from typing import Annotated, Any

from fastapi import APIRouter, Body, Header, Request
from fastapi.responses import JSONResponse, Response

from ..ark_video_safety import ARK_VIDEO_MODELS, resolve_source, validate_identifier
from ..errors import ApiError
from ..video_access import require_access
from ..security import ModelPrincipalDependency, acquire_model_quota
from ..toc_requests import failed_request_outcome, reserve_toc_request


router = APIRouter(prefix="/api/v3", include_in_schema=False, tags=["火山方舟兼容视频中转"])

ARK_VIDEO_FIELDS = {
    "model",
    "content",
    "duration",
    "frames",
    "resolution",
    "ratio",
    "generate_audio",
    "draft",
    "seed",
    "camera_fixed",
    "watermark",
    "return_last_frame",
    "service_tier",
    "execution_expires_after",
    "safety_identifier",
    "task_type",
    "omni_reference_task_type",
    "output_format",
    "vega",
}
FORBIDDEN_ROUTE_FIELDS = {
    "provider",
    "channel",
    "channel_id",
    "base_url",
    "api_key",
    "project",
    "project_name",
}


def _video_payload(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ApiError("请求体必须是JSON对象", 422, "invalid_request_body")
    forbidden = sorted(FORBIDDEN_ROUTE_FIELDS & set(value))
    if forbidden:
        raise ApiError(
            "请求不能指定供应商、渠道、项目或Base URL",
            422,
            "route_override_forbidden",
            details={"fields": forbidden},
        )
    unknown = sorted(set(value) - ARK_VIDEO_FIELDS)
    if unknown:
        raise ApiError(
            "视频请求包含火山兼容接口不支持的字段",
            422,
            "video_parameter_unsupported",
            details={"fields": unknown},
        )
    model = value.get("model")
    if not isinstance(model, str) or not model.strip() or len(model) > 128:
        raise ApiError("model不能为空", 422, "model_required")
    return dict(value)


def _idempotency_key(value: str | None) -> str | None:
    if value is not None and not 1 <= len(value) <= 128:
        raise ApiError("Idempotency-Key长度无效", 422, "idempotency_key_invalid")
    return value


@router.post("/contents/generations/tasks")
async def create_video_task(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[Any, Body()],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    require_access(request, principal)
    payload = _video_payload(raw)
    alias = str(payload["model"]).strip()
    request.state.requested_alias = alias
    normalized_key = _idempotency_key(idempotency_key)
    # Reject bad identifiers before wallet reservations, rate limits and task creation.
    domestic = alias in ARK_VIDEO_MODELS
    validate_identifier(payload, required=domestic and principal.ark_video_safety_required)
    if domestic and principal.ark_video_source_ip and "safety_identifier" not in payload:
        # Include rate-limit failures and idempotent replays in the source log.
        request.state.ark_video_source = resolve_source(principal, payload).log_metadata()
    reservation = await reserve_toc_request(
        request, principal, alias=alias, operation="video", payload=payload,
        idempotency_key=normalized_key,
    )
    payload = reservation["payload"]
    reservation_id = reservation["reservationId"]
    try:
        data = await request.app.state.provider_relay.create_ark_video(
            principal,
            alias,
            payload,
            normalized_key,
            acquire_quota=lambda: acquire_model_quota(request, principal),
            request_state=request.scope['state'],
        )
    except BaseException as error:
        # A rate-limited replay cannot reject the original submission.
        if reservation["replay"]:
            raise
        task_id = request.app.state.toc_wallet.find_task_id(principal.id, "video", normalized_key)
        if not task_id and isinstance(getattr(error, "details", None), dict):
            task_id = error.details.get("taskId")
        request.app.state.toc_wallet.finish_request(
            reservation_id,
            outcome=failed_request_outcome(error),
            task_id=task_id,
        )
        raise
    request.app.state.toc_wallet.attach_task(reservation_id, str(data["id"]))
    request.state.video_task_id = data["id"]
    if getattr(request.state, "created_model_task_id", None) == data["id"]:
        request.app.state.key_risk.prompts.capture(request.state.request_id, "video", payload)
    metadata = data.get("metadata")
    if isinstance(metadata, dict) and metadata.get("draft_task_id"):
        # Verified local reference, including when replaying an idempotent task.
        request.state.draft_task_id = metadata["draft_task_id"]
    return JSONResponse(content={"id": data["id"]})


@router.get("/contents/generations/tasks/{task_id}")
async def get_video_task(task_id: str, request: Request, principal: ModelPrincipalDependency):
    require_access(request, principal)
    task = request.app.state.provider_relay.get_local_task(principal, task_id)
    if task['operation'] != 'video':
        raise ApiError('视频任务不存在', 404, 'video_task_not_found')
    request.app.state.model_rate.check(principal, task['model_alias'], 'query', existing_task=True, request_state=request.scope['state'])
    await acquire_model_quota(request, principal)
    data = await request.app.state.provider_relay.refresh_ark_video(principal, task_id)
    request.app.state.toc_wallet.settle_task(task_id)
    return data


@router.delete("/contents/generations/tasks/{task_id}")
async def delete_video_task(task_id: str, request: Request, principal: ModelPrincipalDependency):
    require_access(request, principal)
    task = request.app.state.provider_relay.get_local_task(principal, task_id)
    if task['operation'] != 'video':
        raise ApiError('视频任务不存在', 404, 'video_task_not_found')
    request.app.state.model_rate.check(principal, task['model_alias'], 'cancel', existing_task=True, request_state=request.scope['state'])
    await acquire_model_quota(request, principal)
    await request.app.state.provider_relay.cancel_ark_video(principal, task_id)
    request.app.state.toc_wallet.settle_task(task_id)
    return Response(status_code=204)
