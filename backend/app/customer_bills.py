"""Read-only, account or authorized statement scoped call bills."""
import csv
import json
import sqlite3
from datetime import date
from tempfile import SpooledTemporaryFile
from typing import Literal

from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.background import BackgroundTask

from .billing import _csv_field, micros_to_yuan, month_bounds_utc
from .errors import ApiError


class BillQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    projectName: str | None = Field(None, min_length=1, max_length=64)
    month: str
    startDate: date | None = None
    endDate: date | None = None
    keyId: str | None = Field(None, min_length=1, max_length=120)
    model: str | None = Field(None, min_length=1, max_length=128)
    status: Literal["rated", "pending", "released", "adjustment"] | None = None
    reference: str | None = Field(None, min_length=1, max_length=256)
    page: int = Field(1, ge=1, le=100000000)
    format: Literal["json", "csv"] = "json"


PAGE_SIZE = 25
LABELS = {"rated": "已计价", "pending": "待核对", "released": "未扣费", "adjustment": "人工调整"}
METRICS = {
    "input_tokens": "输入 Token", "cached_input_tokens": "缓存 Token", "output_tokens": "输出 Token",
    "total_tokens": "总 Token", "generated_images": "图片数", "video_seconds": "视频秒数",
    "audio_seconds": "音频秒数", "input_characters": "输入字符",
}
PERSONAL = """
    SELECT r.id, datetime(COALESCE(u.created_at,r.created_at),'+8 hours') AS occurred,
           r.api_key_id AS keyId,k.name AS keyName,r.model_alias AS model,
           COALESCE(u.request_id,r.source_request_id) AS requestId,u.task_id AS taskId,
           CASE WHEN r.status='settled' AND r.actual_micro IS NOT NULL THEN 'rated'
                WHEN r.status='released' THEN 'released' ELSE 'pending' END AS status,
           NULL AS original,CASE WHEN r.status='settled' THEN r.actual_micro END AS amount,
           NULL AS lateFrom,NULL AS components,u.input_tokens,u.cached_input_tokens,u.output_tokens,u.total_tokens,
           u.generated_images,u.video_seconds,u.audio_seconds,u.input_characters
      FROM toc_usage_reservations r JOIN api_keys k ON k.id=r.api_key_id AND k.toc_account_id=r.account_id
      LEFT JOIN inference_usage u ON u.id=r.usage_id AND u.api_key_id=k.id
     WHERE r.account_id=? AND COALESCE(u.created_at,r.created_at)>=? AND COALESCE(u.created_at,r.created_at)<?
"""
# A late call is already included in statement adjustments. Show it once under
# its original call time, alongside the manual adjustments in the target month.
ENTERPRISE = """
    SELECT i.id,datetime(i.occurred_at,'+8 hours') AS occurred,i.api_key_id AS keyId,
           k.name AS keyName,i.model_alias AS model,u.request_id AS requestId,
           CASE WHEN i.source_type='legacy_video' THEN substr(i.source_id,length(i.api_key_id)+2)
                ELSE u.task_id END AS taskId,
           i.status, i.list_amount_micros AS original,
           CASE WHEN i.status='rated' THEN i.net_amount_micros END AS amount,i.late_from_month AS lateFrom,
           (SELECT json_group_array(json_array(c.metric,c.resolution,c.quantity,c.unit_size,
                                               c.unit_price_micros,c.net_amount_micros))
              FROM billing_usage_components c WHERE c.item_id=i.id AND i.status='rated') AS components,
           u.input_tokens,u.cached_input_tokens,u.output_tokens,u.total_tokens,
           u.generated_images,u.video_seconds,u.audio_seconds,u.input_characters
      FROM billing_usage_items i JOIN api_keys k ON k.id=i.api_key_id AND k.project_name=i.project_name
      LEFT JOIN inference_usage u ON i.source_type='relay' AND u.id=i.source_id
           AND u.api_key_id=i.api_key_id AND u.project_name=i.project_name
     WHERE i.statement_id=? AND i.project_name=? AND i.status IN ('rated','pending')
    UNION ALL
    SELECT id,datetime(created_at,'+8 hours'),NULL,NULL,NULL,NULL,NULL,'adjustment',NULL,amount_micros,
           NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL
      FROM billing_adjustments WHERE statement_id=? AND adjustment_type='manual'
"""


def _item(row):
    item = dict(row)
    for key in ("amount", "original"):
        value = item.pop(key)
        item[key + "Yuan"] = micros_to_yuan(value) if value is not None else None
    item["usage"] = " · ".join(f"{label} {item[key]}" for key, label in METRICS.items() if item[key] is not None)
    item["breakdown"] = []
    for metric, dimension, quantity, unit, price, net in json.loads(item.pop("components") or "[]"):
        label = METRICS.get(metric, {"video_second": "视频秒数", "image": "图片数"}.get(metric, metric))
        text = f"{label} {dimension} × {quantity}" if dimension else f"{label} × {quantity}"
        if price is not None:
            text += f"，每 {unit} 单位 ¥{micros_to_yuan(price)}"
        if net is not None:
            text += f"，折后 ¥{micros_to_yuan(net)}"
        item["breakdown"].append(text)
    return item


def _export(rows, filters, state):
    # Finish reading the snapshot before sending data to a potentially slow client.
    output = SpooledTemporaryFile(max_size=2**20, mode="w+", encoding="utf-8", newline="")
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(["账期", "项目", "账单状态", "北京时间", "Key ID", "Key 名称", "模型", "请求 ID", "任务 ID",
                     "计费状态", "补记来源月", *METRICS.values(), "计费项明细", "原价（元）", "金额（元）"])
    for row in rows:
        item = _item(row)
        writer.writerow([filters.month, _csv_field(filters.projectName or "个人"), state, item["occurred"],
                         *(_csv_field(item[k]) for k in ("keyId", "keyName", "model", "requestId", "taskId")),
                         LABELS[item["status"]], item["lateFrom"], *(item[k] for k in METRICS),
                         _csv_field(" | ".join(item["breakdown"])), item["originalYuan"], item["amountYuan"]])
    output.seek(0)
    return StreamingResponse(iter(lambda: output.read(65536), ""), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="bill-{filters.month}.csv"'},
                             background=BackgroundTask(output.close))


def bill_response(db: sqlite3.Connection, filters: BillQuery, *, account=None, statement=None):
    start, end = month_bounds_utc(filters.month)
    if filters.startDate and filters.endDate and filters.startDate > filters.endDate:
        raise ApiError("开始日期不能晚于结束日期", 422, "bill_date_invalid")
    if statement is None:
        source, params = PERSONAL, [account, start, end]
        state = "个人钱包"
    else:
        source, params = ENTERPRISE, [statement["id"], filters.projectName, statement["id"]]
        state = {"draft": "预估", "confirmed": "已确认", "paid": "已支付"}[statement["status"]]
    scope_params = params.copy()
    sql = f" FROM ({source}) WHERE 1=1"
    for field in ("keyId", "model", "status"):
        value = getattr(filters, field)
        if value:
            sql += f" AND {field}=?"
            params.append(value)
    if filters.reference:
        sql += " AND (requestId=? OR taskId=?)"
        params.extend([filters.reference] * 2)
    if filters.startDate:
        sql += " AND occurred>=?"
        params.append(filters.startDate.isoformat())
    if filters.endDate:
        sql += " AND occurred<=?"
        params.append(filters.endDate.isoformat() + " 23:59:59")
    ordered = "SELECT *" + sql + " ORDER BY occurred DESC,id DESC"
    if filters.format == "csv":
        return _export(db.execute(ordered, params), filters, state)
    summary = db.execute("SELECT COUNT(*),SUM(amount),COUNT(*) FILTER (WHERE status='pending')" + sql,
                         params).fetchone()
    rows = db.execute(ordered + " LIMIT ? OFFSET ?", [*params, PAGE_SIZE, (filters.page - 1) * PAGE_SIZE])
    options = db.execute(f"SELECT DISTINCT keyId,keyName,model FROM ({source}) WHERE keyId IS NOT NULL",
                         scope_params).fetchall()
    return {"items": [_item(row) for row in rows], "pageSize": PAGE_SIZE, "count": summary[0],
            "totalYuan": micros_to_yuan(summary[1]) if summary[1] is not None else None,
            "pending": summary[2], "state": state,
            "keys": {row["keyId"]: row["keyName"] for row in options},
            "models": sorted({row["model"] for row in options})}
