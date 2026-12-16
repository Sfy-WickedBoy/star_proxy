from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP
from typing import Any

from .billing import micros_to_yuan, signed_yuan_to_micros, yuan_to_micros
from .database import Database
from .errors import ApiError


_MAX_MICROS = 2**63 - 1
TOC_MAX_REQUEST_BYTES = 65_536
TOC_MAX_MESSAGES = 32
TOC_MAX_OUTPUT_TOKENS = 8_192
TOC_MAX_IMAGES = 4
TOC_MAX_IMAGE_PIXELS = 2_610_000
TOC_MAX_VIDEO_SECONDS = 10
TOC_MAX_VIDEO_HEIGHT = 720
TOC_MAX_RESERVATION_MICROS = 10_000_000
_TOC_PRICE_METRICS = {"input_tokens", "cached_input_tokens", "output_tokens", "image", "video_second"}


def _price_snapshot(price_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    for row in price_rows:
        if not isinstance(row, dict):
            continue
        metric = row.get("metric")
        dimension = str(row.get("dimension") or "")
        unit_size = row.get("unitSize")
        try:
            unit_price = Decimal(str(row.get("effectivePriceYuan")))
        except (InvalidOperation, TypeError):
            continue
        if (
            metric not in _TOC_PRICE_METRICS
            or not isinstance(unit_size, int)
            or isinstance(unit_size, bool)
            or unit_size <= 0
            or not unit_price.is_finite()
            or unit_price < 0
        ):
            continue
        rules.append({
            "metric": metric,
            "dimension": dimension,
            "unitSize": unit_size,
            "unitPriceMicros": yuan_to_micros(str(unit_price)),
        })
    if not rules:
        raise ApiError("当前模型没有可用的ToC计费价格", 422, "toc_model_not_billable")
    return rules


def _ceil_cost_micros(quantity: Decimal | int, rule: dict[str, Any]) -> int:
    unit_size = int(rule["unitSize"])
    price = Decimal(int(rule["unitPriceMicros"]))
    amount = Decimal(quantity) * price / Decimal(unit_size)
    return int(amount.to_integral_value(rounding=ROUND_CEILING))


def _max_rule(rules: list[dict[str, Any]], metrics: set[str]) -> dict[str, Any]:
    candidates = [rule for rule in rules if rule["metric"] in metrics]
    if not candidates:
        raise ApiError("模型缺少必要的计费价格", 422, "toc_model_not_billable")
    return max(candidates, key=lambda rule: Decimal(rule["unitPriceMicros"]) / Decimal(rule["unitSize"]))


def _image_pixels(size: Any) -> int | None:
    raw = str(size or "").strip().lower().replace(" ", "")
    if raw in {"1k", "1.0k"}:
        return 1_048_576
    if raw == "1.5k":
        return 2_250_000
    if raw == "2k":
        return TOC_MAX_IMAGE_PIXELS
    match = re.fullmatch(r"(\d{1,5})x(\d{1,5})", raw)
    if not match:
        return None
    width, height = int(match[1]), int(match[2])
    if width <= 0 or height <= 0 or max(width, height) > 16 * min(width, height):
        return None
    return width * height


def _request_message_count(operation: str, payload: dict[str, Any]) -> int:
    if operation == "chat":
        messages = payload.get("messages")
        return len(messages) if isinstance(messages, list) else 0
    value = payload.get("input")
    return len(value) if isinstance(value, list) else (1 if value is not None else 0)


def prepare_toc_request(
    model: dict[str, Any],
    operation: str,
    payload: dict[str, Any],
    *,
    request_bytes: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], int, str]:
    """Apply ToC request ceilings and return payload, price snapshot and max cost."""
    if request_bytes < 0 or request_bytes > TOC_MAX_REQUEST_BYTES:
        raise ApiError("ToC模型请求体不能超过64 KiB", 413, "toc_request_body_too_large",
                       details={"maxBytes": TOC_MAX_REQUEST_BYTES})
    normalized = dict(payload)
    rules = _price_snapshot(model.get("prices") if isinstance(model.get("prices"), list) else [])
    modality = model.get("modality")
    limits = model.get("requestLimits") if isinstance(model.get("requestLimits"), dict) else {}
    request_hash = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    if modality == "text" and operation in {"chat", "responses"}:
        messages = _request_message_count(operation, payload)
        if messages < 1 or messages > TOC_MAX_MESSAGES:
            raise ApiError("文本请求最多支持32条消息或输入项", 422, "toc_message_count_invalid",
                           details={"maxMessages": TOC_MAX_MESSAGES})
        if operation == "chat":
            choices = payload.get("n", 1)
            if isinstance(choices, bool) or not isinstance(choices, int) or choices != 1:
                raise ApiError("ToC文本请求每次仅支持一个候选结果", 422, "toc_text_choice_count_invalid")
            token_fields = [key for key in ("max_tokens", "max_completion_tokens") if key in payload]
            if len(token_fields) > 1:
                raise ApiError("max_tokens与max_completion_tokens不能同时设置", 422, "toc_output_limit_invalid")
            token_field = token_fields[0] if token_fields else (
                "max_completion_tokens"
                if str(model.get("id") or "").lower().startswith(("gpt-5", "o1", "o3", "o4"))
                else "max_tokens"
            )
        else:
            token_field = "max_output_tokens"
        output_limit = normalized.get(token_field, TOC_MAX_OUTPUT_TOKENS)
        if isinstance(output_limit, bool) or not isinstance(output_limit, int) or not 1 <= output_limit <= TOC_MAX_OUTPUT_TOKENS:
            raise ApiError("单次输出Token数必须为1到8192", 422, "toc_output_limit_invalid",
                           details={"maxOutputTokens": TOC_MAX_OUTPUT_TOKENS})
        normalized[token_field] = output_limit
        if not {"input_tokens", "output_tokens"}.issubset({rule["metric"] for rule in rules}):
            raise ApiError("文本模型计费规则不完整", 422, "toc_model_not_billable")
        input_upper = request_bytes + messages * 16
        input_rule = _max_rule(rules, {"input_tokens", "cached_input_tokens"})
        output_rule = _max_rule(rules, {"output_tokens"})
        max_cost = _ceil_cost_micros(input_upper, input_rule) + _ceil_cost_micros(output_limit, output_rule)
    elif modality == "image" and operation == "image":
        maximum_outputs = min(TOC_MAX_IMAGES, int(limits.get("maxImagesPerRequest") or 1))
        count = normalized.get("n", 1)
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= maximum_outputs:
            raise ApiError("单次最多生成4张图片", 422, "toc_image_count_invalid",
                           details={"maxImages": maximum_outputs})
        prompt = normalized.get("prompt")
        if isinstance(prompt, str) and len(prompt.encode("utf-8")) > 32_768:
            raise ApiError("图片提示词不能超过32 KiB", 422, "toc_image_prompt_too_large")
        raw_images = normalized.get("image")
        input_images = len(raw_images) if isinstance(raw_images, list) else int(isinstance(raw_images, str) and bool(raw_images.strip()))
        maximum_references = max(0, min(TOC_MAX_IMAGES, int(limits.get("maxReferenceImages") or 0)))
        if input_images > maximum_references:
            raise ApiError("当前模型不支持该数量的参考图片", 422, "toc_image_reference_count_invalid",
                           details={"maxReferenceImages": maximum_references})
        if input_images + count > TOC_MAX_IMAGES:
            raise ApiError("单次生成和参考图片合计不能超过4张", 422, "toc_image_count_invalid",
                           details={"maxImages": TOC_MAX_IMAGES})
        size = normalized.get("size") or limits.get("defaultImageSize") or "1024x1024"
        pixels = _image_pixels(size)
        maximum_pixels = min(TOC_MAX_IMAGE_PIXELS, int(limits.get("maxOutputPixels") or TOC_MAX_IMAGE_PIXELS))
        if pixels is None or pixels > maximum_pixels:
            raise ApiError("图片输出尺寸最多为标准2K档", 422, "toc_image_size_invalid",
                           details={"maxPixels": maximum_pixels})
        normalized["size"] = size
        image_rules = [rule for rule in rules if rule["metric"] == "image"]
        output_rules = [rule for rule in image_rules if rule["dimension"] in {"", "output:le2610000"}]
        if not output_rules:
            raise ApiError("模型没有已定价的标准2K图片档位", 422, "toc_model_not_billable")
        output_rule = _max_rule(output_rules, {"image"})
        max_cost = _ceil_cost_micros(count, output_rule)
        extra_inputs = max(0, input_images - 1)
        if extra_inputs:
            input_rules = [rule for rule in image_rules if rule["dimension"] == "input:after_first"]
            if not input_rules:
                raise ApiError("当前模型未配置参考图片计费价格", 422, "toc_model_not_billable")
            max_cost += _ceil_cost_micros(extra_inputs, _max_rule(input_rules, {"image"}))
    elif modality == "video" and operation == "video":
        minimum = int(limits.get("minDurationSeconds") or 1)
        maximum = min(TOC_MAX_VIDEO_SECONDS, int(limits.get("maxDurationSeconds") or TOC_MAX_VIDEO_SECONDS))
        duration = normalized.get("duration", maximum)
        if isinstance(duration, bool) or not isinstance(duration, int) or not minimum <= duration <= maximum:
            raise ApiError("视频时长必须为模型支持的范围且不超过10秒", 422, "toc_video_duration_invalid",
                           details={"minDurationSeconds": minimum, "maxDurationSeconds": maximum})
        if "frames" in normalized:
            raise ApiError("ToC视频请求不能使用frames参数", 422, "toc_video_frames_unsupported")
        has_nested_metadata = isinstance(normalized.get("metadata"), dict)
        if has_nested_metadata:
            metadata = dict(normalized["metadata"])
        else:
            metadata = {
                key: normalized[key]
                for key in ("content", "resolution", "ratio", "generate_audio", "watermark")
                if key in normalized
            }
        resolution = str(metadata.get("resolution") or "720p").strip().lower()
        match = re.fullmatch(r"(\d{3,4})p", resolution)
        supported_resolutions = limits.get("supportedResolutions")
        if not isinstance(supported_resolutions, list):
            supported_resolutions = ["720p"]
        supported_resolutions = {
            str(value).strip().lower() for value in supported_resolutions
            if isinstance(value, str)
        }
        default_resolution = "720p" if "720p" in supported_resolutions else (
            max(supported_resolutions, key=lambda value: int(value[:-1]) if value.endswith("p") and value[:-1].isdigit() else 0)
            if supported_resolutions else "720p"
        )
        if "resolution" not in metadata:
            resolution = default_resolution
        if match is None or int(match[1]) > TOC_MAX_VIDEO_HEIGHT or resolution not in supported_resolutions:
            raise ApiError("视频分辨率最高为720p", 422, "toc_video_resolution_invalid",
                           details={"supportedResolutions": sorted(supported_resolutions),
                                    "maxResolution": "720p"})
        metadata["resolution"] = resolution
        if normalized.get("draft") is True or metadata.get("draft") is True:
            raise ApiError("ToC视频暂不开放草稿生成", 422, "toc_video_draft_unsupported")
        content = metadata.get("content")
        if isinstance(content, list):
            if len(content) > TOC_MAX_MESSAGES:
                raise ApiError("视频请求最多包含32项内容", 422, "toc_video_content_invalid")
            if any(
                isinstance(item, dict) and item.get("type") in {"video_url", "audio_url", "draft_task"}
                for item in content
            ):
                raise ApiError("ToC视频暂不支持视频或音频参考输入", 422, "toc_video_reference_unsupported")
            if sum(isinstance(item, dict) and item.get("type") == "image_url" for item in content) > TOC_MAX_IMAGES:
                raise ApiError("视频参考图片最多4张", 422, "toc_video_reference_count_invalid")
        normalized["duration"] = duration
        if has_nested_metadata:
            normalized["metadata"] = metadata
        else:
            normalized.update(metadata)
        video_rules = [rule for rule in rules if rule["metric"] == "video_second"]
        if not video_rules:
            raise ApiError("视频模型计费规则不完整", 422, "toc_model_not_billable")
        max_cost = _ceil_cost_micros(duration, _max_rule(video_rules, {"video_second"}))
    else:
        raise ApiError("当前接口模式未开放ToC计费", 422, "toc_operation_not_billable")

    if max_cost < 0 or max_cost > TOC_MAX_RESERVATION_MICROS:
        raise ApiError("单次请求最高预占不能超过10元", 422, "toc_request_reservation_limit",
                       details={"maxReservationYuan": "10.000000"})
    return normalized, rules, max_cost, request_hash


@dataclass(frozen=True)
class WalletAuditContext:
    actor: str
    actor_id: str
    source_ip: str | None
    user_agent: str | None
    action: str


def _required_text(value: str, *, field: str, maximum: int) -> str:
    normalized = str(value or "").strip()
    if not normalized or len(normalized) > maximum:
        raise ApiError(f"{field}不能为空且长度不能超过{maximum}个字符", 422, "toc_wallet_input_invalid")
    return normalized


def _entry(row: sqlite3.Row) -> dict[str, Any]:
    amount = int(row["amount_micro"])
    available_delta = int(row["available_delta_micro"])
    reserved_delta = int(row["reserved_delta_micro"])
    return {
        "id": row["id"],
        "accountId": row["account_id"],
        "entryType": row["entry_type"],
        "amountMicros": str(amount),
        "amountYuan": micros_to_yuan(amount),
        "availableDeltaMicros": str(available_delta),
        "availableDeltaYuan": _signed_micros_to_yuan(available_delta),
        "reservedDeltaMicros": str(reserved_delta),
        "reservedDeltaYuan": _signed_micros_to_yuan(reserved_delta),
        "sourceType": row["source_type"],
        "sourceId": row["source_id"],
        "reason": row["reason"],
        "actorAdminId": row["actor_admin_id"],
        "createdAt": row["created_at"],
    }


def _signed_micros_to_yuan(value: int) -> str:
    if value < 0:
        return f"-{micros_to_yuan(abs(value))}"
    return micros_to_yuan(value)


def _wallet_snapshot(available_micro: int, reserved_micro: int) -> dict[str, str]:
    return {
        "availableMicros": str(available_micro),
        "availableYuan": micros_to_yuan(available_micro),
        "reservedMicros": str(reserved_micro),
        "reservedYuan": micros_to_yuan(reserved_micro),
    }


class TocWalletService:
    """Atomic account credit changes backed by an immutable SQLite ledger."""

    def __init__(self, database: Database, billing: Any | None = None) -> None:
        self.database = database
        self.billing = billing

    def account_for_key(self, api_key_id: str) -> str | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT toc_account_id FROM api_keys WHERE id=? AND status='active'",
                (api_key_id,),
            ).fetchone()
        return str(row["toc_account_id"]) if row and row["toc_account_id"] else None

    def reserve_model_request(
        self,
        api_key_id: str,
        request_id: str,
        model: dict[str, Any],
        operation: str,
        payload: dict[str, Any],
        *,
        request_bytes: int,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        account_id = self.account_for_key(api_key_id)
        if account_id is None:
            return {"reservationId": None, "accountId": None, "payload": payload, "replay": False}
        if not request_id or len(request_id) > 160:
            raise ApiError("模型请求编号无效", 422, "toc_request_id_invalid")
        if idempotency_key is not None and not 1 <= len(idempotency_key) <= 128:
            raise ApiError("Idempotency-Key长度无效", 422, "idempotency_key_invalid")

        normalized, rules, maximum_micro, request_hash = prepare_toc_request(
            model, operation, payload, request_bytes=request_bytes,
        )
        pricing_snapshot = {
            "rules": rules,
            "requestHash": request_hash,
            "maxCostMicros": str(maximum_micro),
        }
        snapshot_json = json.dumps(pricing_snapshot, ensure_ascii=False, separators=(",", ":"))
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            key = connection.execute(
                "SELECT k.toc_account_id,k.status,a.status AS account_status "
                "FROM api_keys k JOIN toc_accounts a ON a.id=k.toc_account_id "
                "WHERE k.id=?",
                (api_key_id,),
            ).fetchone()
            if key is None or key["toc_account_id"] != account_id or key["status"] != "active" or key["account_status"] != "active":
                raise ApiError("ToC账户或API Key已停用", 401, "toc_key_inactive")
            if idempotency_key is not None:
                existing = connection.execute(
                    "SELECT id,model_alias,operation,pricing_snapshot_json FROM toc_usage_reservations "
                    "WHERE account_id=? AND api_key_id=? AND operation=? AND idempotency_key=?",
                    (account_id, api_key_id, operation, idempotency_key),
                ).fetchone()
                if existing is not None:
                    old_snapshot = json.loads(existing["pricing_snapshot_json"])
                    if (
                        existing["model_alias"] != model.get("id")
                        or old_snapshot.get("requestHash") != request_hash
                    ):
                        raise ApiError("相同幂等键不能用于不同请求", 409, "idempotency_key_conflict")
                    return {
                        "reservationId": existing["id"], "accountId": account_id,
                        "payload": normalized, "replay": True,
                    }
            existing_request = connection.execute(
                "SELECT id FROM toc_usage_reservations WHERE source_request_id=?",
                (request_id,),
            ).fetchone()
            if existing_request is not None:
                return {
                    "reservationId": existing_request["id"], "accountId": account_id,
                    "payload": normalized, "replay": True,
                }
            frozen = connection.execute(
                "SELECT reason FROM toc_wallet_freezes WHERE account_id=?", (account_id,)
            ).fetchone()
            if frozen is not None:
                raise ApiError("账户模型调用已暂停，等待管理员核对", 423, "toc_wallet_frozen")

            wallet = self._wallet_row(connection, account_id)
            available = int(wallet["available_micro"])
            if available < maximum_micro:
                raise ApiError(
                    "账户可用余额不足以覆盖本次请求最高费用",
                    402,
                    "toc_wallet_balance_insufficient",
                    details={"requiredYuan": micros_to_yuan(maximum_micro),
                             "availableYuan": micros_to_yuan(available)},
                )
            reservation_id = f"twr_{uuid.uuid4().hex}"
            connection.execute(
                "UPDATE toc_wallet_accounts SET available_micro=?,reserved_micro=?,updated_at=CURRENT_TIMESTAMP "
                "WHERE account_id=?",
                (available - maximum_micro, int(wallet["reserved_micro"]) + maximum_micro, account_id),
            )
            connection.execute(
                "INSERT INTO toc_usage_reservations(id,account_id,api_key_id,source_request_id,idempotency_key,"
                "model_alias,operation,pricing_snapshot_json,reserved_micro,status) "
                "VALUES (?,?,?,?,?,?,?,?,?,'reserved')",
                (reservation_id, account_id, api_key_id, request_id, idempotency_key,
                 str(model.get("id") or ""), operation, snapshot_json, maximum_micro),
            )
            connection.execute(
                "INSERT INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
                "reserved_delta_micro,source_type,source_id,reason) VALUES (?,?, 'reserve',?,?,?,?,?,?)",
                (f"twl_{uuid.uuid4().hex}", account_id, maximum_micro, -maximum_micro,
                 maximum_micro, "model_reservation", reservation_id, "模型请求最高费用预占"),
            )
        return {
            "reservationId": reservation_id, "accountId": account_id,
            "payload": normalized, "replay": False,
        }

    def attach_task(self, reservation_id: str | None, task_id: str) -> None:
        if reservation_id is None:
            return
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT provider_task_id,status FROM toc_usage_reservations WHERE id=?",
                (reservation_id,),
            ).fetchone()
            if row is None:
                raise ApiError("ToC用量预占不存在", 404, "toc_reservation_not_found")
            if row["provider_task_id"] not in {None, task_id}:
                raise ApiError("ToC用量预占已关联其他任务", 409, "toc_reservation_task_conflict")
            connection.execute(
                "UPDATE toc_usage_reservations SET provider_task_id=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (task_id, reservation_id),
            )

    def find_task_id(self, api_key_id: str, operation: str, idempotency_key: str | None) -> str | None:
        if not idempotency_key:
            return None
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT id FROM inference_tasks WHERE api_key_id=? AND operation=? AND idempotency_key=?",
                (api_key_id, operation, idempotency_key),
            ).fetchone()
        return str(row["id"]) if row else None

    def finish_request(
        self,
        reservation_id: str | None,
        *,
        outcome: str = "completed",
        task_id: str | None = None,
    ) -> dict[str, Any] | None:
        if reservation_id is None:
            return None
        if task_id:
            self.attach_task(reservation_id, task_id)
        row = self._reservation(reservation_id)
        if row is None or row["status"] in {"settled", "released"}:
            return dict(row) if row else None
        task_id = task_id or row["provider_task_id"]
        usage = self._usage_for_reservation(row, task_id)
        if usage is not None and usage["status"] == "succeeded":
            return self._settle_usage(row, usage)
        if outcome == "rejected":
            return self._release_reservation(reservation_id)
        if task_id:
            task = self._task(task_id)
            if task is not None:
                if task["status"] in {"queued", "running"}:
                    return dict(row)
                if task["status"] in {"failed", "canceled"}:
                    if task["error_code"] in {"provider_outcome_unknown", "provider_response_timeout", "provider_unreachable"}:
                        return self._mark_pending(reservation_id, "provider_outcome_unknown")
                    return self._release_reservation(reservation_id)
        if outcome == "unknown":
            return self._mark_pending(reservation_id, "provider_outcome_unknown")
        if usage is not None:
            return self._mark_pending(reservation_id, "usage_not_succeeded")
        return self._mark_pending(reservation_id, "usage_record_missing")

    def settle_task(self, task_id: str) -> dict[str, Any] | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT id FROM toc_usage_reservations WHERE provider_task_id=? ORDER BY created_at DESC LIMIT 1",
                (task_id,),
            ).fetchone()
        return self.finish_request(row["id"], task_id=task_id) if row else None

    async def maintenance_loop(self, provider_relay: Any) -> None:
        from .security import ApiPrincipal

        while True:
            rows = self._unfinished_reservations()
            for row in rows:
                if row["provider_task_id"]:
                    task_id = row["provider_task_id"]
                    if row["operation"] == "image":
                        self.finish_request(row["id"], task_id=task_id)
                        continue
                    if row["operation"] == "video":
                        principal = ApiPrincipal(id=row["api_key_id"], project_name=row["project_name"])
                        try:
                            task = provider_relay.get_local_task(principal, task_id)
                            if task.get("status") not in {"succeeded", "failed", "canceled"}:
                                await provider_relay.refresh_video(principal, task_id)
                            self.finish_request(row["id"], task_id=task_id)
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            continue
                else:
                    # A crash after reservation but before receiving a task ID
                    # leaves the outcome unknown; never release it by guess.
                    self.finish_request(row["id"], outcome="unknown")
            await asyncio.sleep(60)

    def _unfinished_reservations(self) -> list[dict[str, Any]]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT r.id,r.api_key_id,r.operation,COALESCE(r.provider_task_id,("
                "SELECT t.id FROM inference_tasks t WHERE t.api_key_id=r.api_key_id "
                "AND t.operation=r.operation AND t.idempotency_key=r.idempotency_key LIMIT 1)) AS provider_task_id,"
                "k.project_name "
                "FROM toc_usage_reservations r JOIN api_keys k ON k.id=r.api_key_id "
                "WHERE r.status IN ('reserved','pending_review') ORDER BY r.created_at LIMIT 100"
            ).fetchall()
        return [dict(row) for row in rows]

    def _reservation(self, reservation_id: str) -> sqlite3.Row | None:
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT * FROM toc_usage_reservations WHERE id=?", (reservation_id,)
            ).fetchone()

    def _task(self, task_id: str) -> sqlite3.Row | None:
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT status,error_code FROM inference_tasks WHERE id=?", (task_id,)
            ).fetchone()

    def _usage_for_reservation(self, reservation: sqlite3.Row, task_id: str | None) -> sqlite3.Row | None:
        with self.database.connect() as connection:
            if task_id:
                row = connection.execute(
                    "SELECT u.*,m.modality,m.capabilities_json,c.provider,"
                    "COALESCE(t.metadata_json,'{}') AS metadata_json,"
                    "COALESCE(t.billing_metadata_json,'{}') AS billing_metadata_json "
                    "FROM inference_usage u JOIN model_catalog m ON m.alias=u.model_alias "
                    "JOIN provider_channels c ON c.id=u.channel_id "
                    "LEFT JOIN inference_tasks t ON t.id=u.task_id "
                    "WHERE u.task_id=? OR u.request_id=? ORDER BY u.created_at DESC LIMIT 1",
                    (task_id, task_id),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT u.*,m.modality,m.capabilities_json,c.provider,"
                    "'{}' AS metadata_json,'{}' AS billing_metadata_json "
                    "FROM inference_usage u JOIN model_catalog m ON m.alias=u.model_alias "
                    "JOIN provider_channels c ON c.id=u.channel_id WHERE u.request_id=?",
                    (reservation["source_request_id"],),
                ).fetchone()
        return row

    def _mark_pending(self, reservation_id: str, reason: str) -> dict[str, Any] | None:
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE toc_usage_reservations SET status='pending_review',review_reason=?,"
                "updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='reserved'",
                (reason[:120], reservation_id),
            )
            row = connection.execute("SELECT * FROM toc_usage_reservations WHERE id=?", (reservation_id,)).fetchone()
        return dict(row) if row else None

    def _release_reservation(self, reservation_id: str) -> dict[str, Any] | None:
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM toc_usage_reservations WHERE id=?", (reservation_id,)
            ).fetchone()
            if row is None or row["status"] in {"settled", "released"}:
                return dict(row) if row else None
            reserved = int(row["reserved_micro"])
            wallet = self._wallet_row(connection, row["account_id"])
            new_reserved = int(wallet["reserved_micro"]) - reserved
            new_available = int(wallet["available_micro"]) + reserved
            if new_reserved < 0 or new_available > _MAX_MICROS:
                raise ApiError("ToC钱包预占账本不一致", 500, "toc_wallet_invariant_failed")
            connection.execute(
                "UPDATE toc_wallet_accounts SET available_micro=?,reserved_micro=?,updated_at=CURRENT_TIMESTAMP WHERE account_id=?",
                (new_available, new_reserved, row["account_id"]),
            )
            connection.execute(
                "INSERT OR IGNORE INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
                "reserved_delta_micro,source_type,source_id,reason) VALUES (?,?, 'release',?,?,?,?,?,?)",
                (f"twl_{uuid.uuid4().hex}", row["account_id"], reserved, reserved, -reserved,
                 "model_reservation", reservation_id, "未产生成功用量，释放模型费用预占"),
            )
            connection.execute(
                "UPDATE toc_usage_reservations SET status='released',actual_micro=0,"
                "updated_at=CURRENT_TIMESTAMP,settled_at=CURRENT_TIMESTAMP WHERE id=?",
                (reservation_id,),
            )
            result = connection.execute("SELECT * FROM toc_usage_reservations WHERE id=?", (reservation_id,)).fetchone()
        return dict(result)

    def _settle_usage(self, reservation: sqlite3.Row, usage: sqlite3.Row) -> dict[str, Any]:
        if self.billing is None:
            return self._mark_pending(reservation["id"], "billing_service_unavailable") or {}
        snapshot = json.loads(reservation["pricing_snapshot_json"])
        rules = snapshot.get("rules") if isinstance(snapshot.get("rules"), list) else []
        try:
            measurements, reason = self.billing._sales_measurements(dict(usage), rules)
        except Exception:
            measurements, reason = None, "usage_measurement_failed"
        if measurements is None or reason is not None:
            return self._mark_pending(reservation["id"], str(reason or "usage_unknown")) or {}
        rate_map = {(rule["metric"], rule["dimension"]): rule for rule in rules}
        actual_micro = 0
        for metric, dimension, quantity in measurements:
            key = (metric, dimension)
            rule = rate_map.get(key) or rate_map.get((metric, ""))
            if rule is None:
                return self._mark_pending(reservation["id"], "usage_price_snapshot_missing") or {}
            amount = Decimal(quantity) * Decimal(int(rule["unitPriceMicros"])) / Decimal(int(rule["unitSize"]))
            actual_micro += int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT * FROM toc_usage_reservations WHERE id=?", (reservation["id"],)
            ).fetchone()
            if current is None or current["status"] in {"settled", "released"}:
                return dict(current) if current else {}
            reserved = int(current["reserved_micro"])
            if actual_micro > reserved:
                connection.execute(
                    "UPDATE toc_usage_reservations SET status='pending_review',actual_micro=?,"
                    "usage_id=?,review_reason='actual_charge_exceeds_reservation',updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (actual_micro, usage["id"], current["id"]),
                )
                connection.execute(
                    "INSERT INTO toc_wallet_freezes(account_id,reason) VALUES (?,?) "
                    "ON CONFLICT(account_id) DO UPDATE SET reason=excluded.reason",
                    (current["account_id"], "model_usage_exceeded_reserved_maximum"),
                )
                pending = connection.execute(
                    "SELECT * FROM toc_usage_reservations WHERE id=?", (current["id"],)
                ).fetchone()
                return dict(pending)
            wallet = self._wallet_row(connection, current["account_id"])
            reserved_balance = int(wallet["reserved_micro"]) - reserved
            refund = reserved - actual_micro
            new_available = int(wallet["available_micro"]) + refund
            if reserved_balance < 0 or new_available > _MAX_MICROS:
                raise ApiError("ToC钱包预占账本不一致", 500, "toc_wallet_invariant_failed")
            connection.execute(
                "UPDATE toc_wallet_accounts SET available_micro=?,reserved_micro=?,updated_at=CURRENT_TIMESTAMP WHERE account_id=?",
                (new_available, reserved_balance, current["account_id"]),
            )
            connection.execute(
                "INSERT OR IGNORE INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
                "reserved_delta_micro,source_type,source_id,usage_id,reason) VALUES (?,?, 'charge',?,0,?,?,?,?,?)",
                (f"twl_{uuid.uuid4().hex}", current["account_id"], actual_micro, -actual_micro,
                 "model_usage", current["id"], usage["id"], "按真实模型用量结算"),
            )
            if refund:
                connection.execute(
                    "INSERT OR IGNORE INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
                    "reserved_delta_micro,source_type,source_id,usage_id,reason) VALUES (?,?, 'release',?,?,?,?,?,?,?)",
                    (f"twl_{uuid.uuid4().hex}", current["account_id"], refund, refund, -refund,
                     "model_usage", current["id"], usage["id"], "释放未使用的模型费用预占"),
                )
            connection.execute(
                "UPDATE toc_usage_reservations SET status='settled',actual_micro=?,usage_id=?,review_reason=NULL,"
                "updated_at=CURRENT_TIMESTAMP,settled_at=CURRENT_TIMESTAMP WHERE id=?",
                (actual_micro, usage["id"], current["id"]),
            )
            result = connection.execute("SELECT * FROM toc_usage_reservations WHERE id=?", (current["id"],)).fetchone()
        return dict(result)

    def get_wallet(self, account_id: str) -> dict[str, str]:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT available_micro,reserved_micro FROM toc_wallet_accounts WHERE account_id=?",
                (account_id,),
            ).fetchone()
        if row is None:
            raise ApiError("ToC 账户钱包不存在", 404, "toc_wallet_not_found")
        return _wallet_snapshot(int(row["available_micro"]), int(row["reserved_micro"]))

    def list_pending_reviews(self, account_id: str) -> list[dict[str, Any]]:
        with self.database.connect() as connection:
            account = connection.execute("SELECT 1 FROM toc_accounts WHERE id=?", (account_id,)).fetchone()
            if account is None:
                raise ApiError("ToC 账户不存在", 404, "toc_account_not_found")
            rows = connection.execute(
                "SELECT r.id,r.model_alias,r.operation,r.reserved_micro,r.actual_micro,r.status,"
                "r.review_reason,r.usage_id,r.created_at,u.status AS usage_status,u.input_tokens,"
                "u.cached_input_tokens,u.output_tokens,u.generated_images,u.video_seconds,"
                "u.video_width,u.video_height "
                "FROM toc_usage_reservations r LEFT JOIN inference_usage u ON u.id=r.usage_id "
                "WHERE r.account_id=? AND r.status='pending_review' "
                "ORDER BY r.created_at,r.id",
                (account_id,),
            ).fetchall()
            wallet = self._wallet_row(connection, account_id)
        results: list[dict[str, Any]] = []
        for row in rows:
            reserved = int(row["reserved_micro"])
            actual = int(row["actual_micro"]) if row["actual_micro"] is not None else None
            usage_successful = row["usage_status"] == "succeeded"
            can_settle = (
                row["review_reason"] == "actual_charge_exceeds_reservation"
                and actual is not None
                and actual > reserved
                and usage_successful
            )
            additional = max(0, (actual or 0) - reserved)
            results.append({
                "reservationId": row["id"],
                "usageId": row["usage_id"],
                "model": row["model_alias"],
                "operation": row["operation"],
                "status": row["status"],
                "reviewReason": row["review_reason"],
                "usageStatus": row["usage_status"],
                "reservedYuan": micros_to_yuan(reserved),
                "actualYuan": micros_to_yuan(actual) if actual is not None else None,
                "additionalChargeYuan": micros_to_yuan(additional),
                "availableYuan": micros_to_yuan(int(wallet["available_micro"])),
                "settlementSupported": can_settle,
                "usage": {
                    "inputTokens": row["input_tokens"],
                    "cachedInputTokens": row["cached_input_tokens"],
                    "outputTokens": row["output_tokens"],
                    "generatedImages": row["generated_images"],
                    "videoSeconds": row["video_seconds"],
                    "videoWidth": row["video_width"],
                    "videoHeight": row["video_height"],
                },
                "createdAt": row["created_at"],
            })
        return results

    def settle_pending_review(
        self,
        account_id: str,
        reservation_id: str,
        *,
        reason: str,
        actor_admin_id: str,
        audit: WalletAuditContext,
    ) -> dict[str, Any]:
        normalized_reason = _required_text(reason, field="核对说明", maximum=500)
        if self.billing is None:
            raise ApiError("计费服务暂不可用，无法核对真实用量", 503, "toc_wallet_review_unavailable")

        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            reservation = connection.execute(
                "SELECT * FROM toc_usage_reservations WHERE id=? AND account_id=?",
                (reservation_id, account_id),
            ).fetchone()
            if reservation is None:
                raise ApiError("待核对用量不存在", 404, "toc_wallet_review_not_found")
            if reservation["status"] == "settled":
                wallet = self._wallet_row(connection, account_id)
                return {
                    "reservationId": reservation_id,
                    "status": "settled",
                    "actualYuan": micros_to_yuan(int(reservation["actual_micro"] or 0)),
                    "wallet": _wallet_snapshot(int(wallet["available_micro"]), int(wallet["reserved_micro"])),
                    "reviewRequired": connection.execute(
                        "SELECT 1 FROM toc_wallet_freezes WHERE account_id=?", (account_id,)
                    ).fetchone() is not None,
                }
            if reservation["status"] != "pending_review" or reservation["review_reason"] != "actual_charge_exceeds_reservation":
                raise ApiError("该待核对记录没有可确认的真实用量", 409, "toc_wallet_review_not_settleable")
            usage = connection.execute(
                "SELECT u.*,m.modality,m.capabilities_json,c.provider,"
                "COALESCE(t.metadata_json,'{}') AS metadata_json,"
                "COALESCE(t.billing_metadata_json,'{}') AS billing_metadata_json "
                "FROM inference_usage u JOIN model_catalog m ON m.alias=u.model_alias "
                "JOIN provider_channels c ON c.id=u.channel_id "
                "LEFT JOIN inference_tasks t ON t.id=u.task_id "
                "WHERE u.id=? AND u.api_key_id=? AND u.model_alias=? AND u.status='succeeded'",
                (reservation["usage_id"], reservation["api_key_id"], reservation["model_alias"]),
            ).fetchone()
            if usage is None:
                raise ApiError("系统尚无可确认的成功用量记录", 409, "toc_wallet_review_usage_unavailable")

            try:
                snapshot = json.loads(reservation["pricing_snapshot_json"])
                rules = snapshot.get("rules") if isinstance(snapshot.get("rules"), list) else []
                measurements, measurement_error = self.billing._sales_measurements(dict(usage), rules)
            except Exception:
                measurements, measurement_error, rules = None, "usage_measurement_failed", []
            if measurements is None or measurement_error is not None:
                raise ApiError("系统记录的用量或受理时价目快照不完整", 409, "toc_wallet_review_usage_unknown")
            try:
                rate_map = {(rule["metric"], rule["dimension"]): rule for rule in rules}
                calculated_micro = 0
                for metric, dimension, quantity in measurements:
                    rule = rate_map.get((metric, dimension)) or rate_map.get((metric, ""))
                    if rule is None:
                        raise ApiError("受理时的价目快照缺少用量计价维度", 409, "toc_wallet_review_price_missing")
                    unit_size = int(rule["unitSize"])
                    unit_price = int(rule["unitPriceMicros"])
                    if unit_size <= 0 or unit_price < 0:
                        raise ValueError("invalid pricing snapshot")
                    amount = Decimal(quantity) * Decimal(unit_price) / Decimal(unit_size)
                    calculated_micro += int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            except ApiError:
                raise
            except (ArithmeticError, KeyError, TypeError, ValueError):
                raise ApiError("请求受理时的价目快照无效，无法核对结算", 409, "toc_wallet_review_price_invalid") from None

            reserved = int(reservation["reserved_micro"])
            recorded_actual = int(reservation["actual_micro"]) if reservation["actual_micro"] is not None else None
            if recorded_actual is None or calculated_micro != recorded_actual or calculated_micro <= reserved:
                raise ApiError("重新核算的真实费用与待核对记录不一致", 409, "toc_wallet_review_amount_mismatch")

            wallet = self._wallet_row(connection, account_id)
            available = int(wallet["available_micro"])
            reserved_balance = int(wallet["reserved_micro"])
            additional = calculated_micro - reserved
            if reserved_balance < reserved:
                raise ApiError("ToC钱包预占账本不一致", 500, "toc_wallet_invariant_failed")
            if available < additional:
                raise ApiError(
                    "账户可用余额不足，请先发放额度后重试核对",
                    409,
                    "toc_wallet_balance_insufficient",
                    details={"requiredAdditionalYuan": micros_to_yuan(additional),
                             "availableYuan": micros_to_yuan(available)},
                )

            new_available = available - additional
            new_reserved = reserved_balance - reserved
            connection.execute(
                "UPDATE toc_wallet_accounts SET available_micro=?,reserved_micro=?,updated_at=CURRENT_TIMESTAMP WHERE account_id=?",
                (new_available, new_reserved, account_id),
            )
            entry_id = f"twl_{uuid.uuid4().hex}"
            connection.execute(
                "INSERT INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
                "reserved_delta_micro,source_type,source_id,usage_id,actor_admin_id,reason) "
                "VALUES (?,?,'charge',?,?,?,?,?,?,?,?)",
                (entry_id, account_id, calculated_micro, -additional, -reserved,
                 "model_usage_review", reservation_id, usage["id"], actor_admin_id, normalized_reason),
            )
            connection.execute(
                "UPDATE toc_usage_reservations SET status='settled',review_reason=NULL,"
                "updated_at=CURRENT_TIMESTAMP,settled_at=CURRENT_TIMESTAMP WHERE id=?",
                (reservation_id,),
            )
            remaining = connection.execute(
                "SELECT 1 FROM toc_usage_reservations WHERE account_id=? AND status='pending_review' LIMIT 1",
                (account_id,),
            ).fetchone()
            if remaining is None:
                connection.execute(
                    "DELETE FROM toc_wallet_freezes WHERE account_id=? AND reason='model_usage_exceeded_reserved_maximum'",
                    (account_id,),
                )
            self.database.write_admin_audit(
                actor=audit.actor,
                actor_id=audit.actor_id,
                source_ip=audit.source_ip,
                user_agent=audit.user_agent,
                action=audit.action,
                target_type="toc_wallet",
                target_id=account_id,
                before={"availableMicros": available, "reservedMicros": reserved_balance,
                        "reservationId": reservation_id, "actualMicros": calculated_micro},
                after={"availableMicros": new_available, "reservedMicros": new_reserved,
                       "reservationId": reservation_id, "usageId": usage["id"],
                       "ledgerEntryId": entry_id, "reason": normalized_reason,
                       "reviewRequired": remaining is not None},
                connection=connection,
            )
            return {
                "reservationId": reservation_id,
                "status": "settled",
                "actualYuan": micros_to_yuan(calculated_micro),
                "wallet": _wallet_snapshot(new_available, new_reserved),
                "reviewRequired": remaining is not None,
                "ledgerEntryId": entry_id,
            }

    def list_accounts(self) -> list[dict[str, Any]]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT a.id,a.email,a.status,a.email_verified_at,a.created_at,a.masked_number,"
                "a.username,a.wechat_verified_at,"
                "COALESCE(w.available_micro,0) AS available_micro,"
                "COALESCE(w.reserved_micro,0) AS reserved_micro,"
                "f.reason AS review_reason,"
                "COUNT(k.id) AS key_count,"
                "SUM(CASE WHEN k.status='active' THEN 1 ELSE 0 END) AS active_key_count "
                "FROM toc_account_profiles a LEFT JOIN toc_wallet_accounts w ON w.account_id=a.id "
                "LEFT JOIN toc_wallet_freezes f ON f.account_id=a.id "
                "LEFT JOIN api_keys k ON k.toc_account_id=a.id AND k.status!='deleted' "
                "GROUP BY a.id ORDER BY a.created_at DESC,a.id"
            ).fetchall()
        return [{
            "accountId": row["id"],
            "email": row["email"],
            **({"username": row["username"]} if row["username"] else {}),
            **({"wechatBound": True} if row["wechat_verified_at"] else {}),
            **({"phoneMasked": row["masked_number"]} if row["masked_number"] else {}),
            "status": row["status"],
            "emailVerifiedAt": row["email_verified_at"],
            "createdAt": row["created_at"],
            **_wallet_snapshot(int(row["available_micro"]), int(row["reserved_micro"])),
            "reviewRequired": row["review_reason"] is not None,
            "reviewReason": row["review_reason"],
            "keyCount": int(row["key_count"]),
            "activeKeyCount": int(row["active_key_count"] or 0),
        } for row in rows]

    def list_entries(self, account_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        bounded_limit = min(max(int(limit), 1), 500)
        with self.database.connect() as connection:
            account = connection.execute("SELECT 1 FROM toc_accounts WHERE id=?", (account_id,)).fetchone()
            if account is None:
                raise ApiError("ToC 账户不存在", 404, "toc_account_not_found")
            rows = connection.execute(
                "SELECT * FROM toc_wallet_ledger WHERE account_id=? ORDER BY created_at DESC,id DESC LIMIT ?",
                (account_id, bounded_limit),
            ).fetchall()
        return [_entry(row) for row in rows]

    def customer_snapshot(self, account_id: str, *, limit: int = 100) -> dict[str, Any]:
        bounded_limit = min(max(int(limit), 1), 200)
        with self.database.connect() as connection:
            connection.execute("BEGIN")
            account = connection.execute(
                "SELECT a.id,w.available_micro,w.reserved_micro,f.reason AS review_reason "
                "FROM toc_accounts a "
                "LEFT JOIN toc_wallet_accounts w ON w.account_id=a.id "
                "LEFT JOIN toc_wallet_freezes f ON f.account_id=a.id WHERE a.id=?",
                (account_id,),
            ).fetchone()
            if account is None or account["available_micro"] is None:
                raise ApiError("ToC 账户钱包不存在", 404, "toc_wallet_not_found")
            ledger_rows = connection.execute(
                "SELECT * FROM toc_wallet_ledger WHERE account_id=? "
                "ORDER BY created_at DESC,id DESC LIMIT ?",
                (account_id, bounded_limit),
            ).fetchall()
            reservation_rows = connection.execute(
                "SELECT r.id,r.api_key_id,k.name AS api_key_name,r.model_alias,r.operation,"
                "r.reserved_micro,r.actual_micro,r.status,r.review_reason,r.created_at,r.updated_at,r.settled_at "
                "FROM toc_usage_reservations r JOIN api_keys k "
                "ON k.id=r.api_key_id AND k.toc_account_id=r.account_id "
                "WHERE r.account_id=? AND r.status IN ('reserved','pending_review') "
                "ORDER BY r.created_at DESC,r.id LIMIT ?",
                (account_id, bounded_limit),
            ).fetchall()

        return {
            "wallet": {
                **_wallet_snapshot(
                int(account["available_micro"]), int(account["reserved_micro"])
                ),
                "reviewRequired": account["review_reason"] is not None,
                "reviewReason": account["review_reason"],
            },
            "ledger": [
                {
                    "id": row["id"],
                    "entryType": row["entry_type"],
                    "amountYuan": micros_to_yuan(int(row["amount_micro"])),
                    "availableDeltaYuan": _signed_micros_to_yuan(
                        int(row["available_delta_micro"])
                    ),
                    "reservedDeltaYuan": _signed_micros_to_yuan(
                        int(row["reserved_delta_micro"])
                    ),
                    "reason": row["reason"],
                    "createdAt": row["created_at"],
                }
                for row in ledger_rows
            ],
            "reservations": [
                {
                    "id": row["id"],
                    "apiKeyId": row["api_key_id"],
                    "apiKeyName": row["api_key_name"],
                    "model": row["model_alias"],
                    "operation": row["operation"],
                    "reservedYuan": micros_to_yuan(int(row["reserved_micro"])),
                    "actualYuan": (
                        micros_to_yuan(int(row["actual_micro"]))
                        if row["actual_micro"] is not None
                        else None
                    ),
                    "status": row["status"],
                    "reviewReason": row["review_reason"],
                    "createdAt": row["created_at"],
                    "updatedAt": row["updated_at"],
                    "settledAt": row["settled_at"],
                }
                for row in reservation_rows
            ],
        }

    def customer_usage(
        self,
        account_id: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        key_id: str | None = None,
        model: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        bounded_limit = min(max(int(limit), 1), 200)
        clauses = ["k.toc_account_id=?"]
        params: list[Any] = [account_id]
        if key_id:
            clauses.append("u.api_key_id=?")
            params.append(key_id)
        if model:
            clauses.append("u.model_alias=?")
            params.append(model)
        if start_date:
            clauses.append("u.created_at>=?")
            params.append(start_date.isoformat())
        if end_date:
            clauses.append("u.created_at<?")
            params.append((end_date + timedelta(days=1)).isoformat())
        params.append(bounded_limit)

        with self.database.connect() as connection:
            account = connection.execute(
                "SELECT 1 FROM toc_accounts WHERE id=?", (account_id,)
            ).fetchone()
            if account is None:
                raise ApiError("ToC 账户不存在", 404, "toc_account_not_found")
            rows = connection.execute(
                "SELECT u.id,u.request_id,u.task_id,u.api_key_id,k.name AS api_key_name,"
                "u.model_alias,m.modality,u.status,u.input_tokens,u.cached_input_tokens,"
                "u.output_tokens,u.total_tokens,u.generated_images,u.video_seconds,"
                "u.video_width,u.video_height,u.input_characters,u.audio_seconds,u.created_at,"
                "r.status AS reservation_status,r.reserved_micro,r.actual_micro "
                "FROM inference_usage u JOIN api_keys k ON k.id=u.api_key_id "
                "JOIN model_catalog m ON m.alias=u.model_alias "
                "LEFT JOIN toc_usage_reservations r ON r.usage_id=u.id "
                f"WHERE {' AND '.join(clauses)} ORDER BY u.created_at DESC,u.id DESC LIMIT ?",
                params,
            ).fetchall()

        required_metrics = {
            "text": ("input_tokens", "output_tokens"),
            "image": ("generated_images",),
            "video": ("video_seconds",),
            "embedding": ("input_tokens",),
            "audio": ("audio_seconds",),
        }
        metric_names = {
            "input_tokens": "inputTokens",
            "cached_input_tokens": "cachedInputTokens",
            "output_tokens": "outputTokens",
            "total_tokens": "totalTokens",
            "generated_images": "generatedImages",
            "video_seconds": "videoSeconds",
            "video_width": "videoWidth",
            "video_height": "videoHeight",
            "input_characters": "inputCharacters",
            "audio_seconds": "audioSeconds",
        }
        usage_unit = {
            "text": "tokens",
            "image": "images",
            "video": "seconds",
            "embedding": "tokens",
            "audio": "seconds",
        }
        results: list[dict[str, Any]] = []
        for row in rows:
            required = required_metrics.get(row["modality"], ())
            known_count = sum(row[column] is not None for column in required)
            usage_state = (
                "unknown" if known_count == 0 else "known" if known_count == len(required) else "partial"
            )
            actual_micro = row["actual_micro"]
            is_settled = row["reservation_status"] == "settled" and actual_micro is not None
            results.append({
                "id": row["id"],
                "requestId": row["request_id"],
                "taskId": row["task_id"],
                "apiKeyId": row["api_key_id"],
                "apiKeyName": row["api_key_name"],
                "model": row["model_alias"],
                "modality": row["modality"],
                "status": row["status"],
                "usageStatus": usage_state,
                "usageUnit": usage_unit.get(row["modality"]),
                "usage": {public: row[column] for column, public in metric_names.items()},
                "reservationStatus": row["reservation_status"],
                "reservedYuan": (
                    micros_to_yuan(int(row["reserved_micro"]))
                    if row["reserved_micro"] is not None
                    else None
                ),
                "billedYuan": micros_to_yuan(int(actual_micro)) if is_settled else None,
                "createdAt": row["created_at"],
            })
        return results

    def grant(
        self,
        account_id: str,
        amount_yuan: str,
        *,
        source_id: str,
        reason: str,
        actor_admin_id: str,
        audit: WalletAuditContext | None = None,
    ) -> dict[str, Any]:
        amount = yuan_to_micros(amount_yuan)
        if amount <= 0:
            raise ApiError("发放金额必须至少为 0.000001 元", 422, "toc_wallet_amount_invalid")
        return self._append_available_change(
            account_id,
            entry_type="grant",
            source_type="admin_grant",
            source_id=source_id,
            amount_micro=amount,
            available_delta_micro=amount,
            reason=reason,
            actor_admin_id=actor_admin_id,
            audit=audit,
        )

    def adjust(
        self,
        account_id: str,
        delta_yuan: str,
        *,
        source_id: str,
        reason: str,
        actor_admin_id: str,
        audit: WalletAuditContext | None = None,
    ) -> dict[str, Any]:
        delta = signed_yuan_to_micros(delta_yuan)
        return self._append_available_change(
            account_id,
            entry_type="adjustment",
            source_type="admin_adjustment",
            source_id=source_id,
            amount_micro=abs(delta),
            available_delta_micro=delta,
            reason=reason,
            actor_admin_id=actor_admin_id,
            audit=audit,
        )

    def reverse_entry(
        self,
        account_id: str,
        entry_id: str,
        *,
        reason: str,
        actor_admin_id: str,
        audit: WalletAuditContext | None = None,
    ) -> dict[str, Any]:
        normalized_reason = _required_text(reason, field="更正原因", maximum=500)
        normalized_actor = _required_text(actor_admin_id, field="管理员", maximum=120)
        normalized_entry_id = _required_text(entry_id, field="账本记录 ID", maximum=120)
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._require_account(connection, account_id, active_required=False)
            original = connection.execute(
                "SELECT * FROM toc_wallet_ledger WHERE id=? AND account_id=?",
                (normalized_entry_id, account_id),
            ).fetchone()
            if original is None or original["entry_type"] not in {"grant", "adjustment"}:
                raise ApiError("可更正的额度记录不存在", 404, "toc_wallet_entry_not_found")
            if int(original["reserved_delta_micro"]) != 0:
                raise ApiError("该账本记录不能按额度发放更正", 409, "toc_wallet_entry_not_reversible")

            source_type = "ledger_reversal"
            source_id = normalized_entry_id
            existing = connection.execute(
                "SELECT * FROM toc_wallet_ledger WHERE account_id=? AND source_type=? "
                "AND source_id=? AND entry_type='adjustment'",
                (account_id, source_type, source_id),
            ).fetchone()
            delta = -int(original["available_delta_micro"])
            amount = abs(delta)
            if existing is not None:
                self._require_same_operation(
                    existing,
                    amount_micro=amount,
                    available_delta_micro=delta,
                    reason=normalized_reason,
                    actor_admin_id=normalized_actor,
                )
                return self._operation_result(connection, existing)

            wallet = self._wallet_row(connection, account_id)
            new_available = int(wallet["available_micro"]) + delta
            if new_available < 0:
                raise ApiError("当前可用余额不足以冲销该额度记录", 409, "toc_wallet_balance_insufficient")
            if new_available > _MAX_MICROS:
                raise ApiError("账户余额超过系统上限", 422, "toc_wallet_balance_limit")
            connection.execute(
                "UPDATE toc_wallet_accounts SET available_micro=?,updated_at=CURRENT_TIMESTAMP WHERE account_id=?",
                (new_available, account_id),
            )
            entry_id = f"twl_{uuid.uuid4().hex}"
            connection.execute(
                "INSERT INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
                "reserved_delta_micro,source_type,source_id,reason,actor_admin_id) "
                "VALUES (?,?,'adjustment',?,?,0,?,?,?,?)",
                (entry_id, account_id, amount, delta, source_type, source_id, normalized_reason, normalized_actor),
            )
            created = connection.execute(
                "SELECT * FROM toc_wallet_ledger WHERE id=?", (entry_id,)
            ).fetchone()
            self._audit_change(
                connection,
                audit,
                account_id=account_id,
                entry_id=entry_id,
                before_available=int(wallet["available_micro"]),
                after_available=new_available,
                delta=delta,
                reason=normalized_reason,
            )
            return self._operation_result(connection, created)

    def _append_available_change(
        self,
        account_id: str,
        *,
        entry_type: str,
        source_type: str,
        source_id: str,
        amount_micro: int,
        available_delta_micro: int,
        reason: str,
        actor_admin_id: str,
        audit: WalletAuditContext | None,
    ) -> dict[str, Any]:
        normalized_source_id = _required_text(source_id, field="幂等来源", maximum=160)
        normalized_reason = _required_text(reason, field="额度原因", maximum=500)
        normalized_actor = _required_text(actor_admin_id, field="管理员", maximum=120)
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._require_account(connection, account_id, active_required=entry_type == "grant")
            existing = connection.execute(
                "SELECT * FROM toc_wallet_ledger WHERE account_id=? AND source_type=? "
                "AND source_id=? AND entry_type=?",
                (account_id, source_type, normalized_source_id, entry_type),
            ).fetchone()
            if existing is not None:
                self._require_same_operation(
                    existing,
                    amount_micro=amount_micro,
                    available_delta_micro=available_delta_micro,
                    reason=normalized_reason,
                    actor_admin_id=normalized_actor,
                )
                return self._operation_result(connection, existing)

            wallet = self._wallet_row(connection, account_id)
            new_available = int(wallet["available_micro"]) + available_delta_micro
            if new_available < 0:
                raise ApiError("账户可用余额不足", 409, "toc_wallet_balance_insufficient")
            if new_available > _MAX_MICROS:
                raise ApiError("账户余额超过系统上限", 422, "toc_wallet_balance_limit")
            connection.execute(
                "UPDATE toc_wallet_accounts SET available_micro=?,updated_at=CURRENT_TIMESTAMP WHERE account_id=?",
                (new_available, account_id),
            )
            entry_id = f"twl_{uuid.uuid4().hex}"
            connection.execute(
                "INSERT INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
                "reserved_delta_micro,source_type,source_id,reason,actor_admin_id) "
                "VALUES (?,?,?,?,?,0,?,?,?,?)",
                (
                    entry_id,
                    account_id,
                    entry_type,
                    amount_micro,
                    available_delta_micro,
                    source_type,
                    normalized_source_id,
                    normalized_reason,
                    normalized_actor,
                ),
            )
            created = connection.execute(
                "SELECT * FROM toc_wallet_ledger WHERE id=?", (entry_id,)
            ).fetchone()
            self._audit_change(
                connection,
                audit,
                account_id=account_id,
                entry_id=entry_id,
                before_available=int(wallet["available_micro"]),
                after_available=new_available,
                delta=available_delta_micro,
                reason=normalized_reason,
            )
            return self._operation_result(connection, created)

    def _audit_change(
        self,
        connection: sqlite3.Connection,
        audit: WalletAuditContext | None,
        *,
        account_id: str,
        entry_id: str,
        before_available: int,
        after_available: int,
        delta: int,
        reason: str,
    ) -> None:
        if audit is None:
            return
        self.database.write_admin_audit(
            actor=audit.actor,
            actor_id=audit.actor_id,
            source_ip=audit.source_ip,
            user_agent=audit.user_agent,
            action=audit.action,
            target_type="toc_wallet",
            target_id=account_id,
            before={"availableMicros": before_available},
            after={
                "availableMicros": after_available,
                "deltaMicros": delta,
                "entryId": entry_id,
                "reason": reason,
            },
            connection=connection,
        )

    @staticmethod
    def _require_account(
        connection: sqlite3.Connection,
        account_id: str,
        *,
        active_required: bool,
    ) -> None:
        account = connection.execute(
            "SELECT status FROM toc_accounts WHERE id=?", (account_id,)
        ).fetchone()
        if account is None or (active_required and account["status"] != "active"):
            raise ApiError("ToC 账户不存在或不可用", 404, "toc_account_not_found")

    @staticmethod
    def _wallet_row(connection: sqlite3.Connection, account_id: str) -> sqlite3.Row:
        connection.execute(
            "INSERT OR IGNORE INTO toc_wallet_accounts(account_id) VALUES (?)", (account_id,)
        )
        row = connection.execute(
            "SELECT available_micro,reserved_micro FROM toc_wallet_accounts WHERE account_id=?",
            (account_id,),
        ).fetchone()
        if row is None:
            raise ApiError("ToC 账户钱包不存在", 404, "toc_wallet_not_found")
        return row

    @staticmethod
    def _require_same_operation(
        existing: sqlite3.Row,
        *,
        amount_micro: int,
        available_delta_micro: int,
        reason: str,
        actor_admin_id: str,
    ) -> None:
        if (
            int(existing["amount_micro"]) != amount_micro
            or int(existing["available_delta_micro"]) != available_delta_micro
            or existing["reason"] != reason
            or existing["actor_admin_id"] != actor_admin_id
        ):
            raise ApiError("同一额度来源已用于不同操作", 409, "toc_wallet_source_conflict")

    @staticmethod
    def _operation_result(connection: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        wallet = connection.execute(
            "SELECT available_micro,reserved_micro FROM toc_wallet_accounts WHERE account_id=?",
            (row["account_id"],),
        ).fetchone()
        return {
            "entry": _entry(row),
            "wallet": _wallet_snapshot(int(wallet["available_micro"]), int(wallet["reserved_micro"])),
        }
