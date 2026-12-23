import csv
import io
import re
import sqlite3
from datetime import datetime, timezone
from typing import Iterator

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import StreamingResponse

from ..admin_auth import AdminPrincipal
from ..ark_video_safety import source_hash
from ..database import Database
from ..errors import ApiError
from ..network_policy import require_business_ip_policy
from ..project_credentials import ProjectCredentials
from ..schemas import (
    ApiKeyBindProject,
    ApiKeyCreate,
    ApiKeyDelete,
    ApiKeyDisable,
    ApiKeyEnable,
    ApiKeyQuotaUpdate,
    ProjectArkVideoSafetyUpdate,
    ProjectCreate,
    ProjectDelete,
    ProjectMigrate,
    ProjectQuotaUpdate,
    QuotaEventAck,
    VideoSourceLookup,
)
from ..security import BusinessAdminDependency as AdminDependency, generate_api_key, generate_key_id, hash_api_key


router = APIRouter(prefix="/api/internal", tags=["内部控制台"])


def database(request: Request) -> Database:
    return request.app.state.database


def actor_info(request: Request, admin: AdminPrincipal) -> dict:
    return dict(actor=admin.username, actor_id=admin.id, source_ip=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"))


def audit_action(
    request: Request,
    admin: AdminPrincipal,
    action: str,
    target_type: str,
    target_id: str,
    *,
    before: dict | None = None,
    after: dict | None = None,
    connection: sqlite3.Connection | None = None,
) -> None:
    database(request).write_admin_audit(
        **actor_info(request, admin),
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=before,
        after=after,
        connection=connection,
    )


@router.get("/project/list")
def list_projects(request: Request, _: AdminDependency) -> dict:
    projects = database(request).list_projects()
    shared = request.app.state.settings.toc_shared_project_name.strip().casefold()
    for project in projects:
        project["arkVideoSafetyRequired"] = True
        if shared and project["name"].casefold() == shared:
            project["isPersonalWorkspace"] = True
    return {"projects": projects, "dedicatedCredentials": bool(request.app.state.settings.volcengine_project_encryption_key)}


@router.get("/project/sources")
def project_sources(request: Request, _: AdminDependency) -> dict:
    credentials = ProjectCredentials(request.app.state.volcengine)
    return {"required": credentials.required(), "sources": credentials.list_credentials(admin=False)}


@router.post("/project/migrate")
async def migrate_project(payload: ProjectMigrate, request: Request, admin: AdminDependency) -> dict:
    actor = actor_info(request, admin)
    request.app.state.admin_auth.verify_current_password(
        admin, payload.current_password.get_secret_value(), actor["source_ip"], actor["user_agent"], "project.migrate"
    )
    project = await ProjectCredentials(request.app.state.volcengine).bind(
        payload.credential_id, payload.revision, actor, migrate=payload.name,
    )
    return {"project": project}


@router.post("/project/create", status_code=status.HTTP_201_CREATED)
async def create_project(payload: ProjectCreate, request: Request, admin: AdminDependency) -> dict:
    db = database(request)
    credentials = ProjectCredentials(request.app.state.volcengine)
    if payload.credential_id and payload.revision:
        project = await credentials.bind(
            payload.credential_id, payload.revision, actor_info(request, admin),
            display=payload.display_name, description=payload.description.strip(),
        )
        return {"project": project}
    if not payload.name or credentials.required():
        raise ApiError("请选择已核验的火山项目专属凭证", 422, "volc_credential_required")
    if db.resolve_project_name(payload.name) is not None:
        raise ApiError("项目标识已存在", 409, "project_exists")

    volcengine_project = await request.app.state.volcengine.get_project(payload.name)
    if volcengine_project is None:
        raise ApiError(
            "火山引擎中不存在该 ProjectName，请先在火山控制台创建项目",
            422,
            "volcengine_project_not_found",
        )
    if volcengine_project["ProjectName"] != payload.name:
        raise ApiError(
            "ProjectName 必须与火山引擎中的名称完全一致（区分大小写）",
            422,
            "volcengine_project_name_mismatch",
            details={"volcengineProjectName": volcengine_project["ProjectName"]},
        )

    display_name = (payload.display_name or payload.name).strip()
    try:
        project = db.create_project(payload.name, display_name, payload.description.strip())
    except sqlite3.IntegrityError as error:
        raise ApiError("项目标识已存在", 409, "project_exists") from error
    audit_action(request, admin, "project.create", "project", payload.name, after=project)
    return {"project": project}


@router.put("/project/ark-video-safety")
def update_ark_video_safety(
    payload: ProjectArkVideoSafetyUpdate, request: Request, admin: AdminDependency,
) -> dict:
    if not payload.required:
        raise ApiError("所有模型均要求用户标识，无法关闭", 422, "safety_identifier_required")
    with database(request).connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        project = connection.execute(
            "SELECT name,ark_video_safety_required FROM projects WHERE name=? COLLATE NOCASE",
            (payload.project_name,),
        ).fetchone()
        if project is None:
            raise ApiError("项目不存在", 404, "project_not_found")
        name = project["name"]
        previous = bool(project["ark_video_safety_required"])
        if previous != payload.required:
            connection.execute(
                "UPDATE projects SET ark_video_safety_required=? WHERE name=?", (payload.required, name),
            )
            audit_action(
                request, admin, "project.ark_video_safety", "project", name,
                before={"arkVideoSafetyRequired": previous}, after={"arkVideoSafetyRequired": payload.required},
                connection=connection,
            )
    return {"projectName": name, "arkVideoSafetyRequired": payload.required}


@router.delete("/project/delete")
def delete_project(payload: ProjectDelete, request: Request, admin: AdminDependency) -> dict:
    result = database(request).delete_project(payload.name, actor=actor_info(request, admin))
    if result is None:
        raise ApiError("项目不存在", 404, "project_not_found")
    if result["keyCount"]:
        raise ApiError(
            "项目仍有关联 API Key，请先迁移或删除全部 Key",
            409,
            "project_has_api_keys",
            details={"keyCount": result["keyCount"], "assetCount": result["assetCount"]},
        )
    if result["assetCount"]:
        raise ApiError(
            "项目仍有未删除素材，请先完成素材删除和 TOS 清理",
            409,
            "project_has_assets",
            details={"keyCount": 0, "assetCount": result["assetCount"]},
        )
    if result.get("channelCount"):
        raise ApiError(
            "项目仍有供应商渠道，请先删除全部渠道",
            409,
            "project_has_provider_channels",
            details={"channelCount": result["channelCount"]},
        )
    if result.get("billingCount"):
        raise ApiError(
            "项目已有计费账单历史，为保证财务记录不能删除",
            409,
            "project_has_billing_history",
            details={"billingCount": result["billingCount"]},
        )
    if result.get("historyCount"):
        raise ApiError(
            "项目已有业务调用历史，为保证日志归属不能删除",
            409,
            "project_has_call_history",
            details={"historyCount": result["historyCount"]},
        )
    audit_action(
        request, admin, "project.delete", "project", result["projectName"],
        before={"projectName": result["projectName"]}, after={"deleted": True},
    )
    return {"deleted": True, "projectName": result["projectName"]}


@router.get("/apikey/list")
def list_api_keys(request: Request, _: AdminDependency) -> dict:
    return {"apiKeys": database(request).list_api_keys()}


@router.post("/apikey/create", status_code=status.HTTP_201_CREATED)
def create_api_key(payload: ApiKeyCreate, request: Request, admin: AdminDependency) -> dict:
    db = database(request)
    require_business_ip_policy(payload.allowed_ips, payload.confirm_unrestricted)
    request.app.state.admin_auth.verify_current_password(
        admin, payload.current_password.get_secret_value(), request.client.host if request.client else None,
        request.headers.get("user-agent"), "apikey.create",
    )
    secret = generate_api_key()
    key_id = generate_key_id()
    prefix = f"{secret[:16]}…"
    with db.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        project = connection.execute(
            "SELECT name FROM projects WHERE name=? COLLATE NOCASE", (payload.project_name,),
        ).fetchone()
        if project is None:
            raise ApiError("项目不存在，请先创建并绑定真实的火山 ProjectName", 404, "project_not_found")
        project_name = project["name"]
        toc_shared_project = request.app.state.settings.toc_shared_project_name.strip()
        if toc_shared_project and project_name.casefold() == toc_shared_project.casefold():
            raise ApiError("该项目专供 ToC 账户共享使用，不能签发 ToB Key", 409, "toc_shared_project_reserved")
        db.check_project_ready(connection, project_name)
        db.insert_api_key(connection, key_id, payload.name.strip(), prefix, hash_api_key(secret),
                          project_name, payload.customer_ref)
        connection.execute(
            "INSERT INTO api_key_access(key_id,operator_networks) VALUES (?,?)",
            (key_id, ",".join(payload.allowed_ips)),
        )
        audit_action(
            request, admin, "apikey.create", "api_key", key_id, connection=connection,
            after={"name": payload.name.strip(), "projectName": project_name, "status": "active",
                   "customerRef": payload.customer_ref, "allowedIps": payload.allowed_ips,
                   "confirmUnrestricted": payload.confirm_unrestricted},
        )
    return {
        "apiKey": {
            "id": key_id,
            "name": payload.name.strip(),
            "keyPrefix": prefix,
            "projectName": project_name,
            "customerRef": payload.customer_ref,
            "hasIpLimits": bool(payload.allowed_ips),
            "status": "active",
        },
        "secret": secret,
    }


@router.put("/apikey/disable")
def disable_api_key(payload: ApiKeyDisable, request: Request, admin: AdminDependency) -> dict:
    if not database(request).disable_api_key(payload.key_id):
        raise ApiError("API Key 不存在或已禁用", 404, "api_key_not_found")
    audit_action(
        request, admin, "apikey.disable", "api_key", payload.key_id,
        before={"status": "active"}, after={"status": "disabled"},
    )
    return {"disabled": True}


@router.put("/apikey/enable")
def enable_api_key(payload: ApiKeyEnable, request: Request, admin: AdminDependency) -> dict:
    result = database(request).enable_api_key(payload.key_id)
    if result is None:
        raise ApiError("API Key 不存在", 404, "api_key_not_found")
    if result == "active":
        raise ApiError("API Key 已经处于启用状态", 409, "api_key_already_active")
    audit_action(
        request, admin, "apikey.enable", "api_key", payload.key_id,
        before={"status": "disabled"}, after={"status": "active"},
    )
    return {"enabled": True, "keyId": payload.key_id}


@router.delete("/apikey/delete")
def delete_api_key(payload: ApiKeyDelete, request: Request, admin: AdminDependency) -> dict:
    result = database(request).delete_api_key(payload.key_id)
    if result is None:
        raise ApiError("API Key 不存在", 404, "api_key_not_found")
    if result == "active":
        raise ApiError("只有已禁用的 API Key 才能删除", 409, "api_key_must_be_disabled")
    audit_action(
        request, admin, "apikey.delete", "api_key", payload.key_id,
        before={"status": "disabled"}, after={"deleted": True},
    )
    return {"deleted": True, "keyId": payload.key_id}


@router.post("/apikey/bind-project")
def bind_api_key_project(payload: ApiKeyBindProject, request: Request, admin: AdminDependency) -> dict:
    db = database(request)
    project_name = db.resolve_project_name(payload.project_name)
    if project_name is None:
        raise ApiError("项目不存在，请先创建并绑定真实的火山 ProjectName", 404, "project_not_found")
    if project_name.casefold() == request.app.state.settings.toc_shared_project_name.strip().casefold():
        raise ApiError("该项目专供个人工作台使用", 409, "toc_shared_project_reserved")
    if not db.bind_api_key_project(payload.key_id, project_name):
        raise ApiError("API Key 不存在", 404, "api_key_not_found")
    audit_action(
        request, admin, "apikey.bind_project", "api_key", payload.key_id,
        after={"projectName": project_name},
    )
    return {"bound": True, "keyId": payload.key_id, "projectName": project_name}


@router.get("/overview")
def overview(request: Request, _: AdminDependency) -> dict:
    return database(request).overview()


def _utc_sql_timestamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    aware = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return aware.replace(tzinfo=None).isoformat(sep=" ", timespec="seconds")


_CALL_LOG_EXPORT_COLUMNS = (
    ("日志 ID", "id"),
    ("时间", "createdAt"),
    ("项目", "projectName"),
    ("调用归属", "subject"),
    ("Key ID", "apiKeyId"),
    ("Key 版本", "keyGeneration"),
    ("业务 Key 名称", "apiKeyName"),
    ("业务 Key 掩码", "apiKeyPrefix"),
    ("请求 ID", "requestId"),
    ("方法", "method"),
    ("接口", "routeTemplate"),
    ("操作", "action"),
    ("模型", "modelAlias"),
    ("模型调用", "isModelCall"),
    ("输入 Token", "inputTokens"),
    ("输出 Token", "outputTokens"),
    ("总 Token", "totalTokens"),
    ("视频秒数", "videoSeconds"),
    ("状态码", "statusCode"),
    ("成功", "success"),
    ("耗时（毫秒）", "durationMs"),
    ("返回字节数", "responseBytes"),
    ("来源 IP", "sourceIp"),
    ("客户端类型", "userAgent"),
    ("请求元数据", "requestParamsJson"),
    ("响应元数据", "responseSummaryJson"),
    ("错误代码", "errorCode"),
    ("错误信息", "errorMessage"),
)


def _csv_safe(value: object) -> str:
    text = "" if value is None else str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return f"'{text}"
    return text


def _call_log_csv(db: Database, api_key_id: str) -> Iterator[str]:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)

    def encoded_row(values: list[object]) -> str:
        stream.seek(0)
        stream.truncate(0)
        writer.writerow([_csv_safe(value) for value in values])
        return stream.getvalue()

    yield "\ufeff"
    yield encoded_row([title for title, _ in _CALL_LOG_EXPORT_COLUMNS])
    for item in db.iter_api_call_logs_export(api_key_id):
        yield encoded_row([item.get(field) for _, field in _CALL_LOG_EXPORT_COLUMNS])


@router.get("/call-logs/export.csv")
def export_call_logs(
    request: Request,
    admin: AdminDependency,
    api_key_id: str = Query(alias="apiKeyId", min_length=1, max_length=128),
) -> StreamingResponse:
    db = database(request)
    if db.get_api_key_log_identity(api_key_id) is None:
        raise ApiError("API Key 不存在", 404, "api_key_not_found")
    audit_action(request, admin, "apikey.logs_export", "api_key", api_key_id, after={"days": 30})
    return StreamingResponse(
        _call_log_csv(db, api_key_id),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="api-call-logs-last-30-days.csv"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/video-attribution")
def trace_video(request: Request, query: VideoSourceLookup, _: AdminDependency) -> dict:
    # The full upstream identifier belongs in a POST body, never in the URL
    # or stored task metadata. A retry must point to the original submission.
    value = query.value.get_secret_value()
    if re.fullmatch(r"vid_[a-f0-9]{32}", value):
        clause, args = "t.id=?", (value,)
    elif re.fullmatch(r"req_[a-f0-9]{32}", value):
        clause = """t.id=(SELECT json_extract(request_params_json,'$.videoTaskId')
                          FROM request_logs WHERE request_id=? AND action='create_video_task'
                            AND log_type='http' AND created_at>=datetime('now','-30 days')
                            AND json_valid(request_params_json))"""
        args = (value,)
    elif re.fullmatch(r"av_[a-f0-9]{16}", value):
        prefix = value[3:]
        clause, args = "a.source_hash BETWEEN ? AND ?", (prefix + "0" * 48, prefix + "f" * 48)
    elif re.fullmatch(r"[0-9a-f]{64}", value):
        clause, args = "a.source_hash=?", (source_hash(value),)
    else:
        raise ApiError("请输入视频任务 ID、请求 ID、来源指纹或上游的 64 位标识", 422, "invalid_video_lookup")
    with database(request).connect() as db:
        rows = db.execute(
            f"""SELECT t.id AS taskId,t.created_at AS createdAt,t.project_name AS projectName,
                       k.name AS keyName,t.api_key_id AS keyId,t.model_alias AS model,
                       a.customer_ref AS customerRef,a.source_ip AS sourceIp,a.ip_label AS ipLabel,
                       a.source_kind AS kind,'av_'||substr(a.source_hash,1,16) AS fingerprint
                FROM inference_tasks t JOIN api_keys k ON k.id=t.api_key_id
                LEFT JOIN ark_video_task_sources a ON a.task_id=t.id
                WHERE t.operation='video' AND {clause} ORDER BY t.created_at DESC,t.id DESC LIMIT 21""", args,
        ).fetchall()
    return {"items": [dict(row) for row in rows[:20]], "hasMore": len(rows) > 20}


@router.get("/call-logs")
def list_call_logs(
    request: Request,
    _: AdminDependency,
    project_name: str | None = Query(default=None, alias="projectName", min_length=2, max_length=128),
    api_key_id: str | None = Query(default=None, alias="apiKeyId", min_length=1, max_length=128),
    search: str | None = Query(default=None, min_length=1, max_length=128),
    model: str | None = Query(default=None, min_length=1, max_length=128),
    success: bool | None = Query(default=None),
    created_from: datetime | None = Query(default=None, alias="from"),
    created_to: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict:
    return database(request).list_api_call_logs(
        project_name=project_name,
        api_key_id=api_key_id,
        search=search,
        model_alias=model,
        success=success,
        created_from=_utc_sql_timestamp(created_from),
        created_to=_utc_sql_timestamp(created_to),
        limit=limit,
        offset=offset,
    )


@router.get("/project/quota")
def get_project_quota(
    request: Request,
    _: AdminDependency,
    project_name: str = Query(alias="projectName", min_length=2),
) -> dict:
    return {"quota": request.app.state.quota.project_quota(project_name)}


@router.put("/project/quota")
def update_project_quota(payload: ProjectQuotaUpdate, request: Request, admin: AdminDependency) -> dict:
    source_ip = request.client.host if request.client else None
    return {"quota": request.app.state.quota.set_project_quota(
        payload.model_dump(exclude=set() if "tpm" in payload.model_fields_set else {"tpm"}), source_ip, actor_id=admin.id, actor=admin.username,
        user_agent=request.headers.get("user-agent"),
    )}


@router.get("/apikey/quota")
def get_api_key_quota(
    request: Request,
    _: AdminDependency,
    key_id: str = Query(alias="keyId", min_length=1),
) -> dict:
    return {"quota": request.app.state.quota.key_quota(key_id)}


@router.put("/apikey/quota")
def update_api_key_quota(payload: ApiKeyQuotaUpdate, request: Request, admin: AdminDependency) -> dict:
    source_ip = request.client.host if request.client else None
    return {"quota": request.app.state.quota.set_key_quota(
        payload.model_dump(exclude=set() if "tpm" in payload.model_fields_set else {"tpm"}), source_ip, actor_id=admin.id, actor=admin.username,
        user_agent=request.headers.get("user-agent"),
    )}


@router.get("/quota/usage")
def get_quota_usage(
    request: Request,
    _: AdminDependency,
    project_name: str = Query(alias="projectName", min_length=2),
) -> dict:
    return request.app.state.quota.usage(project_name)


@router.get("/quota/events")
def list_quota_events(
    request: Request,
    _: AdminDependency,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    return {"events": request.app.state.quota.events(limit)}


@router.get("/quota/audits")
def list_quota_audits(
    request: Request,
    _: AdminDependency,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    return {"audits": request.app.state.quota.audits(limit)}


@router.post("/quota/event/ack")
def acknowledge_quota_event(payload: QuotaEventAck, request: Request, admin: AdminDependency) -> dict:
    if not request.app.state.quota.acknowledge(payload.event_id):
        raise ApiError("额度事件不存在或已确认", 404, "quota_event_not_found")
    audit_action(
        request, admin, "quota.event.acknowledge", "quota_event", str(payload.event_id),
        after={"acknowledged": True},
    )
    return {"acknowledged": True, "eventId": payload.event_id}
