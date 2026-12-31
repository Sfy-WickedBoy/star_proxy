import sqlite3
from typing import Literal

from fastapi import APIRouter, Body, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from .. import ark_endpoints
from ..admin_auth import AdminPrincipal
from ..aliyun_bailian_catalog import ALIYUN_BAILIAN_MODELS
from ..billing import current_month
from ..errors import ApiError
from ..project_credentials import ProjectCredentials
from ..schemas import (
    AdminArkEndpointsUpdate,
    ArkBillAction,
    AdminProviderChannelCreate,
    AdminProviderChannelCapacityUpdate,
    AdminProviderChannelRename,
    AdminProviderDelete,
    AdminProviderSecretRotate,
    AdminProviderStatusUpdate,
    ProjectModelsUpdate,
    ProjectCredentialAction,
    ProjectModelChannelsUpdate,
)
from ..security import AdminDependency, BusinessAdminDependency


router = APIRouter(prefix="/api/internal", tags=["多供应商模型管理"])


def _with_metering(request: Request, models: list[dict]) -> list[dict]:
    month = current_month()
    for model in models:
        bailian = ALIYUN_BAILIAN_MODELS.get(model["model"])
        if bailian:
            model["channelRegions"] = {"aliyun_bailian": list(bailian["regions"])}
        model["channelMetering"] = {
            provider: request.app.state.billing.channel_metering(model["model"], model["modality"], provider, month)
            for provider in model.get("providers", [])
        }
    return models


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ua(request: Request) -> str | None:
    return request.headers.get("user-agent")


def _audit(
    request: Request,
    principal: AdminPrincipal,
    action: str,
    target_type: str,
    target_id: str,
    *,
    before: dict | None = None,
    after: dict | None = None,
    outcome: str = "success",
    connection: sqlite3.Connection | None = None,
) -> None:
    request.app.state.database.write_admin_audit(
        actor=principal.username,
        actor_id=principal.id,
        source_ip=_ip(request),
        user_agent=_ua(request),
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=before,
        after=after,
        outcome=outcome,
        connection=connection,
    )


def _verify_sensitive(
    request: Request,
    principal: AdminPrincipal,
    current_password: str,
    totp_code: str,
    action: str,
) -> None:
    auth = request.app.state.admin_auth
    auth.require_super_admin(principal)
    auth.verify_reauthentication(principal, current_password, _ip(request), _ua(request), action)
    auth.verify_sensitive_totp(principal, totp_code, _ip(request), _ua(request), action)


@router.get("/volcengine/bill-accounts")
def bill_accounts(request: Request, principal: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(principal)
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        return request.app.state.ark_bills.config.load(db).public(db)


@router.post("/volcengine/bill-accounts")
async def manage_bill_account(payload: ArkBillAction, request: Request, principal: AdminDependency) -> dict:
    action = "ark.bill." + payload.action
    await run_in_threadpool(_verify_sensitive, request, principal, payload.current_password.get_secret_value(),
                            payload.totp_code.get_secret_value(), action)
    service = request.app.state.ark_bills
    target = "…" + payload.owner_id[-4:]
    if payload.action == "test":
        with service.database.connect() as db:
            source = service.config.prepare(db, payload)
        try:
            found = await service.probe(source)
        except ApiError as error:
            _audit(request, principal, action, "ark_bill_account", target, after={"result": error.code}, outcome="failure")
            raise
        _audit(request, principal, action, "ark_bill_account", target, after={"result": "success"})
        return {"hasData": found}
    with service.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        result = service.config.prepare(db, payload)
        account = next((a for a in result["accounts"] if a["ownerId"] == payload.owner_id), None)
        _audit(request, principal, action, "ark_bill_account", target, connection=db, after={
            "enabled": bool(account and account["enabled"]),
            "channelCount": len(account["mappings"]) if account else 0,
            "credentialsChanged": payload.ak is not None,
        })
    service.notify()
    return result


@router.get("/volcengine/credentials")
def list_volc_credentials(request: Request, principal: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(principal)
    store = ProjectCredentials(request.app.state.volcengine)
    return {"configured": bool(store.settings.volcengine_project_encryption_key),
            "credentials": store.list_credentials(admin=True)}


@router.get("/volcengine/credentials/{credential_id}/history")
def volc_history(credential_id: str, request: Request, principal: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(principal)
    return {"history": ProjectCredentials(request.app.state.volcengine).history(credential_id)}


def _actor(request: Request, principal: AdminPrincipal) -> dict:
    return dict(actor=principal.username, actor_id=principal.id, source_ip=_ip(request), user_agent=_ua(request))


@router.post("/volcengine/credentials/{credential_id}/check")
async def check_volc_credential(credential_id: str, request: Request, principal: AdminDependency,
                                revision: int = Body(embed=True, gt=0, strict=True)) -> dict:
    request.app.state.admin_auth.require_super_admin(principal)
    await ProjectCredentials(request.app.state.volcengine).change(
        credential_id, revision, "check", _actor(request, principal))
    return {"ok": True}


@router.post("/volcengine/credentials/{credential_id}/{operation}")
async def manage_volc_credential(credential_id: str, operation: Literal["activate", "enable", "disable", "discard"],
                                 payload: ProjectCredentialAction, request: Request, principal: AdminDependency) -> dict:
    _verify_sensitive(request, principal, payload.current_password.get_secret_value(),
                      payload.totp_code.get_secret_value(), f"volc.{operation}")
    await ProjectCredentials(request.app.state.volcengine).change(
        credential_id, payload.revision, operation, _actor(request, principal))
    return {"ok": True}


@router.get("/provider/projects")
def provider_projects(request: Request, principal: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(principal)
    return {
        "projects": [
            {
                "name": item["name"],
                "displayName": item.get("displayName") or item["name"],
                **{k: item[k] for k in ("volcProjectName", "volcAccountSuffix", "volcUserName") if k in item},
            }
            for item in request.app.state.database.list_projects()
        ]
    }


@router.get("/provider/channels")
def list_provider_channels(
    request: Request,
    _: AdminDependency,
    project_name: str | None = Query(default=None, alias="projectName", max_length=64),
) -> dict:
    return {"channels": request.app.state.provider_relay.list_channels(project_name)}


@router.post("/provider/channels", status_code=status.HTTP_201_CREATED)
def create_provider_channel(
    payload: AdminProviderChannelCreate,
    request: Request,
    principal: AdminDependency,
) -> dict:
    _verify_sensitive(
        request, principal, payload.current_password, payload.totp_code, "provider.channel.create"
    )
    channel = request.app.state.provider_relay.create_channel(
        project_name=payload.project_name,
        name=payload.name,
        provider=payload.provider,
        config=payload.config,
        secret=payload.secret,
        actor_id=principal.id,
        max_qps=payload.max_qps,
        max_concurrency=payload.max_concurrency,
    )
    _audit(
        request,
        principal,
        "provider.channel.create",
        "provider_channel",
        channel["id"],
        after={
            "projectName": channel["projectName"],
            "name": channel["name"],
            "provider": channel["provider"],
            "secretHint": channel["secretHint"],
            "maxQps": channel["maxQps"],
            "maxConcurrency": channel["maxConcurrency"],
            **({"endpointModels": sorted(payload.config["arkEndpoints"])} if channel.get("arkEndpointCount") else {}),
        },
    )
    return {"channel": channel}


@router.get("/provider/channels/{channel_id}/ark-endpoints")
def get_ark_endpoints(channel_id: str, request: Request, principal: AdminDependency) -> dict:
    request.app.state.admin_auth.require_super_admin(principal)
    with request.app.state.database.connect() as connection:
        return ark_endpoints.channel_endpoints(connection, channel_id)


@router.put("/provider/channels/{channel_id}/ark-endpoints")
def update_ark_endpoints(
    channel_id: str, payload: AdminArkEndpointsUpdate, request: Request, principal: AdminDependency,
) -> dict:
    action = "provider.channel.ark_endpoints"
    _verify_sensitive(request, principal, payload.current_password.get_secret_value(),
                      payload.totp_code.get_secret_value(), action)
    with request.app.state.database.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        changed = ark_endpoints.replace_endpoints(
            connection, channel_id, payload.project_name, payload.version, payload.endpoints,
        )
        result = ark_endpoints.channel_endpoints(connection, channel_id)
        _audit(request, principal, action, "provider_channel", channel_id, connection=connection,
               before={"version": payload.version},
               after={"version": result["version"], "projectName": payload.project_name,
                      "changedModels": changed, "endpointModels": sorted(payload.endpoints)})
    return result


@router.put("/provider/channels/{channel_id}/capacity")
def update_provider_channel_capacity(
    channel_id: str,
    payload: AdminProviderChannelCapacityUpdate,
    request: Request,
    principal: AdminDependency,
) -> dict:
    _verify_sensitive(
        request, principal, payload.current_password, payload.totp_code, "provider.channel.capacity"
    )
    before = request.app.state.provider_relay.get_channel(channel_id)
    updates = {
        field: getattr(payload, field)
        for field in ("max_qps", "max_concurrency")
        if field in payload.model_fields_set
    }
    channel = request.app.state.provider_relay.update_channel_capacity(channel_id, updates)
    _audit(
        request,
        principal,
        "provider.channel.capacity",
        "provider_channel",
        channel_id,
        before={key: before.get("maxQps" if key == "max_qps" else "maxConcurrency") for key in updates} if before else None,
        after={key: channel["maxQps" if key == "max_qps" else "maxConcurrency"] for key in updates},
    )
    return {"channel": channel}


@router.post("/provider/channels/{channel_id}/test")
async def test_provider_channel(
    channel_id: str, request: Request, principal: AdminDependency
) -> dict:
    request.app.state.admin_auth.require_super_admin(principal)
    result = await request.app.state.provider_relay.test_channel(channel_id)
    _audit(
        request,
        principal,
        "provider.channel.test",
        "provider_channel",
        channel_id,
        after={"status": result["status"], "latencyMs": result["latencyMs"]},
    )
    return {"test": result}


@router.put("/provider/channels/{channel_id}/name")
def rename_provider_channel(
    channel_id: str,
    payload: AdminProviderChannelRename,
    request: Request,
    principal: AdminDependency,
) -> dict:
    request.app.state.admin_auth.require_super_admin(principal)
    before = request.app.state.provider_relay.get_channel(channel_id)
    channel = request.app.state.provider_relay.rename_channel(channel_id, payload.name)
    _audit(
        request,
        principal,
        "provider.channel.rename",
        "provider_channel",
        channel_id,
        before={"name": before.get("name") if before else None},
        after={"name": channel["name"]},
    )
    return {"channel": channel}


@router.post("/provider/channels/{channel_id}/rotate-key")
def rotate_provider_channel_key(
    channel_id: str,
    payload: AdminProviderSecretRotate,
    request: Request,
    principal: AdminDependency,
) -> dict:
    _verify_sensitive(
        request, principal, payload.current_password, payload.totp_code, "provider.channel.rotate"
    )
    before = request.app.state.provider_relay.get_channel(channel_id)
    channel = request.app.state.provider_relay.rotate_channel_secret(
        channel_id, payload.secret, principal.id
    )
    _audit(
        request,
        principal,
        "provider.channel.rotate",
        "provider_channel",
        channel_id,
        before={"secretHint": before.get("secretHint") if before else None},
        after={"secretHint": channel["secretHint"]},
    )
    return {"channel": channel}


@router.put("/provider/channels/{channel_id}/status")
def update_provider_channel_status(
    channel_id: str,
    payload: AdminProviderStatusUpdate,
    request: Request,
    principal: AdminDependency,
) -> dict:
    _verify_sensitive(
        request, principal, payload.current_password, payload.totp_code, "provider.channel.status"
    )
    before = request.app.state.provider_relay.get_channel(channel_id)
    channel = request.app.state.provider_relay.set_channel_status(channel_id, payload.enabled)
    _audit(
        request,
        principal,
        "provider.channel.status",
        "provider_channel",
        channel_id,
        before={"status": before.get("status") if before else None},
        after={"status": channel["status"]},
    )
    return {"channel": channel}


@router.delete("/provider/channels/{channel_id}")
def delete_provider_channel(
    channel_id: str,
    payload: AdminProviderDelete,
    request: Request,
    principal: AdminDependency,
) -> dict:
    _verify_sensitive(
        request, principal, payload.current_password, payload.totp_code, "provider.channel.delete"
    )
    before = request.app.state.provider_relay.get_channel(channel_id)
    request.app.state.provider_relay.delete_channel(channel_id)
    _audit(
        request,
        principal,
        "provider.channel.delete",
        "provider_channel",
        channel_id,
        before={
            "name": before.get("name") if before else None,
            "provider": before.get("provider") if before else None,
            "secretHint": before.get("secretHint") if before else None,
        },
        after={"deleted": True},
    )
    return {"deleted": True, "channelId": channel_id}


@router.get("/model/catalog")
def model_catalog(request: Request, _: AdminDependency) -> dict:
    return {"models": request.app.state.provider_relay.catalog()}


@router.get("/project/{project_name}/models")
def project_models(
    project_name: str, request: Request, _: BusinessAdminDependency
) -> dict:
    return {
        "projectName": project_name,
        "models": _with_metering(request, request.app.state.provider_relay.project_models(project_name)),
    }


@router.get("/project/{project_name}/models/preview")
def preview_project_models(
    project_name: str, request: Request, _: BusinessAdminDependency,
    key_id: str | None = Query(default=None, alias="keyId", min_length=1, max_length=128),
) -> dict:
    """Read only the public catalog, without using a customer token or consuming quota."""
    database = request.app.state.database
    canonical = database.resolve_project_name(project_name)
    if canonical is None:
        raise ApiError("项目不存在", 404, "project_not_found")
    if key_id is not None:
        with database.connect() as connection:
            key = connection.execute(
                """
                SELECT 1 FROM api_keys k
                LEFT JOIN api_key_access policy ON policy.key_id=k.id
                LEFT JOIN toc_account_profiles a ON a.id=k.toc_account_id
                WHERE k.id=? AND k.project_name=? AND k.status='active'
                  AND (k.toc_account_id IS NULL OR
                       (a.status='active' AND a.identity_at IS NOT NULL))
                  AND (policy.operator_expiry IS NULL OR policy.operator_expiry>unixepoch())
                  AND (policy.owner_expiry IS NULL OR policy.owner_expiry>unixepoch())
                """, (key_id, canonical),
            ).fetchone()
        if key is None:
            raise ApiError("当前项目没有此可用业务 Key，请重新选择", 404, "preview_key_unavailable")
    # Older consoles can still ask about a Key's validity, but it never scopes the catalog.
    return {"projectName": canonical, "models": request.app.state.provider_relay.available_models(canonical)}


@router.put("/project/{project_name}/models")
def update_project_models(
    project_name: str,
    payload: ProjectModelsUpdate,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    bindings = [item.model_dump(by_alias=True) for item in payload.bindings]
    models = request.app.state.provider_relay.set_project_models(
        project_name, bindings, principal.id
    )
    _audit(
        request,
        principal,
        "project.models.update",
        "project",
        project_name,
        after={"models": [item["model"] for item in models if item["enabled"]]},
    )
    return {"projectName": project_name, "models": _with_metering(request, models)}


@router.put("/project/{project_name}/models/{model_alias}/channels")
def update_model_channels(
    project_name: str, model_alias: str, request: Request, principal: BusinessAdminDependency,
    raw: dict = Body(...),
) -> dict:
    legacy_primary_fields = {"primary", "isPrimary", "is_primary", "primaryChannel", "primary_channel"}
    channel_items = raw.get("channels") if isinstance(raw, dict) else None
    if (
        isinstance(raw, dict) and legacy_primary_fields.intersection(raw)
    ) or (
        isinstance(channel_items, list)
        and any(isinstance(item, dict) and legacy_primary_fields.intersection(item) for item in channel_items)
    ):
        raise ApiError("固定主渠道已移除，请升级客户端后仅提交渠道及权重", 409, "channel_group_update_required")
    try:
        payload = ProjectModelChannelsUpdate.model_validate(raw)
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error
    model = request.app.state.provider_relay.set_model_channel_group(
        project_name, model_alias, [item.model_dump(by_alias=True) for item in payload.channels],
        payload.enabled, payload.version, principal.id, payload.routing_mode,
    )
    _audit(request, principal, "project.model.channels.update", "project", project_name,
           after={"model": model_alias, "enabled": model["enabled"], "routingMode": model["routingMode"], "channels": model["channels"]})
    return {"projectName": project_name, "model": _with_metering(request, [model])[0]}


@router.get("/inference/usage")
def inference_usage(
    request: Request,
    _: BusinessAdminDependency,
    project_name: str | None = Query(default=None, alias="projectName"),
    key_id: str | None = Query(default=None, alias="keyId"),
    model: str | None = Query(default=None),
    provider: str | None = Query(default=None, pattern="^(openai|linkcredit|linkcredit_us|deepseek|maxmodel|modeltop|volcengine_ark|byteplus_modelark|volcengine_speech|aliyun_bailian|minimax|vega)$"),
    start: str | None = Query(default=None, max_length=40),
    end: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict:
    return {
        "usage": request.app.state.provider_relay.usage(
            project_name=project_name,
            key_id=key_id,
            model=model,
            provider=provider,
            start=start,
            end=end,
            limit=limit,
        )
    }


@router.get("/inference/channel-stats")
def inference_channel_stats(
    request: Request,
    _: BusinessAdminDependency,
    project_name: str | None = Query(default=None, alias="projectName", max_length=64),
    key_id: str | None = Query(default=None, alias="keyId", max_length=64),
    model: str | None = Query(default=None, max_length=128),
    provider: str | None = Query(default=None, pattern="^(openai|linkcredit|linkcredit_us|deepseek|maxmodel|modeltop|volcengine_ark|byteplus_modelark|volcengine_speech|aliyun_bailian|minimax|vega)$"),
    start: str | None = Query(default=None, max_length=40),
    end: str | None = Query(default=None, max_length=40),
) -> dict:
    return {
        "stats": request.app.state.provider_relay.channel_request_stats(
            project_name=project_name,
            key_id=key_id,
            model=model,
            provider=provider,
            start=start,
            end=end,
        )
    }


@router.get("/inference/tasks")
def inference_tasks(
    request: Request,
    _: BusinessAdminDependency,
    project_name: str | None = Query(default=None, alias="projectName"),
    key_id: str | None = Query(default=None, alias="keyId"),
    model: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict:
    return {
        "tasks": request.app.state.provider_relay.tasks(
            project_name=project_name, key_id=key_id, model=model, limit=limit
        )
    }
