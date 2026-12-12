from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import smtplib
import ssl
import time
import uuid
from dataclasses import dataclass
from email.message import EmailMessage
from urllib.parse import quote
from typing import Callable, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

from .config import Settings
from .database import Database
from .errors import ApiError


logger = logging.getLogger(__name__)
_EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_TOKEN_TTL_SECONDS = {"verify_email": 10 * 60, "reset_password": 60 * 60}
_EMAIL_CODE_LENGTH = 6
_EMAIL_CODE_MAX_ATTEMPTS = 5
_EMAIL_SEND_COOLDOWN_SECONDS = 60
_EMAIL_SEND_MAX_PER_HOUR = 5


@dataclass(frozen=True)
class EmailAction:
    recipient: str
    purpose: Literal["verify_email", "reset_password"]
    token: str


@dataclass(frozen=True)
class TocPrincipal:
    account_id: str
    email: str
    session_id: str
    csrf_token_hash: str
    phone_masked: str | None = None


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_email(value: str) -> str:
    normalized = value.strip().casefold()
    if len(normalized) > 254 or not _EMAIL_PATTERN.fullmatch(normalized):
        raise ApiError("请输入有效邮箱地址", 422, "invalid_email")
    return normalized


def validate_customer_password(password: str, email: str) -> None:
    if len(password) < 14 or len(password) > 128:
        raise ApiError("密码长度必须为 14 到 128 个字符", 422, "invalid_customer_password")
    if password.casefold() == email.casefold():
        raise ApiError("密码不能与邮箱相同", 422, "invalid_customer_password")


class TocEmailSender:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send_action_link(self, action: EmailAction) -> None:
        if not self.settings.toc_email_delivery_configured:
            logger.warning("ToC 事务邮件未发送：配置不完整")
            return

        if action.purpose == "verify_email":
            subject = "Star Proxy 邮箱验证码"
            body = (
                f"你的 Star Proxy 邮箱验证码是：{action.token}\n\n"
                "验证码 10 分钟内有效，只能使用一次。请勿将验证码转发给他人。\n"
            )
        else:
            subject = "重置你的 Star Proxy 密码"
            link = (
                f"{self.settings.toc_public_base_url.rstrip('/')}/workspace/reset-password"
                f"?token={quote(action.token, safe='')}"
            )
            body = f"请在一小时内打开以下链接重置密码：\n\n{link}\n"

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.settings.toc_email_from.strip()
        message["To"] = action.recipient
        message.set_content(body)

        context = ssl.create_default_context()
        try:
            if self.settings.toc_email_smtp_security == "ssl":
                client = smtplib.SMTP_SSL(
                    self.settings.toc_email_smtp_host,
                    self.settings.toc_email_smtp_port,
                    timeout=self.settings.toc_email_smtp_timeout_seconds,
                    context=context,
                )
            else:
                client = smtplib.SMTP(
                    self.settings.toc_email_smtp_host,
                    self.settings.toc_email_smtp_port,
                    timeout=self.settings.toc_email_smtp_timeout_seconds,
                )
            with client:
                if self.settings.toc_email_smtp_security == "starttls":
                    client.ehlo()
                    client.starttls(context=context)
                    client.ehlo()
                username = self.settings.toc_email_smtp_username.strip()
                password = self.settings.toc_email_smtp_password
                if username and password is not None:
                    client.login(username, password.get_secret_value())
                refused = client.send_message(
                    message,
                    from_addr=message["From"],
                    to_addrs=[action.recipient],
                )
                if refused:
                    raise smtplib.SMTPRecipientsRefused(refused)
        except (OSError, smtplib.SMTPException) as error:
            # The verification/reset request stays generic; never log the address, link or SMTP response.
            logger.warning("ToC 事务邮件发送失败：purpose=%s error=%s", action.purpose, type(error).__name__)


class TocAuthService:
    def __init__(
        self,
        database: Database,
        settings: Settings,
        *,
        clock: Callable[[], float] = time.time,
        password_hasher: PasswordHasher | None = None,
    ) -> None:
        self.database = database
        self.settings = settings
        self.clock = clock
        self.password_hasher = password_hasher or PasswordHasher(
            time_cost=settings.admin_argon2_time_cost,
            memory_cost=settings.admin_argon2_memory_cost,
            parallelism=settings.admin_argon2_parallelism,
        )
        self._dummy_hash = self.password_hasher.hash(secrets.token_urlsafe(24))

    def _issue_email_action(
        self,
        connection,
        *,
        account_id: str,
        recipient: str,
        purpose: Literal["verify_email", "reset_password"],
        now: int,
    ) -> EmailAction:
        connection.execute(
            "UPDATE toc_email_tokens SET consumed_at=CURRENT_TIMESTAMP "
            "WHERE account_id=? AND purpose=? AND consumed_at IS NULL",
            (account_id, purpose),
        )
        token = (
            f"{secrets.randbelow(10 ** _EMAIL_CODE_LENGTH):0{_EMAIL_CODE_LENGTH}d}"
            if purpose == "verify_email"
            else secrets.token_urlsafe(32)
        )
        token_hash = self.password_hasher.hash(token) if purpose == "verify_email" else _digest(token)
        connection.execute(
            "INSERT INTO toc_email_tokens(id,account_id,purpose,token_hash,expires_at,issued_at,attempt_count) "
            "VALUES (?,?,?,?,?,?,0)",
            (
                f"ttok_{uuid.uuid4().hex}",
                account_id,
                purpose,
                token_hash,
                str(now + _TOKEN_TTL_SECONDS[purpose]),
                now,
            ),
        )
        return EmailAction(recipient=recipient, purpose=purpose, token=token)

    @staticmethod
    def _can_issue_verification(connection, account_id: str, now: int) -> bool:
        recent = connection.execute(
            "SELECT COUNT(*) AS send_count,MAX(issued_at) AS last_issued_at "
            "FROM toc_email_tokens WHERE account_id=? AND purpose='verify_email' AND issued_at>?",
            (account_id, now - 60 * 60),
        ).fetchone()
        last_issued_at = recent["last_issued_at"]
        return (
            int(recent["send_count"]) < _EMAIL_SEND_MAX_PER_HOUR
            and (last_issued_at is None or now - int(last_issued_at) >= _EMAIL_SEND_COOLDOWN_SECONDS)
        )

    def register(self, email: str, password: str) -> EmailAction | None:
        normalized = normalize_email(email)
        validate_customer_password(password, normalized)
        password_hash = self.password_hasher.hash(password)
        now = int(self.clock())
        action: EmailAction | None = None

        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT id,email,status FROM toc_accounts WHERE email_normalized=?",
                (normalized,),
            ).fetchone()
            if existing is None:
                account_id = f"tacc_{uuid.uuid4().hex}"
                recipient = email.strip()
                connection.execute(
                    "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status) "
                    "VALUES (?,?,?,?, 'pending_email')",
                    (account_id, recipient, normalized, password_hash),
                )
                connection.execute(
                    "INSERT INTO toc_wallet_accounts(account_id) VALUES (?)", (account_id,)
                )
                action = self._issue_email_action(
                    connection,
                    account_id=account_id,
                    recipient=recipient,
                    purpose="verify_email",
                    now=now,
                )
            elif existing["status"] == "pending_email":
                if self._can_issue_verification(connection, existing["id"], now):
                    action = self._issue_email_action(
                        connection,
                        account_id=existing["id"],
                        recipient=existing["email"],
                        purpose="verify_email",
                        now=now,
                    )
        return action

    def resend_verification(self, email: str) -> EmailAction | None:
        normalized = normalize_email(email)
        now = int(self.clock())
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute(
                "SELECT id,email,status FROM toc_accounts WHERE email_normalized=?",
                (normalized,),
            ).fetchone()
            if account is None or account["status"] != "pending_email":
                return None
            if not self._can_issue_verification(connection, account["id"], now):
                return None
            return self._issue_email_action(
                connection,
                account_id=account["id"],
                recipient=account["email"],
                purpose="verify_email",
                now=now,
            )

    def _create_session_in_connection(self, connection, account_id: str, email: str, now: int) -> dict[str, object]:
        session_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        session_id = f"tses_{uuid.uuid4().hex}"
        idle_expires_at = now + self.settings.toc_session_idle_seconds
        absolute_expires_at = now + self.settings.toc_session_absolute_seconds
        connection.execute(
            "INSERT INTO toc_sessions("
            "id,account_id,token_hash,csrf_token_hash,created_at,last_seen_at,"
            "idle_expires_at,absolute_expires_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                session_id,
                account_id,
                _digest(session_token),
                _digest(csrf_token),
                str(now),
                str(now),
                str(idle_expires_at),
                str(absolute_expires_at),
            ),
        )
        identity = connection.execute(
            "SELECT masked_number FROM toc_phone_identities WHERE account_id=?", (account_id,)
        ).fetchone()
        return {
            "account": {"id": account_id, "email": email, **({"phoneMasked": identity[0]} if identity else {})},
            "sessionId": session_id,
            "sessionToken": session_token,
            "csrfToken": csrf_token,
            "absoluteExpiresAt": absolute_expires_at,
        }

    def verify_email(self, token: str) -> dict[str, object]:
        now = int(self.clock())
        session: dict[str, object] | None = None
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT t.id,t.account_id,t.expires_at,t.consumed_at,a.status,a.email "
                "FROM toc_email_tokens t JOIN toc_accounts a ON a.id=t.account_id "
                "WHERE t.token_hash=? AND t.purpose='verify_email'",
                (_digest(token),),
            ).fetchone()
            if (
                row is None
                or row["consumed_at"] is not None
                or int(row["expires_at"]) <= now
                or row["status"] != "pending_email"
            ):
                raise ApiError("验证链接无效或已过期", 400, "invalid_email_token")
            connection.execute(
                "UPDATE toc_email_tokens SET consumed_at=CURRENT_TIMESTAMP WHERE id=?",
                (row["id"],),
            )
            connection.execute(
                "UPDATE toc_accounts SET status='active',email_verified_at=CURRENT_TIMESTAMP,"
                "updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='pending_email'",
                (row["account_id"],),
            )
            session = self._create_session_in_connection(connection, row["account_id"], row["email"], now)
        assert session is not None
        return session

    def verify_email_code(self, email: str, code: str) -> dict[str, object]:
        normalized = normalize_email(email)
        if not re.fullmatch(r"\d{6}", code):
            raise ApiError("验证码无效或已过期，请检查后重试", 400, "invalid_email_code")

        now = int(self.clock())
        session: dict[str, object] | None = None
        verification_attempted = False
        invalid = False
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute(
                "SELECT id,email,status FROM toc_accounts WHERE email_normalized=?",
                (normalized,),
            ).fetchone()
            token = None
            if account is not None and account["status"] == "pending_email":
                token = connection.execute(
                    "SELECT id,token_hash,expires_at,consumed_at,attempt_count "
                    "FROM toc_email_tokens WHERE account_id=? AND purpose='verify_email' "
                    "AND consumed_at IS NULL ORDER BY issued_at DESC LIMIT 1",
                    (account["id"],),
                ).fetchone()

            if (
                account is None
                or account["status"] != "pending_email"
                or token is None
                or int(token["expires_at"]) <= now
                or int(token["attempt_count"]) >= _EMAIL_CODE_MAX_ATTEMPTS
            ):
                invalid = True
            else:
                verification_attempted = True
                try:
                    code_matches = self.password_hasher.verify(token["token_hash"], code)
                except VerificationError:
                    code_matches = False
                if not code_matches:
                    connection.execute(
                        "UPDATE toc_email_tokens SET attempt_count=attempt_count+1 WHERE id=?",
                        (token["id"],),
                    )
                    invalid = True
                else:
                    connection.execute(
                        "UPDATE toc_email_tokens SET consumed_at=CURRENT_TIMESTAMP WHERE id=?",
                        (token["id"],),
                    )
                    connection.execute(
                        "UPDATE toc_accounts SET status='active',email_verified_at=CURRENT_TIMESTAMP,"
                        "updated_at=CURRENT_TIMESTAMP WHERE id=? AND status='pending_email'",
                        (account["id"],),
                    )
                    session = self._create_session_in_connection(
                        connection, account["id"], account["email"], now
                    )

        if invalid:
            if not verification_attempted:
                try:
                    self.password_hasher.verify(self._dummy_hash, code)
                except VerificationError:
                    pass
            raise ApiError("验证码无效或已过期，请检查后重试", 400, "invalid_email_code")
        assert session is not None
        return session

    def request_password_reset(self, email: str) -> EmailAction | None:
        normalized = normalize_email(email)
        now = int(self.clock())
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute(
                "SELECT id,email,status FROM toc_accounts WHERE email_normalized=?",
                (normalized,),
            ).fetchone()
            if account is None or account["status"] != "active":
                return None
            return self._issue_email_action(
                connection,
                account_id=account["id"],
                recipient=account["email"],
                purpose="reset_password",
                now=now,
            )

    def reset_password(self, token: str, new_password: str, source_ip: str | None = None) -> None:
        token_hash = _digest(token)
        now = int(self.clock())
        with self.database.connect() as connection:
            preview = connection.execute(
                "SELECT t.account_id,t.expires_at,t.consumed_at,a.email,a.status "
                "FROM toc_email_tokens t JOIN toc_accounts a ON a.id=t.account_id "
                "WHERE t.token_hash=? AND t.purpose='reset_password'",
                (token_hash,),
            ).fetchone()
        if (
            preview is None
            or preview["consumed_at"] is not None
            or int(preview["expires_at"]) <= now
            or preview["status"] != "active"
        ):
            raise ApiError("重置链接无效或已过期", 400, "invalid_password_reset_token")

        normalized = normalize_email(preview["email"])
        validate_customer_password(new_password, normalized)
        password_hash = self.password_hasher.hash(new_password)
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT t.id,t.account_id,t.expires_at,t.consumed_at,a.email_normalized,a.status "
                "FROM toc_email_tokens t JOIN toc_accounts a ON a.id=t.account_id "
                "WHERE t.token_hash=? AND t.purpose='reset_password'",
                (token_hash,),
            ).fetchone()
            if (
                row is None
                or row["consumed_at"] is not None
                or int(row["expires_at"]) <= now
                or row["status"] != "active"
            ):
                raise ApiError("重置链接无效或已过期", 400, "invalid_password_reset_token")
            connection.execute(
                "UPDATE toc_accounts SET password_hash=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (password_hash, row["account_id"]),
            )
            connection.execute(
                "UPDATE toc_email_tokens SET consumed_at=CURRENT_TIMESTAMP "
                "WHERE account_id=? AND purpose='reset_password' AND consumed_at IS NULL",
                (row["account_id"],),
            )
            connection.execute(
                "UPDATE toc_sessions SET revoked_at=CURRENT_TIMESTAMP "
                "WHERE account_id=? AND revoked_at IS NULL",
                (row["account_id"],),
            )
            connection.execute(
                "DELETE FROM toc_auth_login_limits WHERE identifier_hash=?",
                (_digest(f"login:{row['email_normalized']}"),),
            )
            connection.execute("UPDATE toc_sms_challenges SET code_digest=NULL WHERE account_id=?", (row["account_id"],))
            self.database.record_customer_event(connection, row["account_id"], "password.reset", source_ip)

    def verify_binding_password(self, account_id: str, password: str) -> str:
        now = int(self.clock())
        identifier = _digest(f"phone-bind:{account_id}")
        self._check_login_limit(identifier, now)
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT password_hash FROM toc_accounts WHERE id=? AND status='active' AND email_verified_at IS NOT NULL",
                (account_id,),
            ).fetchone()
        try:
            valid = row is not None and self.password_hasher.verify(row[0], password)
        except VerificationError:
            valid = False
        if not valid:
            self._record_login_failure(identifier, now)
            raise ApiError("当前密码验证失败", 403, "phone_binding_verification_failed")
        return row[0]

    def _check_login_limit(self, identifier_hash: str, now: int) -> None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT locked_until FROM toc_auth_login_limits WHERE identifier_hash=?",
                (identifier_hash,),
            ).fetchone()
        if row and row["locked_until"] is not None and int(row["locked_until"]) > now:
            retry = max(1, int(row["locked_until"]) - now)
            raise ApiError(
                "登录失败次数过多，请稍后再试",
                429,
                "toc_login_rate_limited",
                headers={"Retry-After": str(retry)},
            )

    def _record_login_failure(self, identifier_hash: str, now: int) -> None:
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT failed_attempts,window_started_at FROM toc_auth_login_limits "
                "WHERE identifier_hash=?",
                (identifier_hash,),
            ).fetchone()
            if row is None or now - int(row["window_started_at"]) >= self.settings.toc_login_window_seconds:
                failures = 1
                window_started_at = now
            else:
                failures = int(row["failed_attempts"]) + 1
                window_started_at = int(row["window_started_at"])
            locked_until = (
                now + self.settings.toc_login_lock_seconds
                if failures >= self.settings.toc_login_max_failures
                else None
            )
            connection.execute(
                "INSERT INTO toc_auth_login_limits(identifier_hash,failed_attempts,window_started_at,locked_until) "
                "VALUES (?,?,?,?) ON CONFLICT(identifier_hash) DO UPDATE SET "
                "failed_attempts=excluded.failed_attempts,window_started_at=excluded.window_started_at,"
                "locked_until=excluded.locked_until,updated_at=CURRENT_TIMESTAMP",
                (identifier_hash, failures, window_started_at, locked_until),
            )
        if locked_until is not None:
            retry = max(1, locked_until - now)
            raise ApiError(
                "登录失败次数过多，请稍后再试",
                429,
                "toc_login_rate_limited",
                headers={"Retry-After": str(retry)},
            )

    def login(self, email: str, password: str) -> dict[str, object]:
        normalized = normalize_email(email)
        now = int(self.clock())
        identifier_hash = _digest(f"login:{normalized}")
        self._check_login_limit(identifier_hash, now)
        with self.database.connect() as connection:
            account = connection.execute(
                "SELECT * FROM toc_accounts WHERE email_normalized=?", (normalized,)
            ).fetchone()

        candidate_hash = account["password_hash"] if account is not None else self._dummy_hash
        try:
            password_matches = self.password_hasher.verify(candidate_hash, password)
        except (VerifyMismatchError, VerificationError):
            password_matches = False
        if (
            account is None
            or not password_matches
            or account["status"] != "active"
            or account["email_verified_at"] is None
        ):
            self._record_login_failure(identifier_hash, now)
            raise ApiError("邮箱或密码错误", 401, "invalid_customer_credentials")

        account_changed = False
        session: dict[str, object] | None = None
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current_account = connection.execute(
                "SELECT id,email,status,email_verified_at,password_hash FROM toc_accounts "
                "WHERE id=?",
                (account["id"],),
            ).fetchone()
            if (
                current_account is None
                or current_account["status"] != "active"
                or current_account["email_verified_at"] is None
                or current_account["password_hash"] != account["password_hash"]
            ):
                account_changed = True
            else:
                session = self._create_session_in_connection(
                    connection, current_account["id"], current_account["email"], now
                )
                connection.execute(
                    "DELETE FROM toc_auth_login_limits WHERE identifier_hash=?", (identifier_hash,)
                )
        if account_changed or current_account is None:
            self._record_login_failure(identifier_hash, now)
            raise ApiError("邮箱或密码错误", 401, "invalid_customer_credentials")
        assert session is not None
        return session

    def authenticate_session(self, session_token: str | None) -> TocPrincipal:
        if not session_token:
            raise ApiError("客户会话无效或已过期", 401, "customer_session_required")
        now = int(self.clock())
        principal: TocPrincipal | None = None
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT s.id,s.account_id,s.csrf_token_hash,s.last_seen_at,s.idle_expires_at,"
                "s.absolute_expires_at,s.revoked_at,a.email,a.status,a.email_verified_at,p.masked_number "
                "FROM toc_sessions s JOIN toc_accounts a ON a.id=s.account_id "
                "LEFT JOIN toc_phone_identities p ON p.account_id=a.id "
                "WHERE s.token_hash=?",
                (_digest(session_token),),
            ).fetchone()
            if row is not None:
                invalid = (
                    row["revoked_at"] is not None
                    or row["status"] != "active"
                    or (row["email_verified_at"] is None and not row["masked_number"])
                    or int(row["idle_expires_at"]) <= now
                    or int(row["absolute_expires_at"]) <= now
                )
                if invalid:
                    connection.execute(
                        "UPDATE toc_sessions SET revoked_at=COALESCE(revoked_at,CURRENT_TIMESTAMP) "
                        "WHERE id=?",
                        (row["id"],),
                    )
                else:
                    if now - int(row["last_seen_at"]) >= 60:
                        next_idle_expiry = min(
                            now + self.settings.toc_session_idle_seconds,
                            int(row["absolute_expires_at"]),
                        )
                        connection.execute(
                            "UPDATE toc_sessions SET last_seen_at=?,idle_expires_at=? WHERE id=?",
                            (str(now), str(next_idle_expiry), row["id"]),
                        )
                    principal = TocPrincipal(
                        account_id=row["account_id"],
                        email=row["email"],
                        session_id=row["id"],
                        csrf_token_hash=row["csrf_token_hash"],
                        phone_masked=row["masked_number"],
                    )
        if principal is None:
            raise ApiError("客户会话无效或已过期", 401, "customer_session_required")
        return principal

    def revoke_session(self, session_id: str) -> None:
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE toc_sessions SET revoked_at=COALESCE(revoked_at,CURRENT_TIMESTAMP) WHERE id=?",
                (session_id,),
            )

    @staticmethod
    def csrf_token_matches(principal: TocPrincipal, cookie_token: str | None, header_token: str | None) -> bool:
        if not cookie_token or not header_token:
            return False
        if not hmac.compare_digest(cookie_token, header_token):
            return False
        return hmac.compare_digest(_digest(header_token), principal.csrf_token_hash)
