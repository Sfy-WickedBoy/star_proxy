"""Customer phone identities, verification and delivery. No plaintext codes at rest."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import uuid

import httpx

from .config import Settings
from .errors import ApiError
from .toc_auth import TocAuthService, TocPrincipal
from .volcengine import sign_volcengine_post

CODE_TTL = 300
RESEND_INTERVAL = 60
MAX_TRIES = 5


def sms_key_matches(connection: sqlite3.Connection, settings: Settings) -> bool:
    saved = connection.execute("SELECT fingerprint FROM toc_phone_key_check WHERE id=1").fetchone()
    if not saved:
        return True
    if not settings.toc_sms_hmac_key:
        return False
    key = settings.toc_sms_hmac_key.get_secret_value().encode()
    expected = hmac.new(key, b"key-check:v1", hashlib.sha256).hexdigest()
    return secrets.compare_digest(str(saved[0]).encode(), expected.encode())


def normalize_phone(value: str) -> str:
    number = value.strip().replace(" ", "").replace("-", "")
    if not re.fullmatch(r"(?:\+86)?1[3-9][0-9]{9}", number):
        raise ApiError("请填写有效的中国大陆手机号", 422, "invalid_phone")
    return "+86" + number.removeprefix("+86")


def _unavailable() -> ApiError:
    return ApiError("短信验证暂不可用，请稍后再试", 503, "sms_unavailable")


class VolcSmsSender:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    def send(self, phone: str, code: str) -> None:
        settings = self.settings
        if not settings.toc_sms_configured:
            raise _unavailable()
        url, body, headers = sign_volcengine_post(
            "SendSms",
            {
                "SmsAccount": settings.toc_sms_account.strip(),
                "Sign": settings.toc_sms_sign.strip(),
                "TemplateID": settings.toc_sms_template_id.strip(),
                "TemplateParam": json.dumps({settings.toc_sms_template_variable: code}, separators=(",", ":")),
                "PhoneNumbers": phone,
            },
            access_key=settings.toc_sms_access_key.get_secret_value().strip(),
            secret_key=settings.toc_sms_secret_key.get_secret_value().strip(),
            host="sms.volcengineapi.com", version="2020-01-01", region="cn-north-1", service="volcSMS",
            content_type="application/json;charset=utf-8",
        )
        # Never follow redirects or retry a billable send after an ambiguous response.
        try:
            with httpx.Client(transport=self.transport, timeout=8, trust_env=False) as client:
                response = client.post(url, headers=headers, content=body)
            response.raise_for_status()
            data = response.json()
            ids = data["Result"]["MessageID"]
            if data["ResponseMetadata"].get("Error") or not isinstance(ids, list) or not ids or not ids[0]:
                raise _unavailable()
        except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
            raise _unavailable() from None


class PhoneLogin:
    def __init__(self, auth: TocAuthService, sender: VolcSmsSender):
        self.auth = auth
        self.db = auth.database
        self.settings = auth.settings
        self.sender = sender

    def _digest(self, purpose: str, value: str) -> str:
        if not self.settings.toc_sms_configured:
            raise _unavailable()
        key = self.settings.toc_sms_hmac_key.get_secret_value().encode()
        return hmac.new(key, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()

    def _check_key(self, connection: sqlite3.Connection) -> None:
        # A changed lookup key must not silently create duplicate accounts.
        if not sms_key_matches(connection, self.settings):
            raise _unavailable()

    def _reserve(self, number_hash: str, client_hash: str, account_id: str | None, code: str) -> str:
        now = int(self.auth.clock())
        challenge = uuid.uuid4().hex
        with self.db.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._check_key(connection)
            connection.execute("DELETE FROM toc_sms_challenges WHERE issued_at<=?", (now - 86400,))
            recent = connection.execute(
                "SELECT COUNT(*),MAX(issued_at),SUM(issued_at>?) FROM toc_sms_challenges WHERE phone_hash=?",
                (now - 3600, number_hash),
            ).fetchone()
            per_ip = connection.execute(
                "SELECT COUNT(*) FROM toc_sms_challenges WHERE client_hash=? AND issued_at>?",
                (client_hash, now - 3600),
            ).fetchone()[0]
            total = connection.execute("SELECT COUNT(*) FROM toc_sms_challenges").fetchone()[0]
            if recent[1] is not None and now - recent[1] < RESEND_INTERVAL:
                retry = max(1, RESEND_INTERVAL - (now - recent[1]))
                raise ApiError("请稍后再获取验证码", 429, "sms_cooldown", headers={"Retry-After": str(retry)})
            if recent[0] >= 10 or (recent[2] or 0) >= 5 or per_ip >= 20 or total >= self.settings.toc_sms_daily_limit:
                raise ApiError("短信请求过于频繁，请稍后再试", 429, "sms_rate_limited")
            connection.execute(
                "UPDATE toc_sms_challenges SET code_digest=NULL WHERE phone_hash=? AND account_id IS ?",
                (number_hash, account_id),
            )
            connection.execute(
                "INSERT INTO toc_sms_challenges(id,phone_hash,client_hash,account_id,code_digest,issued_at) "
                "VALUES (?,?,?,?,?,?)",
                (challenge, number_hash, client_hash, account_id, self._digest(challenge, code), now),
            )
        return challenge

    def send(self, phone: str, source_ip: str | None, account_id: str | None = None) -> None:
        number = normalize_phone(phone)
        code = f"{secrets.randbelow(1_000_000):06d}"
        challenge = self._reserve(
            self._digest("phone", number), self._digest("ip", source_ip or "unknown"), account_id, code
        )
        # A pending or failed delivery never grants access. Keep the reservation
        # for rate limiting even if the gateway times out.
        self.sender.send(number, code)
        with self.db.connect() as connection:
            connection.execute("UPDATE toc_sms_challenges SET sent=1 WHERE id=?", (challenge,))

    def _consume(self, connection: sqlite3.Connection, number_hash: str, account_id: str | None,
                 code: str, now: int) -> bool:
        row = connection.execute(
            "SELECT id,code_digest,attempts FROM toc_sms_challenges WHERE phone_hash=? AND account_id IS ? "
            "AND issued_at>? AND sent=1 AND code_digest IS NOT NULL ORDER BY issued_at DESC LIMIT 1",
            (number_hash, account_id, now - CODE_TTL),
        ).fetchone()
        if row is None:
            return False
        matches = secrets.compare_digest(row["code_digest"], self._digest(row["id"], code))
        connection.execute(
            "UPDATE toc_sms_challenges SET attempts=attempts+1,code_digest=? WHERE id=?",
            (None if matches or row["attempts"] + 1 >= MAX_TRIES else row["code_digest"], row["id"]),
        )
        return matches

    def verify(self, phone: str, code: str, source_ip: str | None,
               principal: TocPrincipal | None = None, password: str = "") -> dict:
        number = normalize_phone(phone)
        number_hash = self._digest("phone", number)
        masked = number[3:6] + "****" + number[-4:]
        owner = principal.account_id if principal else None
        password_hash = self.auth.verify_binding_password(owner, password) if owner else None
        now = int(self.auth.clock())
        result = None
        with self.db.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._check_key(connection)
            if self._consume(connection, number_hash, owner, code, now):
                identity = connection.execute(
                    "SELECT a.id,a.email,a.status FROM toc_phone_identities p "
                    "JOIN toc_accounts a ON a.id=p.account_id WHERE p.phone_hash=?", (number_hash,),
                ).fetchone()
                if principal:
                    account = connection.execute(
                        "SELECT 1 FROM toc_accounts a JOIN toc_sessions s ON a.id=s.account_id "
                        "WHERE a.id=? AND a.status='active' AND a.password_hash=? AND s.id=? "
                        "AND s.revoked_at IS NULL AND NOT EXISTS "
                        "(SELECT 1 FROM toc_phone_identities WHERE account_id=a.id)",
                        (owner, password_hash, principal.session_id),
                    ).fetchone()
                    if account and not identity:
                        self._link(connection, owner, number_hash, masked)
                        connection.execute(
                            "UPDATE toc_sessions SET revoked_at=CURRENT_TIMESTAMP WHERE account_id=? AND id!=?",
                            (owner, principal.session_id),
                        )
                        self.db.record_customer_event(connection, owner, "phone.bound", source_ip)
                        result = {"phoneMasked": masked}
                elif not identity or identity["status"] == "active":
                    if not identity:
                        account_id = "tacc_" + uuid.uuid4().hex
                        # Existing databases require a unique non-null email index.
                        # This internal key cannot match a valid email or password.
                        connection.execute(
                            "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status) "
                            "VALUES (?,'',?,'','active')", (account_id, "phone:" + account_id)
                        )
                        connection.execute("INSERT INTO toc_wallet_accounts(account_id) VALUES (?)", (account_id,))
                        self._link(connection, account_id, number_hash, masked)
                    else:
                        account_id = identity["id"]
                    result = self.auth._create_session_in_connection(
                        connection, account_id, identity["email"] if identity else "", now
                    )
                    self.db.record_customer_event(connection, account_id, "login.phone", source_ip)
        # Raise outside the transaction to commit the attempt counter and consumption.
        if result is None:
            raise ApiError("验证码错误、已过期或账号不可用", 400, "phone_verification_failed")
        return result

    def _link(self, connection: sqlite3.Connection, account_id: str, number_hash: str, masked: str) -> None:
        connection.execute(
            "INSERT OR IGNORE INTO toc_phone_key_check(id,fingerprint) VALUES (1,?)",
            (self._digest("key-check", "v1"),),
        )
        connection.execute(
            "INSERT INTO toc_phone_identities(account_id,phone_hash,masked_number) VALUES (?,?,?)",
            (account_id, number_hash, masked),
        )
        connection.execute("UPDATE toc_sms_challenges SET code_digest=NULL WHERE phone_hash=?", (number_hash,))
