"""Two-role customer onboarding. Secret references are resolved only on the server."""

import sqlite3
from collections.abc import AsyncIterator
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from ..admin_auth import AdminPrincipal
from ..errors import ApiError
from ..onboarding import (
    Application, Authorization, Cancel, Issue, OnboardingSpec, catalog, check_spec, issue_key, read_order, view,
)
from ..onboarding_archive import TXT_PREFIX, archive_txt, txt_account
from ..onboarding_txt import MAX_TXT_BYTES, parse_txt
from ..security import AdminDependency, BusinessAdminDependency
from .internal import audit_action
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


def _check_project_name(request: Request, project: str) -> None:
    if project.casefold() == request.app.state.settings.toc_shared_project_name.strip().casefold():
        raise ApiError("此项目专供个人工作台使用", 409, "toc_shared_project_reserved")


def _account(
    request: Request, connection: sqlite3.Connection, ref: str, project: str, *, require_ark: bool = True,
) -> dict[str, str]:
    _check_project_name(request, project)
    if ref.startswith(TXT_PREFIX):
        return txt_account(connection, request.app.state.provider_relay.vault, ref, project, require_ark=require_ark)
    return request.app.state.settings.onboarding_account(ref, project, require_ark=require_ark)


async def _verify_project(request: Request, project: str, account: dict[str, str]) -> None:
    try:
        result = await request.app.state.volcengine.get_project(
            project, credentials=(account["access_key_id"], account["secret_access_key"])
        )
    except ApiError as error:
        # The IAM response may contain details about the submitted identity.
        raise ApiError(error.message, error.status_code, error.code) from None
    if not result:
        raise ApiError("未找到对应的火山项目，请先在火山控制台创建", 422, "volcengine_project_not_found")
    if result["ProjectName"] != project:
        raise ApiError("火山项目名不一致，请检查大小写", 422, "volcengine_project_name_mismatch")


def _check_new(connection: sqlite3.Connection, spec: OnboardingSpec) -> None:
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
        account = _account(request, connection, payload.credentialRef, payload.projectName)
    await _verify_project(request, payload.projectName, account)
    return {"spec": payload.model_dump(mode="json")}


@router.post("", status_code=201)
async def submit(payload: Application, request: Request, admin: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(admin)
    with request.app.state.database.connect() as connection:
        _check_new(connection, payload)
        account = _account(request, connection, payload.credentialRef, payload.projectName)
    await _verify_project(request, payload.projectName, account)
    return _save_order(request, admin, payload)


def _save_order(
    request: Request, admin: AdminPrincipal, payload: OnboardingSpec,
    *, upload: tuple[bytes, dict[str, str]] | None = None,
) -> dict:
    order_id = uuid4().hex
    ref = payload.credentialRef if isinstance(payload, Application) else TXT_PREFIX + order_id
    with request.app.state.database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        _check_new(connection, payload)
        connection.execute(
            "INSERT INTO customer_onboardings(id,project_name,credential_ref,spec_json,stage) "
            "VALUES (?,?,?,?,'project')",
            (order_id, payload.projectName, ref,
             payload.model_dump_json(exclude={"credentialRef"})),
        )
        if upload:
            archive_txt(connection, request.app.state.provider_relay.vault, order_id, payload.projectName, *upload)
        _audit(request, connection, admin, order_id, "submit",
               projectName=payload.projectName, customerRef=payload.customerRef,
               **({"source": "txt"} if upload else {}))
        return {"order": view(read_order(connection, order_id, "project"), supervisor=True)}


async def _bounded_body(request: Request, limit: int) -> AsyncIterator[bytes]:
    # Bound the actual stream, including chunked bodies, before the multipart parser can spill to disk.
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise ApiError("开通单过大，TXT 文件不能超过 64 KiB", 413, "onboarding_txt_too_large")
        yield chunk


def _aliases(request: Request) -> set[str]:
    with request.app.state.database.connect() as connection:
        return {item["model"] for item in catalog(connection)}


@router.post("/parse-txt")
async def parse_upload(request: Request, admin: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(admin)
    if request.headers.get("content-type", "").partition(";")[0].lower() not in {
        "application/octet-stream", "text/plain",
    }:
        raise ApiError("请上传 TXT 文件", 415, "onboarding_txt_type")
    raw = b"".join([chunk async for chunk in _bounded_body(request, MAX_TXT_BYTES)])
    parsed = parse_txt(raw, _aliases(request))
    return {"spec": parsed.spec, "missing": parsed.missing, "warnings": parsed.warnings}


async def _read_form(request: Request) -> tuple[bytes, dict[str, str]]:
    if request.headers.get("content-type", "").partition(";")[0].lower() != "multipart/form-data":
        raise ApiError("请重新选择 TXT 文件", 415, "onboarding_txt_type")
    invalid = ApiError("开通单格式错误，请重新选择 TXT 文件并核对补录内容", 422, "onboarding_txt_form")
    try:
        form = await MultiPartParser(
            request.headers, _bounded_body(request, 128 * 1024), max_files=1, max_fields=5,
        ).parse()
    except (MultiPartException, ValueError, LookupError):
        raise invalid from None
    try:
        file = form.get("file")
        if not isinstance(file, UploadFile) or len(form) != len(form.multi_items()):
            raise invalid
        fields = {key: value for key, value in form.items() if isinstance(value, str)}
        if not {"spec", "currentPassword"} <= fields.keys() <= {"spec", "currentPassword", "ak", "sk", "apiKey"}:
            raise invalid
        if not 1 <= len(fields["currentPassword"]) <= 128:
            raise invalid
        return await file.read(MAX_TXT_BYTES + 1), fields
    finally:
        await form.close()


@router.post("/import-txt", status_code=201)
async def import_upload(request: Request, admin: AdminDependency) -> dict:
    state = request.app.state
    state.admin_auth.require_super_admin(admin)
    raw, fields = await _read_form(request)
    password = fields.pop("currentPassword")
    state.admin_auth.verify_current_password(
        admin, password, request.client.host if request.client else None,
        request.headers.get("user-agent"), "onboarding.import_txt",
    )
    try:
        spec = OnboardingSpec.model_validate_json(fields.pop("spec"))
    except ValidationError:
        raise ApiError("请核对客户、项目、模型、额度和来源策略", 422, "onboarding_txt_spec") from None
    # Reparse the submitted bytes. Preview is stateless and grants no authorization.
    account = parse_txt(raw, _aliases(request), admin_password=password).complete_credentials(fields, spec)
    _check_project_name(request, spec.projectName)
    with state.database.connect() as connection:
        _check_new(connection, spec)
    await _verify_project(request, spec.projectName, account)
    return _save_order(request, admin, spec, upload=(raw, account))


@router.post("/{order_id}/project")
async def confirm_project(order_id: str, request: Request, admin: BusinessAdminDependency) -> dict:
    db = request.app.state.database
    with db.connect() as connection:
        initial = read_order(connection, order_id, "project")
        account = _account(request, connection, initial["credential_ref"], initial["project_name"])
    # Do not hold a write lock while waiting for IAM.
    await _verify_project(request, initial["project_name"], account)
    with db.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = read_order(connection, order_id, "project")
        spec = OnboardingSpec.model_validate_json(row["spec_json"])
        check_spec(connection, spec, phase="project")
        db.insert_project(connection, spec.projectName, spec.customerName, "")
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
        account = _account(request, connection, row["credential_ref"], project)
        if row["linked_project"] != project:
            raise ApiError("项目已变更，请核对开通单", 409, "onboarding_project_changed")
        channel_id = request.app.state.provider_relay.insert_channel(
            connection, project_name=project, name=f"方舟 · {project}", provider="volcengine_ark",
            config={}, secret=account["ark_api_key"], actor_id=admin.id,
        )
        # The channel now owns its versioned Ark key. Never consult the archive to rotate it.
        connection.execute("UPDATE customer_onboarding_txt SET ark_ciphertext=NULL WHERE order_id=?", (order_id,))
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
        _account(request, connection, row["credential_ref"], spec.projectName, require_ark=False)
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
        # Existing linked projects still require their dedicated IAM identity after cancellation.
        connection.execute(
            "UPDATE customer_onboarding_txt SET ark_ciphertext=NULL,"
            "iam_ciphertext=CASE WHEN ? IS NULL THEN NULL ELSE iam_ciphertext END WHERE order_id=?",
            (row["linked_project"], order_id),
        )
        connection.execute(
            "UPDATE customer_onboardings SET stage='cancelled',updated_at=CURRENT_TIMESTAMP WHERE id=?", (order_id,)
        )
        _audit(request, connection, admin, order_id, "cancel", projectName=row["project_name"], stage=payload.stage)
        return {"order": view(read_order(connection, order_id, "cancelled"), supervisor=True)}
