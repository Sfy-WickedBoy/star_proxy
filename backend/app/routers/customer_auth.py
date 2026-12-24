from dataclasses import replace

from fastapi import APIRouter, BackgroundTasks, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from ..config import Settings
from ..enterprise import has_invitations, workspace_membership
from ..errors import ApiError
from ..toc_auth import EmailAction, TocEmailSender
from ..toc_login_settings import configured
from ..toc_phone import RESEND_INTERVAL, PhoneLogin, VolcSmsSender
from ..toc_readiness import account_only, evaluate_toc_readiness
from ..toc_wechat import STATE_TTL, WechatLogin


router = APIRouter(prefix="/api/customer/auth", tags=["ToC 账户认证"])


class Credentials(BaseModel):
    email: str
    password: str


class UsernameCredentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(max_length=64)
    password: SecretStr = Field(min_length=1, max_length=256)


class UsernamePasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(max_length=64)
    recoveryCode: SecretStr = Field(min_length=1, max_length=64)
    newPassword: SecretStr = Field(min_length=1, max_length=256)


class WechatTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: SecretStr = Field(min_length=1, max_length=1024)
    clientState: str = Field(min_length=1, max_length=256)


class CurrentPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    currentPassword: SecretStr = Field(min_length=1, max_length=128)


class EmailRequest(BaseModel):
    email: str


class EmailVerificationCode(BaseModel):
    email: str
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    password: SecretStr | None = Field(default=None, max_length=128)


class TokenRequest(BaseModel):
    token: str


class PasswordReset(TokenRequest):
    newPassword: str


class PhoneRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(min_length=1, max_length=32)


class PhoneCode(PhoneRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class PhoneBinding(PhoneCode):
    currentPassword: SecretStr = Field(min_length=1, max_length=128)


def _phone_ready(request: Request) -> PhoneLogin:
    state = request.app.state
    settings = state.toc_login.effective()
    if not settings.toc_sms_configured or not evaluate_toc_readiness(settings, request.app.state.database).ready:
        raise ApiError("短信验证暂不可用", 503, "sms_unavailable")
    if settings is state.settings:
        return state.toc_phone
    return PhoneLogin(state.toc_auth, VolcSmsSender(settings, state.toc_phone.sender.transport))


def _source(request: Request) -> str | None:
    return request.client.host if request.client else None


def _available_methods(request: Request, settings: Settings) -> dict[str, bool]:
    ready = evaluate_toc_readiness(settings, request.app.state.database).ready
    return {
        name: enabled and (ready or (name == "username" and account_only(settings)))
        for name, enabled in configured(settings).items()
    }


def _require_ready(request: Request, method: str = "email") -> Settings:
    settings = request.app.state.toc_login.effective()
    if not _available_methods(request, settings)[method]:
        raise ApiError("ToC 工作台暂不可用", 503, "toc_workbench_unavailable")
    return settings


def _queue_action(request: Request, background_tasks: BackgroundTasks,
                  action: EmailAction | None, settings: Settings) -> None:
    if action is not None:
        sender = request.app.state.toc_email_sender
        if settings is not sender.settings:
            sender = TocEmailSender(settings, sender.delivery)
        background_tasks.add_task(sender.send_action_link, action)


def _email_access(request: Request, *, sending: bool = False) -> tuple[Settings, bool]:
    state = request.app.state
    settings = state.toc_login.effective()
    personal = evaluate_toc_readiness(settings, state.database).ready
    application = request.query_params.get("application") == "enterprise"
    if not settings.toc_email_delivery_configured or (
        not application and not personal and not has_invitations(state.database)
    ):
        raise ApiError("工作台暂不可用", 503, "toc_workbench_unavailable")
    if sending:
        state.toc_auth.throttle("email-send", _source(request), 20)
    return settings, not personal and not application


def _with_workspace(request: Request, account: dict, session_id: str) -> dict:
    state = request.app.state
    with state.database.connect() as db:
        db.execute("BEGIN")
        if db.execute("SELECT 1 FROM toc_application_sessions WHERE session_id=?", (session_id,)).fetchone():
            return {"id": account["id"], "email": account["email"], "applicationOnly": True}
        company = workspace_membership(db, account["id"], session_id)
        if company and company.get("isMember"):
            return {**account, "enterprise": company, "personalWorkspaceReady": False}
    if state.settings.toc_key_creation_mode == "approval":
        account = {**account, "keyApprovalRequired": True}
    if not company:
        return account
    ready = evaluate_toc_readiness(state.toc_login.effective(), state.database).ready
    return {**account, "enterprise": company, "personalWorkspaceReady": ready}


def _authenticated_customer_response(request: Request, response: Response, session: dict[str, object],
                                     *, event: str | None = "login.email") -> dict[str, object]:
    settings = request.app.state.settings
    if event:
        db = request.app.state.database
        with db.connect() as connection:
            # Limit this session before returning either cookie, including for existing users.
            if event == "login.email" and request.query_params.get("application") == "enterprise":
                connection.execute("INSERT INTO toc_application_sessions(session_id) VALUES (?)", (session["sessionId"],))
            db.record_customer_event(connection, session["account"]["id"], event, _source(request))
    response.set_cookie(
        key="toc_session",
        value=str(session["sessionToken"]),
        max_age=settings.toc_session_absolute_seconds,
        path="/",
        secure=settings.toc_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.set_cookie(
        key="toc_csrf",
        value=str(session["csrfToken"]),
        max_age=settings.toc_session_absolute_seconds,
        path="/",
        secure=settings.toc_cookie_secure,
        httponly=False,
        samesite="lax",
    )
    return {
        "authenticated": True,
        "account": _with_workspace(request, session["account"], session["sessionId"]),
        "csrfToken": session["csrfToken"],
        "absoluteExpiresAt": session["absoluteExpiresAt"],
    }


@router.get("/methods")
def methods(request: Request) -> dict[str, bool]:
    settings = request.app.state.toc_login.effective()
    if request.query_params.get("application") == "enterprise":
        return {"email": settings.toc_email_delivery_configured}
    result = _available_methods(request, settings)
    if not result["email"] and settings.toc_email_delivery_configured and has_invitations(request.app.state.database):
        result.update(email=True, enterpriseOnly=True)
    return result


@router.post("/username/register", status_code=201)
def username_register(payload: UsernameCredentials, request: Request, response: Response) -> dict:
    _require_ready(request, "username")
    session = request.app.state.toc_auth.register_username(
        payload.username, payload.password.get_secret_value(), _source(request),
    )
    result = _authenticated_customer_response(request, response, session, event=None)
    return {**result, "recoveryCode": session["recoveryCode"]}


@router.post("/username/login")
def username_login(payload: UsernameCredentials, request: Request, response: Response) -> dict:
    _require_ready(request, "username")
    session = request.app.state.toc_auth.login_username(
        payload.username, payload.password.get_secret_value(), _source(request),
    )
    return _authenticated_customer_response(request, response, session, event="login.username")


@router.post("/username/recovery-code")
def replace_recovery_code(payload: CurrentPassword, request: Request) -> dict[str, str]:
    _require_ready(request, "username")
    code = request.app.state.toc_auth.replace_recovery_code(
        request.state.toc_principal, payload.currentPassword.get_secret_value(), _source(request),
    )
    return {"recoveryCode": code}


@router.post("/username/password-reset")
def reset_username_password(payload: UsernamePasswordReset, request: Request) -> dict[str, str]:
    _require_ready(request, "username")
    request.app.state.toc_auth.reset_username_password(
        payload.username, payload.recoveryCode.get_secret_value(), payload.newPassword.get_secret_value(), _source(request),
    )
    return {"message": "密码已重置，请使用新密码登录。登录后请在「账号安全」生成新的恢复码。"}


def _wechat(request: Request) -> WechatLogin:
    return WechatLogin(request.app.state.toc_auth, _require_ready(request, "wechat"))


_WECHAT_PATH = "/api/customer/auth/wechat"


@router.post("/wechat/start")
def wechat_start(request: Request, response: Response) -> dict:
    url, browser = _wechat(request).start(_source(request))
    response.set_cookie("toc_wechat", browser, max_age=STATE_TTL, path=_WECHAT_PATH,
                        httponly=True, secure=True, samesite="lax")
    return {"url": url}


@router.post("/wechat/complete")
def wechat_complete(payload: WechatTicket, request: Request, response: Response) -> dict:
    session = _wechat(request).finish(payload.ticket.get_secret_value(), payload.clientState,
                                      request.cookies.get("toc_wechat"), _source(request))
    response.delete_cookie("toc_wechat", path=_WECHAT_PATH, secure=True, httponly=True)
    return _authenticated_customer_response(request, response, session, event=None)


@router.post("/wechat/bind/start")
def wechat_bind_start(payload: CurrentPassword, request: Request, response: Response) -> dict:
    url, browser = _wechat(request).start(
        _source(request), request.state.toc_principal, payload.currentPassword.get_secret_value(),
    )
    response.set_cookie("toc_wechat", browser, max_age=STATE_TTL, path=_WECHAT_PATH,
                        httponly=True, secure=True, samesite="lax")
    return {"url": url}


@router.post("/wechat/bind/complete")
def wechat_bind_complete(payload: WechatTicket, request: Request, response: Response) -> dict:
    result = _wechat(request).finish(payload.ticket.get_secret_value(), payload.clientState,
                                     request.cookies.get("toc_wechat"), _source(request), request.state.toc_principal)
    response.delete_cookie("toc_wechat", path=_WECHAT_PATH, secure=True, httponly=True)
    return result


@router.post("/phone/request", status_code=202)
def request_phone_login(payload: PhoneRequest, request: Request) -> dict:
    _phone_ready(request).send(payload.phone, _source(request))
    return {"resendAfterSeconds": RESEND_INTERVAL}


@router.post("/phone/login")
def phone_login(payload: PhoneCode, request: Request, response: Response) -> dict:
    session = _phone_ready(request).verify(payload.phone, payload.code, _source(request))
    return _authenticated_customer_response(request, response, session, event=None)


@router.post("/phone/bind/request", status_code=202)
def request_binding(payload: PhoneRequest, request: Request) -> dict:
    phone = _phone_ready(request)
    principal = request.state.toc_principal
    if principal.phone_masked or not (principal.email or principal.username):
        raise ApiError("此账号不支持再次绑定手机号", 409, "phone_already_bound")
    phone.send(payload.phone, _source(request), principal.account_id)
    return {"resendAfterSeconds": RESEND_INTERVAL}


@router.post("/phone/bind")
def bind_phone(payload: PhoneBinding, request: Request) -> dict:
    return _phone_ready(request).verify(
        payload.phone, payload.code, _source(request), request.state.toc_principal,
        payload.currentPassword.get_secret_value(),
    )


@router.post("/register", status_code=202)
def register(
    payload: Credentials,
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, object]:
    settings, restricted = _email_access(request, sending=True)
    action = request.app.state.toc_auth.register(payload.email, payload.password, invited_only=restricted)
    _queue_action(request, background_tasks, action, settings)
    return {
        "message": "如果该邮箱可以注册，验证码将发送至该邮箱。请检查收件箱和垃圾邮件。",
        "resendAfterSeconds": 60,
    }


@router.post("/verify-email")
def verify_email(payload: TokenRequest, request: Request, response: Response) -> dict[str, object]:
    _require_ready(request)
    session = request.app.state.toc_auth.verify_email(payload.token)
    return _authenticated_customer_response(request, response, session)


@router.post("/verify-email-code")
def verify_email_code(
    payload: EmailVerificationCode,
    request: Request,
    response: Response,
) -> dict[str, object]:
    _, restricted = _email_access(request)
    if request.query_params.get("application") == "enterprise" and not payload.password:
        raise ApiError("请重新确认邮箱和密码", 422, "invalid_customer_password")
    session = request.app.state.toc_auth.verify_email_code(
        payload.email, payload.code, payload.password.get_secret_value() if payload.password is not None else None,
        invited_only=restricted,
    )
    return _authenticated_customer_response(request, response, session)


@router.post("/resend-verification", status_code=202)
def resend_verification(
    payload: EmailRequest,
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, object]:
    settings, restricted = _email_access(request, sending=True)
    action = request.app.state.toc_auth.resend_verification(payload.email, invited_only=restricted)
    _queue_action(request, background_tasks, action, settings)
    return {
        "message": "如果该邮箱需要验证且未超过发送频率限制，新验证码将发送至该邮箱。请检查收件箱和垃圾邮件。",
        "resendAfterSeconds": 60,
    }


@router.post("/login")
def login(payload: Credentials, request: Request, response: Response) -> dict[str, object]:
    _, restricted = _email_access(request)
    session = request.app.state.toc_auth.login(payload.email, payload.password, invited_only=restricted)
    return _authenticated_customer_response(request, response, session)


@router.get("/session")
def current_session(request: Request) -> dict[str, object]:
    principal = request.state.toc_principal
    csrf_token = request.cookies.get("toc_csrf")
    if not request.app.state.toc_auth.csrf_token_matches(principal, csrf_token, csrf_token):
        raise ApiError("客户会话无效或已过期", 401, "customer_session_required")
    return {
        "authenticated": True,
        "account": _with_workspace(request, principal.account, principal.session_id),
        "csrfToken": csrf_token,
    }


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, str]:
    principal = request.state.toc_principal
    request.app.state.toc_auth.revoke_session(principal.session_id)
    db = request.app.state.database
    with db.connect() as connection:
        db.record_customer_event(connection, principal.account_id, "logout", _source(request))
    secure = request.app.state.settings.toc_cookie_secure
    response.delete_cookie("toc_session", path="/", secure=secure, httponly=True, samesite="lax")
    response.delete_cookie("toc_csrf", path="/", secure=secure, httponly=False, samesite="lax")
    return {"message": "已退出工作台"}


@router.post("/password-reset/request", status_code=202)
def request_password_reset(
    payload: EmailRequest,
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    settings, restricted = _email_access(request, sending=True)
    action = request.app.state.toc_auth.request_password_reset(payload.email, invited_only=restricted)
    if action and request.query_params.get("application") == "enterprise":
        action = replace(action, enterprise_application=True)
    _queue_action(request, background_tasks, action, settings)
    return {"message": "如果该邮箱对应有效账户，密码重置邮件将发送至该邮箱"}


@router.post("/password-reset/complete")
def complete_password_reset(payload: PasswordReset, request: Request) -> dict[str, str]:
    _, restricted = _email_access(request)
    request.app.state.toc_auth.reset_password(payload.token, payload.newPassword, _source(request), invited_only=restricted)
    return {"message": "密码已重置，请使用新密码登录"}
