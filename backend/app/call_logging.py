"""Business audit metadata. Neither JSON bodies nor stream chunks are buffered."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from collections import deque
from http import HTTPStatus
from typing import Any

import anyio
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

_MODEL_CREATE_PATHS = frozenset(
    {
        "/v1/chat/completions",
        "/v1/responses",
        "/v1/images/generations",
        "/v1/images/tasks",
        "/v1/embeddings",
        "/v1/embeddings/multimodal",
        "/v1/audio/speech",
        "/v1/audio/transcriptions",
        "/v1/audio/generations",
        "/api/v3/contents/generations/tasks",
    }
)

_CONTENT_TYPES = {
    "application/json", "application/octet-stream", "application/x-www-form-urlencoded",
    "text/event-stream", "text/plain", "multipart/form-data", "audio/mpeg", "audio/wav",
}


def _media_type(headers: Headers) -> str:
    value = headers.get("content-type", "").split(";", 1)[0].strip().lower()
    return value if value in _CONTENT_TYPES else "other"


def _client_family(headers: Headers) -> str | None:
    # Free-form user agents can contain credentials, email or tracking IDs.
    value = headers.get("user-agent", "").lower()
    for prefix in ("openai/python", "openai/js", "python-httpx", "python-requests",
                   "curl", "go-http-client", "node", "mozilla", "okhttp", "java"):
        if value.startswith(prefix):
            return prefix
    return "other" if value else None


def _known_key_from_authorization(database: Any, authorization: str, *, rejected: bool) -> dict[str, Any] | None:
    scheme, separator, secret = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not secret.strip():
        return None
    digest = hashlib.sha256(secret.strip().encode("utf-8")).hexdigest()
    if rejected:
        # Only inspect retired markers after a 401 with no live identity.
        # They are never part of any authentication or authorization path.
        return database.retired_identity_for_log(digest)
    return database.find_api_key_any_status(digest)


class CallLogWriter:
    """One bounded writer per app. Wait for commit before completing the ASGI call."""

    def __init__(self, database):
        self.loop = asyncio.get_running_loop()
        self.database = database
        self.pending = deque()
        self.slots = asyncio.Semaphore(512)
        self.worker = None

    async def write(self, row):
        with anyio.CancelScope(shield=True):
            async with self.slots:
                done = asyncio.get_running_loop().create_future()
                self.pending.append((row, done))
                if self.worker is None or self.worker.done():
                    self.worker = asyncio.create_task(self._drain())
                return await done

    async def _drain(self):
        await asyncio.sleep(0)
        while self.pending:
            batch = [self.pending.popleft() for _ in range(min(64, len(self.pending)))]
            try:
                results = await asyncio.to_thread(self.database.log_api_batch, [row for row, _ in batch])
            except Exception:
                results = [None] * len(batch)
            for (_, done), result in zip(batch, results):
                if not done.done():
                    done.set_result(result)


class ApiCallLoggingMiddleware:
    """Persist a bounded, allowlisted record for each known business credential."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        mcp = path == "/mcp"
        studio = path.startswith(("/api/customer/studio/api/", "/api/customer/studio/v1/"))
        if (scope["type"] != "http" or not (mcp or path.startswith(("/api/", "/v1/")))
                or (not studio and path.startswith(("/api/internal", "/api/customer", "/api/public", "/v1/media/")))):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        if not studio and not headers.get("authorization"):
            await self.app(scope, receive, send)
            return
        metrics = getattr(scope["app"].state.database, "metrics", None)
        if metrics:
            metrics.start()
        started = time.monotonic()
        request_bytes = response_bytes = 0
        status_code = 500
        media_type = "other"
        completed = False

        async def counted_receive() -> Message:
            nonlocal request_bytes
            message = await receive()
            if message["type"] == "http.request":
                request_bytes += len(message.get("body", b""))
                if metrics:
                    metrics.traffic(received=len(message.get("body", b"")))
            return message

        async def counted_send(message: Message) -> None:
            nonlocal status_code, media_type, response_bytes, completed
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                state = scope.get("state") or {}
                code = state.get("call_error_code")
                if code == "safety_identifier_rate_limited" and state.get("ark_video_source"):
                    state["video_risk_warning"] = True
                limited = code == "account_risk_limited" or state.get("risk_limited")
                if state.get("video_risk_warning") or state.get("risk_warning_ids") or limited:
                    MutableHeaders(scope=message)["X-Account-Risk"] = (
                        "limited" if limited else "warning"
                    )
                media_type = _media_type(Headers(raw=message.get("headers", [])))
            elif message["type"] == "http.response.body":
                response_bytes += len(message.get("body", b""))
                if metrics:
                    metrics.traffic(sent=len(message.get("body", b"")))
                completed = not message.get("more_body", False)
            await send(message)

        failure = None
        try:
            await self.app(scope, counted_receive, counted_send)
        except BaseException as error:
            if isinstance(error, asyncio.CancelledError):
                status_code = 499
                failure = "client_disconnected"
            else:
                failure = "unhandled_exception"
            raise
        finally:
            if metrics:
                metrics.finish()
            services = scope["app"].state
            try:
                state = scope.get("state") or {}
                key = state.get("api_key_identity")
                if not key and not studio and not mcp:
                    key = _known_key_from_authorization(
                        services.database, headers["authorization"],
                        rejected=status_code == 401 and state.get("call_error_code") == "invalid_api_key",
                    )
                if key:
                    await self._record(scope, services, headers, key, state, status_code,
                                 media_type, request_bytes, response_bytes,
                                 max(0, round((time.monotonic() - started) * 1000)),
                                 failure or (None if completed else "client_disconnected"))
            except Exception:
                # Do not change a model response or expose a DB error to the client.
                services.key_risk.record_gap()
                logger.error("Business call log unavailable. Check database health and disk space.")

    @staticmethod
    async def _record(scope: Scope, services: Any, headers: Headers, key: dict, state: dict,
                status: int, media_type: str, received: int, sent: int, elapsed: int,
                failure: str | None) -> None:
        rate = state.get("model_rate_identity") or {}
        error = failure or state.get("call_error_code")
        if error and (not isinstance(error, str) or not re.fullmatch(r"[a-zA-Z0-9_]{1,96}", error)
                      or "vap_live_" in error.lower()):
            error = "request_failed"
        if (status == 429 and rate and state.get("model_rate_outcome") == "allowed"
                and error == "model_rate_limited"):
            try:
                services.model_rate.monitor.record(
                    rate["project"], rate["key"], rate["model"], rate["operation"], "upstream_rejected"
                )
            except Exception:
                logger.error("Could not aggregate upstream rate rejection")
        request = {
            "contentType": _media_type(headers), "receivedBytes": received,
            "hasQuery": bool(scope.get("query_string")),
        }
        if "idempotency-key" in headers:
            request["idempotencyKey"] = "[PRESENT]"
        if state.get("single_turn") is not None:
            request["singleTurn"] = state["single_turn"]
        if re.fullmatch(r"vid_[a-f0-9]{32}", str(state.get("draft_task_id", ""))):
            request["draft_task_id"] = state["draft_task_id"]
        if re.fullmatch(r"vid_[a-f0-9]{32}", str(state.get("video_task_id", ""))):
            request["videoTaskId"] = state["video_task_id"]
        source = state.get("ark_video_source")
        if (isinstance(source, dict) and source.get("kind") in {"ip", "end_user", "account", "customer", "key"}
                and re.fullmatch(r"av_[a-f0-9]{16}", str(source.get("fingerprint", "")))):
            request["arkVideoSource"] = {"kind": source["kind"], "fingerprint": source["fingerprint"]}
        if state.get("video_task_replayed") is True:
            request["videoTaskReplay"] = True
        if state.get("model_task_replayed") is True:
            request["taskReplay"] = True
        response = {"contentType": media_type, "bodyBytes": sent}
        task_id = state.get("created_model_task_id")
        if isinstance(task_id, str) and re.fullmatch(r"(?:vid|img|asr)_[a-f0-9]{32}", task_id):
            response["taskId"] = task_id
        if media_type == "text/event-stream":
            response.update(stream=True, streamCompleted=bool(state.get("stream_completed")) and not failure)
            if not response["streamCompleted"] and not error:
                error = "stream_incomplete"
        if state.get("image_usage"):
            response["body"] = {"usage": state["image_usage"]}
        # Dynamic URL segments, unknown paths and error strings may contain secrets.
        route = scope.get("route")
        template = getattr(route, "path", None) or "[unmatched]"
        if scope["path"] == "/mcp":
            request["clientChannel"] = "mcp"
            if state.get("mcp_tool"):
                request["tool"] = state["mcp_tool"]
            if state.get("mcp_status"):
                status = state["mcp_status"]
            if state.get("mcp_route"):
                template = state["mcp_route"]
        if state.get("authorized_studio_key"):
            template = template.removeprefix("/api/customer/studio")
            request["studioAccountId"] = state["toc_principal"].account_id
        method = scope.get("method")
        if state.get("mcp_method"):
            method = state["mcp_method"]
        if method not in ("GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"):
            method = "OTHER"
        client = scope.get("client")
        try:
            reason = HTTPStatus(status).phrase if status >= 400 else None
        except ValueError:
            reason = None
        row = dict(
            request_id=state.get("request_id") or "",
            api_key_id=key["id"], project_name=key.get("projectName") or "unbound",
            on_logged=(lambda db, index: services.key_risk.record_warning(db, index, state))
            if state.get("risk_warning_ids") or state.get("video_risk_warning") else None,
            identity=key, single_turn=state.get("single_turn"),
            method=method, path=template, route_template=template,
            action=getattr(route, "name", None) or "unmatched",
            model_alias=state.get("requested_alias") or rate.get("model"),
            request_params_json=json.dumps(request, separators=(",", ":")),
            status_code=status, success=200 <= status < 400 and not error,
            response_summary_json=json.dumps(response, separators=(",", ":")),
            error_code=error,
            error_message=reason,
            duration_ms=elapsed, response_bytes=sent, source_ip=client[0] if client else None,
            user_agent=_client_family(headers),
            is_model_call=method == "POST" and template in _MODEL_CREATE_PATHS,
        )
        # Warning callbacks update asyncio events and must run on the app loop.
        writer = getattr(services, "call_log_writer", None)
        if row["on_logged"] is not None or writer is None or writer.loop is not asyncio.get_running_loop():
            logged = services.database.log_api_call(**row)
        else:
            logged = await writer.write(row)
            if logged is None:
                raise RuntimeError("call log transaction failed")
        if logged:
            services.key_risk.wake()
