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
from .enterprise import invited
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
    enterprise_application: bool = False


@dataclass(frozen=True)
class TocPrincipal:
    account_id: str
    email: str
    session_id: str
    csrf_token_hash: str
    phone_masked: str | None = None
    username: str | None = None
    wechat_bound: bool = False
    application_only: bool = False
    project_member: bool = False

    @property
    def account(self) -> dict:
        return account_payload(self.account_id, self.email, self.phone_masked, self.username, self.wechat_bound)


def account_payload(account_id: str, email: str, phone: str | None, username: str | None, wechat: bool) -> dict:
    return {"id": account_id, "email": email, **({"phoneMasked": phone} if phone else {}),
            **({"username": username} if username else {}), **({"wechatBound": True} if wechat else {})}


def normalize_username(name: str) -> str:
    value = name.strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{3,31}", value):
        raise ApiError("用户名须为 4 至 32 位，以字母开头，可包含数字、下划线和短横线", 422, "invalid_username")
    return value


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
        raise ApiError("密码不能与登录账号相同", 422, "invalid_customer_password")


class TocEmailSender:
    def __init__(self, settings: Settings, delivery: Callable[[EmailAction], None] | None = None) -> None:
        self.settings = settings
        self.delivery = delivery

    def send_action_link(self, action: EmailAction) -> None:
        if not self.settings.toc_email_delivery_configured:
            logger.warning("ToC 事务邮件未发送：配置不完整")
            return
        if self.delivery is not None:
            self.delivery(action)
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
            if action.enterprise_application:
                link += "&application=enterprise"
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

    def throttle(self, purpose: str, source_ip: str | None, limit: int) -> None:
        now = int(self.clock())
        bucket = _digest(f"{purpose}:{source_ip or 'unknown'}")
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM toc_auth_requests WHERE issued_at<=?", (now - 3600,))
            if db.execute("SELECT COUNT(*) FROM toc_auth_requests WHERE bucket=?", (bucket,)).fetchone()[0] >= limit:
                raise ApiError("请求次数过多，请稍后重试", 429, "customer_auth_rate_limited")
            db.execute("INSERT INTO toc_auth_requests(bucket,issued_at) VALUES (?,?)", (bucket, now))

    @staticmethod
    def create_account(db, kind: str, password_hash: str = "") -> str:
        # Legacy databases require a non-null unique email index. This opaque
        # identifier is deliberately not a valid login email.
        account_id = f"tacc_{uuid.uuid4().hex}"
        db.execute("INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status) "
                   "VALUES (?,'',?,?,'active')", (account_id, kind + ":" + account_id, password_hash))
        db.execute("INSERT INTO toc_wallet_accounts(account_id) VALUES (?)", (account_id,))
        return account_id

    def register_username(self, username: str, password: str, source_ip: str | None) -> dict:
        name = normalize_username(username)
        validate_customer_password(password, name)
        self.throttle("username-register", source_ip, 10)
        password_hash = self.password_hasher.hash(password)
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM toc_username_identities WHERE username=?", (name,)).fetchone():
                raise ApiError("此用户名不可用，请更换后重试", 409, "username_unavailable")
            account_id = self.create_account(db, "username", password_hash)
            db.execute("INSERT INTO toc_username_identities(account_id,username) VALUES (?,?)", (account_id, name))
            self.database.record_customer_event(db, account_id, "username.registered", source_ip)
            session = self._create_session_in_connection(db, account_id, "", int(self.clock()))
            session["recoveryCode"] = self._issue_recovery_code(db, account_id)
            return session

    @staticmethod
    def _issue_recovery_code(db, account_id: str) -> str:
        raw = secrets.token_hex(16).upper()
        db.execute(
            "INSERT INTO toc_username_recovery(account_id,code_digest) VALUES (?,?) "
            "ON CONFLICT(account_id) DO UPDATE SET code_digest=excluded.code_digest",
            (account_id, _digest(raw)),
        )
        return "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))

    def replace_recovery_code(self, principal: TocPrincipal, password: str, source_ip: str | None) -> str:
        if not principal.username:
            raise ApiError("只有用户名账号可以生成恢复码", 403, "username_required")
        account_id = principal.account_id
        password_hash = self.verify_binding_password(account_id, password, method="recovery")
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            now = int(self.clock())
            if not db.execute(
                "SELECT 1 FROM toc_accounts a JOIN toc_sessions s ON s.account_id=a.id "
                "WHERE a.id=? AND a.status='active' AND a.password_hash=? AND s.id=? "
                "AND s.revoked_at IS NULL AND CAST(s.idle_expires_at AS INTEGER)>? "
                "AND CAST(s.absolute_expires_at AS INTEGER)>?",
                (account_id, password_hash, principal.session_id, now, now),
            ).fetchone():
                raise ApiError("客户会话无效或已过期", 401, "customer_session_required")
            code = self._issue_recovery_code(db, account_id)
            self.database.record_customer_event(db, account_id, "recovery.issued", source_ip)
            return code

    def reset_username_password(self, username: str, code: str, new_password: str, source_ip: str | None) -> None:
        name = normalize_username(username).lower()
        self.throttle("username-recovery", source_ip, 20)
        validate_customer_password(new_password, name)
        raw = code.strip().replace("-", "").upper()
        if new_password.strip().replace("-", "").upper() == raw:
            raise ApiError("新密码不能与恢复码相同", 422, "invalid_customer_password")
        digest = _digest(raw)
        invalid = ApiError("用户名或恢复码无效，请检查后重试", 400, "invalid_recovery_code")
        with self.database.connect() as db:
            row = db.execute(
                "SELECT r.account_id FROM toc_username_recovery r "
                "JOIN toc_username_identities u ON u.account_id=r.account_id "
                "JOIN toc_accounts a ON a.id=r.account_id "
                "WHERE r.code_digest=? AND u.username=? AND a.status='active'", (digest, name),
            ).fetchone()
        if row is None:
            raise invalid
        # Hash outside the write transaction. Only one request can consume the current code.
        account_id = row["account_id"]
        password_hash = self.password_hasher.hash(new_password)
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute(
                "DELETE FROM toc_username_recovery WHERE account_id=? AND code_digest=? "
                "AND EXISTS (SELECT 1 FROM toc_account_profiles WHERE id=? AND username=? COLLATE NOCASE AND status='active')",
                (account_id, digest, account_id, name),
            ).rowcount:
                raise invalid
            self._apply_password_reset(db, account_id, name, password_hash, source_ip)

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
    def _can_issue_verification(connection, account_id: str, now: int, purpose: str = "verify_email") -> bool:
        recent = connection.execute(
            "SELECT COUNT(*) AS send_count,MAX(issued_at) AS last_issued_at "
            "FROM toc_email_tokens WHERE account_id=? AND purpose=? AND issued_at>?",
            (account_id, purpose, now - 60 * 60),
        ).fetchone()
        last_issued_at = recent["last_issued_at"]
        return (
            int(recent["send_count"]) < _EMAIL_SEND_MAX_PER_HOUR
            and (last_issued_at is None or now - int(last_issued_at) >= _EMAIL_SEND_COOLDOWN_SECONDS)
        )

    def register(self, email: str, password: str, *, invited_only: bool = False) -> EmailAction | None:
        normalized = normalize_email(email)
        validate_customer_password(password, normalized)
        password_hash = self.password_hasher.hash(password)
        now = int(self.clock())
        action: EmailAction | None = None

        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if invited_only and (not email.isascii() or not invited(connection, normalized)):
                return None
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
                    "INSERT INTO enterprise_member_accounts(account_id,enterprise_id) "
                    "SELECT ?,enterprise_id FROM enterprise_member_projects WHERE email_normalized=? LIMIT 1",
                    (account_id, normalized),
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

    def resend_verification(self, email: str, *, invited_only: bool = False) -> EmailAction | None:
        normalized = normalize_email(email)
        now = int(self.clock())
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if invited_only and not invited(connection, normalized):
                return None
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
            "SELECT masked_number,username,wechat_verified_at FROM toc_account_profiles WHERE id=?", (account_id,)
        ).fetchone()
        return {
            "account": account_payload(account_id, email, identity["masked_number"], identity["username"],
                                       bool(identity["wechat_verified_at"])),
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
                or invited(connection, row["email"].strip().casefold())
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

    def verify_email_code(self, email: str, code: str, password: str | None = None, *,
                          invited_only: bool = False) -> dict[str, object]:
        normalized = normalize_email(email)
        if password is not None:
            validate_customer_password(password, normalized)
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
            enterprise = invited(connection, normalized)
            # Enterprise activation must set the mailbox owner's password, even
            # when another browser started a pending registration earlier.
            if (account is not None and account["status"] == "pending_email"
                    and (not invited_only or enterprise) and (not enterprise or password is not None)):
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
                    # Only the mailbox owner can confirm the password. A previous
                    # incomplete registration may have used a different one.
                    if password is not None:
                        connection.execute(
                            "UPDATE toc_accounts SET password_hash=? WHERE id=? AND status='pending_email'",
                            (self.password_hasher.hash(password), account["id"]),
                        )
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

    def request_password_reset(self, email: str, *, invited_only: bool = False) -> EmailAction | None:
        normalized = normalize_email(email)
        now = int(self.clock())
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if invited_only and not invited(connection, normalized):
                return None
            account = connection.execute(
                "SELECT id,email,status FROM toc_accounts WHERE email_normalized=?",
                (normalized,),
            ).fetchone()
            if account is None or account["status"] != "active":
                return None
            if not self._can_issue_verification(connection, account["id"], now, "reset_password"):
                return None
            return self._issue_email_action(
                connection,
                account_id=account["id"],
                recipient=account["email"],
                purpose="reset_password",
                now=now,
            )

    def reset_password(self, token: str, new_password: str, source_ip: str | None = None, *,
                       invited_only: bool = False) -> None:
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
                or (invited_only and not invited(connection, row["email_normalized"]))
            ):
                raise ApiError("重置链接无效或已过期", 400, "invalid_password_reset_token")
            self._apply_password_reset(connection, row["account_id"], row["email_normalized"], password_hash, source_ip)

    def _apply_password_reset(self, db, account_id: str, login: str, password_hash: str, source_ip: str | None) -> None:
        db.execute(
            "UPDATE toc_accounts SET password_hash=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (password_hash, account_id),
        )
        db.execute(
            "UPDATE toc_email_tokens SET consumed_at=CURRENT_TIMESTAMP "
            "WHERE account_id=? AND purpose='reset_password' AND consumed_at IS NULL", (account_id,),
        )
        db.execute("UPDATE toc_sessions SET revoked_at=CURRENT_TIMESTAMP WHERE account_id=? AND revoked_at IS NULL",
                   (account_id,))
        db.execute("UPDATE mcp_connections SET revoked=unixepoch() WHERE account_id=? AND revoked IS NULL",
                   (account_id,))
        db.execute("DELETE FROM toc_auth_login_limits WHERE identifier_hash=?", (_digest(f"login:{login}"),))
        db.execute("UPDATE toc_sms_challenges SET code_digest=NULL WHERE account_id=?", (account_id,))
        self.database.record_customer_event(db, account_id, "password.reset", source_ip)

    def verify_binding_password(self, account_id: str, password: str, *,
                                method: Literal["phone", "wechat", "claim", "members", "recovery"] = "phone") -> str:
        now = int(self.clock())
        identifier = _digest(f"identity-bind:{account_id}")
        self._check_login_limit(identifier, now)
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT a.password_hash FROM toc_accounts a JOIN toc_account_profiles p ON a.id=p.id "
                "WHERE a.id=? AND a.status='active' AND (a.email_verified_at IS NOT NULL OR p.username IS NOT NULL)",
                (account_id,),
            ).fetchone()
        try:
            valid = row is not None and self.password_hasher.verify(row[0], password)
        except VerificationError:
            valid = False
        if not valid:
            self._record_login_failure(identifier, now)
            raise ApiError("当前密码验证失败", 403, f"{method}_binding_verification_failed")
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

    def login(self, email: str, password: str, *, invited_only: bool = False) -> dict[str, object]:
        return self._password_login(normalize_email(email), password, username=False, invited_only=invited_only)

    def login_username(self, username: str, password: str, source_ip: str | None) -> dict:
        name = normalize_username(username)
        self.throttle("username-login", source_ip, 120)
        return self._password_login(name.lower(), password, username=True)

    def _password_login(self, normalized: str, password: str, *, username: bool, invited_only: bool = False) -> dict:
        now = int(self.clock())
        identifier_hash = _digest(f"login:{normalized}")
        self._check_login_limit(identifier_hash, now)
        with self.database.connect() as connection:
            if username:
                account = connection.execute(
                    "SELECT a.* FROM toc_username_identities u JOIN toc_accounts a ON a.id=u.account_id "
                    "WHERE u.username=?", (normalized,),
                ).fetchone()
            else:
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
            or (not username and account["email_verified_at"] is None)
        ):
            self._record_login_failure(identifier_hash, now)
            raise ApiError("账号或密码错误", 401, "invalid_customer_credentials")

        account_changed = False
        session: dict[str, object] | None = None
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current_account = connection.execute(
                "SELECT p.id,p.email,p.status,p.email_verified_at,p.username,a.password_hash "
                "FROM toc_account_profiles p JOIN toc_accounts a ON a.id=p.id WHERE a.id=?",
                (account["id"],),
            ).fetchone()
            if (
                current_account is None
                or current_account["status"] != "active"
                or (not username and current_account["email_verified_at"] is None)
                or (invited_only and not invited(connection, normalized))
                or (username and (current_account["username"] or "").lower() != normalized)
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
            raise ApiError("账号或密码错误", 401, "invalid_customer_credentials")
        assert session is not None
        return session

    def authenticate_session(self, session_token: str | None, *, passive: bool = False) -> TocPrincipal:
        if not session_token:
            raise ApiError("客户会话无效或已过期", 401, "customer_session_required")
        now = int(self.clock())
        principal: TocPrincipal | None = None
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT s.id,s.account_id,s.csrf_token_hash,s.last_seen_at,s.idle_expires_at,"
                "s.absolute_expires_at,s.revoked_at,a.email,a.status,a.identity_at,a.masked_number,"
                "EXISTS(SELECT 1 FROM enterprise_member_projects r JOIN toc_accounts t ON t.email_normalized=r.email_normalized "
                "WHERE t.id=a.id) AS project_member,"
                "a.username,a.wechat_verified_at,EXISTS(SELECT 1 FROM toc_application_sessions "
                "WHERE session_id=s.id) AS application_only FROM toc_sessions s JOIN toc_account_profiles a ON a.id=s.account_id "
                "WHERE s.token_hash=?",
                (_digest(session_token),),
            ).fetchone()
            if row is not None:
                invalid = (
                    row["revoked_at"] is not None
                    or row["status"] != "active"
                    or row["identity_at"] is None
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
                    if not passive and now - int(row["last_seen_at"]) >= 60:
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
                        username=row["username"],
                        wechat_bound=bool(row["wechat_verified_at"]),
                        application_only=bool(row["application_only"]),
                        project_member=bool(row["project_member"]),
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
