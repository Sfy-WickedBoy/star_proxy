from __future__ import annotations

import sqlite3
import time
import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from .. import ark_key_bills, enterprise, video_access
from ..admin_auth import AdminPrincipal
from ..customer_bills import BillQuery, bill_response
from ..customer_usage import EnterpriseProject, read_usage
from ..errors import ApiError
from ..key_requests import require_session
from ..mail_settings import valid_email
from ..schemas import PROJECT_NAME_PATTERN
from ..security import BusinessAdminDependency
from ..toc_auth import normalize_email
from ..toc_model_catalog import public_capabilities
from .internal import audit_action


router = APIRouter(tags=["企业工作台"])
ADMIN = "/api/internal/enterprises"
CUSTOMER = "/api/customer/enterprise"


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    projectName: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)
    keyIds: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(max_length=1000)
    historyCount: int = Field(default=0, ge=0, strict=True)
    fullProject: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def require_scope(self) -> Grant:
        if not self.keyIds and not self.historyCount:
            raise ValueError("请至少选择一把 Key 或保留已有历史授权")
        return self


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=254)
    projectNames: list[Annotated[str, Field(pattern=PROJECT_NAME_PATTERN, max_length=64)]] = Field(
        max_length=200)
    revision: int = Field(ge=1, strict=True)
    currentPassword: SecretStr = Field(min_length=1, max_length=256)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=1, max_length=254)
    enabled: bool = Field(strict=True)
    projects: list[Grant] = Field(max_length=200)
    billsOnly: bool = Field(default=False, strict=True)
    revision: int = Field(ge=0, strict=True)
    currentPassword: SecretStr = Field(min_length=1, max_length=256)


def _members(db: sqlite3.Connection, workspace_id: str) -> list[dict]:
    grouped: dict[str, list[str]] = {}
    for row in db.execute("SELECT email_normalized,project_name FROM enterprise_member_projects WHERE enterprise_id=? "
                          "ORDER BY email_normalized,project_name", (workspace_id,)):
        grouped.setdefault(row["email_normalized"], []).append(row["project_name"])
    return [{"email": email, "projectNames": names} for email, names in grouped.items()]


def _insert_members(db: sqlite3.Connection, company: str, pairs: list[tuple[str, str]]) -> None:
    db.executemany("INSERT INTO enterprise_member_projects(enterprise_id,email_normalized,project_name) VALUES (?,?,?)",
                   [(company, email, project) for email, project in pairs])


def _revoke(db: sqlite3.Connection, emails: set[str]) -> None:
    accounts = "SELECT id FROM toc_accounts WHERE email_normalized IN (" + ",".join("?" for _ in emails) + ")"
    db.execute("UPDATE toc_sessions SET revoked_at=CURRENT_TIMESTAMP WHERE revoked_at IS NULL AND "
               f"account_id IN ({accounts})", tuple(emails))
    db.execute("UPDATE toc_email_tokens SET consumed_at=CURRENT_TIMESTAMP WHERE consumed_at IS NULL AND "
               f"account_id IN ({accounts})", tuple(emails))


def _owner(db: sqlite3.Connection, request: Request) -> sqlite3.Row:
    user = request.state.toc_principal
    company = enterprise.membership(db, user.account_id, user.session_id)
    if not company:
        raise ApiError("仅企业负责人可管理子用户", 403, "enterprise_owner_required")
    return db.execute("SELECT id,revision FROM enterprise_workspaces WHERE id=?", (company["id"],)).fetchone()


@router.get(CUSTOMER + "/members")
def list_members(request: Request) -> dict:
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        owner = _owner(db, request)
        return {"revision": owner["revision"], "members": _members(db, owner["id"])}


@router.put(CUSTOMER + "/members")
def update_member(request: Request, change: Member) -> dict:
    state, user = request.app.state, request.state.toc_principal
    email = normalize_email(change.email)
    if not change.email.isascii() or not valid_email(email):
        raise ApiError("请输入有效的子用户邮箱", 422, "enterprise_member_invalid")
    verified = state.toc_auth.verify_binding_password(user.account_id, change.currentPassword.get_secret_value(),
                                                      method="members")
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        account = require_session(db, user, int(time.time()))
        owner = _owner(db, request)
        company = owner["id"]
        if verified != account["password_hash"] or owner["revision"] != change.revision:
            raise ApiError("授权已变更，请刷新后重试", 409, "enterprise_revision_conflict")
        names = set(change.projectNames)
        projects = enterprise.grants(db, company, state.settings.toc_shared_project_name)
        if len(names) != len(change.projectNames) or not names <= projects.keys():
            raise ApiError("只能选择本企业已授权的项目，且不能重复", 409, "enterprise_member_scope")
        members = _members(db, company)
        old = next((m["projectNames"] for m in members if m["email"] == email), [])
        if not old:
            # A customer cannot conscript an unrelated registered account or revoke its sessions.
            if not names or len(members) >= 200 or db.execute("""
                SELECT 1 FROM enterprise_workspaces WHERE email_normalized=?
                UNION ALL SELECT 1 FROM enterprise_member_projects WHERE email_normalized=?
                UNION ALL SELECT 1 FROM toc_accounts a WHERE a.email_normalized=? AND NOT EXISTS (
                    SELECT 1 FROM enterprise_member_accounts m WHERE m.account_id=a.id AND m.enterprise_id=?
                ) LIMIT 1
            """, (email, email, email, company)).fetchone():
                raise ApiError("无法添加子用户，请核对人数并使用独立的新邮箱", 409, "enterprise_member_unavailable")
        db.execute("DELETE FROM enterprise_member_projects WHERE enterprise_id=? AND email_normalized=?", (company, email))
        _insert_members(db, company, [(email, name) for name in names])
        _revoke(db, {email})
        db.execute("UPDATE enterprise_workspaces SET revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=?", (company,))
        state.database.write_admin_audit(
            actor="customer", actor_id=user.account_id, source_ip=request.client.host if request.client else None,
            user_agent=None, action="enterprise.member.update", target_type="enterprise", target_id=company,
            connection=db, before={"email": email, "projectNames": old},
            after={"email": email, "projectNames": sorted(names)})
        return {"revision": change.revision + 1, "members": _members(db, company)}


def _list(db: sqlite3.Connection, shared: str) -> dict:
    workspaces = {}
    for item in db.execute("""
        SELECT e.id,e.name,e.email_normalized AS email,e.enabled,e.revision,
               CASE WHEN a.status='disabled' THEN 'disabled'
                    WHEN a.status='active' AND a.email_verified_at IS NOT NULL AND lower(a.email)=e.email_normalized
                    THEN 'verified' ELSE 'pending' END AS verification
        FROM enterprise_workspaces e LEFT JOIN toc_accounts a ON a.email_normalized=e.email_normalized
        ORDER BY e.name,e.id
    """):
        workspaces[item["id"]] = dict(item, enabled=bool(item["enabled"]), projects=[])
    options = {}
    groups = {}
    for key in db.execute("""
        SELECT p.name AS project,p.display_name,k.id,k.name,k.key_prefix AS keyPrefix,k.status,
               k.customer_ref AS customerRef,g.enterprise_id AS owner,ep.full_project
          FROM api_keys k JOIN projects p ON k.project_name=p.name
          LEFT JOIN enterprise_key_grants g ON g.key_id=k.id AND g.project_name=k.project_name
          LEFT JOIN enterprise_projects ep ON ep.enterprise_id=g.enterprise_id AND ep.project_name=p.name
         WHERE k.toc_account_id IS NULL AND p.name!=? COLLATE NOCASE
         ORDER BY p.display_name,p.name,k.name,k.id
    """, (shared.strip(),)):
        project, owner = key["project"], key["owner"]
        option = options.setdefault(project, {"name": project, "displayName": key["display_name"], "keys": [],
                                              "historyCount": 0})
        deleted = key["status"] == "deleted"
        if deleted:
            option["historyCount"] += 1
        else:
            option["keys"].append({field: key[field] for field in ("id", "name", "keyPrefix", "status", "customerRef", "owner")})
        if owner:
            if (owner, project) not in groups:
                full = bool(key["full_project"])
                grant = {"projectName": project, "keyIds": [], "historyCount": 0, "fullProject": full,
                         "billingAvailable": full and enterprise.whole_project(db, owner, project)}
                groups[owner, project] = grant
                workspaces[owner]["projects"].append(grant)
            if deleted:
                groups[owner, project]["historyCount"] += 1
            else:
                groups[owner, project]["keyIds"].append(key["id"])
    return {"enterprises": list(workspaces.values()), "projects": [p for p in options.values() if p["keys"]]}


@router.get(ADMIN)
def list_enterprises(request: Request, _: BusinessAdminDependency) -> dict:
    state = request.app.state
    with state.database.connect() as db:
        db.execute("BEGIN")
        return {**_list(db, state.settings.toc_shared_project_name),
                "emailConfigured": state.toc_login.effective(db).toc_email_delivery_configured}


def _install(db: sqlite3.Connection, workspace_id: str, grants: list[Grant], shared: str) -> None:
    # Preserve only this workspace's uninterrupted history. Never take retired IDs from the editor.
    history: dict[str, list[str]] = {}
    for row in db.execute("""
        SELECT g.project_name,g.key_id FROM enterprise_key_grants g
        JOIN api_keys k ON k.id=g.key_id AND k.project_name=g.project_name
        WHERE g.enterprise_id=? AND k.toc_account_id IS NULL AND k.status='deleted'
    """, (workspace_id,)):
        history.setdefault(row["project_name"], []).append(row["key_id"])
    db.execute("DELETE FROM enterprise_projects WHERE enterprise_id=?", (workspace_id,))
    seen = set()
    for grant in grants:
        name = grant.projectName
        if name in seen or name.casefold() == shared.strip().casefold():
            raise ApiError("不能重复授权项目或选择个人工作台项目", 409, "enterprise_project_invalid")
        seen.add(name)
        keys = {row["id"]: row for row in db.execute("""
            SELECT k.id,g.enterprise_id FROM api_keys k
            LEFT JOIN enterprise_key_grants g ON g.key_id=k.id
            WHERE k.project_name=? AND k.toc_account_id IS NULL AND k.status!='deleted'
        """, (name,))}
        retained = history.get(name, [])
        if (grant.historyCount != len(retained)
                or len(set(grant.keyIds)) != len(grant.keyIds)
                or any(kid not in keys or keys[kid]["enterprise_id"] for kid in grant.keyIds)):
            raise ApiError("Key 已注销、被占用、重复或不属于所选企业项目，请刷新核对", 409, "enterprise_grant_invalid")
        db.execute("INSERT INTO enterprise_projects(enterprise_id,project_name,full_project) VALUES (?,?,?)",
                   (workspace_id, name, grant.fullProject))
        db.executemany("INSERT INTO enterprise_key_grants(enterprise_id,project_name,key_id) VALUES (?,?,?)",
                       [(workspace_id, name, kid) for kid in grant.keyIds + retained])
        if grant.fullProject and not enterprise.whole_project(db, workspace_id, name):
            raise ApiError("请确认项目全部 Key 和历史账单都属于该企业，或取消整项目授权", 409, "enterprise_not_exclusive")


def _save(request: Request, admin: AdminPrincipal, change: Change, workspace_id: str | None) -> dict:
    state = request.app.state
    action = "enterprise.update" if workspace_id else "enterprise.create"
    state.admin_auth.verify_current_password(
        admin, change.currentPassword.get_secret_value(), request.client.host if request.client else None,
        request.headers.get("user-agent"), action,
    )
    email = normalize_email(change.email)
    if not change.email.isascii() or not valid_email(email) or not change.name.strip():
        raise ApiError("请输入企业名称和有效的登录邮箱", 422, "enterprise_invalid")
    if change.billsOnly and change.projects:
        raise ApiError("官 Key 独立查账不能同时选择平台 Key", 422, "enterprise_bill_mode_conflict")
    if change.enabled and not change.projects and not change.billsOnly:
        raise ApiError("启用前请至少授权一个项目的 Key", 422, "enterprise_grant_required")
    shared = state.settings.toc_shared_project_name
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM enterprise_workspaces WHERE id=?", (workspace_id,)).fetchone()
        if workspace_id and not old:
            raise ApiError("企业不存在", 404, "enterprise_not_found")
        if change.revision != (old["revision"] if old else 0):
            raise ApiError("企业已更新，请刷新后重新编辑", 409, "enterprise_revision_conflict")
        workspace_id = workspace_id or "ent_" + uuid.uuid4().hex
        if db.execute("SELECT 1 FROM enterprise_workspaces WHERE email_normalized=? AND id!=?",
                      (email, workspace_id)).fetchone():
            raise ApiError("该邮箱已绑定其他企业", 409, "enterprise_email_taken")
        if db.execute("SELECT 1 FROM enterprise_member_projects WHERE email_normalized=?", (email,)).fetchone():
            raise ApiError("请先解除该邮箱的子用户授权", 409, "enterprise_email_taken")
        original = _members(db, workspace_id)
        previous = None
        if old:
            previous = {"members": original, "revision": old["revision"], "enabled": bool(old["enabled"]),
                        "projects": [dict(row) for row in db.execute("""
                            SELECT g.project_name,g.key_id,p.full_project FROM enterprise_key_grants g
                            JOIN enterprise_projects p USING(enterprise_id,project_name) WHERE g.enterprise_id=?
                        """, (workspace_id,))]}
        db.execute("""
            INSERT INTO enterprise_workspaces(id,name,email_normalized,enabled) VALUES (?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET name=excluded.name,email_normalized=excluded.email_normalized,
                enabled=excluded.enabled,revision=revision+1,updated_at=CURRENT_TIMESTAMP
        """, (workspace_id, change.name.strip(), email, change.enabled))
        # Rebuilding grants must never transfer an approval to a new owner or a re-added project.
        if old:
            previous_projects = {p["project_name"] for p in previous["projects"]}
            keep = previous_projects & {p.projectName for p in change.projects} if (
                change.enabled and email == old["email_normalized"] and change.name.strip() == old["name"]
            ) else set()
            for item in db.execute("SELECT id,project_name FROM enterprise_video_requests WHERE enterprise_id=? "
                                   "AND status IN ('pending','approved')", (workspace_id,)).fetchall():
                if item["project_name"] not in keep:
                    db.execute("UPDATE enterprise_video_requests SET status='revoked' WHERE id=?", (item["id"],))
                    audit_action(request, admin, "video.revoke", "video_request", item["id"], connection=db,
                                 after={"reason": "enterprise_changed"})
        _install(db, workspace_id, change.projects, shared)
        # Rebuilding grants must never transfer an upstream-cost disclosure to a new customer.
        if old:
            same_owner = change.enabled and email == old["email_normalized"] and change.name.strip() == old["name"]
            full = {grant.projectName for grant in change.projects if grant.fullProject}
            for item in db.execute(
                "SELECT id,project_name FROM ark_official_keys WHERE enterprise_id=? AND shared=1", (workspace_id,)
            ).fetchall():
                if not same_owner or (item["project_name"] and item["project_name"] not in full):
                    db.execute("UPDATE ark_official_keys SET shared=0,revision=revision+1,updated_at=CURRENT_TIMESTAMP "
                               "WHERE id=?", (item["id"],))
                    audit_action(request, admin, "ark.key.hide", "ark_key", item["id"], connection=db,
                                 after={"reason": "enterprise_changed"})
        # _install rebuilds the project rows. Keep only uninterrupted grants under the same owner.
        previous_email = old["email_normalized"] if old else email
        kept = {p.projectName for p in change.projects} if email == previous_email else set()
        _insert_members(db, workspace_id, [(m["email"], name) for m in original
                                           for name in m["projectNames"] if name in kept])
        members = _members(db, workspace_id)
        _revoke(db, {email, previous_email} | {m["email"] for m in original})
        audit_action(request, admin, action, "enterprise", workspace_id, connection=db, before=previous,
                     after={"revision": change.revision + 1, "enabled": change.enabled, "billsOnly": change.billsOnly,
                            "members": members, "emailChanged": email != previous_email, "projects": [p.model_dump() for p in change.projects]})
    return {"id": workspace_id, "revision": change.revision + 1}


@router.post(ADMIN, status_code=201)
def create(change: Change, request: Request, admin: BusinessAdminDependency) -> dict:
    return _save(request, admin, change, None)


@router.put(ADMIN + "/{workspace_id}")
def update(workspace_id: str, change: Change, request: Request, admin: BusinessAdminDependency) -> dict:
    return _save(request, admin, change, workspace_id)


def _scope(db: sqlite3.Connection, request: Request, project: str | None = None) -> tuple[dict, dict]:
    principal = request.state.toc_principal
    db.execute("BEGIN")
    company = enterprise.workspace_membership(db, principal.account_id, principal.session_id)
    if company is None:
        raise ApiError("当前账户没有企业工作台权限", 403, "enterprise_access_denied")
    projects = enterprise.grants(db, company["id"], request.app.state.settings.toc_shared_project_name, project,
                                 allowed=company.get("projectNames"))
    if project is not None and project not in projects:
        raise ApiError("找不到已授权的项目", 404, "enterprise_project_not_found")
    return company, projects


@router.get(CUSTOMER + "/overview")
def overview(request: Request, month: str | None = None) -> dict:
    with request.app.state.database.connect() as db:
        company, projects = _scope(db, request)
        count = sum(1 for _ in ark_key_bills.visible_keys(db, company, projects))
        return {"enterprise": company, **enterprise.overview(db, company["id"], projects, month),
                **({"arkKeyCount": count} if count else {})}


@router.get(CUSTOMER + "/project")
def project(request: Request, project_name: str = Query(alias="projectName", min_length=1, max_length=64),
            month: str | None = None, key_id: str | None = Query(None, alias="keyId", min_length=1, max_length=120),
            before: int | None = Query(None, ge=1, le=9223372036854775807),
            limit: int = Query(25, ge=1, le=100)) -> dict:
    state = request.app.state
    with state.database.connect() as db:
        company, projects = _scope(db, request, project_name)
        enabled = video_access.allowed(db, project_name, state.settings.toc_shared_project_name, company=company["id"])
        data = enterprise.project_detail(db, company["id"], projects[project_name], month, key_id, before, limit)
    # Workspace grants scope usage and billing. Expired or disabled Keys do not revoke project models.
    try:
        models = video_access.visible(state.provider_relay.available_models(project_name), enabled)
        data["models"] = [{"id": item["id"], "displayName": item["display_name"], "modality": item["modality"],
                           "capabilities": public_capabilities(item)}
                          for item in models]
    except ApiError:
        data["models"] = None
    return data


@router.get(CUSTOMER + "/usage")
def request_history(
    request: Request,
    project_name: str = Query(alias="projectName", min_length=1, max_length=64),
    start_date: date | None = Query(None, alias="startDate"),
    end_date: date | None = Query(None, alias="endDate"),
    key_id: str | None = Query(None, alias="keyId", min_length=1, max_length=120),
    model: str | None = Query(None, min_length=1, max_length=128),
    limit: int = Query(100, ge=1, le=200),
) -> dict:
    with request.app.state.database.connect() as db:
        company, projects = _scope(db, request, project_name)
        enterprise.check_key(projects[project_name], key_id)
        return read_usage(db, EnterpriseProject(company["id"], project_name),
                          start_date=start_date, end_date=end_date, key_id=key_id,
                          model=model.strip() if model else None, limit=limit)


@router.get("/api/customer/bill-details")
def bill_details(request: Request, filters: Annotated[BillQuery, Query()]):
    return read_bill_details(request, filters)


@router.post("/api/customer/bill-details")
def read_bill_details(request: Request, filters: BillQuery):
    # The body form supports large batches without URL truncation. The customer
    # middleware also requires the session's CSRF token and origin for POST.
    with request.app.state.database.connect() as db:
        if not filters.projectName:
            if request.state.toc_principal.project_member:
                raise ApiError("请选择已授权的企业项目", 403, "enterprise_member_limited")
            db.execute("BEGIN")
            return bill_response(db, filters, account=request.state.toc_principal.account_id)
        names = list(dict.fromkeys(filters.projectName))
        _, projects = _scope(db, request, names[0] if len(names) == 1 else None)
        month, _, _ = enterprise.period(filters.month)
        statements = []
        allowed_keys = set()
        for name in names:
            project = projects.get(name)
            if not project:
                raise ApiError("找不到已授权的项目", 404, "enterprise_project_not_found")
            if not project["fullProject"]:
                raise ApiError("未授权整张账单", 403, "enterprise_bill_denied")
            statement = enterprise.visible_statement(db, name, month)
            if not statement:
                raise ApiError("所选项目在该账期暂无可见账单", 404, "enterprise_bill_not_found")
            statements.append(statement)
            allowed_keys.update(key["id"] for key in project["keys"])
        if set(filters.keyId) - allowed_keys:
            raise ApiError("找不到已授权的 Key", 404, "enterprise_key_not_found")
        return bill_response(db, filters, statements=statements)

COMMITMENT = ("本企业确认已获授权申请本项目的受限生成服务，仅按已申报用途和供应商许可使用，"
              "对本企业及授权使用者的输入素材、生成内容和传播行为承担相应责任。"
              "禁止转售、共享密钥或向第三方开放接口。违规时平台可暂停或撤销授权。")


class Application(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    projectName: str = Field(pattern=PROJECT_NAME_PATTERN, max_length=64)
    registration: str = Field(pattern="^[0-9A-HJ-NPQRTUWXY]{18}$")
    contact: str = Field(min_length=1, max_length=80)
    phone: str = Field(pattern=r"^\+?[0-9 -]{6,24}$")
    purpose: str = Field(min_length=5, max_length=500)
    commitment: str = Field(max_length=500)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected", "revoked"]
    permission: str = Field(default="", max_length=150)
    confirmed: bool = Field(default=False, strict=True)
    expires: int | None = Field(default=None, strict=True, le=253402300799)
    currentPassword: SecretStr = Field(min_length=1, max_length=256)


@router.get(CUSTOMER + "/access", include_in_schema=False)
def access_status(request: Request, projectName: str):
    with request.app.state.database.connect() as db:
        company, _ = _scope(db, request, projectName)
        item = db.execute("""SELECT status,expires FROM enterprise_video_requests
            WHERE enterprise_id=? AND project_name=? ORDER BY rowid DESC LIMIT 1""",
                          (company["id"], projectName)).fetchone()
        enabled = video_access.allowed(db, projectName, request.app.state.settings.toc_shared_project_name,
                                       company=company["id"])
        return {"enabled": enabled, "owner": not company.get("isMember"), "commitment": COMMITMENT,
                "status": item["status"] if item else None, "expires": item["expires"] if item else None}


@router.get(CUSTOMER + "/access/guide", include_in_schema=False)
def access_guide(request: Request, projectName: str):
    state = request.app.state
    with state.database.connect() as db:
        company, _ = _scope(db, request, projectName)
        if not video_access.allowed(db, projectName, state.settings.toc_shared_project_name, company=company["id"]):
            raise ApiError("当前项目未获授权", 403, "model_not_allowed")
    # This file is provisioned on the private data volume, outside source and static assets.
    guide = state.database.path.parent / "enterprise-guides" / "access.md"
    try:
        if guide.parent.is_symlink() or guide.is_symlink() or not guide.is_file():
            raise OSError
        body = guide.read_text(encoding="utf-8")
        if not body.strip():
            raise ValueError
    except (OSError, ValueError):
        raise ApiError("专属说明暂不可用，请联系管理员", 503, "guide_unavailable") from None
    return {"guide": body}


@router.post(CUSTOMER + "/access", include_in_schema=False)
def apply_access(request: Request, change: Application):
    state, user = request.app.state, request.state.toc_principal
    if change.commitment != COMMITMENT or sum(c.isdigit() for c in change.phone) < 6:
        raise ApiError("请核对联系方式并确认最新承诺书", 422, "application_invalid")
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        company = enterprise.membership(db, user.account_id, user.session_id)
        project = change.projectName
        if not company or not enterprise.grants(db, company["id"], state.settings.toc_shared_project_name, project):
            raise ApiError("仅企业负责人可申请本企业项目", 403, "enterprise_owner_required")
        if db.execute("""SELECT 1 FROM enterprise_video_requests WHERE enterprise_id=? AND project_name=?
                AND (status='pending' OR (status='approved' AND expires>?))""",
                      (company["id"], project, int(time.time()))).fetchone():
            raise ApiError("已有申请或授权，请刷新", 409, "application_exists")
        rid = uuid.uuid4().hex
        db.execute("""INSERT INTO enterprise_video_requests
            (id,enterprise_id,project_name,company,registration,contact,phone,purpose,applicant,commitment,status)
            VALUES (?,?,?,?,?,?,?,?,?,?,'pending')""",
                   (rid, company["id"], project, company["name"], change.registration, change.contact,
                    change.phone, change.purpose, user.account_id, COMMITMENT))
        state.database.write_admin_audit(actor="customer", actor_id=user.account_id,
            source_ip=request.client.host if request.client else None, user_agent=None, action="video.apply",
            target_type="video_request", target_id=rid, connection=db, after={"project": project})
    return {"id": rid}


@router.get(ADMIN + "/access", include_in_schema=False)
def applications(request: Request, _: BusinessAdminDependency):
    with request.app.state.database.connect() as db:
        return {"items": [dict(row) for row in db.execute(
            "SELECT * FROM enterprise_video_requests ORDER BY rowid DESC")]}


@router.post(ADMIN + "/access/{rid}", include_in_schema=False)
def review(request: Request, admin: BusinessAdminDependency, rid: str, change: Review):
    state = request.app.state
    action = "video." + change.decision
    state.admin_auth.verify_current_password(admin, change.currentPassword.get_secret_value(),
        request.client.host if request.client else None, request.headers.get("user-agent"), action)
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM enterprise_video_requests WHERE id=?", (rid,)).fetchone()
        expected = "approved" if change.decision == "revoked" else "pending"
        if not row or row["status"] != expected:
            raise ApiError("申请状态已变化，请刷新", 409, "application_conflict")
        if change.decision == "approved":
            if not change.confirmed or not change.permission.strip() or (change.expires or 0) <= time.time():
                raise ApiError("请确认上游许可、填写许可编号与有效期", 422, "permission_required")
            if not enterprise.grants(db, row["enterprise_id"], state.settings.toc_shared_project_name, row["project_name"]):
                raise ApiError("项目已解除绑定", 409, "application_conflict")
        if change.decision == "revoked":
            db.execute("UPDATE enterprise_video_requests SET status='revoked' WHERE id=?", (rid,))
        else:
            approve = change.decision == "approved"
            db.execute("""UPDATE enterprise_video_requests SET status=?,reviewer=?,reviewed_at=CURRENT_TIMESTAMP,
                permission_ref=?,expires=? WHERE id=?""", (change.decision, admin.username,
                change.permission.strip() if approve else None, change.expires if approve else None, rid))
        audit_action(request, admin, action, "video_request", rid, connection=db,
                     before={"status": expected}, after={"status": change.decision, "project": row["project_name"]})
    return {"status": change.decision}
