"""Business-owned metadata and disclosure for direct Volcano Ark customers."""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Query, Request
from pydantic import Field, SecretStr, StrictBool

from .. import ark_key_bills as bills, enterprise
from ..billing import SHANGHAI
from ..errors import ApiError
from ..onboarding import StrictForm
from ..security import BusinessAdminDependency
from .billing import _reauth
from .enterprises import _scope
from .internal import audit_action

router = APIRouter(tags=["方舟官 Key"])
ADMIN = "/api/internal/ark-keys"
CUSTOMER = "/api/customer/enterprise/ark-bills"


class Sensitive(StrictForm):
    currentPassword: SecretStr = Field(min_length=1, max_length=128)


class Register(Sensitive):
    ownerId: str = Field(pattern=r"^[1-9][0-9]{0,18}$")
    resourceId: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{2,159}$", repr=False)
    cloudProject: str = Field(pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}$")
    label: str = Field(min_length=1, max_length=64)
    enterpriseId: str = Field(min_length=1, max_length=100)
    enterpriseRevision: int = Field(ge=1, strict=True)
    projectName: str | None = Field(default=None, min_length=1, max_length=64)
    start: date


class Change(Sensitive):
    operation: Literal["share", "hide", "close", "rename", "discard"]
    revision: int = Field(ge=1, strict=True)
    enterpriseRevision: int | None = Field(default=None, ge=1, strict=True)
    confirmAmounts: StrictBool = False
    end: date | None = None
    label: str | None = Field(default=None, min_length=1, max_length=64)


class Sync(Sensitive):
    start: date
    end: date


class Review(Sensitive):
    month: str = Field(pattern=r"^[0-9]{4}-(?:0[1-9]|1[0-2])$")
    snapshot: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected: str = Field(pattern=r"^-?[0-9]{1,12}(\.[0-9]{1,6})?$")
    revision: int = Field(ge=1, strict=True)


def _missing():
    return ApiError("官 Key 或企业授权已变更，请刷新后重试", 409, "ark_key_conflict")


def _authorize(db, enterprise_id, revision, local, shared):
    company = db.execute("SELECT * FROM enterprise_workspaces WHERE id=? AND enabled=1 AND revision=?",
                         (enterprise_id, revision)).fetchone()
    if not company:
        raise _missing()
    if local and not enterprise.grants(db, enterprise_id, shared, local).get(local, {}).get("fullProject"):
        raise ApiError("仅可关联该企业已获整项目账单权限的项目", 409, "ark_key_project_denied")


def _label(db, enterprise_id, label, key_id):
    name = (label or "").strip()
    if not name or not name.isprintable() or bills.SECRET_LIKE.search(name):
        raise ApiError("请填写客户可见的官 Key 名称，禁止填写密钥", 422, "ark_key_name_invalid")
    if db.execute("SELECT 1 FROM ark_official_keys WHERE enterprise_id=? AND label=? COLLATE NOCASE AND id!=?",
                  (enterprise_id, name, key_id)).fetchone():
        raise ApiError("该企业已有同名官 Key，请使用可区分的名称", 409, "ark_key_name_taken")
    return name


@router.get(ADMIN)
def ledger(request: Request, _: BusinessAdminDependency, month: str | None = None,
           keyId: str | None = Query(None, min_length=1, max_length=64), export: bool = False):
    state = request.app.state
    worker = state.ark_bills
    month, *_ = enterprise.period(month)
    with state.database.connect() as db:
        db.execute("BEGIN")
        data = bills.report(db, month, worker.latest(), key_id=keyId, export=export)
        if keyId or export:
            return data
        companies = []
        for company in db.execute("SELECT id,name,email_normalized AS email,enabled,revision "
                                  "FROM enterprise_workspaces ORDER BY name,id"):
            projects = enterprise.grants(db, company["id"], state.settings.toc_shared_project_name)
            companies.append(dict(company, projects=[p["name"] for p in projects.values() if p["fullProject"]]))
        jobs = [dict(row) for row in db.execute("""
            SELECT expense_date AS day,state,error_code AS error FROM ark_bill_sync
            WHERE state IN ('queued','running') OR (state='failed' AND substr(expense_date,1,7)=?)
            ORDER BY expense_date DESC
        """, (month,))]
        config = worker.config.load(db)
        return {**data, "companies": companies, "configuration": config.status, "jobs": jobs,
                "accounts": [s["owner_id"] for s in config.active]}


@router.get(CUSTOMER)
def customer_bills(request: Request, month: str | None = None,
                   keyId: str | None = Query(None, min_length=1, max_length=64), export: bool = False):
    state = request.app.state
    with state.database.connect() as db:
        company, projects = _scope(db, request)
        month, *_ = enterprise.period(month)
        return bills.report(db, month, state.ark_bills.latest(), key_id=keyId, company=company, projects=projects,
                            export=export)


@router.post(ADMIN, status_code=201)
def register(request: Request, payload: Register, admin: BusinessAdminDependency):
    state = request.app.state
    action = "ark.key.register"
    _reauth(request, admin, payload.currentPassword.get_secret_value(), action)
    if (bills.SECRET_LIKE.search(payload.resourceId) or bills.SECRET_LIKE.search(payload.cloudProject)
            or payload.resourceId.startswith("ark-") or payload.resourceId == payload.currentPassword.get_secret_value()
            or not date(2026, 5, 1) <= payload.start <= datetime.now(SHANGHAI).date()):
        raise ApiError("请核对方舟资源 ID 和归属日期，切勿填写调用密钥", 422, "ark_key_input_invalid")
    key_id = "oak_" + uuid4().hex
    resource = bills.digest(payload.resourceId)
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        _authorize(db, payload.enterpriseId, payload.enterpriseRevision, payload.projectName,
                   state.settings.toc_shared_project_name)
        name = _label(db, payload.enterpriseId, payload.label, key_id)
        if db.execute("SELECT 1 FROM ark_official_keys WHERE owner_id=? AND resource_hash=?",
                      (payload.ownerId, resource)).fetchone():
            raise ApiError("该主账号下的资源已经登记，不可重复绑定", 409, "ark_key_exists")
        for source in state.ark_bills.config.load(db).accounts:
            if source["owner_id"] != payload.ownerId:
                continue
            if any(bills.conflicting_channels(db, source, {resource: payload.projectName})):
                raise ApiError("已映射渠道的官 Key 必须关联原项目", 409, "ark_key_channel_conflict")
        hint = "…" + payload.resourceId[-4:] if len(payload.resourceId) > 8 else "…" + resource[:4]
        db.execute("""
            INSERT INTO ark_official_keys(id,owner_id,resource_hash,resource_hint,cloud_project,label,
                                          enterprise_id,project_name,start_day) VALUES (?,?,?,?,?,?,?,?,?)
        """, (key_id, payload.ownerId, resource, hint, payload.cloudProject, name, payload.enterpriseId,
              payload.projectName, payload.start.isoformat()))
        audit_action(request, admin, action, "ark_key", key_id, connection=db,
                     after={"enterprise": payload.enterpriseId, "project": payload.projectName,
                            "start": payload.start.isoformat(), "shared": False})
    return {"id": key_id, "shared": False}


@router.post(ADMIN + "/sync")
def sync(request: Request, payload: Sync, admin: BusinessAdminDependency):
    action = "ark.key.sync"
    _reauth(request, admin, payload.currentPassword.get_secret_value(), action)
    worker = request.app.state.ark_bills
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        worker.enqueue_range(db, payload.start, payload.end)
        audit_action(request, admin, action, "ark_bill_day", payload.start.isoformat(),
                     after={"end": payload.end.isoformat()}, connection=db)
    worker.notify()
    return {"days": (payload.end - payload.start).days + 1}


@router.post(ADMIN + "/{key_id}/change")
def change(request: Request, key_id: str, payload: Change, admin: BusinessAdminDependency):
    state = request.app.state
    action = "ark.key." + payload.operation
    _reauth(request, admin, payload.currentPassword.get_secret_value(), action)
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        key = db.execute("SELECT * FROM ark_official_keys WHERE id=? AND revision=?",
                         (key_id, payload.revision)).fetchone()
        if not key:
            raise _missing()
        shared, end, label = key["shared"], key["end_day"], key["label"]
        if payload.operation == "discard":
            if not bills.discardable(db, key):
                raise ApiError("仅可撤销从未修改、未授权且无分账的登记", 409, "ark_key_not_discardable")
            db.execute("DELETE FROM ark_key_days WHERE key_id=? AND COALESCE(line_count,0)=0", (key_id,))
            db.execute("DELETE FROM ark_official_keys WHERE id=?", (key_id,))
            audit_action(request, admin, action, "ark_key", key_id, connection=db,
                         before={"enterprise": key["enterprise_id"], "project": key["project_name"]})
            return {"discarded": True}
        if payload.operation == "share":
            if not payload.confirmAmounts or shared:
                raise ApiError("请确认向该企业披露原价、折后和应付金额", 422, "ark_key_consent")
            _authorize(db, key["enterprise_id"], payload.enterpriseRevision, key["project_name"],
                       state.settings.toc_shared_project_name)
            shared = 1
        elif payload.operation == "hide":
            shared = 0
        elif payload.operation == "rename":
            label = _label(db, key["enterprise_id"], payload.label, key_id)
        else:
            if (end or not payload.end or not key["start_day"] <= payload.end.isoformat()
                    <= datetime.now(SHANGHAI).date().isoformat() or db.execute(
                        "SELECT 1 FROM ark_key_days WHERE key_id=? AND expense_date>? AND line_count>0",
                        (key_id, payload.end.isoformat())).fetchone()):
                raise ApiError("结束日不能覆盖已有账单，且须在归属起日至今天之间", 409, "ark_key_end_invalid")
            end = payload.end.isoformat()
        db.execute("UPDATE ark_official_keys SET shared=?,end_day=?,label=?,revision=revision+1,"
                   "updated_at=CURRENT_TIMESTAMP WHERE id=?", (shared, end, label, key_id))
        audit_action(request, admin, action, "ark_key", key_id, connection=db,
                     after={"enterprise": key["enterprise_id"], "end": end, "shared": bool(shared),
                            "revision": payload.revision + 1})
    return {"revision": payload.revision + 1}


@router.post(ADMIN + "/{key_id}/review")
def review(request: Request, key_id: str, payload: Review, admin: BusinessAdminDependency):
    state = request.app.state
    action = "ark.key.review"
    _reauth(request, admin, payload.currentPassword.get_secret_value(), action)
    enterprise.period(payload.month)
    expected = int(Decimal(payload.expected) * 1_000_000)
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        key = db.execute("SELECT k.*, e.name AS enterprise_name FROM ark_official_keys k "
                         "JOIN enterprise_workspaces e ON e.id=k.enterprise_id WHERE k.id=? AND k.revision=?",
                         (key_id, payload.revision)).fetchone()
        if not key:
            raise _missing()
        summary = bills.monthly(db, key, payload.month, state.ark_bills.latest(), admin=True)
        if summary["status"] != "ready" or payload.snapshot != summary["snapshot"]:
            raise ApiError("账单不完整或已修订，请先补拉并刷新核对", 409, "ark_bill_changed")
        db.execute("""
            INSERT INTO ark_key_reviews(key_id,month,snapshot,expected_micros) VALUES (?,?,?,?)
            ON CONFLICT(key_id,month) DO UPDATE SET snapshot=excluded.snapshot,
                expected_micros=excluded.expected_micros,reviewed_at=CURRENT_TIMESTAMP
        """, (key_id, payload.month, payload.snapshot, expected))
        db.execute("UPDATE ark_official_keys SET revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                   (key_id,))
        audit_action(request, admin, action, "ark_key", key_id, connection=db,
                     after={"month": payload.month, "expectedMicros": expected, "payable": summary["payable"],
                            "snapshot": payload.snapshot})
    return {"revision": payload.revision + 1}
