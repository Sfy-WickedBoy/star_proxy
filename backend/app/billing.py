from __future__ import annotations

import asyncio
import csv
import io
import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from .admin_auth import AdminPrincipal
from .database import Database, _legacy_price_origin
from .errors import ApiError
from . import seedream, ark_audio, ark_coze, vega
from . import vega_image, vega_vl
from .modeltop import (MODELTOP_FX, MODELTOP_FX_SOURCE_URL, MODELTOP_FX_TIMESTAMP,
                      MODELTOP_RATE_VERSION, MODELTOP_RATE_SOURCE_URL, MODELTOP_MODELS, image_token_measurements)
from .platform_billing import platform_sales_measurements
from .token_usage import COMPLETE_TOKENS_SQL, KNOWN_TOKENS_SQL, token_summary
from .official_rates import (
    BYTEPLUS_RATE_SOURCE_URL,
    BYTEPLUS_RATE_VERSION,
    COZE_RATE_SOURCE_URL,
    COZE_RATE_VERSION,
    OFFICIAL_RATES,
    SEEDANCE_DECEMBER_RATES,
    SEEDANCE_SOURCE,
    seedance_rate_version,
    USD_CNY_FX,
    VOLCENGINE_RATE_SOURCE_URL,
    VOLCENGINE_RATE_VERSION,
    VOLCENGINE_SEPTEMBER_RATES,
    VOLCENGINE_SPEECH_RATE_SOURCE_URL,
)


SHANGHAI = timezone(timedelta(hours=8), name="Asia/Shanghai")
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MICROS = Decimal(1_000_000)
TOKEN_UNIT = 1_000_000
VIDEO_RESOLUTIONS = ("480p", "720p", "768p", "1080p")
PRICE_SOURCE_LABELS = {"official": "上游原价", "sales": "平台售价", "mixed": "平台售价与上游原价"}
PRICE_SOURCE_SQL = """CASE WHEN i.status='rated' THEN (
    SELECT CASE WHEN c.reference_rate_id IS NOT NULL THEN 'official'
                WHEN c.sales_rate_id IS NOT NULL THEN 'sales' END
    FROM billing_usage_components c WHERE c.item_id=i.id LIMIT 1
) END"""
RATE_METRICS = {
    "input_tokens", "cached_input_tokens", "output_tokens", "image",
    "video_second", "characters", "audio_second",
}


def current_month(now: datetime | None = None) -> str:
    local = (now or datetime.now(timezone.utc)).astimezone(SHANGHAI)
    return f"{local.year:04d}-{local.month:02d}"


def next_month(month: str) -> str:
    year, value = (int(part) for part in month.split("-"))
    return f"{year + (value == 12):04d}-{1 if value == 12 else value + 1:02d}"


def previous_month(month: str) -> str:
    year, value = (int(part) for part in month.split("-"))
    return f"{year - (value == 1):04d}-{12 if value == 1 else value - 1:02d}"


def validate_month(value: str) -> str:
    if not MONTH_PATTERN.fullmatch(value):
        raise ApiError("账期必须使用YYYY-MM格式", 422, "billing_month_invalid")
    return value


def month_bounds_utc(month: str) -> tuple[str, str]:
    validate_month(month)
    if month < "0002-01" or month > "9999-11":
        raise ApiError("账期超出有效范围", 422, "billing_month_invalid")
    start = datetime.strptime(month + "-01", "%Y-%m-%d").replace(tzinfo=SHANGHAI)
    end_month = next_month(month)
    end = datetime.strptime(end_month + "-01", "%Y-%m-%d").replace(tzinfo=SHANGHAI)
    return (
        start.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        end.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    )


def timestamp_month(value: str | int | float | None) -> str:
    if isinstance(value, (int, float)):
        numeric = float(value)
        if numeric > 10_000_000_000:
            numeric /= 1000
        parsed = datetime.fromtimestamp(numeric, timezone.utc)
    else:
        raw = str(value or "").strip()
        if not raw:
            parsed = datetime.now(timezone.utc)
        else:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
    local = parsed.astimezone(SHANGHAI)
    return f"{local.year:04d}-{local.month:02d}"


def normalize_resolution(value: Any, width: Any = None, height: Any = None) -> str | None:
    raw = str(value or "").strip().lower()
    if raw in {"2k", "4k"}:
        return raw
    if raw in VIDEO_RESOLUTIONS:
        return raw
    if raw.endswith("p") and raw[:-1].isdigit():
        return raw
    try:
        dimensions = [item for item in (int(width or 0), int(height or 0)) if item > 0]
    except (TypeError, ValueError):
        dimensions = []
    if dimensions:
        # Resolution labels refer to the short edge for both landscape and
        # portrait videos (1280x720 and 720x1280 are both 720p).
        short_edge = min(dimensions)
        return min(VIDEO_RESOLUTIONS, key=lambda item: abs(int(item[:-1]) - short_edge))
    return None


def _per_second_resolutions(model: dict[str, Any]) -> tuple[str, ...]:
    # Preserve older cards. New Ark models also expose their actual resolution
    # options through the simple per-second price API, including 4k.
    capabilities = model.get("capabilities") or {}
    if model.get("provider") == "volcengine_ark" and capabilities.get("billingMetric") == "output_tokens":
        return tuple(capabilities["resolutions"])
    return VIDEO_RESOLUTIONS


def yuan_to_micros(value: str) -> int:
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError) as error:
        raise ApiError("金额格式无效", 422, "billing_amount_invalid") from error
    if not amount.is_finite() or amount < 0 or amount > Decimal("100000000"):
        raise ApiError("金额必须在0到1亿元之间", 422, "billing_amount_invalid")
    return int((amount * MICROS).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def signed_yuan_to_micros(value: str) -> int:
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError) as error:
        raise ApiError("调整金额格式无效", 422, "billing_adjustment_invalid") from error
    if not amount.is_finite() or amount == 0 or abs(amount) > Decimal("100000000"):
        raise ApiError("调整金额必须为非零且不超过1亿元", 422, "billing_adjustment_invalid")
    return int((amount * MICROS).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def micros_to_yuan(value: int | None) -> str:
    return f"{(Decimal(int(value or 0)) / MICROS):.6f}"


def _csv_field(value: str | None) -> str:
    text = value or ""
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def _loaded(value: Any, fallback: Any) -> Any:
    try:
        return json.loads(value) if isinstance(value, str) else fallback
    except json.JSONDecodeError:
        return fallback


class BillingManager:
    def __init__(self, database: Database) -> None:
        self.database = database
        self._lock = asyncio.Lock()

    async def maintenance_loop(self) -> None:
        while True:
            try:
                await self.reconcile()
            except Exception:
                # Billing is deliberately outside the customer request path. A later
                # pass or explicit recalculation retries incomplete work.
                pass
            await asyncio.sleep(60)

    @staticmethod
    def _principal_actor(principal: AdminPrincipal) -> str:
        return principal.id

    def _project_exists(self, project_name: str) -> None:
        if not self.database.project_exists(project_name):
            raise ApiError("项目不存在", 404, "project_not_found")

    def _catalog_model(self, alias: str) -> dict[str, Any]:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT alias,display_name,provider,modality,upstream_model,capabilities_json "
                "FROM model_catalog WHERE alias=? AND enabled=1",
                (alias,),
            ).fetchone()
        if row is None:
            raise ApiError("模型不存在或已下架", 404, "billing_model_not_found")
        result = dict(row)
        result["capabilities"] = _loaded(result.pop("capabilities_json"), {})
        return result

    @staticmethod
    def _rate_rows(model: dict[str, Any], prices: dict[str, Any]) -> list[tuple[str, str, int, int]]:
        rules = prices.get("rules")
        if rules is not None:
            if not isinstance(rules, list):
                raise ApiError("价目规则必须为数组", 422, "billing_rate_invalid")
            parsed: list[tuple[str, str, int, int]] = []
            seen: set[tuple[str, str]] = set()
            for rule in rules:
                if not isinstance(rule, dict):
                    raise ApiError("价目规则格式无效", 422, "billing_rate_invalid")
                metric = str(rule.get("metric") or "").strip()
                dimension = str(rule.get("dimension") or "").strip()
                try:
                    unit_size = int(rule.get("unitSize") or 0)
                except (TypeError, ValueError) as error:
                    raise ApiError("计价单位必须为正整数", 422, "billing_rate_invalid") from error
                if metric not in RATE_METRICS or len(dimension) > 80 or unit_size <= 0:
                    raise ApiError("价目规则包含无效的计价指标、维度或单位", 422, "billing_rate_invalid")
                if (metric, dimension) in seen:
                    raise ApiError("同一计价指标和维度不能重复", 422, "billing_rate_invalid")
                price = rule.get("unitPriceYuan")
                if price is None or price == "":
                    continue
                seen.add((metric, dimension))
                parsed.append((metric, dimension, unit_size, yuan_to_micros(str(price))))
            return parsed
        modality = model["modality"]
        rows: list[tuple[str, str, int, int]] = []
        if modality == "text":
            for field, metric in (("inputPerMillionYuan", "input_tokens"), ("outputPerMillionYuan", "output_tokens")):
                value = prices.get(field)
                if value is not None:
                    rows.append((metric, "", TOKEN_UNIT, yuan_to_micros(str(value))))
        elif modality == "image":
            value = prices.get("perImageYuan")
            if value is not None:
                rows.append(("image", "", 1, yuan_to_micros(str(value))))
        elif modality == "embedding":
            value = prices.get("inputPerMillionYuan")
            if value is not None:
                rows.append(("input_tokens", "", TOKEN_UNIT, yuan_to_micros(str(value))))
        elif modality == "audio":
            capabilities = model.get("capabilities") or {}
            metric = capabilities.get("billingMetric")
            unit_size = int(capabilities.get("billingUnit") or 1)
            field = "perTenThousandCharactersYuan" if metric == "characters" else (
                "perHourYuan" if unit_size == 3600 else "perMinuteYuan"
            )
            value = prices.get(field)
            if value is not None:
                rows.append((str(metric), "", unit_size, yuan_to_micros(str(value))))
        else:
            values = prices.get("perSecondByResolution") or {}
            if not isinstance(values, dict):
                raise ApiError("视频单价必须按分辨率填写", 422, "billing_rate_invalid")
            supported = _per_second_resolutions(model)
            for resolution, value in values.items():
                normalized = normalize_resolution(resolution)
                if normalized not in supported:
                    raise ApiError("视频分辨率仅支持" + "、".join(supported), 422, "billing_resolution_invalid")
                if value is not None:
                    rows.append(("video_second", normalized, 1, yuan_to_micros(str(value))))
        return rows

    def set_rate(self, alias: str, effective_month: str, prices: dict[str, Any], actor: AdminPrincipal) -> dict[str, Any]:
        self._set_sales_rate(alias, effective_month, prices, actor)
        return self.get_rate(alias, effective_month)

    def _set_sales_rate(self, alias: str, effective_month: str, prices: dict[str, Any], actor: AdminPrincipal) -> None:
        """Store a new sales-card revision without mutating historical price rows."""
        validate_month(effective_month)
        if effective_month < current_month():
            raise ApiError("不能修改已结束账期的价目", 409, "billing_period_closed")
        rows = self._rate_rows(self._catalog_model(alias), prices)
        if any(_legacy_price_origin(dimension)[0] != "original" for _, dimension, _, _ in rows):
            raise ApiError("销售价格不能包含渠道维度", 422, "billing_rate_invalid")
        if not rows:
            raise ApiError("请至少填写一条销售价格", 422, "billing_rate_invalid")
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM billing_statements WHERE billing_month=? AND status IN ('confirmed','paid') LIMIT 1", (effective_month,)).fetchone():
                raise ApiError("该账期已有确认账单，不能修改价目", 409, "billing_period_closed")
            connection.execute("INSERT OR IGNORE INTO billing_sales_card_resets(model_alias,effective_month) VALUES (?,?)", (alias, effective_month))
            connection.execute("UPDATE billing_sales_rates SET active=0 WHERE model_alias=? AND effective_month=? AND active=1", (alias, effective_month))
            for metric, dimension, unit_size, amount in rows:
                revision = connection.execute("SELECT COALESCE(MAX(revision),0)+1 FROM billing_sales_rates WHERE model_alias=? AND metric=? AND dimension=? AND effective_month=?", (alias, metric, dimension, effective_month)).fetchone()[0]
                connection.execute("INSERT INTO billing_sales_rates(id,model_alias,metric,dimension,effective_month,unit_size,unit_price_micros,revision,created_by) VALUES (?,?,?,?,?,?,?,?,?)", (f"bsale_{uuid.uuid4().hex}", alias, metric, dimension, effective_month, unit_size, amount, revision, actor.id))
            connection.execute("UPDATE billing_sales_migration_conflicts SET status='resolved',resolved_by=?,resolved_at=CURRENT_TIMESTAMP WHERE model_alias=? AND status='pending'", (actor.id, alias))

    def _resolved_sales_rates(self, alias: str, month: str) -> list[dict[str, Any]]:
        validate_month(month)
        with self.database.connect() as connection:
            return self._sales_rows(connection, alias, month)

    @staticmethod
    def _sales_rows(connection: Any, alias: str, month: str) -> list[dict[str, Any]]:
        rows = connection.execute("""
            SELECT r.* FROM billing_sales_rates r JOIN (
                SELECT metric,dimension,MAX(effective_month) AS effective_month FROM billing_sales_rates
                WHERE model_alias=? AND effective_month<=? AND effective_month>=COALESCE((
                    SELECT MAX(effective_month) FROM billing_sales_card_resets
                    WHERE model_alias=? AND effective_month<=?
                ), '') AND active=1 GROUP BY metric,dimension
            ) latest USING (metric,dimension,effective_month) WHERE r.model_alias=? AND r.active=1
        """, (alias, month, alias, month, alias))
        return [dict(row) for row in rows]

    @classmethod
    def _effective_rates(cls, connection: Any, alias: str, month: str) -> list[dict[str, Any]]:
        """Select one card for both measurement and pricing. Never mix billing units."""
        if connection.execute(
            "SELECT 1 FROM billing_sales_migration_conflicts WHERE model_alias=? AND status='pending'", (alias,)
        ).fetchone():
            return []
        sales = cls._sales_rows(connection, alias, month)
        if sales or connection.execute(
            "SELECT 1 FROM platform_meter_cutovers WHERE effective_month<=?", (month,)
        ).fetchone():
            return sales

        # Use the catalog's primary list, independent of routing. Historical Vega
        # site cards do not describe TokenHub, and secondary cards are not substitutes.
        model = connection.execute("SELECT provider FROM model_catalog WHERE alias=?", (alias,)).fetchone()
        family = {
            "volcengine_ark": "volcengine", "volcengine_speech": "volcengine",
            "byteplus_modelark": "byteplus", "modeltop": "modeltop",
        }.get(model["provider"] if model else None)
        if not family:
            return []
        rows = connection.execute("""
            SELECT legacy_rate_id,metric,dimension,effective_month,unit_size,unit_price_micros,source
            FROM billing_reference_rates WHERE model_alias=? AND effective_month<=? AND source LIKE ?
            ORDER BY effective_month DESC,source DESC,metric,dimension
        """, (alias, month, f"system:{family}:%"))
        rules = {}
        version = None
        for row in rows:
            snapshot = (row["effective_month"], row["source"])
            if version is not None and snapshot != version:
                break
            version = snapshot
            origin, dimension = _legacy_price_origin(row["dimension"])
            if origin != ("modeltop" if family == "modeltop" else "original"):
                continue
            key = (row["metric"], dimension)
            if key in rules or row["unit_size"] <= 0 or row["unit_price_micros"] < 0:
                return []
            rules[key] = dict(row, dimension=dimension)
        return list(rules.values())

    def _resolved_rates(self, alias: str, month: str) -> list[dict[str, Any]]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT r.* FROM billing_model_rates r JOIN ("
                "SELECT metric,resolution,MAX(effective_month) AS effective_month FROM billing_model_rates "
                "WHERE model_alias=? AND effective_month<=? GROUP BY metric,resolution"
                ") latest ON latest.metric=r.metric AND latest.resolution=r.resolution "
                "AND latest.effective_month=r.effective_month WHERE r.model_alias=?",
                (alias, month, alias),
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _editable_rule_templates(model: dict[str, Any]) -> list[dict[str, Any]]:
        if model.get("alias") in seedream.MODELS:
            return [{"metric": "image", "dimension": dim, "unitSize": 1, "unitPriceYuan": None}
                    for dim in seedream.PRICES[model["alias"]]]
        if model.get("alias") == ark_audio.ALIAS:
            return [{"metric": "audio_second", "dimension": dim, "unitSize": 60, "unitPriceYuan": None}
                    for dim in ark_audio.PRICES]
        if model.get("provider") == "vega":
            if model["alias"] in vega_image.MODELS:
                return [{"metric": "image", "dimension": dimension, "unitSize": 1, "unitPriceYuan": None}
                        for dimension in vega_image.RATE_DIMENSIONS]
            if model["alias"] in vega_vl.MODELS:
                return [{"metric": metric, "dimension": dimension, "unitSize": unit, "unitPriceYuan": None}
                        for metric, dimension, unit, _ in vega_vl.RATES[model["alias"]]]
            return [{"metric": metric, "dimension": dimension, "unitSize": unit, "unitPriceYuan": None}
                    for metric, dimension, unit, _ in vega.VEGA_RATES[model["alias"]]]
        modality = model["modality"]
        if modality == "text":
            raw = (("input_tokens", "", TOKEN_UNIT), ("output_tokens", "", TOKEN_UNIT))
        elif modality == "image":
            if model.get("capabilities", {}).get("imageTokenBilling"):
                return [{"metric": metric, "dimension": dimension, "unitSize": TOKEN_UNIT, "unitPriceYuan": None}
                        for metric, dimension in (("input_tokens", "text"), ("input_tokens", "image"),
                                                  ("output_tokens", "image"), ("cached_input_tokens", ""))]
            threshold = model.get("capabilities", {}).get("billingPixelThreshold")
            raw = (
                (("image", f"output:le{threshold}", 1), ("image", f"output:gt{threshold}", 1), ("image", "input:after_first", 1))
                if threshold else (("image", "", 1),)
            )
        elif modality == "embedding":
            raw = (("input_tokens", "", TOKEN_UNIT),)
        elif modality == "audio":
            capabilities = model.get("capabilities") or {}
            raw = ((str(capabilities.get("billingMetric") or "audio_second"), "", int(capabilities.get("billingUnit") or 60)),)
        elif (model["provider"] in {"byteplus_modelark", "modeltop"}
              or model.get("capabilities", {}).get("billingMetric") == "output_tokens"):
            capabilities = model.get("capabilities") or {}
            raw = tuple(
                ("output_tokens", f"{resolution}:{variant}", TOKEN_UNIT)
                for resolution in capabilities["resolutions"]
                for variant in ("no_video", "video")
            )
        else:
            raw = tuple(("video_second", resolution, 1) for resolution in VIDEO_RESOLUTIONS)
        return [
            {"metric": metric, "dimension": dimension, "unitSize": unit_size, "unitPriceYuan": None}
            for metric, dimension, unit_size in raw
        ]

    @staticmethod
    def _platform_rule_templates(model: dict[str, Any]) -> list[dict[str, Any]]:
        """Draft units for the platform meter; never derive new prices from old units."""
        modality, capabilities = model["modality"], model.get("capabilities") or {}
        if model.get("alias") in {ark_audio.ALIAS, seedream.V55}:
            return BillingManager._editable_rule_templates(model)
        units: list[tuple[str, str, int]] = []
        if modality == "text":
            units.extend((("input_tokens", "", TOKEN_UNIT), ("output_tokens", "", TOKEN_UNIT)))
            if capabilities.get("imageInput"):
                units.append(("image", "input", 1))
        elif modality == "embedding":
            units.append(("input_tokens", "", TOKEN_UNIT))
            if "image" in capabilities.get("inputTypes", []):
                units.append(("image", "input", 1))
            if "video" in capabilities.get("inputTypes", []):
                units.append(("video_second", "input", 1))
        elif modality == "image":
            if capabilities.get("imageInput"):
                units.append(("image", "input", 1))
            units.append(("image", "output", 1))
            if model.get("alias") == seedream.PRO:
                units.extend(("image", dim, 1) for dim in seedream.PRICES[seedream.PRO] if "layer_" in dim)
        elif modality == "video":
            if capabilities.get("image"):
                units.append(("image", "input", 1))
            if capabilities.get("audio"):
                units.append(("audio_second", "input", 1))
            if capabilities.get("video"):
                units.append(("video_second", "input", 1))
            resolutions = capabilities.get("resolutions") or []
            if resolutions:
                variants = ("no_video", "video") if capabilities.get("video") else ("no_video",)
                units.extend(("video_second", f"output:{resolution.lower()}:{variant}", 1)
                             for resolution in resolutions for variant in variants)
            else:
                units.append(("video_second", "output", 1))
        elif modality == "audio":
            if capabilities.get("speech"):
                units.append(("characters", "", 10_000))
            elif capabilities.get("transcriptions"):
                units.append(("audio_second", "input", 1))
            elif capabilities.get("audioGenerations"):
                units.append(("audio_second", "output", 1))
        return [{"metric": metric, "dimension": dimension, "unitSize": size, "unitPriceYuan": None}
                for metric, dimension, size in units]

    def platform_rate_draft(self, alias: str, month: str) -> dict[str, Any]:
        validate_month(month)
        model = self._catalog_model(alias)
        templates = self._platform_rule_templates(model)
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT metric,dimension,unit_size,unit_price_micros FROM platform_sales_rate_drafts "
                "WHERE model_alias=? AND effective_month=?", (alias, month),
            ).fetchall()
        prices = {(row["metric"], row["dimension"], row["unit_size"]): micros_to_yuan(row["unit_price_micros"])
                  for row in rows}
        rules = [{**rule, "unitPriceYuan": prices.get((rule["metric"], rule["dimension"], rule["unitSize"]))}
                 for rule in templates]
        return {"model": alias, "month": month, "rules": rules, "complete": bool(rules) and all(
            rule["unitPriceYuan"] is not None for rule in rules
        )}

    def set_platform_rate_draft(self, alias: str, month: str, prices: dict[str, Any], actor: AdminPrincipal,
                                *, source_ip: str | None = None, user_agent: str | None = None) -> dict[str, Any]:
        validate_month(month)
        if month < current_month():
            raise ApiError("不能修改已结束账期的平台价目", 409, "billing_period_closed")
        model = self._catalog_model(alias)
        templates = self._platform_rule_templates(model)
        allowed = {(row["metric"], row["dimension"], row["unitSize"]) for row in templates}
        if not isinstance(prices.get("rules"), list):
            raise ApiError("平台价目必须按规则填写", 422, "billing_rate_invalid")
        rows = self._rate_rows(model, prices)
        if any((metric, dimension, size) not in allowed for metric, dimension, size, _ in rows):
            raise ApiError("平台价目与模型计量单位不匹配", 422, "billing_rate_invalid")
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM platform_meter_cutovers WHERE effective_month<=?", (month,)).fetchone():
                raise ApiError("平台计量已生效或已排期，不能修改该草稿", 409, "platform_meter_cutover_locked")
            before = [dict(row) for row in connection.execute(
                "SELECT metric,dimension,unit_size,unit_price_micros FROM platform_sales_rate_drafts "
                "WHERE model_alias=? AND effective_month=? ORDER BY metric,dimension", (alias, month),
            ).fetchall()]
            connection.execute("DELETE FROM platform_sales_rate_drafts WHERE model_alias=? AND effective_month=?", (alias, month))
            for metric, dimension, size, amount in rows:
                connection.execute(
                    "INSERT INTO platform_sales_rate_drafts(model_alias,effective_month,metric,dimension,unit_size,unit_price_micros,updated_by) "
                    "VALUES (?,?,?,?,?,?,?)", (alias, month, metric, dimension, size, amount, actor.id),
                )
            self.database.write_admin_audit(
                actor=actor.username, actor_id=actor.id, source_ip=source_ip, user_agent=user_agent,
                action="billing.platform_rate_draft.update", target_type="billing_model_rate",
                target_id=f"{alias}:{month}", before={"rules": before},
                after={"rules": [{"metric": metric, "dimension": dimension, "unitSize": size,
                                   "unitPriceMicros": amount} for metric, dimension, size, amount in rows]},
                connection=connection,
            )
        return self.platform_rate_draft(alias, month)

    def platform_cutover_readiness(self, month: str) -> dict[str, Any]:
        validate_month(month)
        from .platform_meter_readiness import catalog_cutover_readiness

        return catalog_cutover_readiness(self, month)

    def activate_platform_cutover(
        self,
        month: str,
        actor: AdminPrincipal,
        *,
        source_ip: str | None = None,
        user_agent: str | None = None,
    ) -> dict[str, Any]:
        """Promote a fully priced platform catalog and schedule one immutable cutoff."""
        validate_month(month)
        earliest = next_month(current_month())
        if month < earliest:
            raise ApiError("平台计量切换必须从下一个完整账期生效", 409, "platform_cutover_month_invalid")
        from .platform_meter_readiness import catalog_cutover_readiness

        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM platform_meter_cutovers LIMIT 1").fetchone():
                raise ApiError("平台计量切换已排期，不能重复创建", 409, "platform_cutover_exists")
            readiness = catalog_cutover_readiness(self, month)
            if not readiness["ready"]:
                missing = [item for item in readiness["operations"] if not item["ready"]]
                raise ApiError(
                    "当前模型目录仍有计量规则或价目未就绪", 409, "platform_cutover_not_ready",
                    details={"month": month, "missingOperations": missing[:100]},
                )
            if connection.execute(
                "SELECT 1 FROM billing_statements WHERE billing_month=? AND status IN ('confirmed','paid') LIMIT 1",
                (month,),
            ).fetchone():
                raise ApiError("该账期已有确认账单，不能安排平台计量切换", 409, "billing_period_closed")

            aliases = sorted({item["model"] for item in readiness["operations"]})
            promoted = 0
            for alias in aliases:
                rows = connection.execute(
                    "SELECT metric,dimension,unit_size,unit_price_micros FROM platform_sales_rate_drafts "
                    "WHERE model_alias=? AND effective_month=? ORDER BY metric,dimension",
                    (alias, month),
                ).fetchall()
                if not rows:
                    raise ApiError("平台价目草稿在切换时发生变化", 409, "platform_cutover_not_ready")
                connection.execute(
                    "INSERT OR IGNORE INTO billing_sales_card_resets(model_alias,effective_month) VALUES (?,?)",
                    (alias, month),
                )
                connection.execute(
                    "UPDATE billing_sales_rates SET active=0 WHERE model_alias=? AND effective_month=? AND active=1",
                    (alias, month),
                )
                for row in rows:
                    revision = connection.execute(
                        "SELECT COALESCE(MAX(revision),0)+1 FROM billing_sales_rates "
                        "WHERE model_alias=? AND metric=? AND dimension=? AND effective_month=?",
                        (alias, row["metric"], row["dimension"], month),
                    ).fetchone()[0]
                    connection.execute(
                        "INSERT INTO billing_sales_rates(id,model_alias,metric,dimension,effective_month,unit_size,unit_price_micros,revision,created_by) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (f"bsale_{uuid.uuid4().hex}", alias, row["metric"], row["dimension"], month,
                         row["unit_size"], row["unit_price_micros"], revision, actor.id),
                    )
                promoted += len(rows)

            connection.execute("INSERT INTO platform_meter_cutovers(effective_month) VALUES (?)", (month,))
            self.database.write_admin_audit(
                actor=actor.username,
                actor_id=actor.id,
                source_ip=source_ip,
                user_agent=user_agent,
                action="billing.platform_meter.cutover",
                target_type="platform_meter_cutover",
                target_id=month,
                before={"effectiveMonth": None},
                after={"effectiveMonth": month, "modelCount": len(aliases), "rateCount": promoted},
                connection=connection,
            )
        return {"effectiveMonth": month, "ready": True, "modelCount": len(aliases), "rateCount": promoted}

    def set_platform_operation_status(
        self,
        alias: str,
        operation: str,
        status: str,
        reason: str,
        actor: AdminPrincipal,
        *,
        source_ip: str | None = None,
        user_agent: str | None = None,
    ) -> dict[str, str]:
        from .platform_meter_registry import get_meter_rule

        if get_meter_rule(alias, operation) is None:
            raise ApiError("模型操作没有平台计量规则", 404, "platform_meter_operation_not_found")
        if status not in {"active", "paused"}:
            raise ApiError("平台模型操作状态无效", 422, "platform_meter_operation_status_invalid")
        note = reason.strip()
        if not note or len(note) > 256:
            raise ApiError("请填写不超过256字的操作原因", 422, "platform_meter_operation_reason_invalid")
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not connection.execute("SELECT 1 FROM platform_meter_cutovers LIMIT 1").fetchone():
                raise ApiError("平台计量尚未切换，不能执行平台计量回滚", 409, "platform_cutover_not_active")
            before_row = connection.execute(
                "SELECT status,reason FROM platform_meter_operation_controls WHERE model_alias=? AND operation=?",
                (alias, operation),
            ).fetchone()
            before = dict(before_row) if before_row else {"status": "active", "reason": ""}
            connection.execute(
                "INSERT INTO platform_meter_operation_controls(model_alias,operation,status,reason,updated_by,updated_at) "
                "VALUES (?,?,?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(model_alias,operation) DO UPDATE SET "
                "status=excluded.status,reason=excluded.reason,updated_by=excluded.updated_by,updated_at=CURRENT_TIMESTAMP",
                (alias, operation, status, note, actor.id),
            )
            self.database.write_admin_audit(
                actor=actor.username,
                actor_id=actor.id,
                source_ip=source_ip,
                user_agent=user_agent,
                action=f"billing.platform_meter.operation.{status}",
                target_type="platform_meter_operation",
                target_id=f"{alias}:{operation}",
                before=before,
                after={"status": status, "reason": note},
                connection=connection,
            )
        return {"model": alias, "operation": operation, "status": status, "reason": note}

    def get_rate(self, alias: str, month: str, provider_filter: str | None = None) -> dict[str, Any]:
        validate_month(month)
        model = self._catalog_model(alias)
        with self.database.connect() as connection:
            effective = self._effective_rates(connection, alias, month)
            conflict = connection.execute("SELECT status,candidates_json FROM billing_sales_migration_conflicts WHERE model_alias=?", (alias,)).fetchone()
            reference_rows = connection.execute("SELECT metric,dimension,effective_month,unit_size,unit_price_micros,source FROM billing_reference_rates WHERE model_alias=? AND effective_month<=? ORDER BY source,effective_month DESC,metric,dimension", (alias, month)).fetchall()
        rows = [dict(row, resolution=row["dimension"]) for row in effective if "id" in row]
        candidates: dict[str, dict[tuple[str, str], dict[str, Any]]] = {}
        if conflict and conflict["status"] == "pending":
            for old in _loaded(conflict["candidates_json"], []):
                if old["effective_month"] > month:
                    continue
                origin, dimension = _legacy_price_origin(old["resolution"])
                key = (old["metric"], dimension)
                bucket = candidates.setdefault(origin, {})
                if key not in bucket or bucket[key]["sourceMonth"] < old["effective_month"]:
                    bucket[key] = {"metric": old["metric"], "dimension": dimension, "unitSize": old["unit_size"], "unitPriceYuan": micros_to_yuan(old["unit_price_micros"]), "sourceMonth": old["effective_month"]}
        prices: dict[str, Any]
        simple_rows = [row for row in rows if not row["resolution"]]
        if model["modality"] == "text":
            mapped = {row["metric"]: micros_to_yuan(row["unit_price_micros"]) for row in simple_rows}
            prices = {
                "inputPerMillionYuan": mapped.get("input_tokens"),
                "outputPerMillionYuan": mapped.get("output_tokens"),
            }
        elif model["modality"] == "image":
            row = next((item for item in simple_rows if item["metric"] == "image"), None)
            prices = {"perImageYuan": micros_to_yuan(row["unit_price_micros"]) if row else None}
        elif model["modality"] == "embedding":
            row = next((item for item in simple_rows if item["metric"] == "input_tokens"), None)
            prices = {"inputPerMillionYuan": micros_to_yuan(row["unit_price_micros"]) if row else None}
        elif model["modality"] == "audio":
            capabilities = model.get("capabilities") or {}
            metric = capabilities.get("billingMetric")
            unit_size = int(capabilities.get("billingUnit") or 1)
            row = next((item for item in simple_rows if item["metric"] == metric), None)
            field = "perTenThousandCharactersYuan" if metric == "characters" else (
                "perHourYuan" if unit_size == 3600 else "perMinuteYuan"
            )
            prices = {field: micros_to_yuan(row["unit_price_micros"]) if row else None}
        else:
            mapped = {
                row["resolution"]: micros_to_yuan(row["unit_price_micros"])
                for row in rows if row["metric"] == "video_second"
            }
            prices = {"perSecondByResolution": {res: mapped.get(res) for res in _per_second_resolutions(model)}}
        effective_rules = [
            {
                "metric": row["metric"],
                "dimension": row["dimension"],
                "unitSize": row["unit_size"],
                "unitPriceYuan": micros_to_yuan(row["unit_price_micros"]),
                "sourceMonth": row["effective_month"],
            }
            for row in sorted(effective, key=lambda item: (item["metric"], item["dimension"]))
        ]
        rules = effective_rules if rows else []
        provider = model["provider"]
        if provider == "vega":
            official = {"version": vega.VEGA_VERSION, "url": vega.VEGA_SOURCE, "currency": "CNY",
                        "fxRateToCny": str(vega.VEGA_FX), "fxSource": vega.VEGA_FX_SOURCE,
                        "fxTimestamp": vega.VEGA_FX_TIMESTAMP,
                        "note": "国内站人民币刊例价；international维度为国际站USD按汇率快照折算"}
            if alias in vega_image.MODELS:
                official = {"version": vega_image.VERSION, "currency": "CNY",
                            "document": "3. Vega-Image - 生图模型.pdf",
                            "note": "用户提供的Vega-Image刊例价；仅国内站，国际站需人工配置"}
            elif alias in vega_vl.MODELS:
                official.pop("url")
                official["document"] = "Vega-VL 刊例价.pdf"
        elif provider == "modeltop":
            official = {"version": MODELTOP_RATE_VERSION, "url": MODELTOP_RATE_SOURCE_URL,
                        "currency": "USD", "fxRateToCny": str(MODELTOP_FX),
                        "fxSource": MODELTOP_FX_SOURCE_URL, "fxTimestamp": MODELTOP_FX_TIMESTAMP}
        elif provider == "byteplus_modelark":
            official = {"version": BYTEPLUS_RATE_VERSION, "url": BYTEPLUS_RATE_SOURCE_URL,
                        "currency": "USD", "fxRateToCny": str(USD_CNY_FX)}
        elif provider == "volcengine_speech":
            official = {"version": VOLCENGINE_RATE_VERSION, "url": VOLCENGINE_SPEECH_RATE_SOURCE_URL}
        elif alias in seedream.MODELS and provider == "volcengine_ark" and month >= seedream.VERSION[:7]:
            official = {"version": seedream.VERSION, "url": seedream.SOURCE, "currency": "CNY"}
        elif provider == "volcengine_ark" and alias == ark_audio.ALIAS:
            official = {"version": ark_audio.VERSION, "url": ark_audio.SOURCE, "currency": "CNY"}
        elif provider == "volcengine_ark" and alias == ark_coze.ALIAS:
            official = {"version": COZE_RATE_VERSION, "url": COZE_RATE_SOURCE_URL}
        elif provider == "volcengine_ark" and alias in SEEDANCE_DECEMBER_RATES and month >= seedance_rate_version(alias)[:7]:
            version = seedance_rate_version(alias)
            official = {"version": version, "url": SEEDANCE_SOURCE}
            reference_rows = [row for row in reference_rows if not (
                row["source"].startswith("system:volcengine:") and row["effective_month"] < version[:7]
            )]
        elif provider == "volcengine_ark" and alias in VOLCENGINE_SEPTEMBER_RATES:
            official = {"version": VOLCENGINE_RATE_VERSION, "url": VOLCENGINE_RATE_SOURCE_URL}
        else:
            official = None
        editable_rules = rules or self._editable_rule_templates(model)
        if provider == "vega" and not rules:
            unique: dict[tuple[str, str], dict[str, Any]] = {}
            for rule in self._editable_rule_templates(model):
                dimension = _legacy_price_origin(rule["dimension"])[1]
                unique.setdefault((rule["metric"], dimension), {**rule, "dimension": dimension})
            editable_rules = list(unique.values())
        return {
            "model": model["alias"],
            "displayName": model["display_name"],
            "provider": provider_filter or model["provider"],
            "modality": model["modality"],
            "billingMetric": model.get("capabilities", {}).get("billingMetric"),
            "billingUnit": model.get("capabilities", {}).get("billingUnit"),
            "month": month,
            "sourceMonths": sorted({row["effective_month"] for row in rows}),
            "prices": prices,
            "rules": rules,
            "effectiveRules": effective_rules,
            "priceSource": "sales" if rules else "official" if effective_rules else None,
            "editableRules": editable_rules,
            "configured": bool(rules),
            "migrationConflict": {"status": "pending", "candidates": [{"source": source, "rules": list(group.values())} for source, group in candidates.items()]} if conflict and conflict["status"] == "pending" else None,
            "referenceRates": [{"source": row["source"], "metric": row["metric"], "dimension": row["dimension"], "sourceMonth": row["effective_month"], "unitSize": row["unit_size"], "unitPriceYuan": micros_to_yuan(row["unit_price_micros"])} for row in reference_rows],
            "scope": "global",
            "officialSource": official if alias in OFFICIAL_RATES or provider == "vega" else None,
            "additionalSources": [{"version": MODELTOP_RATE_VERSION, "url": MODELTOP_RATE_SOURCE_URL,
                                   "currency": "USD", "fxRateToCny": str(MODELTOP_FX)}]
                if provider_filter is None and provider != "modeltop" and alias in MODELTOP_MODELS else [],
        }

    def rates(self, month: str, *, recent_first: bool = False) -> list[dict[str, Any]]:
        validate_month(month)
        with self.database.connect() as connection:
            aliases = [row[0] for row in connection.execute(
                "SELECT alias FROM model_catalog WHERE enabled=1 ORDER BY modality,display_name"
            ).fetchall()]
            if recent_first:
                # Count client submissions once, excluding polling and upstream retries.
                calls = dict(connection.execute(
                    "SELECT model_alias, COUNT(*) FROM request_logs "
                    "WHERE log_type='http' AND success=1 AND is_model_call=1 "
                    "AND created_at BETWEEN datetime('now','-7 days') AND CURRENT_TIMESTAMP "
                    "AND model_alias IS NOT NULL GROUP BY model_alias"
                ))
        rates = [self.get_rate(alias, month) for alias in aliases]
        if recent_first:
            # Stable ties retain catalog order. An explicit zero price is configured.
            rates.sort(key=lambda rate: (-calls.get(rate["model"], 0), not rate["configured"]))
        return rates

    def channel_metering(self, alias: str, modality: str, provider: str, month: str) -> dict[str, Any]:
        """Conservative prediction; each completed call still requires actual usage."""
        rate = self.get_rate(alias, month)
        if not rate["effectiveRules"]:
            return {"status": "unknown", "message": "销售价未确认，调用可能待核算", "missingMetrics": []}
        metrics = {rule["metric"] for rule in rate["effectiveRules"]}
        possible = {
            "text": {"input_tokens", "cached_input_tokens", "output_tokens"},
            "image": {"image", "input_tokens", "cached_input_tokens", "output_tokens"},
            "video": {"video_second", "output_tokens", "image"},
            "audio": {"audio_second", "characters"},
            "embedding": {"input_tokens"},
        }.get(modality, set())
        impossible = sorted(metrics - possible)
        if impossible:
            return {"status": "incompatible", "message": "销售价要求模型无法提供的计量，调用将待核算", "missingMetrics": impossible}
        known = {
            ("text", "deepseek"): {"input_tokens", "cached_input_tokens", "output_tokens"},
            ("image", "modeltop"): {"image", "input_tokens", "cached_input_tokens", "output_tokens"},
            ("image", "volcengine_ark"): {"image"},
            ("image", "byteplus_modelark"): {"image"},
            # TokenHub's documented video status response does not expose
            # billable output seconds; only image generation count is known.
            ("video", "vega"): {"image"},
            ("image", "vega"): {"image"},
            ("video", "volcengine_ark"): {"output_tokens"},
            ("video", "byteplus_modelark"): {"output_tokens"},
            ("video", "modeltop"): {"output_tokens"},
            ("embedding", "volcengine_ark"): {"input_tokens"},
            ("audio", "volcengine_ark"): {"audio_second"},
        }.get((modality, provider), set())
        missing = sorted(metrics - known)
        if missing:
            return {"status": "unknown", "message": "渠道能否返回全部计量尚未确认，缺失时待核算", "missingMetrics": missing}
        return {"status": "compatible", "message": "渠道支持所需计量，实际缺失时仍待核算", "missingMetrics": []}

    def public_rates(
        self,
        project_name: str | None,
        available_models: list[dict[str, Any]],
        model_filter: str | None = None,
        *,
        include_references: bool = False,
        personal_wallet: bool = False,
    ) -> dict[str, Any]:
        """Project requests use their own terms. The public catalog passes None
        to obtain list prices without reading any customer or project terms.
        """
        month = current_month()
        terms = self.project_terms(project_name, month) if project_name is not None else {
            "enabled": False, "discountBps": 10_000,
        }
        needle = str(model_filter or "").strip().casefold()
        data: list[dict[str, Any]] = []
        for available in available_models:
            alias = str(available.get("id") or "")
            display_name = str(available.get("display_name") or alias)
            if needle and needle not in alias.casefold() and needle not in display_name.casefold():
                continue
            rate = self.get_rate(alias, month, str(available.get("provider") or self._catalog_model(alias)["provider"]))
            rules = []
            # The personal wallet requires explicitly published prices. Enterprise
            # quotes use the same default card as monthly reconciliation.
            explicit_only = personal_wallet or project_name is None
            for rule in rate["rules" if explicit_only else "effectiveRules"]:
                list_micros = yuan_to_micros(rule["unitPriceYuan"])
                effective_micros = int(
                    (Decimal(list_micros) * Decimal(terms["discountBps"]) / Decimal(10_000))
                    .quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                )
                rules.append({
                    "metric": rule["metric"],
                    "dimension": rule["dimension"] or None,
                    "unit_size": rule["unitSize"],
                    "list_price_yuan": micros_to_yuan(list_micros),
                    "effective_price_yuan": micros_to_yuan(effective_micros),
                })
            data.append({
                "id": alias,
                "object": "model_price",
                "display_name": display_name,
                "modality": rate["modality"],
                "currency": "CNY",
                "tax_inclusive": False,
                "configured": bool(rules),
                "prices": rules,
            })
            if not personal_wallet or not include_references:
                data[-1]["price_source"] = rate["priceSource"] if rules else None
            if include_references:
                data[-1]["reference_rates"] = rate["referenceRates"]
        return {
            "object": "list",
            "month": month,
            "currency": "CNY",
            "tax_inclusive": False,
            "billing_enabled": terms["enabled"],
            "discount_bps": terms["discountBps"],
            "data": data,
        }

    def _terms(self, project_name: str, month: str) -> dict[str, Any] | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM project_billing_terms WHERE project_name=? AND effective_month<=? "
                "ORDER BY effective_month DESC LIMIT 1",
                (project_name, month),
            ).fetchone()
        return dict(row) if row else None

    def project_terms(self, project_name: str, month: str) -> dict[str, Any]:
        validate_month(month)
        self._project_exists(project_name)
        row = self._terms(project_name, month)
        return {
            "projectName": project_name,
            "month": month,
            "enabled": bool(row and row["enabled"]),
            "discountBps": int(row["discount_bps"]) if row else 10000,
            "sourceMonth": row["effective_month"] if row else None,
        }

    def set_project_terms(
        self, project_name: str, effective_month: str, enabled: bool, discount_bps: int, actor: AdminPrincipal
    ) -> dict[str, Any]:
        validate_month(effective_month)
        self._project_exists(project_name)
        if effective_month < current_month():
            raise ApiError("不能修改已结束账期的项目计费规则", 409, "billing_period_closed")
        with self.database.connect() as connection:
            closed = connection.execute(
                "SELECT 1 FROM billing_statements WHERE project_name=? AND billing_month=? "
                "AND status IN ('confirmed','paid')",
                (project_name, effective_month),
            ).fetchone()
            if closed:
                raise ApiError("账单已经确认，不能修改项目计费规则", 409, "billing_statement_locked")
            connection.execute(
                "INSERT INTO project_billing_terms(id,project_name,effective_month,enabled,discount_bps,updated_by) "
                "VALUES (?,?,?,?,?,?) ON CONFLICT(project_name,effective_month) DO UPDATE SET "
                "enabled=excluded.enabled,discount_bps=excluded.discount_bps,updated_by=excluded.updated_by,created_at=CURRENT_TIMESTAMP",
                (f"bterm_{uuid.uuid4().hex}", project_name, effective_month, int(enabled), discount_bps, actor.id),
            )
        return self.project_terms(project_name, effective_month)

    @staticmethod
    def _statement_number(project_name: str, month: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9]", "", project_name.upper())[:12] or "PROJECT"
        return f"RB-{month.replace('-', '')}-{safe}-{uuid.uuid4().hex[:6].upper()}"

    def _ensure_statement(self, connection: Any, project_name: str, month: str) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM billing_statements WHERE project_name=? AND billing_month=?",
            (project_name, month),
        ).fetchone()
        if row:
            return dict(row)
        statement_id = f"bill_{uuid.uuid4().hex}"
        connection.execute(
            "INSERT INTO billing_statements(id,statement_number,project_name,billing_month) VALUES (?,?,?,?)",
            (statement_id, self._statement_number(project_name, month), project_name, month),
        )
        return dict(connection.execute("SELECT * FROM billing_statements WHERE id=?", (statement_id,)).fetchone())

    def _rate_for(self, connection: Any, alias: str, metric: str, resolution: str, month: str,
                  rules: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
        if rules is None:
            rules = self._effective_rates(connection, alias, month)
        return next((r for r in rules if r["metric"] == metric and r["dimension"] == resolution), None)

    @staticmethod
    def _amount(quantity: Decimal, unit_size: int, unit_price_micros: int) -> int:
        amount = quantity * Decimal(unit_price_micros) / Decimal(unit_size)
        return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def _model_alias(self, connection: Any, value: str) -> str | None:
        row = connection.execute(
            "SELECT alias FROM model_catalog WHERE alias=? OR upstream_model=? ORDER BY alias=? DESC LIMIT 1",
            (value, value, value),
        ).fetchone()
        return str(row["alias"]) if row else None

    def _billing_month_for(self, connection: Any, project_name: str, usage_month: str) -> tuple[str, str | None]:
        statement = connection.execute(
            "SELECT status FROM billing_statements WHERE project_name=? AND billing_month=?",
            (project_name, usage_month),
        ).fetchone()
        if statement and statement["status"] in {"confirmed", "paid"}:
            return current_month(), usage_month
        return usage_month, None

    def _upsert_item(
        self,
        connection: Any,
        *,
        source_type: str,
        source_id: str,
        api_key_id: str,
        project_name: str,
        model_alias: str | None,
        occurred_at: str,
        measurements: list[tuple[str, str, Decimal]] | None,
        pending_reason: str | None,
        rate_policy_month: str | None = None,
        rules: list[dict[str, Any]] | None = None,
    ) -> None:
        usage_month = timestamp_month(occurred_at)
        rate_policy_month = rate_policy_month or usage_month
        terms = self._terms(project_name, usage_month)
        if not terms or not terms["enabled"]:
            return
        existing = connection.execute(
            "SELECT i.*,s.status AS statement_status FROM billing_usage_items i "
            "LEFT JOIN billing_statements s ON s.id=i.statement_id WHERE source_type=? AND source_id=?",
            (source_type, source_id),
        ).fetchone()
        if existing and existing["statement_status"] in {"confirmed", "paid"}:
            return
        billing_month, late_from = self._billing_month_for(connection, project_name, usage_month)
        item_id = existing["id"] if existing else f"bitem_{uuid.uuid4().hex}"
        if existing and pending_reason != "provider_outcome_unknown":
            resolution = connection.execute("SELECT measurements_json FROM billing_usage_resolutions WHERE item_id=? AND active=1", (item_id,)).fetchone()
            if resolution:
                stored = _loaded(resolution["measurements_json"], [])
                measurements = [(item["metric"], item["dimension"], Decimal(item["quantity"])) for item in stored]
                pending_reason = None
        status = "pending"
        components: list[tuple[str, str, Decimal, dict[str, Any], int, int]] = []
        list_amount = 0
        net_amount = 0
        reason = pending_reason
        if model_alias is None:
            reason = reason or "model_unmapped"
        elif measurements is None:
            reason = reason or "usage_unknown"
        elif connection.execute("SELECT 1 FROM billing_sales_migration_conflicts WHERE model_alias=? AND status='pending'", (model_alias,)).fetchone():
            reason = "sales_price_conflict"
        else:
            missing: list[str] = []
            for metric, resolution, quantity in measurements:
                rate = self._rate_for(connection, model_alias, metric, resolution, rate_policy_month, rules)
                if rate is None:
                    missing.append(f"{metric}:{resolution}" if resolution else metric)
                    continue
                component_list = self._amount(quantity, rate["unit_size"], rate["unit_price_micros"])
                component_net = int(
                    (Decimal(component_list) * Decimal(terms["discount_bps"]) / Decimal(10000)).quantize(
                        Decimal("1"), rounding=ROUND_HALF_UP
                    )
                )
                components.append((metric, resolution, quantity, rate, component_list, component_net))
                list_amount += component_list
                net_amount += component_net
            if missing:
                reason = "rate_missing:" + ",".join(missing)
            else:
                status = "rated"
                reason = None
        connection.execute(
            "INSERT INTO billing_usage_items(id,source_type,source_id,api_key_id,project_name,model_alias,"
            "usage_month,rate_policy_month,billing_month,late_from_month,occurred_at,status,pending_reason,discount_bps,"
            "list_amount_micros,net_amount_micros,rated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP) "
            "ON CONFLICT(source_type,source_id) DO UPDATE SET model_alias=excluded.model_alias,billing_month=excluded.billing_month,"
            "rate_policy_month=excluded.rate_policy_month,late_from_month=excluded.late_from_month,status=excluded.status,pending_reason=excluded.pending_reason,"
            "discount_bps=excluded.discount_bps,list_amount_micros=excluded.list_amount_micros,"
            "net_amount_micros=excluded.net_amount_micros,rated_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP",
            (
                item_id, source_type, source_id, api_key_id, project_name, model_alias or "unmapped",
                usage_month, rate_policy_month, billing_month, late_from, occurred_at, status, reason,
                terms["discount_bps"], list_amount if status == "rated" else None,
                net_amount if status == "rated" else None,
            ),
        )
        connection.execute("DELETE FROM billing_usage_components WHERE item_id=?", (item_id,))
        if status == "rated":
            for metric, resolution, quantity, rate, component_list, component_net in components:
                connection.execute(
                    "INSERT INTO billing_usage_components(item_id,metric,resolution,quantity,unit_size,sales_rate_id,"
                    "reference_rate_id,unit_price_micros,list_amount_micros,net_amount_micros) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        item_id, metric, resolution, format(quantity, "f"), rate["unit_size"],
                        rate.get("id"), rate.get("legacy_rate_id"),
                        rate["unit_price_micros"], component_list, component_net,
                    ),
                )
        if late_from:
            source_statement = connection.execute(
                "SELECT id FROM billing_statements WHERE project_name=? AND billing_month=?",
                (project_name, late_from),
            ).fetchone()
            if status == "rated" and net_amount:
                target = self._ensure_statement(connection, project_name, billing_month)
                connection.execute(
                    "INSERT INTO billing_adjustments(id,statement_id,amount_micros,reason,adjustment_type,"
                    "source_item_id,source_statement_id,created_by) VALUES (?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(source_item_id) DO UPDATE SET statement_id=excluded.statement_id,"
                    "amount_micros=excluded.amount_micros,reason=excluded.reason",
                    (
                        f"badj_late_{item_id}", target["id"], net_amount,
                        f"{late_from} 账期迟到用量 · {model_alias}", "late_usage", item_id,
                        source_statement["id"] if source_statement else None, "system",
                    ),
                )
            else:
                connection.execute(
                    "DELETE FROM billing_adjustments WHERE source_item_id=?", (item_id,)
                )

    @staticmethod
    def _text_rate_dimension(model_alias: str, input_tokens: int) -> str:
        dimensions = {dimension for _, dimension, _, _ in OFFICIAL_RATES.get(model_alias, ())}
        if "tokens:0-32000" not in dimensions:
            return ""
        if input_tokens <= 32_000:
            return "tokens:0-32000"
        if input_tokens <= 128_000:
            return "tokens:32001-128000"
        return "tokens:128001-256000"

    @staticmethod
    def _image_pixel_bucket(value: Any) -> str | None:
        raw = str(value or "").strip().lower().replace(" ", "")
        match = re.fullmatch(r"(\d+)x(\d+)", raw)
        if match:
            pixels = int(match.group(1)) * int(match.group(2))
            return "output:le2610000" if pixels <= 2_610_000 else "output:gt2610000"
        # Ark size shorthands represent an area class. 1K and 2K remain in the
        # lower official bucket; 4K belongs to the larger output-image bucket.
        if raw in {"1k", "1.5k", "2k"}:
            return "output:le2610000"
        if raw == "4k":
            return "output:gt2610000"
        return None

    @classmethod
    def _relay_measurements(cls, row: dict[str, Any]) -> tuple[list[tuple[str, str, Decimal]] | None, str | None]:
        if row.get("provider") == "vega":
            if row.get("model_alias") in vega_image.MODELS:
                return vega_image.measurements(row)
            if row.get("model_alias") in vega_vl.MODELS:
                return vega_vl.measurements(row)
            return vega.measurements(row)
        if row["modality"] == "text":
            if row["input_tokens"] is None or row["output_tokens"] is None:
                return None, "usage_unknown"
            input_tokens = int(row["input_tokens"])
            cached_tokens = int(row.get("cached_input_tokens") or 0)
            if cached_tokens < 0 or cached_tokens > input_tokens:
                return None, "usage_invalid"
            dimension = cls._text_rate_dimension(str(row.get("model_alias") or ""), input_tokens)
            measurements = [
                ("input_tokens", dimension, Decimal(input_tokens - cached_tokens)),
                ("output_tokens", dimension, Decimal(row["output_tokens"])),
            ]
            if cached_tokens:
                measurements.append(("cached_input_tokens", dimension, Decimal(cached_tokens)))
            return measurements, None
        if row["modality"] == "image":
            if row.get("provider") == "modeltop":
                response = _loaded(row.get("metadata_json"), {}).get("response", {})
                usage = response.get("usage") if isinstance(response, dict) else None
                measurements, reason = image_token_measurements(usage if isinstance(usage, dict) else {})
                return ([(metric, "modeltop:" + dimension, quantity) for metric,dimension,quantity in measurements], None) if measurements is not None else (None, reason)
            if row["generated_images"] is None:
                return None, "usage_unknown"
            alias = row.get("model_alias")
            if alias in {seedream.V55, seedream.PRO}:
                meta = _loaded(row.get("billing_metadata_json"), {})
                layers = bool(meta.get("layerDecomposition"))
                if alias == seedream.V55 or layers:
                    response = _loaded(row.get("metadata_json"), {}).get("response") or {}
                    tiers = seedream.buckets(alias, layers, response.get("data"), row["generated_images"])
                    if not tiers:
                        return None, "image_size_unknown"
                    if alias == seedream.V55:
                        refs = meta.get("inputImageCount")
                        if type(refs) is not int or refs < 0:
                            return None, "usage_unknown"
                        if refs:
                            tiers["input"] = refs
                    return [("image", dim, Decimal(qty)) for dim, qty in tiers.items()], None
            if row.get("model_alias") == "dola-seedream-5.0-pro":
                billing_meta = _loaded(row.get("billing_metadata_json"), {})
                provider_meta = _loaded(row.get("metadata_json"), {})
                response = provider_meta.get("response", {})
                outputs = response.get("data", []) if isinstance(response, dict) else []
                outputs = [item for item in outputs if isinstance(item, dict) and (item.get("url") or item.get("b64_json")) and not item.get("error")]
                if len(outputs) != row["generated_images"]:
                    return None, "image_size_unknown"
                buckets: dict[str, Decimal] = {}
                for image in outputs:
                    size = image.get("size") or billing_meta.get("requestedSize")
                    match = re.fullmatch(r"(\d+)x(\d+)", str(size or ""))
                    if not match or min(int(match[1]), int(match[2])) <= 0:
                        return None, "image_size_unknown"
                    bucket = "output:le2610000" if int(match[1]) * int(match[2]) <= 2610000 else "output:gt2610000"
                    buckets[bucket] = buckets.get(bucket, Decimal(0)) + 1
                input_count = max(0, int(billing_meta.get("inputImageCount") or 0) - 1)
                if input_count:
                    buckets["input:after_first"] = Decimal(input_count)
                return [("image", dimension, count) for dimension, count in buckets.items()], None
            if row.get("model_alias") == "doubao-seedream-5.0-pro":
                billing_meta = _loaded(row.get("billing_metadata_json"), {})
                bucket = cls._image_pixel_bucket(billing_meta.get("requestedSize"))
                if bucket is None:
                    return None, "image_size_unknown"
                measurements = [("image", bucket, Decimal(row["generated_images"]))]
                input_count = max(0, int(billing_meta.get("inputImageCount") or 0) - 1)
                if input_count:
                    measurements.append(("image", "input:after_first", Decimal(input_count)))
                return measurements, None
            return [("image", "", Decimal(row["generated_images"]))], None
        if row["modality"] == "embedding":
            if row["input_tokens"] is None:
                return None, "usage_unknown"
            dimension = str(row.get("usage_dimension") or "").strip()
            if row.get("model_alias") == "doubao-embedding-vision" and dimension not in {"text", "image"}:
                return None, "embedding_input_unknown"
            return [("input_tokens", dimension, Decimal(row["input_tokens"]))], None
        if row["modality"] == "audio":
            capabilities = _loaded(row.get("capabilities_json"), {})
            metric = capabilities.get("billingMetric")
            if metric == "characters":
                if row.get("input_characters") is None:
                    return None, "usage_unknown"
                return [("characters", "", Decimal(row["input_characters"]))], None
            if row.get("audio_seconds") is None or Decimal(str(row["audio_seconds"])) <= 0:
                return None, "usage_unknown"
            dimension = ""
            if row.get("model_alias") == ark_audio.ALIAS:
                dimension = row.get("usage_dimension")
                if dimension not in ark_audio.PRICES:
                    return None, "usage_unknown"
            return [("audio_second", dimension, Decimal(str(row["audio_seconds"])))], None
        billing_meta = _loaded(row.get("billing_metadata_json"), {})
        provider_meta = _loaded(row.get("metadata_json"), {})
        if row.get("provider") in {"volcengine_ark", "byteplus_modelark", "modeltop"}:
            if row.get("output_tokens") is None or int(row["output_tokens"]) <= 0:
                return None, "usage_unknown"
            dimensions = {dimension for _, dimension, _, _ in OFFICIAL_RATES.get(row["model_alias"], ())}
            if dimensions == {""}:
                return [("output_tokens", "", Decimal(row["output_tokens"]))], None
            resolution = normalize_resolution(
                provider_meta.get("resolution") or billing_meta.get("resolution"),
                row.get("video_width"), row.get("video_height"),
            )
            if not resolution:
                return None, "resolution_unknown"
            variant = "video" if billing_meta.get("containsVideoInput") else "no_video"
            prefix = "modeltop:" if row.get("provider") == "modeltop" else ""
            return [("output_tokens", f"{prefix}{resolution}:{variant}", Decimal(row["output_tokens"]))], None
        if row["video_seconds"] is None or Decimal(str(row["video_seconds"])) <= 0:
            return None, "usage_unknown"
        resolution = normalize_resolution(
            provider_meta.get("resolution") or billing_meta.get("resolution"),
            row.get("video_width"), row.get("video_height"),
        )
        if not resolution:
            return None, "resolution_unknown"
        return [("video_second", resolution, Decimal(str(row["video_seconds"])))], None

    @classmethod
    def _sales_measurements(cls, row: dict[str, Any], rules: list[dict[str, Any]]) -> tuple[list[tuple[str, str, Decimal]] | None, str | None]:
        """Translate only recorded quantities into the selected model sales contract."""
        keys = {(rule["metric"], rule["dimension"]) for rule in rules}
        metrics = {metric for metric, _ in keys}
        if row["modality"] == "text":
            if metrics - {"input_tokens", "cached_input_tokens", "output_tokens"}:
                return None, "usage_unsupported"
            if row.get("input_tokens") is None or row.get("output_tokens") is None:
                return None, "usage_unknown"
            total = int(row["input_tokens"])
            cached = row.get("cached_input_tokens")
            if cached is None and "cached_input_tokens" in metrics:
                return None, "cached_usage_unknown"
            cached = int(cached or 0)
            if cached < 0 or cached > total:
                return None, "usage_invalid"
            if "cached_input_tokens" not in metrics:
                cached = 0
            dim = "" if ("input_tokens", "") in keys else cls._text_rate_dimension(str(row.get("model_alias") or ""), total)
            result = [("input_tokens", dim, Decimal(total - cached)), ("output_tokens", dim, Decimal(row["output_tokens"]))]
            if cached:
                result.append(("cached_input_tokens", dim, Decimal(cached)))
            return result, None
        if row["modality"] == "image" and ("image", "") in keys:
            if metrics - {"image"}:
                return None, "usage_unsupported"
            count = row.get("generated_images")
            if count is None or int(count) <= 0:
                return None, "usage_unknown"
            return [("image", "", Decimal(count))], None
        if row["modality"] == "video" and row.get("provider") == "vega" and "video_second" in metrics:
            if metrics - {"video_second", "image"} or ("image" in metrics and ("image", "input:after_five") not in keys):
                return None, "usage_unsupported"
            metadata = _loaded(row.get("metadata_json"), {})
            billing = _loaded(row.get("billing_metadata_json"), {})
            usage = metadata.get("usage", {}).get("vega", {})
            output = vega.number(usage.get("OutputSeconds"))
            video_input = billing.get("containsVideoInput")
            if output is None or output <= 0 or not isinstance(video_input, bool):
                return None, "usage_unknown"
            inputs = vega.number(usage.get("InputSeconds"))
            if video_input and inputs is None:
                return None, "usage_unknown"
            if not video_input and inputs is not None and inputs > 0:
                return None, "usage_invalid"
            resolution = normalize_resolution(metadata.get("resolution") or billing.get("resolution"))
            dimension = "" if ("video_second", "") in keys else f"{resolution}:{'video' if video_input else 'no_video'}"
            if not resolution and dimension:
                return None, "resolution_unknown"
            result = [("video_second", dimension, output + (inputs if video_input else Decimal(0)))]
            if ("image", "input:after_five") in keys:
                images = vega.number(usage.get("InputImageCount"))
                if images is None or images != images.to_integral_value():
                    return None, "usage_unknown"
                result.append(("image", "input:after_five", max(Decimal(0), images - 5)))
            return result, None
        if row["modality"] == "video" and "video_second" in metrics:
            if metrics - {"video_second"}:
                return None, "usage_unsupported"
            seconds = row.get("video_seconds")
            if seconds is None or Decimal(str(seconds)) <= 0:
                return None, "usage_unknown"
            metadata = _loaded(row.get("metadata_json"), {})
            billing = _loaded(row.get("billing_metadata_json"), {})
            resolution = normalize_resolution(metadata.get("resolution") or billing.get("resolution"), row.get("video_width"), row.get("video_height"))
            dimension = "" if ("video_second", "") in keys else resolution
            if dimension is None:
                return None, "resolution_unknown"
            return [("video_second", dimension, Decimal(str(seconds)))], None
        if row["modality"] == "video" and "output_tokens" in metrics and any(d.endswith(":video") or d.endswith(":no_video") for _, d in keys):
            metadata = _loaded(row.get("billing_metadata_json"), {})
            if not isinstance(metadata.get("containsVideoInput"), bool):
                return None, "video_input_unknown"
        measured, reason = cls._relay_measurements(row)
        if measured is None:
            return None, reason
        normalized: dict[tuple[str, str], Decimal] = {}
        for metric, raw_dimension, quantity in measured:
            dimension = _legacy_price_origin(raw_dimension)[1]
            if (metric, dimension) not in keys and (metric, "") in keys:
                dimension = ""
            key = (metric, dimension)
            normalized[key] = normalized.get(key, Decimal(0)) + quantity
        if metrics - {metric for metric, _ in normalized}:
            return None, "usage_unknown"
        return [(metric, dimension, quantity) for (metric, dimension), quantity in normalized.items()], None

    def _collect_sources(self, connection: Any) -> set[tuple[str, str]]:
        touched: set[tuple[str, str]] = set()
        cards: dict[tuple[str, str], list[dict[str, Any]]] = {}

        def rules_for(alias: str, month: str) -> list[dict[str, Any]]:
            if (alias, month) not in cards:
                cards[alias, month] = self._effective_rates(connection, alias, month)
            return cards[alias, month]

        cutoff = connection.execute("SELECT MIN(effective_month) FROM platform_meter_cutovers").fetchone()[0]
        relay_rows = connection.execute(
            "SELECT u.*,m.modality,c.provider,m.capabilities_json,t.metadata_json,t.billing_metadata_json,"
            "t.created_at AS task_created_at,"
            "p.status AS platform_status,p.metrics_json AS platform_metrics_json,"
            "p.measurement_method AS platform_measurement_method,p.pending_reason AS platform_pending_reason "
            "FROM inference_usage u "
            "JOIN model_catalog m ON m.alias=u.model_alias JOIN provider_channels c ON c.id=u.channel_id LEFT JOIN inference_tasks t ON t.id=u.task_id "
            "LEFT JOIN platform_usage_measurements p ON p.usage_id=u.id "
            "WHERE u.status IN ('succeeded','unknown') ORDER BY u.created_at"
        ).fetchall()
        for raw in relay_rows:
            row = dict(raw)
            policy_month = timestamp_month(row.get("meter_policy_started_at") or row.get("task_created_at") or row["created_at"])
            # Preserve the legacy completion-month rules unless a request crosses
            # the platform cutover, or began under the new platform policy.
            rate_month = policy_month if cutoff is not None and timestamp_month(row["created_at"]) >= cutoff else timestamp_month(row["created_at"])
            sales_rules = rules_for(row["model_alias"], rate_month)
            if row["status"] == "unknown":
                measurements, reason = None, "provider_outcome_unknown"
            elif cutoff is not None and timestamp_month(row.get("meter_policy_started_at") or row.get("task_created_at") or row["created_at"]) >= cutoff:
                platform = None if row["platform_status"] is None else {
                    "status": row["platform_status"], "metrics_json": row["platform_metrics_json"],
                    "measurement_method": row["platform_measurement_method"], "pending_reason": row["platform_pending_reason"],
                }
                measurements, reason = platform_sales_measurements(platform, sales_rules)
            else:
                measurements, reason = self._sales_measurements(row, sales_rules)
            self._upsert_item(
                connection,
                source_type="relay", source_id=row["id"], api_key_id=row["api_key_id"],
                project_name=row["project_name"], model_alias=row["model_alias"],
                occurred_at=row["created_at"], measurements=measurements, pending_reason=reason, rate_policy_month=rate_month,
                rules=sales_rules,
            )
            touched.add((row["project_name"], timestamp_month(row["created_at"])))
        legacy_rows = connection.execute(
            "SELECT u.*,t.record_json,t.status AS task_status FROM video_usage u "
            "LEFT JOIN video_tasks t ON t.api_key_id=u.api_key_id AND t.task_id=u.task_id ORDER BY u.created_at"
        ).fetchall()
        for raw in legacy_rows:
            row = dict(raw)
            record = _loaded(row.get("record_json"), {})
            alias = self._model_alias(connection, row["model"])
            status = str(row.get("task_status") or record.get("status") or "").lower()
            # A video_usage row can be written before a legacy task reaches its
            # terminal state. Failed, canceled and in-flight tasks are not usage
            # gaps: they are deliberately excluded from billing. Confirmation
            # separately checks for unfinished tasks in the statement period.
            if status and status not in {"succeeded", "success"}:
                continue
            measurements = None
            reason = None
            official_rules = OFFICIAL_RATES.get(alias or "", ())
            token_dimensions = {dimension for metric, dimension, _, _ in official_rules if metric == "output_tokens"}
            if token_dimensions:
                output_tokens = row.get("output_tokens")
                if output_tokens is None or int(output_tokens) <= 0:
                    reason = "usage_unknown"
                elif token_dimensions == {""}:
                    measurements = [("output_tokens", "", Decimal(output_tokens))]
                else:
                    resolution = normalize_resolution(record.get("resolution"))
                    if not resolution:
                        reason = "resolution_unknown"
                    else:
                        assets = record.get("assets") if isinstance(record.get("assets"), list) else []
                        contains_video = any(
                            isinstance(asset, dict) and str(asset.get("assetType") or "").lower() == "video"
                            for asset in assets
                        )
                        variant = "video" if contains_video else "no_video"
                        measurements = [("output_tokens", f"{resolution}:{variant}", Decimal(output_tokens))]
            else:
                try:
                    duration = Decimal(str(record.get("duration")))
                except (InvalidOperation, TypeError):
                    duration = Decimal(0)
                resolution = normalize_resolution(record.get("resolution"))
                if duration > 0 and resolution:
                    measurements = [("video_second", resolution, duration)]
                else:
                    reason = "usage_unknown" if duration <= 0 else "resolution_unknown"
            self._upsert_item(
                connection,
                source_type="legacy_video", source_id=f"{row['api_key_id']}:{row['task_id']}",
                api_key_id=row["api_key_id"], project_name=row["project_name"], model_alias=alias,
                occurred_at=row["created_at"], measurements=measurements, pending_reason=reason,
                rules=rules_for(alias, timestamp_month(row["created_at"])) if alias else [],
            )
            touched.add((row["project_name"], timestamp_month(row["created_at"])))
        return touched

    def _rebuild_statement(self, connection: Any, project_name: str, month: str) -> dict[str, Any] | None:
        terms = self._terms(project_name, month)
        existing = connection.execute(
            "SELECT * FROM billing_statements WHERE project_name=? AND billing_month=?",
            (project_name, month),
        ).fetchone()
        if (not terms or not terms["enabled"]) and existing is None:
            return None
        statement = dict(existing) if existing else self._ensure_statement(connection, project_name, month)
        if statement["status"] != "draft":
            return statement
        statement_id = statement["id"]
        if not terms or not terms["enabled"]:
            connection.execute("DELETE FROM billing_statement_lines WHERE statement_id=?", (statement_id,))
            connection.execute("UPDATE billing_usage_items SET statement_id=NULL WHERE statement_id=?", (statement_id,))
            connection.execute(
                "UPDATE billing_statements SET subtotal_micros=0,discount_micros=0,adjustment_micros=0,"
                "total_micros=0,pending_count=0,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (statement_id,),
            )
            return dict(connection.execute("SELECT * FROM billing_statements WHERE id=?", (statement_id,)).fetchone())
        connection.execute("DELETE FROM billing_statement_lines WHERE statement_id=?", (statement_id,))
        connection.execute(
            "UPDATE billing_usage_items SET statement_id=NULL WHERE statement_id=?", (statement_id,)
        )
        rows = connection.execute(
            "SELECT c.*,i.model_alias FROM billing_usage_components c JOIN billing_usage_items i ON i.id=c.item_id "
            "WHERE i.project_name=? AND i.billing_month=? AND i.status='rated' AND i.late_from_month IS NULL",
            (project_name, month),
        ).fetchall()
        grouped: dict[tuple[str, str, str, int, int], dict[str, Any]] = {}
        for row in rows:
            key = (row["model_alias"], row["metric"], row["resolution"], row["unit_size"], row["unit_price_micros"])
            current = grouped.setdefault(key, {"quantity": Decimal(0), "list": 0, "net": 0, "sources": set()})
            current["sources"].add("official" if row["reference_rate_id"] else "sales")
            current["quantity"] += Decimal(row["quantity"])
            current["list"] += row["list_amount_micros"]
            current["net"] += row["net_amount_micros"]
        for (alias, metric, resolution, unit_size, unit_price), values in grouped.items():
            connection.execute(
                "INSERT INTO billing_statement_lines(id,statement_id,model_alias,metric,resolution,quantity,unit_size,"
                "unit_price_micros,list_amount_micros,net_amount_micros,price_source) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    f"bline_{uuid.uuid4().hex}", statement_id, alias, metric, resolution,
                    format(values["quantity"], "f"), unit_size, unit_price, values["list"], values["net"],
                    next(iter(values["sources"])) if len(values["sources"]) == 1 else "mixed",
                ),
            )
        connection.execute(
            "UPDATE billing_usage_items SET statement_id=? WHERE project_name=? AND billing_month=?",
            (statement_id, project_name, month),
        )
        totals = connection.execute(
            "SELECT COALESCE(SUM(list_amount_micros),0) AS subtotal,COALESCE(SUM(net_amount_micros),0) AS net "
            "FROM billing_usage_items WHERE project_name=? AND billing_month=? AND status='rated' "
            "AND late_from_month IS NULL",
            # Late usage is represented by a system adjustment so confirmed history
            # remains immutable and the next open statement still explains the delta.
            (project_name, month),
        ).fetchone()
        pending = connection.execute(
            "SELECT COUNT(*) FROM billing_usage_items WHERE project_name=? AND billing_month=? AND status='pending'",
            (project_name, month),
        ).fetchone()[0]
        adjustment = connection.execute(
            "SELECT COALESCE(SUM(amount_micros),0) FROM billing_adjustments WHERE statement_id=?",
            (statement_id,),
        ).fetchone()[0]
        subtotal = int(totals["subtotal"])
        net = int(totals["net"])
        connection.execute(
            "UPDATE billing_statements SET subtotal_micros=?,discount_micros=?,adjustment_micros=?,"
            "total_micros=?,pending_count=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (subtotal, subtotal - net, adjustment, net + adjustment, pending, statement_id),
        )
        return dict(connection.execute("SELECT * FROM billing_statements WHERE id=?", (statement_id,)).fetchone())

    async def reconcile(self, project_name: str | None = None, month: str | None = None) -> None:
        async with self._lock:
            with self.database.connect() as connection:
                touched = self._collect_sources(connection)
                if project_name and month:
                    touched.add((project_name, validate_month(month)))
                current = current_month()
                active = connection.execute(
                    "SELECT DISTINCT project_name FROM project_billing_terms WHERE enabled=1 AND effective_month<=?",
                    (current,),
                ).fetchall()
                touched.update((row["project_name"], current) for row in active)
                previous = previous_month(current)
                touched.update((row["project_name"], previous) for row in active)
                for project, billing_month in sorted(touched):
                    if project_name and project != project_name:
                        continue
                    if month and billing_month != month:
                        continue
                    self._rebuild_statement(connection, project, billing_month)

    @staticmethod
    def _statement_payload(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"], "number": row["statement_number"], "projectName": row["project_name"],
            "month": row["billing_month"], "status": row["status"], "currency": row["currency"],
            "subtotalYuan": micros_to_yuan(row["subtotal_micros"]),
            "discountYuan": micros_to_yuan(row["discount_micros"]),
            "adjustmentYuan": micros_to_yuan(row["adjustment_micros"]),
            "totalYuan": micros_to_yuan(row["total_micros"]), "pendingCount": row["pending_count"],
            "generatedAt": row["generated_at"], "updatedAt": row["updated_at"],
            "confirmedAt": row["confirmed_at"], "paidAt": row["paid_at"],
            "paymentReference": row["payment_reference"], "paymentNote": row["payment_note"],
        }

    def usage_trend(self, project_name: str, month: str) -> dict[str, Any]:
        """Summarize all successful calls, independent of prices and pagination."""
        self._project_exists(project_name)
        start, end = month_bounds_utc(month)
        with self.database.connect() as db:
            rows = db.execute(f"""
                WITH usage AS (
                    SELECT date(created_at,'+8 hours') AS day,model_alias,COUNT(*) AS calls,
                        SUM({KNOWN_TOKENS_SQL}) AS tokens,
                        SUM(CASE WHEN {COMPLETE_TOKENS_SQL} THEN 0 ELSE 1 END) AS incomplete,
                        SUM(video_seconds) AS seconds,SUM(generated_images) AS images,
                        SUM(audio_seconds) AS audio,SUM(input_characters) AS characters
                    FROM inference_usage WHERE project_name=? AND status='succeeded'
                        AND created_at>=? AND created_at<? GROUP BY day,model_alias
                )
                SELECT day,NULL AS model,SUM(calls) AS calls,SUM(tokens) AS knownTokens,
                    SUM(incomplete) AS incompleteCalls,SUM(seconds) AS videoSeconds,
                    NULL AS generatedImages,NULL AS audioSeconds,NULL AS inputCharacters
                FROM usage GROUP BY day
                UNION ALL
                SELECT NULL,model_alias,SUM(calls),SUM(tokens),SUM(incomplete),SUM(seconds),
                    SUM(images),SUM(audio),SUM(characters)
                FROM usage GROUP BY model_alias ORDER BY day,calls DESC,model
            """, (project_name, start, end)).fetchall()
        return {
            "month": month,
            "days": [{key: row[key] for key in ("day", "calls", "knownTokens", "incompleteCalls", "videoSeconds")}
                     for row in rows if row["day"]],
            "models": [{key: row[key] for key in row.keys() if key != "day"} for row in rows if row["model"]],
        }

    def usage_csv(self, project_name: str, month: str) -> bytes:
        self._project_exists(project_name)
        start, end = month_bounds_utc(month)
        enabled = self.project_terms(project_name, month)["enabled"]
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["北京时间", "项目", "业务 Key 名称", "Key ID", "模型", "任务或请求 ID",
                         "输入 Token", "输出 Token", "供应商总 Token", "已知 Token", "Token 完整",
                         "视频秒数", "图片张数", "音频秒数", "输入字符", "月结状态", "归属账期", "折后金额（元）",
                         "价格来源", "原价金额（元）", "待核算原因"])
        with self.database.connect() as db:
            rows = db.execute(f"""
                SELECT datetime(u.created_at,'+8 hours') AS local_time,u.*,k.name AS key_name,
                       i.status AS billing_status,i.billing_month,i.net_amount_micros,i.list_amount_micros,
                       i.pending_reason,{PRICE_SOURCE_SQL} AS price_source
                FROM inference_usage u LEFT JOIN api_keys k ON k.id=u.api_key_id AND k.project_name=u.project_name
                LEFT JOIN billing_usage_items i ON i.source_type='relay' AND i.source_id=u.id
                    AND i.project_name=u.project_name AND i.api_key_id=u.api_key_id
                WHERE u.project_name=? AND u.status='succeeded' AND u.created_at>=? AND u.created_at<?
                ORDER BY u.created_at,u.request_id
            """, (project_name, start, end))
            for row in rows:
                known, complete = token_summary(row["input_tokens"], row["output_tokens"], row["total_tokens"])
                state = {"pending": "待核算", "rated": "已计价", "excluded": "不计费"}.get(row["billing_status"], "待归集")
                charged = enabled and row["billing_status"] == "rated" and row["net_amount_micros"] is not None
                writer.writerow([
                    row["local_time"], _csv_field(project_name), _csv_field(row["key_name"]),
                    _csv_field(row["api_key_id"]), _csv_field(row["model_alias"]),
                    _csv_field(row["task_id"] or row["request_id"]), row["input_tokens"], row["output_tokens"],
                    row["total_tokens"], known, "是" if complete else "否", row["video_seconds"],
                    row["generated_images"], row["audio_seconds"], row["input_characters"],
                    state if enabled else "未启用月结", row["billing_month"] if enabled else None,
                    micros_to_yuan(row["net_amount_micros"]) if charged else None,
                    PRICE_SOURCE_LABELS.get(row["price_source"]) if charged else None,
                    micros_to_yuan(row["list_amount_micros"]) if charged and row["list_amount_micros"] is not None else None,
                    _csv_field(row["pending_reason"]) if enabled and row["billing_status"] == "pending" else None,
                ])
        return ("\ufeff" + output.getvalue()).encode("utf-8")

    def calls(self, project_name: str, month: str | None, limit: int, offset: int,
              day: date | None = None) -> dict[str, Any]:
        """Read the project ledger independently of billing activation and statement creation."""
        self._project_exists(project_name)
        params = [project_name, project_name]
        date_filter = ""
        if day:
            if day.year < 2 or day.year >= 9999 or month and month != day.isoformat()[:7]:
                raise ApiError("调用日期无效或不在该账期内", 422, "billing_day_invalid")
            start = datetime.combine(day, datetime.min.time(), tzinfo=SHANGHAI).astimezone(timezone.utc)
            date_filter = "WHERE occurred_at>=? AND occurred_at<?"
            params.extend(value.strftime("%Y-%m-%d %H:%M:%S") for value in (start, start + timedelta(days=1)))
        elif month:
            date_filter = "WHERE occurred_at>=? AND occurred_at<?"
            params.extend(month_bounds_utc(month))
        with self.database.connect() as connection:
            # Use completion time for measured usage, just like reconciliation. An async
            # task is visible from submission and drops out of the second branch on settlement.
            rows = connection.execute(f"""
                WITH calls AS (
                    SELECT u.id AS usage_id,u.request_id,u.task_id,u.api_key_id,u.model_alias,
                        u.status,u.created_at AS occurred_at
                    FROM inference_usage u WHERE u.project_name=?
                    UNION ALL
                    SELECT NULL,t.id,t.id,t.api_key_id,t.model_alias,t.status,
                        COALESCE(t.completed_at,datetime(CASE WHEN t.created_at > 10000000000
                            THEN t.created_at / 1000 ELSE t.created_at END,'unixepoch'))
                    FROM inference_tasks t WHERE t.project_name=? AND NOT EXISTS (
                        SELECT 1 FROM inference_usage u WHERE u.task_id=t.id
                          AND u.project_name=t.project_name AND u.api_key_id=t.api_key_id
                    )
                ), page AS (
                    SELECT * FROM calls {date_filter}
                    ORDER BY occurred_at DESC,request_id DESC LIMIT ? OFFSET ?
                )
                SELECT c.*,k.name AS key_name,u.input_tokens,u.output_tokens,u.total_tokens,
                    u.video_seconds,u.generated_images,u.audio_seconds,u.input_characters,
                    p.status AS platform_status,p.metrics_json,p.measurement_method,p.pending_reason AS meter_reason,
                    i.status AS billing_status,i.net_amount_micros,i.list_amount_micros,i.discount_bps,
                    i.billing_month,i.pending_reason,{PRICE_SOURCE_SQL} AS price_source
                FROM page c
                LEFT JOIN api_keys k ON k.id=c.api_key_id AND k.project_name=?
                LEFT JOIN inference_usage u ON u.id=c.usage_id
                LEFT JOIN platform_usage_measurements p ON p.usage_id=c.usage_id
                LEFT JOIN billing_usage_items i ON i.source_type='relay' AND i.source_id=c.usage_id
                    AND i.project_name=? AND i.api_key_id=c.api_key_id
                ORDER BY c.occurred_at DESC,c.request_id DESC
            """, (*params, limit + 1, offset, project_name, project_name)).fetchall()
            terms = connection.execute(
                "SELECT effective_month,enabled FROM project_billing_terms "
                "WHERE project_name=? ORDER BY effective_month DESC", (project_name,),
            ).fetchall()
        items = []
        for row in rows[:limit]:
            usage_month = timestamp_month(row["occurred_at"])
            enabled = next((t["enabled"] for t in terms if t["effective_month"] <= usage_month), False)
            if row["status"] != "succeeded":
                billing_status = "excluded"
            elif not row["usage_id"]:
                billing_status = "missing"
            elif not enabled:
                billing_status = "disabled"
            else:
                billing_status = row["billing_status"] or "unrated"
            known, complete = token_summary(row["input_tokens"], row["output_tokens"], row["total_tokens"])
            items.append({
                "requestId": row["request_id"], "taskId": row["task_id"], "model": row["model_alias"],
                "apiKeyId": row["api_key_id"], "keyName": row["key_name"], "status": row["status"],
                "occurredAt": row["occurred_at"], "inputTokens": row["input_tokens"],
                "outputTokens": row["output_tokens"], "totalTokens": row["total_tokens"],
                "knownTokens": known, "tokenUsageComplete": complete,
                "videoSeconds": row["video_seconds"], "generatedImages": row["generated_images"],
                "audioSeconds": row["audio_seconds"], "inputCharacters": row["input_characters"],
                "platformMeasurement": {
                    "status": row["platform_status"], "metrics": _loaded(row["metrics_json"], {}),
                    "method": row["measurement_method"], "pendingReason": row["meter_reason"],
                } if row["platform_status"] else None,
                "billingStatus": billing_status,
                "billingMonth": row["billing_month"] if billing_status in {"rated", "pending"} else None,
                "pendingReason": row["pending_reason"] if billing_status == "pending" else None,
                "priceSource": row["price_source"] if billing_status == "rated" else None,
                "discountBps": row["discount_bps"] if billing_status == "rated" else None,
                "listAmountYuan": micros_to_yuan(row["list_amount_micros"])
                    if billing_status == "rated" and row["list_amount_micros"] is not None else None,
                "netAmountYuan": micros_to_yuan(row["net_amount_micros"])
                    if billing_status == "rated" and row["net_amount_micros"] is not None else None,
            })
        return {"items": items, "hasMore": len(rows) > limit}

    async def preview(self, project_name: str, month: str) -> dict[str, Any]:
        validate_month(month)
        self._project_exists(project_name)
        await self.reconcile(project_name, month)
        terms = self.project_terms(project_name, month)
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM billing_statements WHERE project_name=? AND billing_month=?",
                (project_name, month),
            ).fetchone()
        return {"terms": terms, "statement": self._statement_payload(dict(row)) if row else None}

    def statements(self, project_name: str | None, month: str | None, status: str | None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        for column, value in (("project_name", project_name), ("billing_month", month), ("status", status)):
            if value:
                clauses.append(f"{column}=?")
                params.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM billing_statements" + where + " ORDER BY billing_month DESC,project_name", params
            ).fetchall()
        return [self._statement_payload(dict(row)) for row in rows]

    def statement(self, statement_id: str) -> dict[str, Any]:
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM billing_statements WHERE id=?", (statement_id,)).fetchone()
            if row is None:
                raise ApiError("账单不存在", 404, "billing_statement_not_found")
            lines = connection.execute(
                "SELECT * FROM billing_statement_lines WHERE statement_id=? ORDER BY model_alias,metric,resolution",
                (statement_id,),
            ).fetchall()
            adjustments = connection.execute(
                "SELECT * FROM billing_adjustments WHERE statement_id=? ORDER BY created_at,id", (statement_id,)
            ).fetchall()
            pending = connection.execute(
                "SELECT model_alias,pending_reason,COUNT(*) AS count FROM billing_usage_items "
                "WHERE statement_id=? AND status='pending' GROUP BY model_alias,pending_reason",
                (statement_id,),
            ).fetchall()
            pending_items = []
            required_rules = {}
            for item in connection.execute("""
                SELECT i.id,i.source_type,i.source_id,i.api_key_id,i.model_alias,i.occurred_at,
                       i.usage_month,i.rate_policy_month,i.pending_reason,
                       u.request_id AS requestId,COALESCE(u.task_id,v.task_id) AS taskId,
                       COALESCE(u.input_tokens,NULLIF(v.input_tokens,0)) AS inputTokens,
                       COALESCE(u.output_tokens,NULLIF(v.output_tokens,0)) AS outputTokens,
                       COALESCE(u.total_tokens,NULLIF(v.total_tokens,0)) AS totalTokens,
                       u.video_seconds AS videoSeconds,u.generated_images AS generatedImages,
                       u.audio_seconds AS audioSeconds,u.input_characters AS inputCharacters
                FROM billing_usage_items i
                LEFT JOIN inference_usage u ON i.source_type='relay' AND u.id=i.source_id
                    AND u.project_name=i.project_name AND u.api_key_id=i.api_key_id
                LEFT JOIN video_usage v ON i.source_type='legacy_video' AND v.api_key_id=i.api_key_id
                    AND v.project_name=i.project_name AND v.task_id=substr(i.source_id,length(i.api_key_id)+2)
                WHERE i.statement_id=? AND i.status='pending' ORDER BY i.occurred_at,i.id
            """, (statement_id,)):
                key = (item["model_alias"], item["rate_policy_month"] or item["usage_month"])
                if key not in required_rules:
                    required_rules[key] = [
                        {"metric": rule["metric"], "dimension": rule["dimension"], "unitSize": rule["unit_size"]}
                        for rule in self._effective_rates(connection, *key)
                    ]
                known, complete = token_summary(item["inputTokens"], item["outputTokens"], item["totalTokens"])
                pending_items.append(dict(item, requiredRules=required_rules[key], knownTokens=known,
                                          tokenUsageComplete=complete))
        payload = self._statement_payload(dict(row))
        payload["lines"] = [
            {
                "id": item["id"], "model": item["model_alias"], "metric": item["metric"],
                "resolution": item["resolution"] or None, "quantity": item["quantity"],
                "unitSize": item["unit_size"], "unitPriceYuan": micros_to_yuan(item["unit_price_micros"]),
                "priceSource": item["price_source"],
                "listAmountYuan": micros_to_yuan(item["list_amount_micros"]),
                "netAmountYuan": micros_to_yuan(item["net_amount_micros"]),
            }
            for item in lines
        ]
        payload["adjustments"] = [
            {
                "id": item["id"], "amountYuan": micros_to_yuan(item["amount_micros"]),
                "reason": item["reason"], "type": item["adjustment_type"],
                "createdAt": item["created_at"],
            }
            for item in adjustments
        ]
        payload["pending"] = [dict(item) for item in pending]
        payload["pendingItems"] = pending_items
        return payload

    def resolve_usage(self, statement_id: str, item_id: str, measurements: list[dict[str, Any]], evidence: str, actor: AdminPrincipal, source_ip: str | None = None, user_agent: str | None = None) -> None:
        evidence = evidence.strip()
        if not evidence:
            raise ApiError("请填写真实用量依据", 422, "billing_evidence_required")
        parsed = []
        seen = set()
        for item in measurements:
            metric = str(item.get("metric") or "").strip()
            dimension = str(item.get("dimension") or "").strip()
            try:
                quantity = Decimal(str(item.get("quantity")))
            except (InvalidOperation, TypeError, ValueError) as error:
                raise ApiError("用量格式无效", 422, "billing_usage_invalid") from error
            if metric not in RATE_METRICS or len(dimension) > 80 or _legacy_price_origin(dimension)[0] != "original" or not quantity.is_finite() or quantity < 0 or quantity > Decimal("1000000000000000") or (metric, dimension) in seen:
                raise ApiError("用量指标、维度或数量无效", 422, "billing_usage_invalid")
            seen.add((metric, dimension))
            parsed.append({"metric": metric, "dimension": dimension, "quantity": format(quantity, "f")})
        if not parsed:
            raise ApiError("请填写真实用量", 422, "billing_usage_invalid")
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._draft(connection, statement_id)
            item = connection.execute("SELECT status,pending_reason,model_alias,usage_month,rate_policy_month FROM billing_usage_items WHERE id=? AND statement_id=?", (item_id, statement_id)).fetchone()
            if item is None:
                raise ApiError("待核算用量不存在", 404, "billing_usage_not_found")
            permitted = {"usage_unknown", "cached_usage_unknown", "video_input_unknown", "resolution_unknown", "image_size_unknown", "embedding_input_unknown", "usage_dimension_unknown", "usage_invalid", "usage_unsupported"}
            if item["status"] != "pending" or item["pending_reason"] not in permitted:
                raise ApiError("该待核算项不能通过补录用量处理", 409, "billing_usage_resolution_forbidden")
            rules = self._effective_rates(connection, item["model_alias"], item["rate_policy_month"] or item["usage_month"])
            required_metrics = {rule["metric"] for rule in rules}
            valid_keys = {(rule["metric"], rule["dimension"]) for rule in rules}
            if not required_metrics or {value["metric"] for value in parsed} != required_metrics or any((value["metric"], value["dimension"]) not in valid_keys for value in parsed):
                raise ApiError("请按生效销售规则填写每项指标及有效维度", 422, "billing_usage_rule_mismatch")
            connection.execute("UPDATE billing_usage_resolutions SET active=0 WHERE item_id=? AND active=1", (item_id,))
            connection.execute("INSERT INTO billing_usage_resolutions(id,item_id,measurements_json,evidence,actor_id) VALUES (?,?,?,?,?)", (f"bres_{uuid.uuid4().hex}", item_id, json.dumps(parsed, ensure_ascii=False, separators=(",", ":")), evidence, actor.id))
            self.database.write_admin_audit(actor=actor.username, actor_id=actor.id, source_ip=source_ip, user_agent=user_agent, action="billing.usage.resolve", target_type="billing_usage_item", target_id=item_id, after={"statementId": statement_id, "measurements": parsed, "evidence": evidence}, connection=connection)

    def _draft(self, connection: Any, statement_id: str) -> dict[str, Any]:
        row = connection.execute("SELECT * FROM billing_statements WHERE id=?", (statement_id,)).fetchone()
        if row is None:
            raise ApiError("账单不存在", 404, "billing_statement_not_found")
        if row["status"] != "draft":
            raise ApiError("账单已锁定，不能修改", 409, "billing_statement_locked")
        return dict(row)

    def add_adjustment(self, statement_id: str, amount_yuan: str, reason: str, actor: AdminPrincipal) -> dict[str, Any]:
        amount = signed_yuan_to_micros(amount_yuan)
        reason = reason.strip()
        if not reason:
            raise ApiError("必须填写调整原因", 422, "billing_adjustment_reason_required")
        with self.database.connect() as connection:
            statement = self._draft(connection, statement_id)
            adjustment_id = f"badj_{uuid.uuid4().hex}"
            connection.execute(
                "INSERT INTO billing_adjustments(id,statement_id,amount_micros,reason,created_by) VALUES (?,?,?,?,?)",
                (adjustment_id, statement_id, amount, reason[:500], actor.id),
            )
            self._rebuild_statement(connection, statement["project_name"], statement["billing_month"])
        return self.statement(statement_id)

    def delete_adjustment(self, statement_id: str, adjustment_id: str) -> dict[str, Any]:
        with self.database.connect() as connection:
            statement = self._draft(connection, statement_id)
            cursor = connection.execute(
                "DELETE FROM billing_adjustments WHERE id=? AND statement_id=? AND adjustment_type='manual'",
                (adjustment_id, statement_id),
            )
            if not cursor.rowcount:
                raise ApiError("调整项不存在", 404, "billing_adjustment_not_found")
            self._rebuild_statement(connection, statement["project_name"], statement["billing_month"])
        return self.statement(statement_id)

    def confirm(self, statement_id: str, actor: AdminPrincipal) -> dict[str, Any]:
        with self.database.connect() as connection:
            statement = self._draft(connection, statement_id)
            if statement["billing_month"] >= current_month():
                raise ApiError("当前自然月账单只能预览，月结后才能确认", 409, "billing_current_month_open")
            rebuilt = self._rebuild_statement(connection, statement["project_name"], statement["billing_month"])
            if rebuilt and rebuilt["pending_count"]:
                raise ApiError("账单仍有待计价用量，暂时不能确认", 409, "billing_usage_pending", details={"pendingCount": rebuilt["pending_count"]})
            start, end = month_bounds_utc(statement["billing_month"])
            active_relay = connection.execute(
                "SELECT COUNT(*) FROM inference_tasks WHERE project_name=? AND status IN ('queued','running') "
                "AND operation IN ('video','image','transcription') "
                "AND datetime(created_at,'unixepoch')>=? AND datetime(created_at,'unixepoch')<?",
                (statement["project_name"], start, end),
            ).fetchone()[0]
            active_legacy = connection.execute(
                "SELECT COUNT(*) FROM video_tasks WHERE project_name=? AND status IN ('queued','running') "
                "AND datetime(created_at/1000,'unixepoch')>=? AND datetime(created_at/1000,'unixepoch')<?",
                (statement["project_name"], start, end),
            ).fetchone()[0]
            if active_relay or active_legacy:
                raise ApiError("账期内仍有未完成任务，暂时不能确认", 409, "billing_tasks_active", details={"activeTasks": active_relay + active_legacy})
            connection.execute(
                "UPDATE billing_statements SET status='confirmed',confirmed_at=CURRENT_TIMESTAMP,confirmed_by=?,"
                "updated_at=CURRENT_TIMESTAMP WHERE id=?", (actor.id, statement_id)
            )
        return self.statement(statement_id)

    def mark_paid(self, statement_id: str, paid_at: str | None, reference: str | None, note: str | None, actor: AdminPrincipal) -> dict[str, Any]:
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT status FROM billing_statements WHERE id=?", (statement_id,)).fetchone()
            if row is None:
                raise ApiError("账单不存在", 404, "billing_statement_not_found")
            if row["status"] != "confirmed":
                raise ApiError("只有已确认账单可以标记为已支付", 409, "billing_statement_not_confirmed")
            payment_time = paid_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            if paid_at:
                try:
                    datetime.fromisoformat(paid_at.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ApiError("支付日期格式无效", 422, "billing_paid_at_invalid") from exc
            connection.execute(
                "UPDATE billing_statements SET status='paid',paid_at=?,paid_by=?,payment_reference=?,payment_note=?,"
                "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (payment_time, actor.id, (reference or "").strip()[:100] or None, (note or "").strip()[:500] or None, statement_id),
            )
            # The statement may contain late usage from different months and
            # several customers. Release only the exact source usages it paid.
            connection.execute("""
                UPDATE enterprise_credit_entries SET state='paid',updated_at=unixepoch()
                WHERE state='unpaid' AND usage_id IN (
                    SELECT source_id FROM billing_usage_items
                    WHERE source_type='relay' AND status='rated' AND statement_id=?
                )
            """, (statement_id,))
        return self.statement(statement_id)

    def csv_bytes(self, statement_id: str) -> bytes:
        statement = self.statement(statement_id)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["账单号", _csv_field(statement["number"]), "客户项目", _csv_field(statement["projectName"]), "账期", statement["month"], "状态", statement["status"]])
        writer.writerow(["模型", "指标", "分辨率", "数量", "计价单位", "单价（元）", "原价金额（元）", "折后金额（元）", "价格来源"])
        labels = {"input_tokens": "输入Token", "output_tokens": "输出Token", "image": "图片", "video_second": "视频秒数"}
        for line in statement["lines"]:
            model = _csv_field(line["model"])
            unit = "Token" if "tokens" in line["metric"] else {"image": "张", "characters": "字符"}.get(line["metric"], "秒")
            unit = f'{line["unitSize"]}{unit}'
            writer.writerow([model, labels.get(line["metric"], line["metric"]), _csv_field(line["resolution"]), line["quantity"], unit, line["unitPriceYuan"], line["listAmountYuan"], line["netAmountYuan"], PRICE_SOURCE_LABELS.get(line["priceSource"])])
        for adjustment in statement["adjustments"]:
            reason = _csv_field(adjustment["reason"])
            writer.writerow(["调整项", reason, "", "", "", "", "", adjustment["amountYuan"]])
        writer.writerow([])
        writer.writerow(["原价合计", statement["subtotalYuan"], "折扣优惠", statement["discountYuan"], "调整合计", statement["adjustmentYuan"], "应付合计", statement["totalYuan"]])
        if statement["pendingItems"]:
            writer.writerow([])
            writer.writerow(["待核算模型", "任务或请求 ID", "已知 Token", "视频秒数", "图片张数", "音频秒数", "输入字符", "待核算原因"])
            for item in statement["pendingItems"]:
                writer.writerow([_csv_field(item["model_alias"]), _csv_field(item["taskId"] or item["requestId"] or item["source_id"]),
                                 item["knownTokens"], item["videoSeconds"], item["generatedImages"],
                                 item["audioSeconds"], item["inputCharacters"], _csv_field(item["pending_reason"])])
        return ("\ufeff" + output.getvalue()).encode("utf-8")
