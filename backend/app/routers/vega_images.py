"""Asynchronous Vega image endpoints, authenticated with the business API Key."""
from typing import Annotated, Any

from fastapi import APIRouter, Body, Header, Request

from ..security import ModelPrincipalDependency, acquire_model_quota
from ..vega_image_relay import VegaImages
from .openai_compat import _payload, _check_image_rate

router = APIRouter(prefix="/v1/images/tasks", tags=["Vega异步生图"])


@router.post("")
async def create_image_task(request: Request, principal: ModelPrincipalDependency,
                            raw: Annotated[dict[str, Any], Body()],
                            idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None):
    payload = _payload(raw, request)
    alias = _check_image_rate(request, principal, payload["model"], payload, idempotency_key)
    await acquire_model_quota(request, principal)
    return await VegaImages(request.app.state.provider_relay).create(
        principal, alias, payload, idempotency_key, request_state=request.scope["state"]
    )


@router.get("/{task_id}")
async def get_image_task(request: Request, principal: ModelPrincipalDependency, task_id: str):
    images = VegaImages(request.app.state.provider_relay)
    task = images.local(principal, task_id)
    request.app.state.model_rate.check(principal, task['model_alias'], 'query', existing_task=True, request_state=request.scope['state'])
    await acquire_model_quota(request, principal)
    return await images.refresh(principal, task_id)
