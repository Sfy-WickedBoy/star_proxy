from dataclasses import replace
from typing import Annotated, Any
from contextlib import contextmanager
import asyncio
import json

from fastapi import APIRouter, Body, Header, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool

from ..ark_video_safety import resolve_source, source_hash, validate_identifier
from ..errors import ApiError
from .. import ark_audio, seedream
from ..ark_video_safety import ARK_VIDEO_MODELS
from ..video_access import key_allowed, visible
from ..security import PrincipalDependency, ModelPrincipalDependency, acquire_model_quota
from ..toc_requests import failed_request_outcome, reserve_toc_request
from ..platform_media_fetch import MediaFetchError, open_media_stream


router = APIRouter(prefix="/v1", tags=["OpenAI兼容模型中转"])


@router.get("/media/{token}", name="platform_media")
async def platform_media(token: str, request: Request):
    """Serve only an encrypted, short-lived media resource registered by a successful model result."""
    resource = request.app.state.provider_relay.media_resources.resolve(token)
    try:
        stream = await run_in_threadpool(
            open_media_stream,
            resource["url"],
            allowed_hosts=resource["allowed_hosts"],
            timeout_seconds=180,
        )
    except MediaFetchError as error:
        raise ApiError("生成媒体暂时不可用", 502, "platform_media_unavailable") from error
    headers = {
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "inline",
        "Accept-Ranges": "none",
    }
    if stream.content_length is not None:
        headers["Content-Length"] = str(stream.content_length)

    def chunks():
        try:
            yield from stream.iter_chunks()
        finally:
            stream.close()

    return StreamingResponse(chunks(), media_type=stream.content_type, headers=headers)

FORBIDDEN_ROUTE_FIELDS = {
    "provider", "channel", "channel_id", "base_url", "api_key", "project", "project_name"
}
IMAGE_FIELDS = {
    "model", "safety_identifier", "prompt", "n", "size", "quality", "style", "response_format", "user",
    "background", "moderation", "output_compression", "output_format", "image", "stream",
    "sequential_image_generation", "sequential_image_generation_options", "watermark",
    "optimize_prompt_options", "tools", "guidance_scale", "seed",
}
CHAT_FIELDS = {
    "model", "safety_identifier", "messages", "stream", "stream_options", "frequency_penalty", "function_call",
    "functions", "logit_bias", "logprobs", "top_logprobs", "max_completion_tokens",
    "max_tokens", "n", "parallel_tool_calls", "presence_penalty", "reasoning_effort",
    "response_format", "seed", "service_tier", "stop", "store", "temperature",
    "tool_choice", "tools", "top_p", "user", "metadata", "thinking_enabled", "reasoning_split",
}
RESPONSE_FIELDS = {
    "model", "input", "stream", "background", "conversation", "include", "instructions",
    "max_output_tokens", "max_tool_calls", "metadata", "parallel_tool_calls",
    "previous_response_id", "prompt", "reasoning", "safety_identifier", "service_tier",
    "store", "stream_options", "temperature", "text", "tool_choice", "tools",
    "top_logprobs", "top_p", "truncation", "user",
}
EMBEDDING_FIELDS = {
    "model", "safety_identifier", "input", "encoding_format", "dimensions", "user", "instructions",
    "sparse_embedding",
}
MULTIMODAL_EMBEDDING_FIELDS = {
    "model", "safety_identifier", "input", "encoding_format", "dimensions", "instructions",
}
SPEECH_FIELDS = {"model", "safety_identifier", "input", "voice", "response_format", "speed", "sample_rate"}
TRANSCRIPTION_FIELDS = {"model", "safety_identifier", "url", "language", "enable_speaker_info"}
AUDIO_GENERATION_FIELDS = {
    "model", "safety_identifier", "prompt", "speaker", "audio_url", "audio_data", "image_url", "image_data",
    "duration", "format",
}


def _payload(value: Any, request: Request, principal):
    if not isinstance(value, dict):
        raise ApiError("请求体必须是JSON对象", 422, "invalid_request_body")
    validate_identifier(value, required=True)
    source = resolve_source(principal, value)
    request.state.ark_video_source = source.log_metadata()
    candidate = value.get("model")
    if isinstance(candidate, str) and len(candidate) <= 128:
        # The logger only accepts aliases present in the local catalog.
        request.state.requested_alias = candidate.strip()
    forbidden = sorted(FORBIDDEN_ROUTE_FIELDS & set(value))
    if forbidden:
        raise ApiError(
            "请求不能指定供应商、渠道、项目或Base URL",
            422,
            "route_override_forbidden",
            details={"fields": forbidden},
        )
    model = value.get("model")
    if not isinstance(model, str) or not model.strip() or len(model) > 128:
        raise ApiError("model不能为空", 422, "model_required")
    payload = dict(value)
    # Bind retries to the submitted ID, even when personal risk accounting uses the account.
    identifier = payload.pop("safety_identifier")
    return payload, replace(principal, model_user_hash=source_hash(identifier))


def _check_image_rate(request: Request, principal, alias: str, payload: dict, idempotency_key: str | None) -> str:
    relay = request.app.state.provider_relay
    relay.require_enabled()
    # ToC applies defaults (e.g. size) after rate limiting. The wallet checks
    # the original body and the relay checks the normalized body before replay.
    existing = None
    if idempotency_key:
        if request.app.state.toc_wallet.account_for_key(principal.id) is not None:
            existing = relay._task_by_key(principal, "image", idempotency_key)
        else:
            existing = relay._find_idempotent_task(principal, "image", idempotency_key, payload)
    if existing and existing['project_name'] != principal.project_name:
        raise ApiError('生图任务不存在', 404, 'image_task_not_found')
    if existing:
        request.state.model_task_replayed = True
    return request.app.state.model_rate.check(
        principal, existing['model_alias'] if existing else alias, 'inference', existing_task=bool(existing), request_state=request.scope['state']
    )


@router.get("/models")
def models(request: Request, principal: PrincipalDependency) -> dict:
    available = request.app.state.provider_relay.available_models(principal.project_name)
    items = visible(available, key_allowed(request, principal))
    for model in items:
        if model["modality"] == "video" and model["id"] in ARK_VIDEO_MODELS:
            model["capabilities"]["supportsUserIdentifier"] = True
    return {"object": "list", "data": items}


@router.get("/pricing")
def pricing(
    request: Request,
    principal: PrincipalDependency,
    model: str | None = Query(default=None, min_length=1, max_length=128),
) -> dict:
    available = visible(request.app.state.provider_relay.available_models(principal.project_name), key_allowed(request, principal))
    return request.app.state.billing.public_rates(
        principal.project_name, available, model, personal_wallet=principal.toc_account_id is not None
    )


def _single_turn(payload: dict[str, Any], operation: str) -> bool:
    """Only record conversation shape. No text, identifiers or content hashes."""
    if payload.get("previous_response_id") or payload.get("conversation"):
        return False
    messages = payload.get("messages" if operation == "chat" else "input")
    if isinstance(messages, str):
        return operation != "chat"
    if not isinstance(messages, list) or not messages:
        return False
    users = 0
    for message in messages:
        if not isinstance(message, dict):
            return False
        role = message.get("role")
        if role == "user":
            users += 1
        elif role not in ("system", "developer"):
            return False
    return users == 1


@contextmanager
def _credit(request: Request, principal, alias, operation):
    credit = request.app.state.provider_relay.credit
    hold = credit.reserve_sync(principal, request.state.request_id, alias, operation)
    try:
        yield
    except BaseException as error:
        credit.fail_sync(hold, error)
        raise


async def _text(
    operation: str,
    request: Request,
    principal: PrincipalDependency,
    raw: dict[str, Any],
):
    payload, principal = _payload(raw, request, principal)
    request.state.single_turn = _single_turn(payload, operation)
    allowed = CHAT_FIELDS if operation == "chat" else RESPONSE_FIELDS
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ApiError(
            "文本请求包含不支持的字段",
            422,
            "text_parameter_unsupported",
            details={"fields": unknown},
        )
    if "stream" in payload and not isinstance(payload["stream"], bool):
        raise ApiError("stream必须是布尔值", 422, "stream_parameter_invalid", details={"param": "stream"})
    alias = str(payload["model"]).strip()
    request.app.state.provider_relay.require_enabled()
    alias = request.app.state.model_rate.check(principal, alias, 'inference', request_state=request.scope['state'])
    await acquire_model_quota(request, principal, operation=operation, payload=payload)
    reservation = await reserve_toc_request(
        request, principal, alias=alias, operation=operation, payload=payload,
    )
    payload = reservation["payload"]
    reservation_id = reservation["reservationId"]
    stream = payload.get("stream") is True
    if stream:
        credit = request.app.state.provider_relay.credit
        hold = credit.reserve_sync(principal, request.state.request_id, alias, operation)
        try:
            route = request.app.state.provider_relay.validate_text_operation(
                principal, alias, operation, stream=True, payload=payload, resilient=True
            )
            request.app.state.provider_relay.validate_deepseek_text_payload(route, operation, payload)
        except BaseException as error:
            credit.fail_sync(hold, error)
            request.app.state.toc_wallet.finish_request(
                reservation_id, outcome=failed_request_outcome(error),
            )
            raise
        async def events():
            stream_error: BaseException | None = None
            try:
                async for chunk in request.app.state.provider_relay.text_stream(principal, alias, operation, payload,
                    user_session_id=request.headers.get("Tx-User-Session-Id"), route=route,
                    request_id=getattr(request.state, "request_id", None)):
                    yield chunk
                request.state.stream_completed = True
                request.app.state.key_risk.prompts.capture(request.state.request_id, operation, payload)
            except ApiError as error:
                stream_error = error
                # Headers are already sent; return a structured SSE error,
                # never a misleading successful EOF or a second HTTP response.
                from ..platform_errors import public_model_error
                _, data, _ = public_model_error(error, getattr(request.state, "request_id", None))
                request.state.call_error_code = data["error"]["code"]
                yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
            except BaseException as error:
                stream_error = error
                raise
            finally:
                if stream_error is not None:
                    credit.fail_sync(hold, stream_error)
                outcome = "completed" if stream_error is None else failed_request_outcome(stream_error)
                await asyncio.shield(asyncio.to_thread(
                    request.app.state.toc_wallet.finish_request,
                    reservation_id,
                    outcome=outcome,
                ))

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    request_id = getattr(request.state, "request_id", None)
    try:
        with _credit(request, principal, alias, operation):
            data, request_id = await request.app.state.provider_relay.text_json(
                principal, alias, operation, payload, user_session_id=request.headers.get("Tx-User-Session-Id"),
                request_id=request_id,
            )
    except BaseException as error:
        request.app.state.toc_wallet.finish_request(
            reservation_id, outcome=failed_request_outcome(error),
        )
        raise
    request.app.state.toc_wallet.finish_request(reservation_id)
    request.app.state.key_risk.prompts.capture(request.state.request_id, operation, payload)
    headers = {"X-Request-Id": request_id} if request_id else None
    return JSONResponse(content=data, headers=headers)


@router.post("/chat/completions")
async def chat_completions(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[dict[str, Any], Body()],
):
    return await _text("chat", request, principal, raw)


@router.post("/responses")
async def responses(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[dict[str, Any], Body()],
):
    return await _text("responses", request, principal, raw)


@router.post("/images/generations")
async def images_generations(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[dict[str, Any], Body()],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    payload, principal = _payload(raw, request, principal)
    from ..vega_image import MODELS as VEGA_IMAGE_MODELS
    allowed = IMAGE_FIELDS | ({"aspect_ratio"} if payload["model"] in VEGA_IMAGE_MODELS else set())
    if payload["model"] in seedream.MODELS:
        allowed = allowed | seedream.LAYER_FIELDS
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ApiError(
            "图片请求包含不支持的字段",
            422,
            "image_parameter_unsupported",
            details={"fields": unknown},
        )
    prompt = payload.get("prompt")
    reference_only = (payload["model"] in VEGA_IMAGE_MODELS or payload.get("layer_decomposition") is True) and payload.get("image") and prompt in (None, "")
    if not reference_only and (not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 32000):
        raise ApiError("prompt不能为空或过长", 422, "image_prompt_invalid")
    if "n" in payload and (not isinstance(payload["n"], int) or isinstance(payload["n"], bool) or not 1 <= payload["n"] <= 15):
        raise ApiError("n必须是1到15的整数", 422, "image_count_invalid", details={"param": "n"})
    if payload.get("response_format", "url") not in {"url", "b64_json"}:
        raise ApiError("response_format仅支持url或b64_json", 422, "image_response_format_invalid")
    if "stream" in payload and not isinstance(payload["stream"], bool):
        raise ApiError("stream必须是布尔值", 422, "stream_parameter_invalid", details={"param": "stream"})
    if idempotency_key is not None and not (1 <= len(idempotency_key) <= 128):
        raise ApiError("Idempotency-Key长度无效", 422, "idempotency_key_invalid")
    alias = str(payload["model"]).strip()
    alias = _check_image_rate(request, principal, alias, payload, idempotency_key)
    await acquire_model_quota(request, principal)
    reservation = await reserve_toc_request(
        request, principal, alias=alias, operation="image", payload=raw,
        idempotency_key=idempotency_key,
    )
    payload = dict(reservation["payload"])
    payload.pop("safety_identifier", None)
    reservation_id = reservation["reservationId"]
    try:
        data = await request.app.state.provider_relay.generate_image(
            principal, alias, payload, idempotency_key, request_state=request.scope["state"]
        )
    except BaseException as error:
        # A 409 from a replay describes this attempt, not the original job.
        if reservation["replay"]:
            raise
        task_id = request.app.state.toc_wallet.find_task_id(principal.id, "image", idempotency_key)
        if not task_id and isinstance(getattr(error, "details", None), dict):
            task_id = error.details.get("taskId")
        request.app.state.toc_wallet.finish_request(
            reservation_id,
            outcome=failed_request_outcome(error),
            task_id=task_id,
        )
        raise
    task_id = request.app.state.toc_wallet.find_task_id(principal.id, "image", idempotency_key)
    request.app.state.toc_wallet.finish_request(reservation_id, task_id=task_id)
    if getattr(request.state, "created_model_task_id", None):
        request.app.state.key_risk.prompts.capture(request.state.request_id, "image", payload)
    if isinstance(data, dict) and isinstance(data.get("usage"), dict):
        request.state.image_usage = {
            k: v for k, v in data["usage"].items()
            if k in {"prompt_tokens", "completion_tokens", "input_tokens", "output_tokens",
                     "total_tokens", "input_images", "output_images"}
            and type(v) is int and v >= 0
        }
    return JSONResponse(content=data)


async def _embedding(
    request: Request,
    principal: PrincipalDependency,
    raw: dict[str, Any],
    *,
    multimodal: bool,
):
    payload, principal = _payload(raw, request, principal)
    allowed = MULTIMODAL_EMBEDDING_FIELDS if multimodal else EMBEDDING_FIELDS
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ApiError(
            "向量化请求包含不支持的字段", 422, "embedding_parameter_unsupported",
            details={"fields": unknown},
        )
    value = payload.get("input")
    if value is None or value == "" or value == []:
        raise ApiError("input不能为空", 422, "embedding_input_invalid")
    dimensions = payload.get("dimensions")
    if dimensions is not None and dimensions not in {1024, 2048}:
        raise ApiError("dimensions仅支持1024或2048", 422, "embedding_dimensions_invalid")
    request.app.state.provider_relay.require_enabled()
    alias = request.app.state.model_rate.check(principal, str(payload["model"]).strip(), 'inference', request_state=request.scope['state'])
    await acquire_model_quota(request, principal, operation="embeddings", payload=payload)
    with _credit(request, principal, alias, "embeddings"):
        data, request_id = await request.app.state.provider_relay.embeddings(
            principal, alias, payload, multimodal=multimodal,
            request_id=getattr(request.state, "request_id", None),
        )
    return JSONResponse(content=data, headers={"X-Request-Id": request_id})


@router.post("/embeddings")
async def embeddings(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[dict[str, Any], Body()],
):
    return await _embedding(request, principal, raw, multimodal=False)


@router.post("/embeddings/multimodal")
async def multimodal_embeddings(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[dict[str, Any], Body()],
):
    return await _embedding(request, principal, raw, multimodal=True)


@router.post("/audio/speech")
async def audio_speech(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[dict[str, Any], Body()],
):
    payload, principal = _payload(raw, request, principal)
    unknown = sorted(set(payload) - SPEECH_FIELDS)
    if unknown:
        raise ApiError("语音合成请求包含不支持的字段", 422, "audio_parameter_unsupported", details={"fields": unknown})
    request.app.state.provider_relay.require_enabled()
    alias = request.app.state.model_rate.check(principal, str(payload["model"]).strip(), 'inference', request_state=request.scope['state'])
    await acquire_model_quota(request, principal)
    with _credit(request, principal, alias, "tts"):
        content, media_type, headers = await request.app.state.provider_relay.synthesize_speech(
            principal, alias, payload, request_id=getattr(request.state, "request_id", None)
        )
    return Response(content=content, media_type=media_type, headers=headers)


@router.post("/audio/transcriptions")
async def audio_transcriptions(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[dict[str, Any], Body()],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    payload, principal = _payload(raw, request, principal)
    unknown = sorted(set(payload) - TRANSCRIPTION_FIELDS)
    if unknown:
        raise ApiError("录音识别请求包含不支持的字段", 422, "audio_parameter_unsupported", details={"fields": unknown})
    if idempotency_key is not None and not (1 <= len(idempotency_key) <= 128):
        raise ApiError("Idempotency-Key长度无效", 422, "idempotency_key_invalid")
    data = await request.app.state.provider_relay.create_transcription(
        principal, str(payload["model"]).strip(), payload, idempotency_key,
        acquire_quota=lambda: acquire_model_quota(request, principal), request_state=request.scope['state'],
    )
    return JSONResponse(content=data, status_code=202)


@router.get("/audio/transcriptions/{task_id}")
async def audio_transcription_status(
    task_id: str,
    request: Request,
    principal: ModelPrincipalDependency,
):
    task = request.app.state.provider_relay.get_local_task(principal, task_id)
    if task['operation'] != 'transcription':
        raise ApiError('录音识别任务不存在', 404, 'transcription_task_not_found')
    request.app.state.model_rate.check(principal, task['model_alias'], 'query', existing_task=True, request_state=request.scope['state'])
    await acquire_model_quota(request, principal)
    return JSONResponse(content=await request.app.state.provider_relay.refresh_transcription(principal, task_id))


@router.post("/audio/generations")
async def audio_generations(
    request: Request,
    principal: ModelPrincipalDependency,
    raw: Annotated[dict[str, Any], Body()],
):
    payload, principal = _payload(raw, request, principal)
    fields = ark_audio.FIELDS if payload["model"].strip() == ark_audio.ALIAS else AUDIO_GENERATION_FIELDS
    unknown = sorted(set(payload) - fields)
    if unknown:
        raise ApiError("音频生成请求包含不支持的字段", 422, "audio_parameter_unsupported", details={"fields": unknown})
    request.app.state.provider_relay.require_enabled()
    alias = request.app.state.model_rate.check(principal, str(payload["model"]).strip(), 'inference', request_state=request.scope['state'])
    await acquire_model_quota(request, principal)
    with _credit(request, principal, alias, "audio_generation"):
        data, request_id = await request.app.state.provider_relay.generate_audio(
            principal, alias, payload, request_id=request.state.request_id,
        )
    return JSONResponse(content=data, headers={"X-Request-Id": request_id})
