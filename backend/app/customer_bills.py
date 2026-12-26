"""Read-only call bills. Queries, previews, and CSV share the same authorized rows."""
import json
import sqlite3
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .billing import BillingManager, micros_to_yuan, month_bounds_utc
from .customer_bill_export import export_bill
from .errors import ApiError

Name = Annotated[str, Field(min_length=1, max_length=128)]
Amount = Annotated[str, Field(pattern=r"^-?[0-9]{1,12}(\.[0-9]{1,6})?$")]
Quantity = Annotated[str, Field(pattern=r"^[0-9]{1,15}(\.[0-9]{1,6})?$")]
Metric = Literal["input_tokens", "cached_input_tokens", "output_tokens", "total_tokens",
                 "generated_images", "video_seconds", "audio_seconds", "input_characters"]


class BillQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    projectName: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(default_factory=list, max_length=200)
    month: str
    startDate: date | None = None
    endDate: date | None = None
    keyId: list[Name] = Field(default_factory=list, max_length=100)
    model: list[Name] = Field(default_factory=list, max_length=100)
    status: list[Literal["rated", "pending", "released", "adjustment"]] = Field(default_factory=list)
    modality: list[Literal["text", "image", "video", "embedding", "audio"]] = Field(default_factory=list)
    kind: list[Literal["call", "late", "adjustment"]] = Field(default_factory=list)
    state: list[Literal["draft", "confirmed", "paid"]] = Field(default_factory=list)
    metric: list[Name] = Field(default_factory=list, max_length=50)
    dimension: list[Name] = Field(default_factory=list, max_length=50)
    reference: list[Annotated[str, Field(min_length=1, max_length=256)]] = Field(default_factory=list, max_length=100)
    referenceType: Literal["call", "requestId", "taskId", "id", "statementNumber"] = "call"
    hasTask: bool | None = None
    discounted: bool | None = None
    amountType: Literal["positive", "zero", "negative", "unknown"] | None = None
    minAmount: Amount | None = None
    maxAmount: Amount | None = None
    measure: Metric | None = None
    minUsage: Quantity | None = None
    maxUsage: Quantity | None = None
    groupBy: Literal["detail", "day", "key", "model", "project"] = "detail"
    sortBy: Name | None = None
    order: Literal["asc", "desc"] = "desc"
    page: int = Field(1, ge=1, le=100000000)
    pageSize: int = Field(25, ge=1, le=100)
    column: list[Name] = Field(default_factory=list, max_length=60)
    format: Literal["json", "csv", "zip", "preview"] = "json"


LABELS = {"rated": "已计价", "pending": "待核对", "released": "未扣费", "adjustment": "人工调整"}
STATES = {"draft": "预估", "confirmed": "已确认", "paid": "已支付", "wallet": "个人钱包"}
KINDS = {"call": "调用", "late": "跨月补记", "adjustment": "人工调整"}
MODALITIES = {"text": "文本", "image": "图片", "video": "视频", "embedding": "向量", "audio": "音频"}
METRICS = {
    "input_tokens": "输入 Token", "cached_input_tokens": "缓存 Token", "output_tokens": "输出 Token",
    "total_tokens": "总 Token", "generated_images": "图片数", "video_seconds": "视频秒数",
    "audio_seconds": "音频秒数", "input_characters": "输入字符",
}
PRICING = {**METRICS, "video_second": "视频秒数", "image": "图片数", "audio_second": "音频秒数", "characters": "输入字符"}
# Only these public columns can be selected. Internal wallet and provider records
# never form part of the export schema, even when the client asks for every field.
GROUPS = {
    "账单信息": {"month": "账务账期", "state": "账单状态", "statementNumber": "账单编号", "id": "明细 ID",
               "kind": "费用类型", "status": "计费状态", "records": "记录数", "pending": "待核对笔数"},
    "时间信息": {"occurred": "北京时间", "day": "消费日期", "usageMonth": "消费账期", "usageSettledAt": "用量结算时间",
               "lateFrom": "补记来源月", "priceMonth": "价格适用账期", "settledAt": "钱包结算时间"},
    "项目信息": {"projectName": "项目", "projectLabel": "项目名称", "keyName": "Key 名称", "keyId": "Key ID"},
    "模型与调用": {"modality": "模型类型", "model": "模型", "modelName": "模型名称",
                  "requestId": "请求 ID", "taskId": "任务 ID"},
    "用量信息": {"usage": "用量摘要", **METRICS, "videoWidth": "视频宽度", "videoHeight": "视频高度"},
    "计费信息": {"pricingMetric": "计费项", "dimension": "计费规格", "quantity": "计费数量",
               "unit": "用量单位", "unitSize": "计价单位数量", "unitPrice": "单价（元）", "componentAmount": "计费项金额（元）", "breakdown": "计费项明细"},
    "金额信息": {"reservedYuan": "预占金额（元）", "originalYuan": "原价（元）", "discountRate": "折扣率",
               "discountYuan": "优惠金额（元）", "amountYuan": "金额（元）", "currency": "币种"},
}
ENTERPRISE_FIELDS = {"statementNumber", "projectLabel", "priceMonth", "kind", "lateFrom", "originalYuan",
                     "discountRate", "discountYuan"}
GROUP_KEYS = {"day": ["day"], "model": ["model"], "key": ["keyName", "keyId"], "project": ["projectName"]}
MONEY = {"amountYuan": "amount", "originalYuan": "original", "discountYuan": "discount", "reservedYuan": "reserved"}
NUMBERS = {*MONEY, *METRICS, "videoWidth", "videoHeight", "records", "pending"}
SORTABLE = {**{k: k for k in NUMBERS | {"occurred", "day", "model", "keyName", "projectName"}}, **MONEY}
# Preserve existing CSV consumers when no custom column list was supplied.
LEGACY_CSV = ["month", "projectName", "state", "occurred", "keyId", "keyName", "model", "requestId",
              "taskId", "status", "lateFrom", *METRICS, "breakdown", "originalYuan", "amountYuan"]


def _columns(filters: BillQuery) -> dict[str, dict]:
    if filters.groupBy == "detail":
        hidden = {"records", "pending"}
        hidden.update({"reservedYuan", "settledAt"} if filters.projectName else ENTERPRISE_FIELDS)
        visible = {key for group in GROUPS.values() for key in group} - hidden
    else:
        visible = {"month", "currency", "records", "pending", *METRICS, "amountYuan", *GROUP_KEYS[filters.groupBy]}
        if filters.projectName:
            visible.update(["originalYuan", "discountYuan"])
    return {key: {"id": key, "label": label, "group": group, "numeric": key in NUMBERS, "sortable": key in SORTABLE}
            for group, fields in GROUPS.items() for key, label in fields.items() if key in visible}


# Keep the underlying amounts in integer micros through all filters, sorting and grouping.
PERSONAL = """
    SELECT r.id,datetime(COALESCE(u.created_at,r.created_at),'+8 hours') AS occurred,
           '个人' AS projectName,NULL AS projectLabel,NULL AS priceMonth,'wallet' AS state,NULL AS statementNumber,'call' AS kind,
           r.api_key_id AS keyId,k.name AS keyName,r.model_alias AS model,
           m.display_name AS modelName,m.modality,
           COALESCE(u.request_id,r.source_request_id) AS requestId,u.task_id AS taskId,
           CASE WHEN r.status='settled' AND r.actual_micro IS NOT NULL THEN 'rated'
                WHEN r.status='released' THEN 'released' ELSE 'pending' END AS status,
           NULL AS original,NULL AS discount,NULL AS discountBps,
           CASE WHEN r.status='settled' THEN r.actual_micro END AS amount,
           r.reserved_micro AS reserved,datetime(r.settled_at,'+8 hours') AS settledAt,
           NULL AS lateFrom,u.input_tokens,u.cached_input_tokens,u.output_tokens,u.total_tokens,
           u.generated_images,u.video_seconds,u.audio_seconds,u.input_characters,
           u.video_width AS videoWidth,u.video_height AS videoHeight,datetime(u.settled_at,'+8 hours') AS usageSettledAt
      FROM toc_usage_reservations r JOIN api_keys k ON k.id=r.api_key_id AND k.toc_account_id=r.account_id
      LEFT JOIN inference_usage u ON u.id=r.usage_id AND u.api_key_id=k.id AND u.project_name=k.project_name
      LEFT JOIN model_catalog m ON m.alias=r.model_alias
     WHERE r.account_id=? AND COALESCE(u.created_at,r.created_at)>=? AND COALESCE(u.created_at,r.created_at)<?
"""
# A late call appears once under its original call time. Only manual adjustments
# are unioned in: late_usage adjustments already have a corresponding item.
ENTERPRISE = """
    SELECT i.id,datetime(i.occurred_at,'+8 hours') AS occurred,s.project_name AS projectName,
           s.display_name AS projectLabel,i.rate_policy_month AS priceMonth,s.status AS state,CASE WHEN s.status!='draft' THEN s.statement_number END AS statementNumber,
           CASE WHEN i.late_from_month IS NULL THEN 'call' ELSE 'late' END AS kind,
           i.api_key_id AS keyId,k.name AS keyName,i.model_alias AS model,m.display_name AS modelName,
           CASE WHEN i.source_type='legacy_video' THEN 'video' ELSE m.modality END AS modality,
           u.request_id AS requestId,
           CASE WHEN i.source_type='legacy_video' THEN substr(i.source_id,length(i.api_key_id)+2)
                ELSE u.task_id END AS taskId,
           i.status,i.list_amount_micros AS original,i.list_amount_micros-i.net_amount_micros AS discount,
           CASE WHEN i.status='rated' THEN i.discount_bps END AS discountBps,
           CASE WHEN i.status='rated' THEN i.net_amount_micros END AS amount,
           NULL AS reserved,NULL AS settledAt,i.late_from_month AS lateFrom,
           COALESCE(u.input_tokens,NULLIF(v.input_tokens,0)) AS input_tokens,u.cached_input_tokens,
           COALESCE(u.output_tokens,NULLIF(v.output_tokens,0)) AS output_tokens,
           COALESCE(u.total_tokens,NULLIF(v.total_tokens,0)) AS total_tokens,
           u.generated_images,u.video_seconds,u.audio_seconds,u.input_characters,
           u.video_width AS videoWidth,u.video_height AS videoHeight,datetime(u.settled_at,'+8 hours') AS usageSettledAt
      FROM visible s JOIN billing_usage_items i ON i.statement_id=s.id AND i.project_name=s.project_name
      JOIN api_keys k ON k.id=i.api_key_id AND k.project_name=i.project_name
      LEFT JOIN inference_usage u ON i.source_type='relay' AND u.id=i.source_id
           AND u.api_key_id=i.api_key_id AND u.project_name=i.project_name
      LEFT JOIN video_usage v ON i.source_type='legacy_video' AND v.api_key_id=i.api_key_id
           AND v.project_name=i.project_name AND v.task_id=substr(i.source_id,length(i.api_key_id)+2)
      LEFT JOIN model_catalog m ON m.alias=i.model_alias
     WHERE i.status IN ('rated','pending')
    UNION ALL
    SELECT a.id,datetime(a.created_at,'+8 hours'),s.project_name,s.display_name,NULL,s.status,
           CASE WHEN s.status!='draft' THEN s.statement_number END,'adjustment',
           NULL,NULL,NULL,NULL,NULL,NULL,NULL,'adjustment',NULL,NULL,NULL,a.amount_micros,NULL,NULL,NULL,
           NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL
      FROM visible s JOIN billing_adjustments a ON a.statement_id=s.id WHERE a.adjustment_type='manual'
"""
COMPONENTS = """(SELECT json_group_array(json_array(c.metric,c.resolution,c.quantity,c.unit_size,
                                                     c.unit_price_micros,c.net_amount_micros,c.list_amount_micros))
                   FROM billing_usage_components c WHERE c.item_id=b.id AND b.status='rated') AS components"""


def _invalid(message: str):
    raise ApiError(message, 422, "bill_filter_invalid")


def _filter(filters: BillQuery) -> tuple[str, list]:
    clauses, params = [], []

    def include(field: str, values: list):
        if values:
            clauses.append(f"{field} IN (SELECT value FROM json_each(?))")
            params.append(json.dumps(values))

    for field in ("projectName", "keyId", "model", "modality", "status", "state", "kind"):
        include(field, getattr(filters, field))
    if filters.referenceType == "statementNumber" and not filters.projectName:
        _invalid("个人钱包不支持账单编号筛选")
    if filters.reference:
        if filters.referenceType == "call":
            clauses.append("(requestId IN (SELECT value FROM json_each(?)) OR taskId IN (SELECT value FROM json_each(?)))")
            params.extend([json.dumps(filters.reference)] * 2)
        else:
            include(filters.referenceType, filters.reference)
    elif filters.referenceType != "call":
        _invalid("请提供需要查询的编号")
    if filters.hasTask is not None:
        clauses.append("taskId IS NOT NULL" if filters.hasTask else "taskId IS NULL")
    if not filters.projectName and (filters.state or filters.kind or filters.metric or filters.dimension
                                    or filters.discounted is not None or filters.groupBy == "project"):
        _invalid("个人钱包不支持企业账单筛选项")
    if filters.discounted is not None:
        clauses.append("discountBps<10000" if filters.discounted else "discountBps=10000")
    if filters.metric or filters.dimension:
        # A metric and dimension must match the same component. Do not multiply
        # the call's amount if it has multiple matching components.
        parts = ["c.item_id=e.id"]
        for field, values in (("metric", filters.metric), ("resolution", filters.dimension)):
            if values:
                parts.append(f"c.{field} IN (SELECT value FROM json_each(?))")
                params.append(json.dumps(values))
        clauses.append("status='rated' AND EXISTS(SELECT 1 FROM billing_usage_components c WHERE "
                       + " AND ".join(parts) + ")")
    if filters.startDate and filters.endDate and filters.startDate > filters.endDate:
        raise ApiError("开始日期不能晚于结束日期", 422, "bill_date_invalid")
    if filters.startDate:
        clauses.append("occurred>=?")
        params.append(filters.startDate.isoformat())
    if filters.endDate:
        clauses.append("occurred<=?")
        params.append(filters.endDate.isoformat() + " 23:59:59")
    if filters.amountType:
        clauses.append({"positive": "amount>0", "negative": "amount<0", "zero": "amount=0",
                        "unknown": "amount IS NULL"}[filters.amountType])

    def bounds(field: str, low: str | None, high: str | None, *, money=False):
        if low is not None and high is not None and Decimal(low) > Decimal(high):
            _invalid("下限不能大于上限")
        for op, value in ((">=", low), ("<=", high)):
            if value is not None:
                clauses.append(f"{field}{op}?")
                params.append(int(Decimal(value) * 1_000_000) if money else value)

    bounds("amount", filters.minAmount, filters.maxAmount, money=True)
    if filters.measure:
        # Compound SELECTs can lose column affinity on the manual-adjustment arm.
        field = f"CAST({filters.measure} AS NUMERIC)"
        clauses.append(f"{field} IS NOT NULL")
        bounds(field, filters.minUsage, filters.maxUsage)
    elif filters.minUsage is not None or filters.maxUsage is not None:
        _invalid("请先选择用量指标")
    return (" AND ".join(clauses) or "1"), params


UNITS = {"image": "张", "characters": "字符", "video_second": "秒", "audio_second": "秒",
         "input_tokens": "Token", "output_tokens": "Token", "cached_input_tokens": "Token"}


def _wallet_components(row: sqlite3.Row) -> list:
    """Recover only verifiable lines from the same inputs and rounding used at settlement."""
    if row["status"] != "rated" or not row["_provider"]:
        return []
    try:
        rules = json.loads(row["_snapshot"])["rules"]
        usage = {key: row[key] for key in METRICS}
        usage.update(modality=row["modality"], model_alias=row["model"], provider=row["_provider"],
                     video_width=row["videoWidth"], video_height=row["videoHeight"],
                     usage_dimension=row["_dimension"], capabilities_json=row["_capabilities"] or "{}",
                     metadata_json=row["_metadata"] or "{}", billing_metadata_json=row["_billing"] or "{}")
        measurements, reason = BillingManager._sales_measurements(usage, rules)
        if reason or not measurements:
            return []
        rates = {(r["metric"], r["dimension"]): r for r in rules}
        lines = []
        for metric, dimension, quantity in measurements:
            rule = rates.get((metric, dimension)) or rates[(metric, "")]
            size, price = int(rule["unitSize"]), int(rule["unitPriceMicros"])
            if size <= 0 or price < 0 or quantity < 0 or metric not in UNITS:
                return []
            amount = BillingManager._amount(quantity, size, price)
            lines.append((metric, dimension, format(quantity, "f"), size, price, amount, None))
        return lines if sum(line[5] for line in lines) == row["amount"] else []
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        # Old or incomplete snapshots cannot justify an itemized amount.
        return []


def _item(row: sqlite3.Row, month: str) -> dict:
    item = {key: row[key] for key in row.keys() if not key.startswith("_")}
    item.update(month=month, currency="CNY")
    for public, field in MONEY.items():
        if field in item:
            value = item.pop(field)
            item[public] = micros_to_yuan(value) if value is not None else None
    if "occurred" not in item:
        return item
    item["day"] = item["occurred"][:10]
    item["usageMonth"] = item["day"][:7]
    item["state"] = STATES[item["state"]]
    item["kind"] = KINDS[item["kind"]]
    item["modality"] = MODALITIES.get(item["modality"])
    bps = item.pop("discountBps")
    item["discountRate"] = f"{Decimal(bps) / 100:.2f}%" if bps is not None else None
    item["usage"] = " · ".join(f"{label} {item[key]}" for key, label in METRICS.items() if item[key] is not None)
    item["breakdown"] = []
    components = _wallet_components(row) if "_snapshot" in row.keys() else json.loads(item.pop("components") or "[]")
    # Legacy component sets may be incomplete. Never publish a partial breakdown as a reconciled one.
    if components and (any(c[5] is None for c in components) or sum(c[5] for c in components) != row["amount"]):
        components = []
    item["lines"] = []
    for metric, dimension, quantity, unit, price, net, original in components:
        label = PRICING.get(metric, metric)
        item["lines"].append({
            "pricingMetric": label, "dimension": dimension or None, "quantity": str(quantity),
            "unit": UNITS.get(metric), "unitSize": unit,
            "unitPrice": micros_to_yuan(price) if price is not None else None,
            "originalYuan": micros_to_yuan(original) if original is not None else None,
            "discountYuan": micros_to_yuan(original - net) if original is not None and net is not None else None,
            "componentAmount": micros_to_yuan(net) if net is not None else None,
        })
        text = f"{label} {dimension} × {quantity}" if dimension else f"{label} × {quantity}"
        if price is not None:
            text += f"，每 {unit} 单位 ¥{micros_to_yuan(price)}"
        if net is not None:
            text += f"，折后 ¥{micros_to_yuan(net)}"
        item["breakdown"].append(text)
    for key in GROUPS["计费信息"]:
        if key != "breakdown":
            values = [line[key] for line in item["lines"]]
            item[key] = (" | ".join(str(v) if v is not None else "" for v in values)
                         if any(v is not None for v in values) else None)
    return item


def _options(db: sqlite3.Connection, entries: str, params: list, enterprise: bool) -> dict:
    # Include choices from the whole authorized period, even for an empty filter result.
    options = db.execute(entries + " SELECT DISTINCT keyId,keyName,model FROM entries WHERE keyId IS NOT NULL "
                         "ORDER BY keyName,keyId", params).fetchall()
    pairs = []
    if enterprise:
        pairs = db.execute("""SELECT DISTINCT c.metric,c.resolution FROM billing_usage_items i
                               JOIN billing_usage_components c ON c.item_id=i.id
                               JOIN billing_statements s ON s.id=i.statement_id AND s.project_name=i.project_name
                              WHERE i.status='rated' AND s.id IN (SELECT value FROM json_each(?))
                              ORDER BY c.metric,c.resolution""", params).fetchall()
    return {"keys": {row["keyId"]: row["keyName"] for row in options},
            "models": sorted({row["model"] for row in options if row["model"]}),
            "metrics": {row[0]: PRICING.get(row[0], row[0]) for row in pairs},
            "dimensions": sorted({row[1] for row in pairs if row[1]})}


def bill_response(db: sqlite3.Connection, filters: BillQuery, *, account=None, statements=None, include_options=True):
    start, end = month_bounds_utc(filters.month)
    if account is not None and not filters.projectName:
        entries, scope = f"WITH entries AS ({PERSONAL})", [account, start, end]
        state = STATES["wallet"]
    elif statements and filters.projectName:
        entries = f"""WITH visible AS (SELECT s.id,s.statement_number,s.project_name,s.status,p.display_name
                                        FROM billing_statements s JOIN projects p ON p.name=s.project_name
                                        WHERE s.id IN (SELECT value FROM json_each(?))),
                           entries AS ({ENTERPRISE})"""
        scope = [json.dumps([s["id"] for s in statements])]
        state = "、".join(sorted({STATES[s["status"]] for s in statements}))
    else:
        raise TypeError("Missing bill scope")
    columns = _columns(filters)
    if filters.format == "zip" and (filters.groupBy != "detail" or filters.column):
        _invalid("完整对账包始终包含逐笔明细与全部字段")
    if len(set(filters.column)) != len(filters.column) or set(filters.column) - columns.keys():
        _invalid("导出列重复或不可用")
    if filters.sortBy and (filters.sortBy not in columns or filters.sortBy not in SORTABLE):
        _invalid("不支持该排序字段")
    where, values = _filter(filters)
    selected = entries + f", selected AS (SELECT * FROM entries e WHERE {where}) "
    params = [*scope, *values]
    detail = filters.groupBy == "detail"
    if detail:
        result, tie = "selected", "id DESC"
    else:
        keys = GROUP_KEYS[filters.groupBy]
        fields = ["substr(occurred,1,10) AS day" if k == "day" else k for k in keys]
        aggregates = [f"SUM({k}) AS {k}" for k in METRICS]
        if statements:
            aggregates.extend(["SUM(original) AS original", "SUM(discount) AS discount"])
        selected += f""", grouped AS (
            SELECT {','.join(fields)},COUNT(*) AS records,COUNT(*) FILTER (WHERE status='pending') AS pending,
                   SUM(amount) AS amount,{','.join(aggregates)}
              FROM selected GROUP BY {','.join(keys)}) """
        result, tie = "grouped", ",".join(keys)
    sort = SORTABLE[filters.sortBy or ("occurred" if detail else "amountYuan")]
    if detail and sort == "day":
        sort = "substr(occurred,1,10)"
    ordered = f"SELECT * FROM {result} ORDER BY {sort} {filters.order} NULLS LAST,{tie}"
    if filters.format in ("json", "preview"):
        summary = db.execute(selected + """SELECT COUNT(*),SUM(amount),COUNT(*) FILTER (WHERE status='pending')
                                            FROM selected""", params).fetchone()
        count = summary[0] if detail else db.execute(selected + "SELECT COUNT(*) FROM grouped", params).fetchone()[0]
        meta = {"count": summary[0], "rowCount": count, "pending": summary[2], "state": state,
                "totalYuan": micros_to_yuan(summary[1]) if summary[1] is not None else None,
                "columns": list(columns.values())}
        if filters.format == "preview":
            return meta
        ordered += " LIMIT ? OFFSET ?"
        params.extend([filters.pageSize, (filters.page - 1) * filters.pageSize])
    if detail and statements:
        # Expand prices after pagination. No component join can duplicate a call.
        ordered = f"SELECT b.*,{COMPONENTS} FROM ({ordered}) b"
    elif detail:
        # The original customer price snapshot is private. Load only after limiting
        # the page, and never pass raw rule, task or provider data to a serializer.
        ordered = f"""SELECT b.*,r.pricing_snapshot_json AS _snapshot,c.provider AS _provider,
                            u.usage_dimension AS _dimension,m.capabilities_json AS _capabilities,
                            t.metadata_json AS _metadata,t.billing_metadata_json AS _billing
                       FROM ({ordered}) b JOIN toc_usage_reservations r ON r.id=b.id
                       LEFT JOIN inference_usage u ON u.id=r.usage_id AND u.api_key_id=b.keyId
                       LEFT JOIN model_catalog m ON m.alias=b.model
                       LEFT JOIN provider_channels c ON c.id=u.channel_id AND c.project_name=u.project_name
                       LEFT JOIN inference_tasks t ON t.id=b.taskId AND t.api_key_id=b.keyId
                           AND t.project_name=u.project_name AND t.model_alias=b.model
                       ORDER BY {("substr(b.occurred,1,10)" if filters.sortBy == "day" else "b." + sort)}
                           {filters.order} NULLS LAST,b.id DESC"""
    rows = db.execute(selected + ordered, params)
    items = (_item(row, filters.month) for row in rows)
    if filters.format in ("csv", "zip"):
        labels = {key: label for group in GROUPS.values() for key, label in group.items()}
        fields = filters.column or (LEGACY_CSV if detail and filters.format == "csv" else list(columns))
        return export_bill(items, filters, fields, labels, LABELS)
    return {**meta, "items": list(items), "pageSize": filters.pageSize,
            **(_options(db, entries, scope, bool(statements)) if include_options else {})}
