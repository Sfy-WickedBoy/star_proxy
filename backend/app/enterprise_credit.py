"""Enterprise procurement exposure. A single SQLite writer owns admission and settlement."""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from datetime import datetime, timezone
from decimal import DecimalException

from .billing import micros_to_yuan
from .credit_pricing import measured_cost, quote
from .errors import ApiError

logger = logging.getLogger(__name__)
CREDIT_RULES = ("credit_daily", "credit_peak", "credit_limit", "credit_blocked", "credit_review", "credit_stalled")
STALE_AFTER = 86_400


def day_start(now: int) -> int:
    return (now + 28_800) // 86_400 * 86_400 - 28_800


def windows(db, account_id: str, now: int) -> tuple[int, int]:
    # Attribute spend to submission time, including still running and unknown
    # requests. Payment releases credit but never erases evidence of a burst.
    start = day_start(now)
    row = db.execute("""
        SELECT COALESCE(SUM(CASE WHEN created_at>=? THEN COALESCE(cost_micros,reserved_micros) END),0),
               COALESCE(SUM(CASE WHEN created_at>? THEN COALESCE(cost_micros,reserved_micros) END),0)
        FROM enterprise_credit_entries WHERE account_id=? AND created_at>=? AND state!='released'
    """, (start, now - 600, account_id, min(start, now - 600))).fetchone()
    return row[0], row[1]


def exposure(account) -> int:
    return account["opening_micros"] + account["unpaid_micros"] + account["reserved_micros"]


def _paid(db, usage_id: str | None) -> bool:
    return bool(usage_id and db.execute("""
        SELECT 1 FROM billing_usage_items i JOIN billing_statements s ON s.id=i.statement_id
        WHERE i.source_type='relay' AND i.source_id=? AND i.status='rated' AND s.status='paid'
    """, (usage_id,)).fetchone())


def uncertain(error: BaseException) -> bool:
    if not isinstance(error, ApiError):
        return True
    known = error.details.get("outcomeUnknown")
    if isinstance(known, bool):
        return known
    return error.status_code >= 500 and error.code not in {
        "model_channels_unavailable", "model_capacity_exceeded", "provider_channel_capacity_limited",
        "model_channel_unavailable", "model_route_unavailable", "model_meter_not_ready",
        "provider_encryption_key_unavailable", "provider_adapter_invalid",
    }


class EnterpriseCredit:
    def __init__(self, database, settings):
        self.database = database
        self.settings = settings

    def _alert(self, db, account, event: dict, rule: str, now: int, value: int, threshold: int,
               *, reason: str | None = None) -> bool:
        # Share the existing operator inbox and signed delivery queue. Admission
        # does not depend on request log retention, the scanner or a webhook.
        scope = "credit:" + account["id"]
        db.execute("SAVEPOINT credit_notification")
        try:
            previous = db.execute("""
                SELECT id,status,closed_at,updated_at FROM key_risk_incidents
                WHERE scope=? AND rule=? ORDER BY id DESC LIMIT 1
            """, (scope, rule)).fetchone()
            if previous and previous["closed_at"] and now < previous["closed_at"] + 600:
                return False
            if rule == "credit_stalled" and previous and previous["updated_at"] >= event["created_at"] + STALE_AFTER:
                return False
            window = 1440 if rule == "credit_daily" else 10 if rule == "credit_peak" else 0
            evidence = {
                "accountId": account["id"], "accountName": account["name"],
                "amountYuan": micros_to_yuan(value), "thresholdYuan": micros_to_yuan(threshold),
                "windowMinutes": window, "windowStart": day_start(now) if window == 1440 else now - window * 60,
                "requestId": event["request_id"], "model": event["model_alias"],
                "route": event["operation"], "reason": reason,
                "occurredAt": datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            }
            args = (event["project_name"], "credit:" + account["name"], event["api_key_id"],
                    event["generation"], event["key_prefix"], json.dumps(evidence, ensure_ascii=False), now)
            if previous and previous["status"] == "open":
                db.execute("""
                    UPDATE key_risk_incidents SET project_name=?,subject=?,api_key_id=?,generation=?,
                    key_prefix=?,evidence_json=?,updated_at=? WHERE id=?
                """, (*args, previous["id"]))
            else:
                delivery = "pending" if self.settings.key_risk_webhook_url else "off"
                db.execute("""
                    INSERT INTO key_risk_incidents(project_name,subject,api_key_id,generation,key_prefix,
                        evidence_json,updated_at,rule,scope,severity,opened_at,last_log_id,delivery,next_attempt)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,0,?,?)
                """, (*args, rule, scope, "review" if rule == "credit_daily" else "high",
                      now, delivery, now if delivery == "pending" else None))
                return True
        except sqlite3.Error:
            db.execute("ROLLBACK TO credit_notification")
            if rule == "credit_stalled":
                # A failed scheduled check must be visible in monitor health.
                raise
            logger.error("企业授信告警写入失败，请检查告警库")
        finally:
            db.execute("RELEASE credit_notification")
        return False

    def check_stalled(self, db, now: int) -> int:
        """One alert per account with new overdue holds. Never change task state."""
        opened = 0
        # SQLite's single MAX selects the other columns from a latest overdue
        # request in each group. Only the group total determines the amount.
        rows = db.execute("""
            SELECT account_id,api_key_id,project_name,generation,key_prefix,request_id,model_alias,
                operation,MAX(created_at) AS created_at,SUM(reserved_micros) AS total
            FROM enterprise_credit_entries
            WHERE state='reserved' AND created_at<=? GROUP BY account_id
        """, (now - STALE_AFTER,)).fetchall()
        for row in rows:
            account = db.execute("SELECT * FROM enterprise_credit_accounts WHERE id=?", (row["account_id"],)).fetchone()
            opened += self._alert(db, account, row, "credit_stalled", now, row["total"],
                                  account["limit_micros"], reason="stalled")
        return opened

    def _check(self, db, account, event, now, total, daily, peak) -> None:
        if daily * 10 >= account["daily_micros"] * 13:
            self._alert(db, account, event, "credit_daily", now, daily, (account["daily_micros"] * 13 + 9) // 10)
        if peak >= account["peak_micros"] * 3:
            self._alert(db, account, event, "credit_peak", now, peak, account["peak_micros"] * 3)
        if total * 5 >= account["limit_micros"] * 4:
            self._alert(db, account, event, "credit_limit", now, total, account["limit_micros"])

    def reserve(self, db, principal, request_id: str, alias: str, operation: str, payload: dict,
                metadata: dict | None = None, provider: str | None = None) -> ApiError | None:
        """Caller holds BEGIN IMMEDIATE. Return denials so their incident commits
        without a task or a reservation. An exception rolls back both writes.
        """
        if principal.toc_account_id is not None:
            return None
        account = db.execute("""
            SELECT a.*,k.key_prefix,k.generation,k.status,k.project_name AS bound_project,
                k.customer_ref AS bound_ref,k.toc_account_id FROM enterprise_credit_scopes s
            JOIN enterprise_credit_accounts a ON a.id=s.account_id
            LEFT JOIN api_keys k ON k.id=?
            WHERE s.project_name=? AND a.enabled=1
              AND (s.customer_ref='' OR s.customer_ref=k.customer_ref OR s.customer_ref=?)
        """, (principal.id, principal.project_name, principal.customer_ref)).fetchone()
        if not account:
            return None
        # A media probe may have yielded while an operator moved or disabled a Key.
        if (account["status"] != "active" or account["bound_project"] != principal.project_name
                or principal.project_name.casefold() == self.settings.toc_shared_project_name.strip().casefold()
                or account["toc_account_id"] is not None
                or (principal.customer_ref is not None and account["bound_ref"] != principal.customer_ref)):
            raise ApiError("业务 Key 状态或归属已变更，请重新验证", 403, "invalid_project_binding")
        now = int(time.time())
        event = dict(api_key_id=principal.id, generation=account["generation"], key_prefix=account["key_prefix"],
                     request_id=request_id, project_name=principal.project_name, operation=operation, model_alias=alias)
        pricing = quote(account, alias, operation, payload, metadata or {}, provider)
        # One model may route to multiple suppliers. Never charge an unrelated
        # provider at an Ark tariff, even on a safe pre-acceptance failover.
        if pricing and pricing[1]["unit"].startswith("ark_") and db.execute("""
            SELECT 1 FROM project_model_channels g JOIN provider_channels c ON c.id=g.channel_id
            WHERE g.project_name=? AND g.model_alias=? AND c.provider!='volcengine_ark'
              AND c.deleted_at IS NULL AND c.status='active' LIMIT 1
        """, (principal.project_name, alias)).fetchone():
            pricing = None
        if not pricing:
            self._alert(db, account, event, "credit_blocked", now, exposure(account), account["limit_micros"],
                        reason="price_missing")
            return ApiError("该模型尚未配置企业成本，请联系管理员", 403, "enterprise_cost_unconfigured",
                            details={"automaticRetry": False, "outcomeUnknown": False})
        amount, snapshot = pricing
        total = exposure(account) + amount
        if total > account["limit_micros"]:
            self._alert(db, account, event, "credit_blocked", now, total, account["limit_micros"], reason="limit")
            return ApiError("企业可用额度不足，请联系管理员核对回款或调整额度", 402, "enterprise_credit_exceeded",
                            details={"automaticRetry": False, "outcomeUnknown": False})
        daily, peak = windows(db, account["id"], now)
        if account["throttle"] and peak + amount > 3 * account["peak_micros"]:
            self._alert(db, account, event, "credit_peak", now, peak + amount, 3 * account["peak_micros"],
                        reason="throttled")
            return ApiError("企业短时用量已达上限，请暂停批量任务并联系管理员", 429,
                            "enterprise_credit_peak_limited", details={"automaticRetry": False, "outcomeUnknown": False})
        updated = db.execute("""
            UPDATE enterprise_credit_accounts SET reserved_micros=reserved_micros+?
            WHERE id=? AND enabled=1 AND opening_micros+reserved_micros+unpaid_micros+?<=limit_micros
        """, (amount, account["id"], amount))
        if updated.rowcount != 1:
            raise ApiError("企业额度暂不可用，请联系管理员", 503, "enterprise_credit_unavailable",
                           details={"automaticRetry": False, "outcomeUnknown": False})
        db.execute("""
            INSERT INTO enterprise_credit_entries(request_id,account_id,project_name,api_key_id,generation,
                key_prefix,model_alias,operation,quote_json,reserved_micros,state,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,'reserved',?,?)
        """, (request_id, account["id"], principal.project_name, principal.id, account["generation"],
              account["key_prefix"], alias, operation, json.dumps(snapshot), amount, now, now))
        self._check(db, account, event, now, total, daily + amount, peak + amount)
        return None

    def reserve_sync(self, principal, request_id, alias, operation) -> str | None:
        if principal.toc_account_id is not None:
            return None
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            denial = self.reserve(db, principal, request_id, alias, operation, {})
            active = db.execute("SELECT 1 FROM enterprise_credit_entries WHERE request_id=?", (request_id,)).fetchone()
        if denial:
            raise denial
        return request_id if active else None

    def fail_sync(self, request_id: str | None, error: BaseException) -> None:
        if request_id:
            with self.database.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                self.failed(db, request_id, unknown=uncertain(error))

    def failed(self, db, request_id: str, *, unknown: bool = False) -> None:
        if unknown:
            self.review(db, request_id, "outcome_unknown")
        else:
            db.execute("""
                UPDATE enterprise_credit_entries SET state='released',updated_at=unixepoch()
                WHERE request_id=? AND state='reserved'
            """, (request_id,))

    def review(self, db, request_id: str, reason: str, usage_id: str | None = None) -> None:
        row = db.execute("""
            UPDATE enterprise_credit_entries SET state='review',reason=?,usage_id=?,updated_at=unixepoch()
            WHERE request_id=? AND state='reserved' RETURNING *
        """, (reason, usage_id, request_id)).fetchone()
        if row:
            account = db.execute("SELECT * FROM enterprise_credit_accounts WHERE id=?", (row["account_id"],)).fetchone()
            self._alert(db, account, row, "credit_review", int(time.time()), row["reserved_micros"],
                        account["limit_micros"], reason=reason)

    def interrupted(self, db, request_id: str) -> None:
        # A task without an upstream ID cannot be polled. Stop the local queue,
        # keep the full amount, and preserve the idempotency key for lookup.
        db.execute("""
            UPDATE inference_tasks SET status='failed',error_code='provider_outcome_unknown',
                error_message='提交结果未确认，请联系管理员核对，勿重复提交',
                metadata_json=json_set(metadata_json,'$.outcomeUnknown',json('true')),
                completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP
            WHERE id=? AND upstream_task_id IS NULL AND status IN ('queued','running')
              AND EXISTS(SELECT 1 FROM enterprise_credit_entries WHERE request_id=? AND state='reserved')
        """, (request_id, request_id))
        self.review(db, request_id, "interrupted")

    def finish(self, db, request_id: str) -> None:
        entry = db.execute("""
            SELECT * FROM enterprise_credit_entries WHERE request_id=? AND state='reserved'
        """, (request_id,)).fetchone()
        if not entry:
            return
        usage = db.execute("""
            SELECT * FROM inference_usage WHERE request_id=? AND api_key_id=? AND project_name=? AND model_alias=?
        """, (request_id, entry["api_key_id"], entry["project_name"], entry["model_alias"])).fetchone()
        if not usage or usage["status"] != "succeeded":
            self.review(db, request_id, "outcome_unknown", usage["id"] if usage else None)
            return
        try:
            snapshot = json.loads(entry["quote_json"])
            meta = {}
            if snapshot["unit"] in {"ark_image", "ark_video"}:
                task = db.execute("SELECT metadata_json FROM inference_tasks WHERE id=?", (request_id,)).fetchone()
                meta = json.loads(task[0]) if task else {}
            amount = measured_cost(snapshot, usage, meta)
        except (ValueError, KeyError, TypeError, AttributeError, DecimalException, OverflowError):
            amount = None
        if amount is None or not 0 <= amount <= 100_000_000_000_000:
            self.review(db, request_id, "usage_unknown", usage["id"])
            return
        now = int(time.time())
        overrun = amount > entry["reserved_micros"]
        state = "paid" if _paid(db, usage["id"]) else "unpaid"
        db.execute("""
            UPDATE enterprise_credit_entries SET state=?,cost_micros=?,usage_id=?,updated_at=?,reason=?
            WHERE request_id=? AND state='reserved'
        """, (state, amount, usage["id"], now, "overrun" if overrun else None, request_id))
        if overrun:
            account = db.execute("SELECT * FROM enterprise_credit_accounts WHERE id=?", (entry["account_id"],)).fetchone()
            self._alert(db, account, entry, "credit_review", now, amount, entry["reserved_micros"], reason="overrun")
            self._check(db, account, entry, now, exposure(account), *windows(db, account["id"], now))

    def recover(self) -> None:
        """Single-instance startup. Keep all ambiguous money held. Never resubmit a POST."""
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("""
                SELECT e.request_id,t.status,t.upstream_task_id,u.id AS usage_id
                FROM enterprise_credit_entries e LEFT JOIN inference_tasks t ON t.id=e.request_id
                LEFT JOIN inference_usage u ON u.request_id=e.request_id WHERE e.state='reserved'
            """).fetchall()
            for row in rows:
                if row["usage_id"]:
                    self.finish(db, row["request_id"])
                elif row["status"] not in {"queued", "running"} or not row["upstream_task_id"]:
                    self.interrupted(db, row["request_id"])
