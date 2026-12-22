"""Two-role customer onboarding. Secret references are resolved only on the server."""

import sqlite3
import time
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
from ..project_credentials import ProjectCredentials, conflict
from ..project_secrets import ProjectKeys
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


def _check_project_name(request: Request, project: str) -> None:
    if project.casefold() == request.app.state.settings.toc_shared_project_name.strip().casefold():
        raise ApiError("此项目专供个人工作台使用", 409, "toc_shared_project_reserved")


def _account(
    request: Request, connection: sqlite3.Connection, ref: str, project: str,
    *, require_ark: bool = True, credential_id: str | None = None,
) -> dict[str, str]:
    _check_project_name(request, project)
    if ref.startswith(TXT_PREFIX):
        return txt_account(connection, request.app.state.provider_relay.vault, ref, project,
                           require_ark=require_ark, credential_id=credential_id)
    return request.app.state.settings.onboarding_account(ref, project, require_ark=require_ark)


def _registered_account(
    request: Request, connection: sqlite3.Connection, row: sqlite3.Row, *, require_ark: bool,
) -> dict[str, str]:
    cid = row["iam_credential_id"]
    account = _account(request, connection, row["credential_ref"], row["project_name"],
                       require_ark=require_ark, credential_id=cid)
    if cid != account.get("credential_id"):
        raise conflict()
    if cid and not connection.execute(
        "SELECT 1 FROM projects p JOIN volcengine_credentials v ON v.id=p.volc_credential_id "
        "WHERE p.name=? AND v.id=? AND v.enabled=1 AND v.upstream_name=p.name", (row["project_name"], cid)
    ).fetchone():
        raise conflict()
    return account


async def _verify_project(
    request: Request, project: str, account: dict[str, str], admin: AdminPrincipal, *, upload: bool = False,
) -> sqlite3.Row | None:
    store = ProjectCredentials(request.app.state.volcengine)
    if cid := account.get("credential_id"):
        return await store.verify_for_order(cid, project, actor_info(request, admin))
    if store.required():
        if not upload:
            raise ApiError("已启用专属用户，请使用已核验的凭证编号配置开通引用", 422, "volc_credential_required")
        matched = store.match_for_order(project, ProjectKeys(account["access_key_id"], account["secret_access_key"]))
        verified = await store.verify_for_order(matched["id"], project, actor_info(request, admin))
        if verified["revision"] != matched["revision"]:
            raise conflict()
        return verified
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
    return None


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
        rows = connection.execute("""
            SELECT o.*, EXISTS(
                SELECT 1 FROM key_requests r WHERE r.project_name=o.linked_project
                AND r.kind='enterprise_first' AND r.status='approved' AND r.claim_deadline>unixepoch()
            ) AS awaiting_claim, EXISTS(
                SELECT 1 FROM key_requests r WHERE r.issued_key_id=o.issued_key_id
            ) AS claimed
            FROM customer_onboardings o ORDER BY o.stage IN ('complete','cancelled'),o.updated_at DESC,o.rowid DESC
        """)
        orders = []
        for row in rows:
            order = view(row, supervisor=supervisor)
            if row["stage"] == "issue" and row["awaiting_claim"]:
                order["awaitingClaim"] = True
            if row["stage"] == "complete" and row["claimed"]:
                order["claimedByApplicant"] = True
            orders.append(order)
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
    await _verify_project(request, payload.projectName, account, admin)
    return {"spec": payload.model_dump(mode="json")}


@router.post("", status_code=201)
async def submit(payload: Application, request: Request, admin: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(admin)
    with request.app.state.database.connect() as connection:
        _check_new(connection, payload)
        account = _account(request, connection, payload.credentialRef, payload.projectName)
    verified = await _verify_project(request, payload.projectName, account, admin)
    return _save_order(request, admin, payload, verified)


def _save_order(
    request: Request, admin: AdminPrincipal, payload: OnboardingSpec, verified: sqlite3.Row | None,
    *, upload: tuple[bytes, dict[str, str]] | None = None,
) -> dict:
    order_id = uuid4().hex
    ref = payload.credentialRef if isinstance(payload, Application) else TXT_PREFIX + order_id
    with request.app.state.database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        _check_new(connection, payload)
        if verified:
            if not connection.execute(
                "SELECT 1 FROM volcengine_credentials WHERE id=? AND enabled=1 AND revision=?",
                (verified["id"], verified["revision"]),
            ).fetchone():
                raise conflict()
        elif connection.execute("SELECT 1 FROM volcengine_credentials LIMIT 1").fetchone():
            raise conflict()
        connection.execute(
            "INSERT INTO customer_onboardings(id,project_name,credential_ref,iam_credential_id,spec_json,stage) "
            "VALUES (?,?,?,?,?,'project')",
            (order_id, payload.projectName, ref, verified["id"] if verified else None,
             payload.stored_json()),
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
    verified = await _verify_project(request, spec.projectName, account, admin, upload=True)
    if verified:
        account = {"credential_id": verified["id"], "ark_api_key": account["ark_api_key"]}
    return _save_order(request, admin, spec, verified, upload=(raw, account))


@router.post("/{order_id}/project")
async def confirm_project(order_id: str, request: Request, admin: BusinessAdminDependency) -> dict:
    db = request.app.state.database
    with db.connect() as connection:
        initial = read_order(connection, order_id, "project")
        account = _account(request, connection, initial["credential_ref"], initial["project_name"],
                           credential_id=initial["iam_credential_id"])
    # Do not hold a write lock while waiting for IAM.
    verified = await _verify_project(request, initial["project_name"], account, admin)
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
        spec = OnboardingSpec.model_validate_json(row["spec_json"])
        channel_id = request.app.state.provider_relay.insert_channel(
            connection, project_name=project, name=f"方舟 · {project}", provider="volcengine_ark",
            config={"arkEndpoints": spec.arkEndpoints}, secret=account["ark_api_key"], actor_id=admin.id,
        )
        # The channel now owns its versioned Ark key. Never consult the archive to rotate it.
        connection.execute("UPDATE customer_onboarding_txt SET ark_ciphertext=NULL WHERE order_id=?", (order_id,))
        connection.execute(
            "UPDATE customer_onboardings SET stage='issue',channel_id=?,updated_at=CURRENT_TIMESTAMP "
            "WHERE id=?", (channel_id, order_id)
        )
        _audit(request, connection, admin, order_id, "channel", projectName=project, channelId=channel_id,
               endpointModels=sorted(spec.arkEndpoints))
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
        if connection.execute(
            "SELECT 1 FROM key_requests WHERE kind='enterprise_first' AND project_name=? "
            "AND status='approved' AND claim_deadline>?", (row["linked_project"], int(time.time())),
        ).fetchone():
            raise ApiError("该项目已有待领取的首把 Key，请先处理开通申请", 409, "key_request_reserved")
        spec = OnboardingSpec.model_validate_json(row["spec_json"])
        _registered_account(request, connection, row, require_ark=False)
        key_id, secret = issue_key(connection, request.app.state.provider_relay, row, spec, payload, admin.id)
        _audit(request, connection, admin, order_id, "issue", keyId=key_id, channelId=row["channel_id"],
               **spec.model_dump(mode="json", exclude={"volcengineUsername", "arkEndpoints"}))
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
        connection.execute("UPDATE key_requests SET status='invalidated',revision=revision+1,unread=1,"
                           "updated_at=unixepoch() WHERE project_name=? AND kind='enterprise_first' "
                           "AND status='approved'", (row["linked_project"],))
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
