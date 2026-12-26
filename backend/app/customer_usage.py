"""Shared request history with distinct, server-selected access boundaries."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from .billing import micros_to_yuan
from .errors import ApiError


# This is a reporting source only. Adding failures to inference_usage would
# change settlement and recovery, which rely on the absence of a usage row.
# Apply permissions, date/model filters and pagination to the combined rows.
_METRICS = (
    "input_tokens", "cached_input_tokens", "output_tokens", "total_tokens",
    "generated_images", "video_seconds", "video_width", "video_height",
    "input_characters", "audio_seconds",
)
_NO_USAGE = ", ".join("NULL" for _ in _METRICS)
_REQUEST_HISTORY = f"""
    SELECT id,request_id,task_id,api_key_id,project_name,model_alias,status,created_at,
           {", ".join(_METRICS)}
      FROM inference_usage
     WHERE api_key_id IN permitted
    UNION ALL
    SELECT 'task:' || t.id,COALESCE(f.request_id,t.id),t.id,t.api_key_id,t.project_name,t.model_alias,
           CASE WHEN t.error_code='provider_outcome_unknown'
                     OR (CASE WHEN json_valid(t.metadata_json)
                              THEN json_extract(t.metadata_json,'$.outcomeUnknown') END)=1
                THEN 'unknown' ELSE 'failed' END,
           COALESCE(datetime(t.created_at,'unixepoch'),t.completed_at,t.updated_at),{_NO_USAGE}
      FROM inference_tasks t
      LEFT JOIN failed_model_requests f ON f.task_id=t.id AND f.api_key_id=t.api_key_id
           AND f.project_name=t.project_name AND f.model_alias=t.model_alias
     WHERE t.status='failed' AND t.operation IN ('video','image','transcription')
       AND t.api_key_id IN permitted
       AND NOT EXISTS (SELECT 1 FROM inference_usage u WHERE u.task_id=t.id)
       AND NOT EXISTS (SELECT 1 FROM inference_usage u WHERE u.request_id IN (t.id,f.request_id))
    UNION ALL
    SELECT 'request:' || f.request_id,f.request_id,NULL,f.api_key_id,f.project_name,
           f.model_alias,'failed',f.created_at,{_NO_USAGE}
      FROM failed_model_requests f
     WHERE f.task_id IS NULL AND f.api_key_id IN permitted
       AND NOT EXISTS (SELECT 1 FROM inference_usage u WHERE u.request_id=f.request_id)
"""


@dataclass(frozen=True)
class PersonalAccount:
    account_id: str


@dataclass(frozen=True)
class EnterpriseProject:
    enterprise_id: str
    project_name: str


def usage_breakdown(rows: Iterable[sqlite3.Row], size: int, *, include_statuses: bool = False) -> tuple[list, list]:
    """Roll up one authorized query grouped by time slot and public model alias."""
    empty = {"calls": 0, "tokens": None, "images": None, "videoSeconds": None, "audioSeconds": None, "characters": None}
    if include_statuses:
        empty.update(requests=0, failed=0)
    series = [empty.copy() for _ in range(size)]
    models = {}
    for row in rows:
        slot = series[row["slot"]]
        model = models.setdefault(row["model"], empty.copy())
        # Match SQL SUM: leave a metric null until at least one value is known.
        for field in empty:
            value = row[field]
            if value is not None:
                slot[field] = (slot[field] or 0) + value
                model[field] = (model[field] or 0) + value
    return series, [{"model": name, **values} for name, values in models.items()]


def _statistics(db: sqlite3.Connection, source: str, params: list[Any],
                start: date, end: date) -> dict:
    """Aggregate the authorized selection before the request history limit."""
    days = (end - start).days + 1
    # Keep the series small even for open-ended or multi-year selections.
    step = (days + 30) // 31
    if days == 1:
        bucket = "CAST(substr(u.created_at,12,2) AS INTEGER)"
        size = 24
    else:
        bucket = "CAST((julianday(substr(u.created_at,1,10)) - julianday(?)) / ? AS INTEGER)"
        params = [start.isoformat(), step, *params]
        size = (days + step - 1) // step
    rows = db.execute(f"""
        SELECT {bucket} AS slot,u.model_alias AS model,COUNT(*) AS requests,
               COUNT(*) FILTER (WHERE u.status='succeeded') AS calls,
               COUNT(*) FILTER (WHERE u.status='failed') AS failed,
               SUM(u.total_tokens) FILTER (WHERE u.status='succeeded') AS tokens,
               SUM(u.generated_images) FILTER (WHERE u.status='succeeded') AS images,
               SUM(u.video_seconds) FILTER (WHERE u.status='succeeded') AS videoSeconds,
               SUM(u.audio_seconds) FILTER (WHERE u.status='succeeded') AS audioSeconds,
               SUM(u.input_characters) FILTER (WHERE u.status='succeeded') AS characters
          {source} GROUP BY slot,u.model_alias
    """, params)
    series, models = usage_breakdown(rows, size, include_statuses=True)
    return {
        "startDate": start.isoformat(), "endDate": end.isoformat(),
        "intervalHours": 1 if days == 1 else step * 24,
        "series": series, "models": models,
    }


def read_usage(
    db: sqlite3.Connection,
    scope: PersonalAccount | EnterpriseProject,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    key_id: str | None = None,
    model: str | None = None,
    limit: int = 100,
    billing_time: bool = False,
) -> dict[str, Any]:
    if start_date and end_date and start_date > end_date:
        raise ApiError("开始日期不能晚于结束日期", 422, "toc_usage_date_range_invalid")
    if isinstance(scope, EnterpriseProject):
        # The caller verified membership in this same read transaction. Rejoin
        # current grants so a project or a filter alone never grants access.
        extra = ""
        permitted = """SELECT k.id FROM enterprise_key_grants g
                       JOIN api_keys k ON k.id=g.key_id AND k.project_name=g.project_name
                       WHERE g.enterprise_id=? AND g.project_name=? AND k.toc_account_id IS NULL"""
        reservation = ""
        params: list[Any] = [scope.enterprise_id, scope.project_name]
    elif isinstance(scope, PersonalAccount):
        extra = ",r.status AS reservation_status,r.reserved_micro,r.actual_micro"
        permitted = "SELECT k.id FROM api_keys k WHERE k.toc_account_id=?"
        reservation = "LEFT JOIN toc_usage_reservations r ON r.usage_id=u.id AND r.account_id=k.toc_account_id"
        params = [scope.account_id]
    else:
        raise TypeError("Missing usage scope")
    if key_id:
        permitted += " AND k.id=?"
        params.append(key_id)
    clauses = []
    if model:
        clauses.append("u.model_alias=?")
        params.append(model)
    if start_date:
        clauses.append("u.created_at>=?")
        params.append(start_date.isoformat())
    if end_date and end_date < date.max:
        clauses.append("u.created_at<?")
        params.append((end_date + timedelta(days=1)).isoformat())
    limit = min(max(int(limit), 1), 200)
    # Constrain each UNION branch before combining rows, even for accounts
    # that have no keys. A filter on the outer join alone can scan all tenants.
    history = _REQUEST_HISTORY
    if billing_time:
        # Match the statement timezone for both filtering and aggregate buckets.
        history = f"""SELECT id,request_id,task_id,api_key_id,project_name,model_alias,status,
                      datetime(created_at,'+8 hours') AS created_at,{", ".join(_METRICS)}
                      FROM ({history})"""
    source = f"""FROM (WITH permitted AS ({permitted}) {history}) u
                 JOIN api_keys k ON k.id=u.api_key_id AND k.project_name=u.project_name
                 JOIN model_catalog m ON m.alias=u.model_alias"""
    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    rows = db.execute(f"""
        SELECT u.id,u.request_id,u.task_id,u.api_key_id,k.name AS api_key_name,
               u.model_alias,m.modality,u.status,u.input_tokens,u.cached_input_tokens,
               u.output_tokens,u.total_tokens,u.generated_images,u.video_seconds,
               u.video_width,u.video_height,u.input_characters,u.audio_seconds,u.created_at{extra}
          {source} {reservation} {where} ORDER BY u.created_at DESC,u.id DESC LIMIT ?
    """, [*params, limit]).fetchall()
    statistics = None
    if rows:
        selection = f"{source} {where}"
        if start_date is None:
            first = db.execute(f"SELECT MIN(u.created_at) {selection}", params).fetchone()[0]
            start_date = date.fromisoformat(first[:10])
        end_date = end_date or date.fromisoformat(rows[0]["created_at"][:10])
        statistics = _statistics(db, selection, params, start_date, end_date)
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
        item = {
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
            "createdAt": row["created_at"],
        }
        if isinstance(scope, PersonalAccount):
            actual_micro = row["actual_micro"]
            is_settled = row["reservation_status"] == "settled" and actual_micro is not None
            item.update({
                "reservationStatus": row["reservation_status"],
                "reservedYuan": (
                    micros_to_yuan(int(row["reserved_micro"]))
                    if row["reserved_micro"] is not None
                    else None
                ),
                "billedYuan": micros_to_yuan(int(actual_micro)) if is_settled else None,
            })
        results.append(item)
    return {"usage": results, "limit": limit, "statistics": statistics}
