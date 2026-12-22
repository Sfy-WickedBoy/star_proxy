"""Business-operator controls for pooled enterprise credit. No public price data."""
from __future__ import annotations

import json
import time
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..billing import current_month, micros_to_yuan, yuan_to_micros
from ..credit_pricing import ARK_MEDIA, UNITS
from ..enterprise_credit import day_start, exposure, windows
from ..errors import ApiError
from ..schemas import CustomerRef, PROJECT_NAME_PATTERN
from ..security import BusinessAdminDependency
from .billing import _reauth
from .internal import audit_action


router = APIRouter(prefix="/api/internal/billing/credits", tags=["企业授信"])
Money = Annotated[str, Field(pattern=r"^[0-9]{1,9}(\.[0-9]{1,6})?$")]

# A previous personal workspace can retain personal keys after the shared project
# setting changes. Keep empty projects eligible for setup before first issuance.
_CREDIT_PROJECT = """
    p.name != ? COLLATE NOCASE AND (
        NOT EXISTS (SELECT 1 FROM api_keys k WHERE k.project_name=p.name AND k.toc_account_id IS NOT NULL)
        OR EXISTS (SELECT 1 FROM api_keys k WHERE k.project_name=p.name
                   AND k.toc_account_id IS NULL AND k.status!='deleted')
    )
"""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Scope(Strict):
    projectName: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)
    customerRef: CustomerRef | None = None


class CostRule(Strict):
    model: str = Field(min_length=1, max_length=128)
    unit: str = Field(min_length=1, max_length=32)
    unitPriceYuan: Money
    inputPriceYuan: Money | None = None
    reserveYuan: Money


class Policy(Strict):
    name: str = Field(min_length=1, max_length=80)
    enabled: bool
    scopes: list[Scope] = Field(max_length=200)
    limitYuan: Money
    openingYuan: Money
    dailyPlanYuan: Money
    peakTenMinutesYuan: Money
    throttle: bool = False
    costBps: int = Field(default=10_000, ge=1, le=10_000)
    rules: list[CostRule] = Field(default_factory=list, max_length=500)
    revision: int = Field(ge=0, lt=2**63)
    currentPassword: SecretStr = Field(min_length=1, max_length=256)


class Resolution(Strict):
    action: Literal["no_charge", "confirm_cost", "external_payment"]
    costYuan: Money | None = None
    currentPassword: SecretStr = Field(min_length=1, max_length=256)


def _policy(db, row) -> dict:
    return {
        "id": row["id"], "name": row["name"], "enabled": bool(row["enabled"]), "revision": row["revision"],
        "limitYuan": micros_to_yuan(row["limit_micros"]), "openingYuan": micros_to_yuan(row["opening_micros"]),
        "dailyPlanYuan": micros_to_yuan(row["daily_micros"]), "peakTenMinutesYuan": micros_to_yuan(row["peak_micros"]),
        "throttle": bool(row["throttle"]), "costBps": row["cost_bps"],
        "rules": list(json.loads(row["rules_json"]).values()),
        "scopes": [{"projectName": s[0], "customerRef": s[1] or None} for s in db.execute("""
            SELECT project_name,customer_ref FROM enterprise_credit_scopes
            WHERE account_id=? ORDER BY project_name,customer_ref
        """, (row["id"],))],
    }


def _summary(db, row, now: int) -> dict:
    total = exposure(row)
    daily, peak = windows(db, row["id"], now)
    reviews = db.execute("""
        SELECT COUNT(*) FROM enterprise_credit_entries WHERE account_id=? AND state='review'
    """, (row["id"],)).fetchone()[0]
    return {
        **_policy(db, row), "reservedYuan": micros_to_yuan(row["reserved_micros"]),
        "unpaidYuan": micros_to_yuan(row["unpaid_micros"]), "usedYuan": micros_to_yuan(total),
        "availableYuan": micros_to_yuan(max(0, row["limit_micros"] - total)),
        "todayYuan": micros_to_yuan(daily), "lastTenMinutesYuan": micros_to_yuan(peak),
        "reviewCount": reviews,
    }


@router.get("")
def list_accounts(request: Request, _: BusinessAdminDependency) -> dict:
    state = request.app.state
    now = int(time.time())
    with state.database.connect() as db:
        db.execute("BEGIN")
        accounts = [_summary(db, row, now) for row in db.execute("SELECT * FROM enterprise_credit_accounts ORDER BY name")]
        projects = {row["name"]: dict(row, monthly=bool(row["monthly"]), keyGroups=[], models=[])
                    for row in db.execute(f"""
            SELECT p.name,p.display_name AS displayName,
                (SELECT enabled FROM project_billing_terms WHERE project_name=p.name AND effective_month<=?
                 ORDER BY effective_month DESC LIMIT 1) AS monthly
            FROM projects p WHERE {_CREDIT_PROJECT} ORDER BY p.display_name,p.name
        """, (current_month(), state.settings.toc_shared_project_name.strip()))}
        for row in db.execute("""
            SELECT project_name,customer_ref,COUNT(*) AS n FROM api_keys
            WHERE toc_account_id IS NULL AND status='active' GROUP BY project_name,customer_ref ORDER BY customer_ref
        """):
            if row["project_name"] in projects:
                projects[row["project_name"]]["keyGroups"].append({"customerRef": row["customer_ref"], "count": row["n"]})
        for row in db.execute("""
            SELECT b.project_name,b.model_alias,m.modality,MIN(c.provider='volcengine_ark') AS ark_only
            FROM project_model_bindings b JOIN model_catalog m ON m.alias=b.model_alias
            JOIN project_model_channels g USING(project_name,model_alias)
            JOIN provider_channels c ON c.id=g.channel_id AND c.project_name=b.project_name
            WHERE b.enabled=1 AND m.enabled=1 AND c.status='active' AND c.deleted_at IS NULL
            GROUP BY b.project_name,b.model_alias ORDER BY b.model_alias
        """):
            if row["project_name"] in projects:
                projects[row["project_name"]]["models"].append({
                    "model": row["model_alias"], "units": UNITS[row["modality"]],
                    "automatic": bool(row["ark_only"] and row["model_alias"] in ARK_MEDIA),
                })
    return {"accounts": accounts, "projects": list(projects.values()), "webhook": bool(state.settings.key_risk_webhook_url)}


def _validate_rules(db, rules: list[CostRule]) -> str:
    prices = {}
    for rule in rules:
        row = db.execute("SELECT modality FROM model_catalog WHERE alias=?", (rule.model,)).fetchone()
        if not row or rule.unit not in UNITS[row["modality"]] or rule.model in prices:
            raise ApiError("模型、计价单位无效或同一模型重复配置", 422, "credit_rule_invalid")
        reserve, price = yuan_to_micros(rule.reserveYuan), yuan_to_micros(rule.unitPriceYuan)
        if (not reserve or not price or (rule.unit == "request" and reserve < price)
                or (rule.unit == "tokens") != (rule.inputPriceYuan is not None)):
            raise ApiError("请检查预占金额和采购单价，按输入输出 Token 计价需填写两项价格", 422, "credit_price_invalid")
        if rule.inputPriceYuan is not None:
            yuan_to_micros(rule.inputPriceYuan)
        prices[rule.model] = rule.model_dump(exclude_none=True)
    return json.dumps(prices, separators=(",", ":"))


def _save(request: Request, admin, change: Policy, account_id: str | None) -> dict:
    action = "enterprise_credit.update" if account_id else "enterprise_credit.create"
    _reauth(request, admin, change.currentPassword.get_secret_value(), action)
    name = change.name.strip()
    daily, peak = yuan_to_micros(change.dailyPlanYuan), yuan_to_micros(change.peakTenMinutesYuan)
    if not name or not daily or not peak or (change.enabled and not change.scopes):
        raise ApiError("请填写账户名、正数日计划和峰值，启用前至少选择一个项目", 422, "credit_policy_invalid")
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM enterprise_credit_accounts WHERE id=?", (account_id,)).fetchone()
        if account_id and not old:
            raise ApiError("授信账户不存在", 404, "credit_not_found")
        if change.revision != (old["revision"] if old else 0):
            raise ApiError("授信设置已变化，请刷新后再操作", 409, "credit_revision_conflict")
        before = _policy(db, old) if old else None
        account_id = account_id or "ec_" + uuid.uuid4().hex
        if db.execute("SELECT 1 FROM enterprise_credit_accounts WHERE name=? AND id!=?", (name, account_id)).fetchone():
            raise ApiError("授信账户名称已使用", 409, "credit_name_conflict")
        db.execute("""
            INSERT INTO enterprise_credit_accounts(id,name,enabled,limit_micros,opening_micros,daily_micros,
                peak_micros,throttle,cost_bps,rules_json) VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET name=excluded.name,enabled=excluded.enabled,
                limit_micros=excluded.limit_micros,opening_micros=excluded.opening_micros,
                daily_micros=excluded.daily_micros,peak_micros=excluded.peak_micros,
                throttle=excluded.throttle,cost_bps=excluded.cost_bps,rules_json=excluded.rules_json,
                revision=revision+1,updated_at=CURRENT_TIMESTAMP
        """, (account_id, name, change.enabled, yuan_to_micros(change.limitYuan), yuan_to_micros(change.openingYuan),
              daily, peak, change.throttle, change.costBps, _validate_rules(db, change.rules)))
        db.execute("DELETE FROM enterprise_credit_scopes WHERE account_id=?", (account_id,))
        shared = request.app.state.settings.toc_shared_project_name.strip()
        for scope in change.scopes:
            project, ref = scope.projectName, scope.customerRef or ""
            if not db.execute(
                f"SELECT 1 FROM projects p WHERE p.name=? AND {_CREDIT_PROJECT}", (project, shared)
            ).fetchone():
                raise ApiError("请选择有效的企业项目", 422, "credit_project_invalid")
            if db.execute("""
                SELECT 1 FROM enterprise_credit_scopes WHERE project_name=? AND
                    (customer_ref='' OR ?='' OR customer_ref=?)
            """, (project, ref, ref)).fetchone():
                raise ApiError("授信范围重复，请检查整项目和客户编号是否重叠", 409, "credit_scope_conflict")
            db.execute("INSERT INTO enterprise_credit_scopes(account_id,project_name,customer_ref) VALUES (?,?,?)",
                       (account_id, project, ref))
        saved = db.execute("SELECT * FROM enterprise_credit_accounts WHERE id=?", (account_id,)).fetchone()
        audit_action(request, admin, action, "enterprise_credit", account_id, connection=db,
                     before=before, after=_policy(db, saved))
        return _summary(db, saved, int(time.time()))


@router.post("", status_code=201)
def create(change: Policy, request: Request, admin: BusinessAdminDependency) -> dict:
    return _save(request, admin, change, None)


@router.put("/{account_id}")
def update(account_id: str, change: Policy, request: Request, admin: BusinessAdminDependency) -> dict:
    return _save(request, admin, change, account_id)


@router.get("/{account_id}/days")
def daily_costs(account_id: str, request: Request, _: BusinessAdminDependency) -> dict:
    """Compute only on explicit operator request. Include cross-midnight bursts."""
    now = int(time.time())
    start = day_start(now) - 13 * 86_400
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM enterprise_credit_accounts WHERE id=?", (account_id,)).fetchone():
            raise ApiError("授信账户不存在", 404, "credit_not_found")
        rows = db.execute("""
            WITH bursts AS (
                SELECT created_at,cost_micros,reserved_micros,
                    SUM(COALESCE(cost_micros,reserved_micros)) OVER (
                        ORDER BY created_at RANGE BETWEEN 599 PRECEDING AND CURRENT ROW
                    ) AS rolling
                FROM enterprise_credit_entries
                WHERE account_id=? AND created_at>? AND created_at<=? AND state!='released'
            )
            SELECT date(created_at,'unixepoch','+8 hours') AS day,COUNT(*) AS requests,
                COALESCE(SUM(cost_micros),0) AS measured,
                SUM(CASE WHEN cost_micros IS NULL THEN reserved_micros ELSE 0 END) AS pending,
                MAX(rolling) AS peak
            FROM bursts WHERE created_at>=? GROUP BY day ORDER BY day DESC
        """, (account_id, start - 600, now, start))
        return {"items": [{"date": r["day"], "requests": r["requests"],
                           "costYuan": micros_to_yuan(r["measured"]), "pendingYuan": micros_to_yuan(r["pending"]),
                           "peakTenMinutesYuan": micros_to_yuan(r["peak"])} for r in rows]}


_ENTRIES = """
    SELECT e.*,i.statement_id,s.status AS statement_status,
           CASE WHEN e.state='unpaid' AND i.id IS NULL AND (u.id IS NULL OR u.status!='succeeded' OR
              COALESCE((SELECT enabled FROM project_billing_terms WHERE project_name=e.project_name
                       AND effective_month<=strftime('%Y-%m',u.created_at,'+8 hours')
                       ORDER BY effective_month DESC LIMIT 1),0)=0) THEN 1 ELSE 0 END AS external
    FROM enterprise_credit_entries e LEFT JOIN inference_usage u ON u.id=e.usage_id
    LEFT JOIN billing_usage_items i ON i.source_type='relay' AND i.source_id=e.usage_id
    LEFT JOIN billing_statements s ON s.id=i.statement_id
"""


@router.get("/{account_id}/entries")
def entries(account_id: str, request: Request, _: BusinessAdminDependency,
            state: Literal["reserved", "review", "unpaid", "paid", "released", "all"] = "all",
            offset: int = Query(0, ge=0, le=2**31-1), limit: int = Query(25, ge=1, le=100)) -> dict:
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        account = db.execute("SELECT * FROM enterprise_credit_accounts WHERE id=?", (account_id,)).fetchone()
        if not account:
            raise ApiError("授信账户不存在", 404, "credit_not_found")
        where = " WHERE e.account_id=?" + (" AND e.state=?" if state != "all" else "")
        params = (account_id,) if state == "all" else (account_id, state)
        count = db.execute("SELECT COUNT(*) FROM enterprise_credit_entries e" + where, params).fetchone()[0]
        rows = db.execute(_ENTRIES + where + " ORDER BY e.created_at DESC,e.rowid DESC LIMIT ? OFFSET ?",
                          (*params, limit, offset))
        return {"account": _summary(db, account, int(time.time())), "total": count, "items": [
            {"requestId": row["request_id"], "model": row["model_alias"], "keyPrefix": row["key_prefix"],
             "projectName": row["project_name"], "state": row["state"], "createdAt": row["created_at"],
             "reserveYuan": micros_to_yuan(row["reserved_micros"]), "reason": row["reason"],
             "costYuan": micros_to_yuan(row["cost_micros"]) if row["cost_micros"] is not None else None,
             "statementId": row["statement_id"], "canRegisterPayment": bool(row["external"])}
            for row in rows]}


@router.post("/{account_id}/entries/{request_id}/resolve")
def resolve(account_id: str, request_id: str, change: Resolution, request: Request,
            admin: BusinessAdminDependency) -> dict:
    action = "enterprise_credit." + change.action
    _reauth(request, admin, change.currentPassword.get_secret_value(), action)
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(_ENTRIES + " WHERE e.account_id=? AND e.request_id=?", (account_id, request_id)).fetchone()
        if not row:
            raise ApiError("记录不存在", 404, "credit_entry_not_found")
        cost = row["cost_micros"]
        if change.action == "external_payment" and row["external"]:
            state = "paid"
        elif row["state"] == "review" and change.action == "no_charge":
            state = "released"
        elif row["state"] == "review" and change.action == "confirm_cost":
            cost = yuan_to_micros(change.costYuan or "0")
            if not cost:
                raise ApiError("请填写已核实的采购成本", 422, "credit_cost_invalid")
            state = "paid" if row["statement_status"] == "paid" else "unpaid"
        else:
            raise ApiError("状态已变化或应通过月度账单登记回款", 409, "credit_entry_conflict")
        db.execute("""
            UPDATE enterprise_credit_entries SET state=?,cost_micros=?,reason=?,updated_at=unixepoch()
            WHERE request_id=? AND state=?
        """, (state, cost, change.action, request_id, row["state"]))
        audit_action(request, admin, action, "enterprise_credit_entry", request_id, connection=db,
                     before={"state": row["state"], "reason": row["reason"], "accountId": account_id},
                     after={"state": state, "costYuan": micros_to_yuan(cost) if cost is not None else None})
        return {"state": state}
