import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .admin_auth import AdminAuthService
from .backup import BackupManager
from .billing import BillingManager
from .call_logging import ApiCallLoggingMiddleware, CallLogWriter
from .config import Settings, get_settings
from .database import Database
from .errors import ApiError, install_error_handlers
from .key_risk import KeyRiskMonitor
from .key_risk_delivery import delivery_loop
from .maintenance import MaintenanceGate, MaintenanceMiddleware
from .mcp import access, oauth, transport, finance
from .network_policy import allowed, resolve_client
from .model_rate_limit import ModelRateService
from .security import ModelQuotaLifetimeMiddleware
from .provider_relay import ProviderRelay
from .quota import QuotaManager
from .ark_bills import ArkBills
from .ark_cloud import ArkCloud
from .routers import (
    admin,
    ark_cloud,
    ark_compat,
    ark_keys,
    assets,
    auth,
    billing,
    customer_auth,
    customer_keys,
    customer_models,
    customer_wallet,
    enterprise_credit,
    enterprises,
    key_requests,
    internal,
    key_access,
    key_risk,
    onboarding,
    openai_compat,
    providers,
    studio,
    vega,
)
from .routers import vega_images, model_rates
from .storage import TosStorage
from .system_monitor import DiskMonitor
from .toc_auth import TocAuthService, TocEmailSender
from .toc_login_settings import LoginSettingsStore
from .toc_model_catalog import TocModelCatalog
from .toc_phone import PhoneLogin, VolcSmsSender
from .toc_wallet import TocWalletService
from .volcengine import VolcengineClient
from .vega_resources import VegaResources


_PUBLIC_CUSTOMER_AUTH_PATHS = frozenset(
    {
        "/api/customer/auth/methods",
        "/api/customer/auth/username/register",
        "/api/customer/auth/username/login",
        "/api/customer/auth/username/password-reset",
        "/api/customer/auth/wechat/start",
        "/api/customer/auth/wechat/complete",
        "/api/customer/auth/phone/request",
        "/api/customer/auth/phone/login",
        "/api/customer/auth/register",
        "/api/customer/auth/verify-email",
        "/api/customer/auth/verify-email-code",
        "/api/customer/auth/resend-verification",
        "/api/customer/auth/login",
        "/api/customer/auth/password-reset/request",
        "/api/customer/auth/password-reset/complete",
    }
)


def _origin_tuple(value: str | None) -> tuple[str, str, int] | None:
    if not value:
        return None
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        return None
    scheme = parsed.scheme.lower()
    if (
        scheme not in {"https", "http"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        return None
    return scheme, parsed.hostname.lower(), port or (443 if scheme == "https" else 80)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if "multi_provider_enabled" in resolved.model_fields_set:
            logging.getLogger(__name__).warning("MULTI_PROVIDER_ENABLED 已废弃且不再控制模型中转，请检查项目模型权限")
        database = Database(resolved.database_path, toc_shared_project_name=resolved.toc_shared_project_name)
        database.initialize()
        app.state.toc_login = LoginSettingsStore(database, resolved)
        app.state.toc_auth = TocAuthService(database, resolved)
        app.state.toc_phone = PhoneLogin(app.state.toc_auth, VolcSmsSender(resolved))
        app.state.toc_email_sender = TocEmailSender(resolved)
        app.state.settings = resolved
        app.state.database = database
        app.state.call_log_writer = CallLogWriter(database)
        app.state.maintenance_gate = MaintenanceGate()
        app.state.key_risk = KeyRiskMonitor(database, resolved, app.state.maintenance_gate)
        app.state.admin_auth = AdminAuthService(database, resolved)
        app.state.backup = BackupManager(
            database,
            resolved,
            app.state.maintenance_gate,
            app.state.admin_auth.validate_encrypted_totp_secret,
        )
        app.state.quota = QuotaManager(database)
        app.state.model_rate = ModelRateService(database)
        app.state.billing = BillingManager(database)
        app.state.toc_wallet = TocWalletService(database, app.state.billing)
        app.state.provider_relay = ProviderRelay(resolved, database)
        app.state.provider_relay.billing = app.state.billing
        app.state.provider_relay.model_rate = app.state.model_rate
        app.state.toc_model_catalog = TocModelCatalog(app.state.provider_relay, app.state.billing)
        app.state.provider_relay.recover_interrupted_images()
        app.state.provider_relay.recover_interrupted_video_submissions()
        VegaResources(app.state.provider_relay).recover_interrupted_creates()
        app.state.provider_relay.credit.recover()
        volcengine = VolcengineClient(resolved, database, vault=app.state.provider_relay.vault)
        app.state.volcengine = volcengine
        app.state.ark_cloud = ArkCloud(volcengine, app.state.maintenance_gate)
        app.state.ark_cloud.recover()
        app.state.storage = TosStorage(
            resolved, database, app.state.quota, app.state.maintenance_gate
        )
        app.state.system_monitor = DiskMonitor(
            database, resolved, maintenance_gate=app.state.maintenance_gate
        )
        maintenance = asyncio.create_task(app.state.storage.maintenance_loop())
        backup_maintenance = asyncio.create_task(app.state.backup.maintenance_loop())
        system_monitor_maintenance = asyncio.create_task(app.state.system_monitor.maintenance_loop())
        billing_maintenance = asyncio.create_task(app.state.billing.maintenance_loop())
        app.state.ark_bills = ArkBills(database, resolved, app.state.maintenance_gate, vault=app.state.provider_relay.vault)
        ark_sync = asyncio.create_task(app.state.ark_bills.run())
        cloud_work = asyncio.create_task(app.state.ark_cloud.run())
        video_maintenance = asyncio.create_task(
            app.state.provider_relay.video_maintenance_loop(app.state.maintenance_gate)
        )
        toc_wallet_maintenance = asyncio.create_task(
            app.state.toc_wallet.maintenance_loop(app.state.provider_relay)
        )
        async def model_rate_maintenance() -> None:
            while True:
                await asyncio.sleep(60)
                await asyncio.to_thread(app.state.model_rate.monitor.flush)
        model_rate_maintenance_task = asyncio.create_task(model_rate_maintenance())
        risk_checks = asyncio.create_task(app.state.key_risk.run())
        risk_delivery = asyncio.create_task(delivery_loop(app.state.key_risk))
        database.start_reuse()
        try:
            yield
        finally:
            database.stop_reuse()
            maintenance.cancel()
            backup_maintenance.cancel()
            system_monitor_maintenance.cancel()
            billing_maintenance.cancel()
            ark_sync.cancel()
            cloud_work.cancel()
            video_maintenance.cancel()
            toc_wallet_maintenance.cancel()
            model_rate_maintenance_task.cancel()
            risk_checks.cancel()
            risk_delivery.cancel()
            for task in (risk_checks, risk_delivery, ark_sync, cloud_work):
                with suppress(asyncio.CancelledError):
                    await task
            with suppress(asyncio.CancelledError):
                await maintenance
            with suppress(asyncio.CancelledError):
                await backup_maintenance
            with suppress(asyncio.CancelledError):
                await system_monitor_maintenance
            with suppress(asyncio.CancelledError):
                await billing_maintenance
            with suppress(asyncio.CancelledError):
                await video_maintenance
            with suppress(asyncio.CancelledError):
                await toc_wallet_maintenance
            with suppress(asyncio.CancelledError):
                await model_rate_maintenance_task
            await asyncio.to_thread(app.state.model_rate.monitor.flush)
            if app.state.call_log_writer.worker is not None:
                await app.state.call_log_writer.worker
            await app.state.provider_relay.aclose()
            await app.state.system_monitor.aclose()
            await volcengine.aclose()

    app = FastAPI(
        title="Star Proxy API",
        version="1.0.0",
        description="企业素材库与模型服务。",
        lifespan=lifespan,
        docs_url="/docs" if resolved.enable_api_docs else None,
        redoc_url="/redoc" if resolved.enable_api_docs else None,
        openapi_url="/openapi.json" if resolved.enable_api_docs else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.allowed_origins,
        allow_origin_regex=resolved.cors_origin_regex or None,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "Tx-User-Session-Id",
            "X-CSRF-Token",
        ],
        expose_headers=[
            "X-Request-Id", "X-Platform-Request-Id", "X-Platform-Meter-Version",
            "X-Platform-Usage-Status", "X-Platform-Usage-Characters",
            "X-Platform-Usage-Input-Tokens", "X-Platform-Usage-Output-Tokens",
            "X-Platform-Usage-Total-Tokens", "Retry-After", "X-Account-Risk",
        ],
    )
    app.add_middleware(ApiCallLoggingMiddleware)
    app.add_middleware(ModelQuotaLifetimeMiddleware)

    app.add_middleware(MaintenanceMiddleware)

    @app.middleware("http")
    async def customer_session_boundary(request, call_next):
        path = request.scope["path"]
        if (path in _PUBLIC_CUSTOMER_AUTH_PATHS and request.method == "POST"
                and (request.query_params.get("application") == "enterprise" or
                     path.startswith(("/api/customer/auth/phone/", "/api/customer/auth/username/",
                                      "/api/customer/auth/wechat/")))):
            origin = _origin_tuple(request.headers.get("origin"))
            if origin is None or origin != _origin_tuple(resolved.toc_public_base_url):
                return JSONResponse(status_code=403, content={
                    "error": {"code": "customer_origin_failed", "message": "请求来源校验失败"}
                })
        if not path.startswith("/api/customer/") or path in _PUBLIC_CUSTOMER_AUTH_PATHS:
            return await call_next(request)
        if request.method.upper() == "OPTIONS":
            return await call_next(request)

        try:
            principal = request.app.state.toc_auth.authenticate_session(
                request.cookies.get("toc_session"),
                passive=request.method == "GET" and request.headers.get("X-Workspace-Poll") == "1",
            )
        except ApiError as error:
            return JSONResponse(
                status_code=error.status_code,
                content={"error": {"code": error.code, "message": error.message}},
                headers=error.headers,
            )

        if principal.project_member and not path.startswith("/api/customer/studio/") and (request.method, path) not in {
            ("GET", "/api/customer/auth/session"), ("POST", "/api/customer/auth/logout"),
            ("GET", "/api/customer/security/events"),
            ("GET", "/api/customer/enterprise/access"), ("GET", "/api/customer/enterprise/access/guide"),
            ("GET", "/api/customer/enterprise/overview"), ("GET", "/api/customer/enterprise/project"),
            ("GET", "/api/customer/enterprise/usage"), ("GET", "/api/customer/bill-details"),
            ("GET", "/api/customer/enterprise/ark-bills"),
            ("POST", "/api/customer/bill-details"),
        }:
            return JSONResponse(status_code=403, content={"error": {
                "code": "enterprise_member_limited", "message": "子用户仅可使用授权项目并查看账单和用量，开通 Key 请联系企业负责人"
            }})
        if (principal.application_only and path not in {"/api/customer/auth/session", "/api/customer/auth/logout",
                                                        "/api/customer/key-requests"}
                and not path.startswith("/api/customer/key-requests/")):
            return JSONResponse(status_code=403, content={"error": {
                "code": "application_session_limited", "message": "当前会话仅用于企业首次接入申请"
            }})
        if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            settings = request.app.state.settings
            origin = _origin_tuple(request.headers.get("origin"))
            expected_origin = _origin_tuple(settings.toc_public_base_url)
            csrf_valid = request.app.state.toc_auth.csrf_token_matches(
                principal,
                request.cookies.get("toc_csrf"),
                request.headers.get("x-csrf-token"),
            )
            if origin is None or expected_origin is None or origin != expected_origin or not csrf_valid:
                return JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "code": "customer_csrf_failed",
                            "message": "请求来源或 CSRF 校验失败",
                        }
                    },
                )

        request.state.toc_principal = principal
        response = await call_next(request)
        if path.startswith("/api/customer/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.middleware("http")
    async def client_boundary(request, call_next):
        host = resolve_client(request.scope, resolved.trusted_proxy_cidrs)
        path = request.scope["path"]
        internal = path.startswith("/api/internal/")
        if internal and not allowed(host, resolved.admin_ip_allowlist):
            return JSONResponse(
                status_code=403,
                content={"error": {"code": "admin_ip_denied", "message": "当前网络无权访问管理服务"}},
                headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
            )
        response = await call_next(request)
        if path.startswith(("/oauth/", "/.well-known/oauth-", "/api/customer/mcp")) or path == "/mcp":
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Pragma"] = "no-cache"
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Robots-Tag"] = "noindex"
        elif internal or path.startswith(("/api/customer/", "/api/v3/")) or path in {"/api/auth/me", "/v1/models", "/v1/pricing"}:
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Robots-Tag"] = "noindex"
        return response

    install_error_handlers(app)
    app.include_router(admin.router)
    app.include_router(auth.router)
    app.include_router(customer_auth.router)
    app.include_router(customer_keys.router)
    app.include_router(customer_models.router)
    app.include_router(customer_models.public_router)
    app.include_router(customer_wallet.router)
    app.include_router(access.router)
    app.include_router(finance.router)
    app.include_router(oauth.router)
    app.include_router(transport.router)
    app.include_router(studio.router)
    app.include_router(enterprises.router)
    app.include_router(key_requests.router)
    app.include_router(key_access.router)
    app.include_router(key_risk.router)
    app.include_router(internal.router)
    app.include_router(onboarding.router)
    app.include_router(ark_keys.router)
    app.include_router(ark_cloud.router)
    app.include_router(providers.router)
    app.include_router(billing.router)
    app.include_router(enterprise_credit.router)
    app.include_router(assets.router)
    app.include_router(openai_compat.router)
    app.include_router(vega_images.router)
    app.include_router(model_rates.router)
    app.include_router(ark_compat.router)
    app.include_router(vega.router)

    @app.get("/health", tags=["系统"])
    def health() -> dict[str, str | bool]:
        return {
            "status": "ok",
            "service": "avatar-proxy-api",
            "maintenance": bool(getattr(app.state, "maintenance_gate", None) and app.state.maintenance_gate.active),
        }

    return app


app = create_app()
