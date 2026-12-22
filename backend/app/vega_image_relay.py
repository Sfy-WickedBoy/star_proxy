"""Persisted Vega image tasks shared by async and OpenAI-compatible clients."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time

from . import vega_image
from .errors import ApiError
from .platform_media_meter import count_input_images, count_output_images
from .platform_tokenizer import TOKENIZER_VERSION, count_segmented_tokens

logger = logging.getLogger(__name__)


class VegaImages:
    def __init__(self, relay):
        self.relay = relay
        self.database = relay.database

    def public(self, task):
        meta = json.loads(task.get("metadata_json") or "{}")
        result = {"id": task["id"], "object": "image_task", "model": task["model_alias"],
                  "status": task["status"], "progress": int(task.get("progress") or 0)}
        if task["status"] == "succeeded":
            response = meta.get("response")
            if isinstance(response, dict):
                result["result"] = self.relay._public_image_response(task["id"], response)
            else:
                result["platform_usage_status"] = "pending"
        if task.get("error_code"):
            result["error"] = {"code": "image_generation_failed", "message": "图片生成失败"}
        return result

    def local(self, principal, task_id):
        try:
            task = self.relay.get_local_task(principal, task_id)
        except ApiError as error:
            if error.code != "video_task_not_found":
                raise
            raise ApiError("生图任务不存在", 404, "image_task_not_found") from error
        if task["operation"] != "image" or task["model_alias"] not in vega_image.MODELS:
            raise ApiError("生图任务不存在", 404, "image_task_not_found")
        return task

    async def create(self, principal, alias, payload, idempotency_key, *, response_mode="async_submit",
                     metric_reference=None, request_state=None):
        if isinstance(idempotency_key, str) and idempotency_key:
            existing = self.relay._find_idempotent_task(
                principal, "image", idempotency_key, payload
            )
            if existing:
                saved = self.local(principal, existing["id"])
                if saved["status"] not in {"succeeded", "failed", "canceled"}:
                    old_route = self.relay._task_route(saved)
                    if old_route.provider == "vega" and not self.relay._is_tokenhub_route(old_route):
                        raise ApiError("腾讯云点播渠道已退役；历史未完成任务不再查询",
                                       410, "legacy_vod_retired", details={"taskId": saved["id"]})
                return self.public(saved)
        route = self.relay.resolve(principal, alias, operation="image", resilient=True, response_mode=response_mode)
        if route.provider != "vega" or route.alias not in vega_image.MODELS:
            raise ApiError("该模型不支持Vega异步生图接口", 422, "image_provider_unsupported")
        if not self.relay._is_tokenhub_route(route):
            raise ApiError("腾讯云点播渠道已退役；请为新请求配置 TokenHub API Key",
                           410, "legacy_vod_retired")
        upstream = vega_image.tokenhub_submit_payload(route, payload)
        if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 128:
            raise ApiError("Vega生图须提供1到128字符的Idempotency-Key", 422, "idempotency_key_required")
        task, created = self.relay._create_task(
            principal, route, "image", payload, idempotency_key, request_state=request_state
        )
        if not created:
            return self.public(self.local(principal, task["id"]))
        try:
            input_metrics = {"input_tokens": await asyncio.to_thread(count_segmented_tokens, str(payload.get("prompt") or "")),
                             "image:input": count_input_images(payload)}
            meta = {"vegaAsync": True, "platformInputMetrics": input_metrics}
        except Exception:
            meta = {"vegaAsync": True, "platformInputMetrics": None}
        with self.database.connect() as c:
            c.execute("UPDATE inference_tasks SET metadata_json=? WHERE id=?", (json.dumps(meta), task["id"]))
        try:
            def prepare(candidate):
                return "/v1/wand/vega-images/generations", vega_image.tokenhub_submit_payload(candidate, payload)
            def compatible(candidate):
                return candidate.provider == "vega" and self.relay._is_tokenhub_route(candidate) and prepare(candidate) is not None
            def validate_response(_candidate, _response, data):
                upstream_id = data.get("task_id")
                if not isinstance(upstream_id, str) or not upstream_id or len(upstream_id) > 2048:
                    raise ApiError("Vega未返回生图任务ID，请联系管理员核对，勿重复生成", 502,
                                   "provider_task_id_missing", details={"outcomeUnknown": True})
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", upstream_id):
                    raise ApiError("TokenHub返回了无效任务ID，请勿更换幂等键重试", 502,
                                   "provider_task_id_invalid", details={"outcomeUnknown": True})
            route, _, data = await self.relay._submit_resilient_task(
                principal, route, task, "image", prepare, compatible=compatible, validate_response=validate_response,
                response_mode=response_mode, score_submission=response_mode == "async_submit",
                metric_reference=metric_reference,
            )
            upstream_id = data.get("task_id")
            if not isinstance(upstream_id, str) or not upstream_id or len(upstream_id) > 2048:
                raise ApiError("Vega未返回生图任务ID，请联系管理员核对，勿重复生成", 502,
                               "provider_task_id_missing", details={"outcomeUnknown": True})
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", upstream_id):
                raise ApiError("TokenHub返回了无效任务ID，请勿更换幂等键重试", 502,
                               "provider_task_id_invalid", details={"outcomeUnknown": True})
        except (ApiError, asyncio.CancelledError) as error:
            route = task.get("_selected_route", route)
            unknown = isinstance(error, asyncio.CancelledError) or (
                error.details.get("outcomeUnknown", error.code != "vega_request_failed")
                if isinstance(error, ApiError) else True
            )
            code = error.code if isinstance(error, ApiError) else "provider_outcome_unknown"
            message = error.message if isinstance(error, ApiError) else "任务提交中断，请核对供应商结果"
            with self.database.connect() as c:
                c.execute("UPDATE inference_tasks SET status='failed',error_code=?,error_message=?,metadata_json=?,"
                          "updated_at=CURRENT_TIMESTAMP,completed_at=CURRENT_TIMESTAMP WHERE id=?",
                          (code, message, json.dumps({"vegaAsync": True, "outcomeUnknown": unknown}), task["id"]))
                self.relay.credit.failed(c, task["id"], unknown=unknown)
            if unknown:
                self.relay._record_usage(request_id=task["id"], task_id=task["id"], principal=principal, route=route, status="unknown")
            raise
        provider_request_id = data.get("request_id")
        with self.database.connect() as c:
            c.execute("UPDATE inference_tasks SET upstream_task_id=?,provider_request_id=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                      (upstream_id, provider_request_id, task["id"]))
        return self.public(self.local(principal, task["id"]))

    def record_success(self, principal, task):
        meta = json.loads(task.get("metadata_json") or "{}")
        response = meta.get("response")
        if isinstance(response, dict) and isinstance(response.get("data"), list) and response["data"]:
            input_metrics = meta.get("platformInputMetrics")
            try:
                metrics = dict(input_metrics) if isinstance(input_metrics, dict) else {}
                metrics["image:output"] = count_output_images(response)
                pending_reason = None if isinstance(input_metrics, dict) else "image_input_measurement_unknown"
                if pending_reason:
                    metrics = {}
            except Exception:
                metrics, pending_reason = {}, "image_output_measurement_unknown"
            try:
                successful_count = count_output_images(response)
            except Exception:
                successful_count = len(response["data"])
            self.relay._record_usage(request_id=task["id"], task_id=task["id"], principal=principal,
                                     route=self.relay._task_route(task), status="succeeded",
                                     provider_request_id=task.get("provider_request_id"), generated_images=successful_count,
                                     usage=meta.get("usage") if isinstance(meta.get("usage"), dict) else None,
                                     shadow_measurement={"metrics": metrics, "meter_version": "image-v1",
                                                         "tokenizer_version": TOKENIZER_VERSION,
                                                         "measurement_method": "shadow_media",
                                                         "pending_reason": pending_reason}, operation="image",
                                     meter_policy_started_at=task.get("created_at"))

    async def refresh(self, principal, task_id):
        task = self.local(principal, task_id)
        if task["status"] in ("succeeded", "failed", "canceled"):
            if task["status"] == "succeeded":
                self.record_success(principal, task)
            return self.public(task)
        route = self.relay._task_route(task)
        if route.provider == "vega" and not self.relay._is_tokenhub_route(route):
            raise ApiError("腾讯云点播渠道已退役；历史未完成任务不再查询",
                           410, "legacy_vod_retired", details={"taskId": task_id})
        if not task.get("upstream_task_id"):
            return self.public(task)
        _, data = await self.relay._request(route, "GET", f"/v1/wand/vega-images/tasks/{task['upstream_task_id']}")
        result = vega_image.tokenhub_task_result(data)
        old_meta = json.loads(task.get("metadata_json") or "{}")
        meta = {"vegaAsync": True, "platformInputMetrics": old_meta.get("platformInputMetrics")}
        if result["status"] == "succeeded":
            meta.update({"vegaInputImageCount": result["input_count"], "response": {
                "created": int(task["created_at"]), "model": route.alias, "task_id": task_id, "data": result["data"]}})
        if result.get("usage"):
            meta["usage"] = result["usage"]
        progress = result.get("progress", 0)
        progress = min(100, max(0, progress)) if type(progress) is int else 0
        with self.database.connect() as c:
            changed = c.execute("UPDATE inference_tasks SET status=?,progress=?,metadata_json=?,provider_request_id=?,error_code=?,error_message=?,"
                      "updated_at=CURRENT_TIMESTAMP,completed_at=CASE WHEN ? IN ('succeeded','failed') THEN CURRENT_TIMESTAMP ELSE completed_at END "
                      "WHERE id=? AND status IN ('queued','running')",
                      (result["status"], progress, json.dumps(meta), data.get("request_id"), result.get("error_code"),
                       result.get("error"), result["status"], task_id))
            if changed.rowcount and result["status"] in ("failed", "canceled"):
                self.relay.credit.failed(c, task_id)
        task = self.local(principal, task_id)
        if task["status"] == "succeeded":
            self.record_success(principal, task)
        return self.public(task)

    async def generate(self, principal, alias, payload, idempotency_key, *, request_state=None):
        metric_reference = {}
        created = await self.create(principal, alias, payload, idempotency_key, response_mode="sync",
                                    metric_reference=metric_reference, request_state=request_state)
        deadline = time.monotonic() + self.relay.settings.model_generation_timeout_seconds
        while True:
            result = await self.refresh(principal, created["id"])
            if result["status"] == "succeeded":
                if metric_reference.get("id") is not None:
                    try:
                        with self.relay.database.connect() as connection:
                            connection.execute("UPDATE provider_request_metrics SET score_duration_ms=?,score_status='succeeded' WHERE id=? AND score_duration_ms IS NULL",
                                               (max(0, round((time.monotonic() - metric_reference["started"]) * 1000)), metric_reference["id"]))
                    except Exception:
                        # Telemetry must not alter the result of a completed generation.
                        logger.warning("Could not update provider channel score metric", exc_info=True)
                return result["result"]
            if result["status"] in ("failed", "canceled"):
                if metric_reference.get("id") is not None:
                    try:
                        with self.relay.database.connect() as connection:
                            connection.execute("UPDATE provider_request_metrics SET score_duration_ms=?,score_status='failed' WHERE id=?",
                                               (max(0, round((time.monotonic() - metric_reference["started"]) * 1000)), metric_reference["id"]))
                    except Exception:
                        logger.warning("Could not update provider channel score metric", exc_info=True)
                raise ApiError("图片生成失败", 502, "image_generation_failed",
                               details={"taskId": created["id"], "automaticRetry": False})
            if time.monotonic() >= deadline:
                raise ApiError("生图仍在处理中，请使用返回的taskId查询", 504, "image_task_pending",
                               details={"taskId": created["id"], "outcomeUnknown": False, "automaticRetry": False})
            await asyncio.sleep(2)
