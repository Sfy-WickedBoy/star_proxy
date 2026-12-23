"""Model admission counters. Only quota windows use provisional token counts."""
import json
from dataclasses import dataclass

from .errors import ApiError
from .platform_text_meter import normalized_input
from .platform_tokenizer import count_segmented_tokens
from .token_usage import token_summary


@dataclass
class ModelMinute:
    request_id: str
    alias: str
    operation: str | None
    payload: dict | None
    amount: int | None = None
    reserved: bool = False

    def measure(self):
        payload = self.payload
        try:
            inputs = count_segmented_tokens(normalized_input(self.operation, payload))
        except Exception:
            raise ApiError("暂时无法核算输入，请稍后重试", 503, "token_meter_unavailable") from None
        outputs = 0
        for field in ("max_tokens", "max_completion_tokens", "max_output_tokens"):
            value = payload.get(field)
            if value is not None:
                if type(value) is not int or value < 1:
                    raise ApiError("输出上限必须为正整数", 422, "invalid_request_body", details={"param": field})
                outputs = max(outputs, value)
        self.amount = inputs + outputs

    def scopes(self, db, project, key, tokens):
        requests = []
        rows = db.execute(
            "SELECT api_key_id,rpm,tpm FROM model_minute_limits WHERE project_name=? AND model_alias=? "
            "AND (api_key_id IS NULL OR api_key_id=?)", (project, self.alias, key),
        )
        for owner, rpm, tpm in rows:
            scope = "key_model" if owner else "project_model"
            identity = json.dumps([project, owner, self.alias], separators=(",", ":"))
            if rpm is not None:
                requests.append((scope, identity, rpm))
            if tpm is not None and self.operation:
                tokens.append((scope, identity, tpm))
        return requests


def admit(db, minute, metric, scopes, amount, request_id, retry):
    """Caller owns BEGIN IMMEDIATE across every applicable RPM and TPM bucket."""
    for scope, identity, limit in scopes:
        bucket = (scope, identity, metric, minute)
        row = db.execute(
            "SELECT value+reserved FROM quota_usage_windows WHERE scope_type=? AND scope_id=? "
            "AND metric=? AND window_start=?", bucket,
        ).fetchone()
        if (row[0] if row else 0) + amount > limit:
            label = "请求数" if metric == "rpm" else "Token 数"
            raise ApiError(f"已超过每分钟{label}上限", 429, f"{metric}_limit_exceeded",
                           headers={"Retry-After": str(retry)})
        column = "reserved" if metric == "tpm" else "value"
        db.execute(
            f"INSERT INTO quota_usage_windows(scope_type,scope_id,metric,window_start,{column}) "
            f"VALUES(?,?,?,?,?) ON CONFLICT(scope_type,scope_id,metric,window_start) DO UPDATE SET "
            f"{column}={column}+excluded.{column},updated_at=CURRENT_TIMESTAMP", (*bucket, amount),
        )
        if metric == "tpm":
            db.execute(
                "INSERT INTO quota_reservations(reservation_id,scope_type,scope_id,metric,window_start,amount) "
                "VALUES(?,?,?,?,?,?)", (request_id, *bucket, amount),
            )


def settle_tokens(db, request_id):
    """Settle exactly once in the admission window, including on startup recovery."""
    rows = db.execute(
        "SELECT scope_type,scope_id,window_start,amount FROM quota_reservations "
        "WHERE reservation_id=? AND metric='tpm'", (request_id,),
    ).fetchall()
    if not rows:
        return
    usage = db.execute(
        "SELECT status,input_tokens,output_tokens,total_tokens FROM inference_usage WHERE request_id=?",
        (request_id,),
    ).fetchone()
    for scope, identity, minute, held in rows:
        actual = 0
        if usage and usage[0] in ("succeeded", "unknown"):
            total, complete = token_summary(*usage[1:])
            actual = total if complete else max(held, total or 0)
        db.execute(
            "UPDATE quota_usage_windows SET reserved=reserved-?,value=value+?,updated_at=CURRENT_TIMESTAMP "
            "WHERE scope_type=? AND scope_id=? AND metric='tpm' AND window_start=?",
            (held, min(actual, 2**53 - 1), scope, identity, minute),
        )
    db.execute("DELETE FROM quota_reservations WHERE reservation_id=? AND metric='tpm'", (request_id,))
