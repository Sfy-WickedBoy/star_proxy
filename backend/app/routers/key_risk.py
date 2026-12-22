"""Review and containment for business operators only."""
from __future__ import annotations

import json
import time
from typing import Literal

from fastapi import APIRouter, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..errors import ApiError
from ..enterprise_credit import CREDIT_RULES
from ..key_risk import RULES
from ..security import BusinessAdminDependency

router = APIRouter(prefix="/api/internal/key-risks", tags=["业务密钥风险复核"])

# Structured review codes keep customer conversations and credentials out of
# audit records. Only operators can record an outcome after investigation.
CREDIT_RESOLUTIONS = {"cost_verified", "payment_verified", "production_adjusted"}
REASONS = {
    "dismiss": {"authorized_usage", "shared_gateway", "outdated_client"},
    "resolve": {"access_tightened", "rotated", "client_updated", "retired"} | CREDIT_RESOLUTIONS,
    "suspend": {"possible_leak", "unauthorized_resale", "unapproved_training", "pending_review"},
    "retry": set(),
}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["resolve", "dismiss", "suspend", "retry"]
    apiKeyId: str = Field(min_length=1, max_length=128)
    generation: int = Field(strict=True, gt=0, lt=2**63)
    reason: str | None = Field(default=None, max_length=32)
    currentPassword: SecretStr = Field(min_length=1, max_length=256)


@router.get("/summary")
def summary(request: Request, _: BusinessAdminDependency) -> dict:
    return request.app.state.key_risk.summary()


@router.get("")
def incidents(
    request: Request, _: BusinessAdminDependency,
    status: Literal["open", "closed", "all", "failed"] = "open",
    rule: str | None = Query(None, max_length=32),
    search: str | None = Query(None, max_length=128),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, lt=2**31),
) -> dict:
    filters = {
        "open": "i.status='open'", "closed": "i.status!='open'", "all": "1", "failed": "i.delivery='failed'",
    }
    where = filters[status]
    params = []
    if rule:
        if rule not in RULES:
            raise ApiError("风险类型无效", 422, "invalid_risk_rule")
        where += " AND i.rule=?"
        params.append(rule)
    if search and search.strip():
        where += (" AND (instr(lower(i.project_name),?) OR instr(lower(i.subject),?) "
                  "OR instr(lower(k.name),?) OR instr(lower(i.api_key_id),?) OR CAST(i.id AS TEXT)=?)")
        params.extend([search.strip().lower()] * 5)
    tables = " FROM key_risk_incidents i LEFT JOIN api_keys k ON i.api_key_id=k.id WHERE " + where
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        total = db.execute("SELECT COUNT(*)" + tables, params).fetchone()[0]
        rows = db.execute("""
            SELECT i.id,i.rule,i.severity,i.project_name AS projectName,i.subject,
                i.api_key_id AS apiKeyId,i.generation,i.key_prefix AS keyPrefix,
                COALESCE(k.name,'已删除 Key') AS keyName,
                CASE WHEN k.status='active' AND k.generation=i.generation
                    AND k.project_name=i.project_name AND i.status='open' THEN 1 ELSE 0 END AS canSuspend,
                i.limited_at AS limitedAt,i.warned_through IS NOT NULL AS warned,i.status,i.opened_at AS openedAt,i.updated_at AS updatedAt,
                i.closed_at AS closedAt,i.closed_by AS closedBy,i.closed_reason AS closedReason,i.evidence_json,
                i.delivery,i.attempts,i.next_attempt AS nextAttempt
        """ + tables + " ORDER BY i.updated_at DESC,i.id DESC LIMIT ? OFFSET ?", (*params, limit, offset)).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["warned"] = bool(item["warned"])
        item["canSuspend"] = bool(item["canSuspend"])
        item["evidence"] = json.loads(item.pop("evidence_json"))
        items.append(item)
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@router.post("/scan")
async def scan(request: Request, admin: BusinessAdminDependency) -> dict:
    monitor = request.app.state.key_risk
    try:
        opened = await monitor.check(full=True, manual=True)
    except Exception:
        raise ApiError("排查暂未完成，后台会继续重试", 503, "risk_scan_delayed") from None
    monitor.database.write_admin_audit(
        actor=admin.username, actor_id=admin.id, source_ip=request.client.host if request.client else None,
        user_agent=None, action="key_risk.scan", target_type="key_risk", target_id="all", after={"opened": opened},
    )
    return {"opened": opened, **monitor.summary()}


@router.post("/{incident_id}/decision")
def decide(
    request: Request, admin: BusinessAdminDependency, payload: Decision,
    incident_id: int = Path(gt=0, lt=2**63),
) -> dict:
    services = request.app.state
    source = request.client.host if request.client else None
    action = f"key_risk.{payload.action}"
    if payload.reason is not None and payload.reason not in REASONS[payload.action]:
        raise ApiError("请为当前操作选择有效的复核原因", 422, "invalid_review_reason")
    services.admin_auth.verify_current_password(
        admin, payload.currentPassword.get_secret_value(), source, None, action
    )
    now = int(time.time())
    with services.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        case = db.execute("SELECT * FROM key_risk_incidents WHERE id=?", (incident_id,)).fetchone()
        if not case:
            raise ApiError("未找到该告警", 404, "incident_not_found")
        if payload.reason in CREDIT_RESOLUTIONS and case["rule"] not in CREDIT_RULES:
            raise ApiError("请为当前告警选择有效的复核原因", 422, "invalid_review_reason")
        if (case["status"] != "open" or case["api_key_id"] != payload.apiKeyId
                or case["generation"] != payload.generation):
            raise ApiError("告警或归属已变更，请刷新后再核对", 409, "incident_changed")
        if payload.action == "retry":
            if case["delivery"] != "failed" or not services.settings.key_risk_webhook_url:
                raise ApiError("此告警当前不能重发", 409, "delivery_unavailable")
            db.execute("""
                UPDATE key_risk_incidents SET delivery='pending',attempts=0,next_attempt=? WHERE id=?
            """, (now, incident_id))
            status = "open"
        else:
            status = {"dismiss": "dismissed", "resolve": "resolved", "suspend": "suspended"}[payload.action]
            if payload.action == "suspend":
                updated = db.execute("""
                    UPDATE api_keys SET status='disabled' WHERE id=? AND generation=?
                    AND project_name=? AND status='active'
                """, (case["api_key_id"], case["generation"], case["project_name"]))
                if not updated.rowcount:
                    raise ApiError("密钥已轮换、已停用或归属变更，请重新核对", 409, "incident_key_changed")
                owner = db.execute(
                    "SELECT toc_account_id FROM api_keys WHERE id=?", (case["api_key_id"],)
                ).fetchone()[0]
                if owner:
                    services.database.record_customer_event(db, owner, "key.operator_disabled", None, case["api_key_id"])
            db.execute("""
                UPDATE key_risk_incidents SET status=?,closed_at=?,closed_by=?,closed_reason=?,updated_at=?,
                    closed_through=MAX(last_log_id,COALESCE((SELECT MAX(id) FROM request_logs),0)),
                    delivery=CASE WHEN delivery IN ('pending','failed') THEN 'cancelled' ELSE delivery END,
                    next_attempt=NULL WHERE id=?
            """, (status, now, admin.username, payload.reason, now, incident_id))
        services.database.write_admin_audit(
            actor=admin.username, actor_id=admin.id, source_ip=source, user_agent=None,
            action=action, target_type="api_key", target_id=case["api_key_id"],
            before={"incidentId": incident_id, "status": "open", "rule": case["rule"], "delivery": case["delivery"]},
            after={"status": status, "apiKeyId": case["api_key_id"], "generation": case["generation"],
                   "projectName": case["project_name"], "logId": case["last_log_id"],
                   "reason": payload.reason}, connection=db,
        )
    return {"id": incident_id, "status": status}
