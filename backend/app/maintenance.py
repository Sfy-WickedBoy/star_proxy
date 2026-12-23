import asyncio
import secrets
from contextlib import asynccontextmanager
from typing import AsyncIterator

import anyio
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class MaintenanceMiddleware:
    """Keep the maintenance slot until streaming and audit writes finish."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = f"req_{secrets.token_hex(16)}"
        scope.setdefault("state", {})["request_id"] = request_id
        gate = getattr(scope["app"].state, "maintenance_gate", None) if scope["path"] != "/health" else None

        async def with_id(message: Message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).setdefault("X-Request-Id", request_id)
            await send(message)

        if gate is not None and not await gate.begin_request():
            response = JSONResponse(
                status_code=503,
                content={"error": {"code": "system_maintenance", "message": "系统正在恢复数据库，请稍后重试"}},
                headers={"Retry-After": "3"},
            )
            await response(scope, receive, with_id)
            return
        try:
            await self.app(scope, receive, with_id)
        finally:
            if gate is not None:
                with anyio.CancelScope(shield=True):
                    await gate.finish_request()


class MaintenanceGate:
    """Drains in-flight work and blocks new API work during an exclusive restore."""

    def __init__(self) -> None:
        self._condition = asyncio.Condition()
        self._active = 0
        self._maintenance = False

    @property
    def active(self) -> bool:
        return self._maintenance

    async def begin_request(self) -> bool:
        async with self._condition:
            if self._maintenance:
                return False
            self._active += 1
            return True

    async def finish_request(self) -> None:
        async with self._condition:
            self._active = max(0, self._active - 1)
            self._condition.notify_all()

    @asynccontextmanager
    async def background_activity(self) -> AsyncIterator[None]:
        async with self._condition:
            while self._maintenance:
                await self._condition.wait()
            self._active += 1
        try:
            yield
        finally:
            await self.finish_request()

    @asynccontextmanager
    async def exclusive_restore(self) -> AsyncIterator[None]:
        async with self._condition:
            if self._maintenance:
                raise RuntimeError("系统已经处于维护模式")
            self._maintenance = True
            # The restore HTTP request itself occupies one request slot.
            while self._active > 1:
                await self._condition.wait()
        try:
            yield
        finally:
            async with self._condition:
                self._maintenance = False
                self._condition.notify_all()
