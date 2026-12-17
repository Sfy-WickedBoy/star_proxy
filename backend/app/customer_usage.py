"""Shared request history with distinct, server-selected access boundaries."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from .billing import micros_to_yuan
from .errors import ApiError


@dataclass(frozen=True)
class PersonalAccount:
    account_id: str


@dataclass(frozen=True)
class EnterpriseProject:
    enterprise_id: str
    project_name: str


def read_usage(
    db: sqlite3.Connection,
    scope: PersonalAccount | EnterpriseProject,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    key_id: str | None = None,
    model: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    if start_date and end_date and start_date > end_date:
        raise ApiError("开始日期不能晚于结束日期", 422, "toc_usage_date_range_invalid")
    if isinstance(scope, EnterpriseProject):
        # The caller verified membership in this same read transaction. Rejoin
        # current grants so a project or a filter alone never grants access.
        extra = ""
        join = """JOIN enterprise_key_grants g
                    ON g.key_id=k.id AND g.project_name=k.project_name AND g.project_name=u.project_name"""
        clauses = ["g.enterprise_id=?", "g.project_name=?", "k.toc_account_id IS NULL"]
        params: list[Any] = [scope.enterprise_id, scope.project_name]
    elif isinstance(scope, PersonalAccount):
        extra = ",r.status AS reservation_status,r.reserved_micro,r.actual_micro"
        join = "LEFT JOIN toc_usage_reservations r ON r.usage_id=u.id AND r.account_id=k.toc_account_id"
        clauses = ["k.toc_account_id=?"]
        params = [scope.account_id]
    else:
        raise TypeError("Missing usage scope")
    if key_id:
        clauses.append("u.api_key_id=?")
        params.append(key_id)
    if model:
        clauses.append("u.model_alias=?")
        params.append(model)
    if start_date:
        clauses.append("u.created_at>=?")
        params.append(start_date.isoformat())
    if end_date and end_date < date.max:
        clauses.append("u.created_at<?")
        params.append((end_date + timedelta(days=1)).isoformat())
    params.append(min(max(int(limit), 1), 200))
    rows = db.execute(f"""
        SELECT u.id,u.request_id,u.task_id,u.api_key_id,k.name AS api_key_name,
               u.model_alias,m.modality,u.status,u.input_tokens,u.cached_input_tokens,
               u.output_tokens,u.total_tokens,u.generated_images,u.video_seconds,
               u.video_width,u.video_height,u.input_characters,u.audio_seconds,u.created_at{extra}
          FROM inference_usage u JOIN api_keys k ON k.id=u.api_key_id
          JOIN model_catalog m ON m.alias=u.model_alias
          {join}
         WHERE {" AND ".join(clauses)} ORDER BY u.created_at DESC,u.id DESC LIMIT ?
    """, params).fetchall()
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
    return results
