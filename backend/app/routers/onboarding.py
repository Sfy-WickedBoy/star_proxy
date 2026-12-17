"""Two-role customer onboarding. Secret references are resolved only on the server."""

import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Request

from ..admin_auth import AdminPrincipal
from ..errors import ApiError
from ..onboarding import (
    Application, Authorization, Cancel, Issue, OnboardingSpec, catalog, check_spec, issue_key, read_order, view,
)
from ..project_credentials import ProjectCredentials, conflict
from ..security import AdminDependency, BusinessAdminDependency
from .internal import actor_info, audit_action
from .providers import _verify_sensitive

router = APIRouter(prefix="/api/internal/onboarding", tags=["客户开通中心"])


def _audit(
    request: Request, connection: sqlite3.Connection, admin: AdminPrincipal, order_id: str,
    action: str, **after,
) -> None:
    request.app.state.database.write_admin_audit(
        actor=admin.username, actor_id=admin.id, source_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"), action="onboarding." + action,
        target_type="customer_onboarding", target_id=order_id, after=after, connection=connection,
    )


def _account(request: Request, ref: str, project: str, *, require_ark: bool = True) -> dict[str, str]:
    settings = request.app.state.settings
    if project.casefold() == settings.toc_shared_project_name.strip().casefold():
        raise ApiError("此项目专供个人工作台使用", 409, "toc_shared_project_reserved")
    return settings.onboarding_account(ref, project, require_ark=require_ark)


def _registered_account(
    request: Request, connection: sqlite3.Connection, row: sqlite3.Row, *, require_ark: bool,
) -> dict[str, str]:
    account = _account(request, row["credential_ref"], row["project_name"], require_ark=require_ark)
    cid = row["iam_credential_id"]
    if cid != account.get("credential_id"):
        raise conflict()
    if cid and not connection.execute(
        "SELECT 1 FROM projects p JOIN volcengine_credentials v ON v.id=p.volc_credential_id "
        "WHERE p.name=? AND v.id=? AND v.enabled=1 AND v.upstream_name=p.name", (row["project_name"], cid)
    ).fetchone():
        raise conflict()
    return account


async def _verify_project(
    request: Request, ref: str, project: str, admin: AdminPrincipal,
) -> sqlite3.Row | None:
    account = _account(request, ref, project)
    store = ProjectCredentials(request.app.state.volcengine)
    if cid := account.get("credential_id"):
        return await store.verify_for_order(cid, project, actor_info(request, admin))
    if store.required():
        raise ApiError("已启用专属用户，请使用已核验的凭证编号配置开通引用", 422, "volc_credential_required")
    result = await request.app.state.volcengine.get_project(
        project, credentials=(account["access_key_id"], account["secret_access_key"])
    )
    if not result:
        raise ApiError("未找到对应的火山项目，请先在火山控制台创建", 422, "volcengine_project_not_found")
    if result["ProjectName"] != project:
        raise ApiError("火山项目名不一致，请检查大小写", 422, "volcengine_project_name_mismatch")
    return None


def _check_new(connection: sqlite3.Connection, spec: Application) -> None:
    check_spec(connection, spec)
    if connection.execute(
        "SELECT 1 FROM customer_onboardings WHERE project_name=? AND stage='project'", (spec.projectName,)
    ).fetchone():
        raise ApiError("此项目已有开通单，请刷新查看", 409, "onboarding_duplicate")


@router.get("")
def list_orders(request: Request, admin: AdminDependency) -> dict:
    supervisor = admin.role == "super_admin"
    with request.app.state.database.connect() as connection:
        rows = connection.execute(
            "SELECT * FROM customer_onboardings ORDER BY stage IN ('complete','cancelled'),updated_at DESC,rowid DESC"
        )
        orders = [view(row, supervisor=supervisor) for row in rows]
        enabled = connection.execute("SELECT enabled FROM model_rate_settings WHERE id=1").fetchone()[0]
        return {
            "orders": orders, "models": catalog(connection), "rateEnabled": bool(enabled),
            **({"references": request.app.state.settings.onboarding_references()}
               if supervisor else {}),
        }


@router.post("/preview")
async def preview(payload: Application, request: Request, admin: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(admin)
    with request.app.state.database.connect() as connection:
        _check_new(connection, payload)
    await _verify_project(request, payload.credentialRef, payload.projectName, admin)
    return {"spec": payload.model_dump(mode="json")}


@router.post("", status_code=201)
async def submit(payload: Application, request: Request, admin: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(admin)
    with request.app.state.database.connect() as connection:
        _check_new(connection, payload)
    verified = await _verify_project(request, payload.credentialRef, payload.projectName, admin)
    order_id = uuid4().hex
    with request.app.state.database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        _check_new(connection, payload)
        connection.execute(
            "INSERT INTO customer_onboardings(id,project_name,credential_ref,iam_credential_id,spec_json,stage) "
            "VALUES (?,?,?,?,?,'project')",
            (order_id, payload.projectName, payload.credentialRef, verified["id"] if verified else None,
             payload.model_dump_json(exclude={"credentialRef"})),
        )
        _audit(request, connection, admin, order_id, "submit",
               projectName=payload.projectName, customerRef=payload.customerRef)
        return {"order": view(read_order(connection, order_id, "project"), supervisor=True)}


@router.post("/{order_id}/project")
async def confirm_project(order_id: str, request: Request, admin: BusinessAdminDependency) -> dict:
    db = request.app.state.database
    with db.connect() as connection:
        initial = read_order(connection, order_id, "project")
    # Do not hold a write lock while waiting for IAM.
    verified = await _verify_project(request, initial["credential_ref"], initial["project_name"], admin)
    with db.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = read_order(connection, order_id, "project")
        spec = OnboardingSpec.model_validate_json(row["spec_json"])
        check_spec(connection, spec, phase="project")
        if row["iam_credential_id"] != (verified["id"] if verified else None):
            raise conflict()
        if not verified and connection.execute("SELECT 1 FROM volcengine_credentials LIMIT 1").fetchone():
            raise conflict()
        db.insert_project(connection, spec.projectName, spec.customerName, "")
        if verified:
            ProjectCredentials.attach_to_order(connection, spec.projectName, verified)
            audit_action(
                request, admin, "volc.bind", "volc_credential", verified["id"], connection=connection,
                after={"localName": spec.projectName, "version": verified["version"]},
            )
        connection.execute(
            "UPDATE customer_onboardings SET stage='channel',linked_project=?,updated_at=CURRENT_TIMESTAMP "
            "WHERE id=?", (spec.projectName, order_id)
        )
        _audit(request, connection, admin, order_id, "project", projectName=spec.projectName)
        return {"order": view(read_order(connection, order_id, "channel"), supervisor=False)}


def _reauth(request: Request, admin: AdminPrincipal, payload: Authorization, action: str) -> None:
    _verify_sensitive(
        request, admin, payload.currentPassword.get_secret_value(), payload.totpCode.get_secret_value(),
        "onboarding." + action,
    )


@router.post("/{order_id}/channel")
def authorize_channel(order_id: str, payload: Authorization, request: Request, admin: AdminDependency) -> dict:
    _reauth(request, admin, payload, "channel")
    with request.app.state.database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = read_order(connection, order_id, "channel")
        project = row["project_name"]
        account = _registered_account(request, connection, row, require_ark=True)
        if row["linked_project"] != project:
            raise ApiError("项目已变更，请核对开通单", 409, "onboarding_project_changed")
        channel_id = request.app.state.provider_relay.insert_channel(
            connection, project_name=project, name=f"方舟 · {project}", provider="volcengine_ark",
            config={}, secret=account["ark_api_key"], actor_id=admin.id,
        )
        connection.execute(
            "UPDATE customer_onboardings SET stage='issue',channel_id=?,updated_at=CURRENT_TIMESTAMP "
            "WHERE id=?", (channel_id, order_id)
        )
        _audit(request, connection, admin, order_id, "channel", projectName=project, channelId=channel_id)
        return {"order": view(read_order(connection, order_id, "issue"), supervisor=True)}


@router.post("/{order_id}/issue")
def issue(order_id: str, payload: Issue, request: Request, admin: BusinessAdminDependency) -> dict:
    request.app.state.admin_auth.verify_current_password(
        admin, payload.currentPassword.get_secret_value(), request.client.host if request.client else None,
        request.headers.get("user-agent"), "onboarding.issue",
    )
    with request.app.state.database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = read_order(connection, order_id, "issue")
        spec = OnboardingSpec.model_validate_json(row["spec_json"])
        _registered_account(request, connection, row, require_ark=False)
        key_id, secret = issue_key(connection, request.app.state.provider_relay, row, spec, payload, admin.id)
        _audit(request, connection, admin, order_id, "issue", keyId=key_id, channelId=row["channel_id"],
               **spec.model_dump(mode="json", exclude={"volcengineUsername"}))
        audit_action(
            request, admin, "apikey.create", "api_key", key_id, connection=connection,
            after={"name": spec.keyName, "projectName": spec.projectName, "status": "active",
                   "customerRef": spec.customerRef, "onboardingId": order_id},
        )
        order = view(read_order(connection, order_id, "complete"), supervisor=False)
    return {"order": order, "secret": secret}


@router.post("/{order_id}/cancel")
def cancel(order_id: str, payload: Cancel, request: Request, admin: AdminDependency) -> dict:
    _reauth(request, admin, payload, "cancel")
    with request.app.state.database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = read_order(connection, order_id, payload.stage)
        connection.execute(
            "UPDATE customer_onboardings SET stage='cancelled',updated_at=CURRENT_TIMESTAMP WHERE id=?", (order_id,)
        )
        _audit(request, connection, admin, order_id, "cancel", projectName=row["project_name"], stage=payload.stage)
        return {"order": view(read_order(connection, order_id, "cancelled"), supervisor=True)}
