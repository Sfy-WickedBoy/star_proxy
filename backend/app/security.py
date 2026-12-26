import hashlib
import secrets
import sqlite3
import time
import uuid
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Annotated, AsyncIterator

from fastapi import Cookie, Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .admin_auth import AdminPrincipal
from .database import Database
from .errors import ApiError
from .minute_limits import ModelMinute
from .network_policy import allowed, canonical_ip


bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class ApiPrincipal:
    id: str
    project_name: str
    customer_ref: str | None = None
    toc_account_id: str | None = None
    ark_video_safety_required: bool = False
    onboarding_ref: str | None = None
    ark_video_source_ip: str | None = None
    model_user_hash: str | None = None


def hash_api_key(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_api_key() -> str:
    return f"vap_live_{secrets.token_urlsafe(24)}"


def generate_key_id() -> str:
    return str(uuid.uuid4())


def require_admin_session(
    request: Request,
    session_token: Annotated[str | None, Cookie(alias="avatar_admin_session")] = None,
    csrf_cookie: Annotated[str | None, Cookie(alias="avatar_admin_csrf")] = None,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> AdminPrincipal:
    return request.app.state.admin_auth.authenticate_session(
        session_token,
        csrf_cookie,
        csrf_header,
        require_csrf=request.method.upper() not in {"GET", "HEAD", "OPTIONS"},
        # Passive inbox and call-log refreshes still require a valid session,
        # but must never keep an unattended administrator signed in.
        user_activity=not (request.method == "GET" and request.headers.get("X-Console-Poll") == "1"),
    )


def require_admin(
    principal: Annotated[AdminPrincipal, Depends(require_admin_session)],
) -> AdminPrincipal:
    if principal.must_change_password:
        raise ApiError("首次登录必须先修改密码", 403, "password_change_required")
    if (principal.role == "super_admin" and not principal.mfa_verified
            and not (principal.login_totp_bypass and principal.totp_enabled)):
        code = "totp_setup_required" if not principal.totp_enabled else "admin_totp_required"
        message = "超级管理员必须先绑定TOTP二次验证" if not principal.totp_enabled else "超级管理员TOTP验证未完成"
        raise ApiError(message, 403, code)
    return principal


def require_business_admin(
    principal: Annotated[AdminPrincipal, Depends(require_admin)],
) -> AdminPrincipal:
    if principal.role == "super_admin":
        raise ApiError("超级管理员仅用于账号与安全管理，请使用普通管理员处理日常业务", 403, "super_admin_security_only")
    return principal


def _ip_denied() -> ApiError:
    return ApiError("当前出口 IP 无法使用此 Key，请核对绑定 IP 和白名单。更换出口需轮换密钥。", 403, "api_key_ip_denied")


def check_key_access(row: dict | sqlite3.Row, host: str | None) -> str:
    now = int(time.time())
    for scope in ("operator", "owner"):
        expiry = row[f"{scope}_expiry"]
        if expiry is not None and expiry <= now:
            raise ApiError("API Key 已到期", 401, "api_key_expired")
        if not allowed(host, row[f"{scope}_networks"] or ""):
            raise _ip_denied()
    try:
        ip = canonical_ip(host or "")
    except ValueError:
        raise _ip_denied() from None
    if row["bound_ip"] is not None and row["bound_ip"] != ip:
        raise _ip_denied()
    return ip


def has_enterprise_ip_allowlist(row: dict | sqlite3.Row) -> bool:
    return bool(row["operator_networks"] and row["toc_account_id"] is None)


def _bearer_identity(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> dict:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise ApiError("请使用 Authorization: Bearer <API_KEY>", 401, "missing_api_key")
    database: Database = request.app.state.database
    row = database.find_api_key(hash_api_key(credentials.credentials))
    if not row:
        known = database.find_api_key_any_status(hash_api_key(credentials.credentials))
        if known:
            request.state.api_key_identity = known
            request.state.api_key_id = known["id"]
            request.state.api_project_name = known.get("projectName") or "unbound"
        raise ApiError("API Key 无效或已禁用", 401, "invalid_api_key")
    return row


def _authenticate_key(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> ApiPrincipal:
    # Only the private studio router can install a verified identity. Normal
    # /api and /v1 requests always need the original business Bearer key.
    row = getattr(request.state, "authorized_studio_key", None)
    if row is None:
        row = _bearer_identity(request, credentials)
    return authenticate_identity(request, row)


def authenticate_identity(request: Request, row: dict) -> ApiPrincipal:
    """Apply the same live project, network, expiry and first-use policy to a verified identity."""
    database: Database = request.app.state.database
    project_name = (row.get("projectName") or "").strip()
    request.state.api_key_identity = row
    request.state.api_key_id = row["id"]
    request.state.api_project_name = project_name or "unbound"
    host = request.client.host if request.client else None
    ip = check_key_access(row, host)
    if not project_name or not database.project_exists(project_name):
        raise ApiError("API Key 未绑定有效项目", 403, "invalid_project_binding")
    if row["bound_ip"] is None and not database.bind_api_key_ip(
        row["id"], row["generation"], row["access_revision"], ip,
    ):
        raise _ip_denied()
    return ApiPrincipal(
        id=row["id"], project_name=project_name, customer_ref=row["customer_ref"],
        toc_account_id=row["toc_account_id"], ark_video_safety_required=bool(row["ark_video_safety_required"]),
        onboarding_ref=row["onboarding_ref"],
        # Recheck enterprise network access after media probing, even when an
        # end-user ID is required and the address cannot be the identifier.
        ark_video_source_ip=ip if has_enterprise_ip_allowlist(row) else None,
    )


async def require_api_key(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AsyncIterator[ApiPrincipal]:
    principal = _authenticate_key(request, credentials)
    async with request.app.state.quota.request_slot(
        principal.project_name,
        principal.id,
        write=request.app.state.quota.is_write_request(request),
    ):
        request.app.state.database.touch_api_key(principal.id)
        yield principal


async def require_model_api_key(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> ApiPrincipal:
    return _authenticate_key(request, credentials)


async def acquire_model_quota(request: Request, principal: ApiPrincipal, *,
                              operation: str | None = None, payload: dict | None = None) -> None:
    identity = getattr(request.state, "model_rate_identity", {})
    model = None
    if identity.get("operation") == "inference":
        model = ModelMinute(request.state.request_id, identity["model"], operation, payload)
    stack = request.scope['state']['model_quota_stack']
    await stack.enter_async_context(request.app.state.quota.request_slot(
        principal.project_name, principal.id,
        write=request.app.state.quota.is_write_request(request), model=model,
    ))
    request.app.state.database.touch_api_key(principal.id)


class ModelQuotaLifetimeMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        async with AsyncExitStack() as stack:
            scope.setdefault('state', {})['model_quota_stack'] = stack
            await self.app(scope, receive, send)


AdminSessionDependency = Annotated[AdminPrincipal, Depends(require_admin_session)]
AdminDependency = Annotated[AdminPrincipal, Depends(require_admin)]
BusinessAdminDependency = Annotated[AdminPrincipal, Depends(require_business_admin)]
PrincipalDependency = Annotated[ApiPrincipal, Depends(require_api_key)]
ModelPrincipalDependency = Annotated[ApiPrincipal, Depends(require_model_api_key)]
