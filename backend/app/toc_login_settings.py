"""Encrypted, per-method overrides for the personal workspace only."""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
from typing import Annotated, Literal

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .config import Settings
from .database import Database
from .errors import ApiError
from .mail_settings import MAIL_PROVIDERS, valid_email
from .toc_phone import sms_key_matches

CALLBACK_PATH = "/workspace/wechat"
KEY_FILENAME = "toc_login.key"
SECRET_FIELDS = {
    "toc_email_smtp_password", "toc_sms_access_key", "toc_sms_secret_key", "toc_sms_hmac_key",
    "toc_wechat_site_secret", "toc_wechat_hmac_key",
}


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    enabled: bool
    currentPassword: SecretStr = Field(min_length=1, max_length=256)
    totpCode: SecretStr = Field(min_length=6, max_length=6)


class UsernameChange(Change):
    method: Literal["username"]


class EmailChange(Change):
    method: Literal["email"]
    provider: Literal["qq", "163"] | None = None
    sender: str = Field(default="", max_length=254)
    authorizationCode: SecretStr | None = Field(default=None, max_length=256)


class SmsChange(Change):
    method: Literal["phone"]
    account: str = Field(default="", max_length=128)
    sign: str = Field(default="", max_length=64)
    templateId: str = Field(default="", max_length=128)
    variable: str = Field(default="code", pattern=r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
    dailyLimit: int = Field(default=500, ge=1, le=100000)
    accessKey: SecretStr | None = Field(default=None, max_length=256)
    secretKey: SecretStr | None = Field(default=None, max_length=256)


class WechatChange(Change):
    method: Literal["wechat"]
    siteKey: str = Field(default="", max_length=128)
    siteSecret: SecretStr | None = Field(default=None, max_length=512)


LoginChange = Annotated[UsernameChange | EmailChange | SmsChange | WechatChange, Field(discriminator="method")]


def _value(secret: SecretStr | None) -> str:
    return secret.get_secret_value().strip() if secret else ""


def _secret(new: SecretStr | None, old: SecretStr | None) -> str:
    value = _value(new) or _value(old)
    if not value or any(c in value for c in "\r\n\x00"):
        raise ApiError("请填写完整的服务凭据", 422, "login_credentials_required")
    return value


def _identity_key(key: SecretStr | None) -> str:
    # Generated keys live only inside the encrypted method document. Unlike site
    # secrets, they must stay stable across credential rotations.
    if not key or not key.get_secret_value():
        return secrets.token_urlsafe(36)
    return key.get_secret_value()


def _provider(settings: Settings) -> str | None:
    return next((name for name in ("qq", "163") if settings.toc_email_smtp_host == MAIL_PROVIDERS[name]["host"]
                 and settings.toc_email_smtp_security == "ssl" and settings.toc_email_smtp_port == 465
                 and settings.toc_email_smtp_username == settings.toc_email_from), None)


def _email_values(change: EmailChange, old: Settings) -> dict:
    sender = change.sender.strip().lower()
    if not change.provider or not valid_email(sender) or sender.rpartition("@")[2] not in MAIL_PROVIDERS[change.provider]["domains"]:
        raise ApiError("请填写与所选服务商匹配的完整发件邮箱", 422, "login_email_invalid")
    same = sender == old.toc_email_from.lower() and change.provider == _provider(old)
    return {
        "toc_email_smtp_host": MAIL_PROVIDERS[change.provider]["host"], "toc_email_smtp_port": 465,
        "toc_email_smtp_security": "ssl", "toc_email_smtp_username": sender, "toc_email_from": sender,
        "toc_email_smtp_password": _secret(change.authorizationCode, old.toc_email_smtp_password if same else None),
    }


def _sms_values(change: SmsChange, old: Settings) -> dict:
    if not all(s.strip() and not any(c in s for c in "\r\n\x00")
               for s in (change.account, change.sign, change.templateId)):
        raise ApiError("请填写短信账号、签名和模板 ID", 422, "login_sms_invalid")
    if bool(_value(change.accessKey)) != bool(_value(change.secretKey)):
        raise ApiError("短信 AK 与 SK 必须成对更新", 422, "login_sms_key_pair")
    return {
        "toc_sms_account": change.account.strip(), "toc_sms_sign": change.sign.strip(),
        "toc_sms_template_id": change.templateId.strip(), "toc_sms_template_variable": change.variable,
        "toc_sms_daily_limit": change.dailyLimit, "toc_sms_access_key": _secret(change.accessKey, old.toc_sms_access_key),
        "toc_sms_secret_key": _secret(change.secretKey, old.toc_sms_secret_key),
        "toc_sms_hmac_key": _identity_key(old.toc_sms_hmac_key),
    }


def _wechat_values(change: WechatChange, old: Settings) -> dict:
    site = change.siteKey.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", site):
        raise ApiError("请填写正确的微信站点标识", 422, "login_wechat_invalid")
    return {
        "toc_wechat_site_key": site,
        "toc_wechat_site_secret": _secret(change.siteSecret, old.toc_wechat_site_secret if site == old.toc_wechat_site_key else None),
        "toc_wechat_hmac_key": _identity_key(old.toc_wechat_hmac_key),
    }


def configured(settings: Settings) -> dict[str, bool]:
    return {
        "username": settings.toc_username_configured, "phone": settings.toc_sms_configured,
        "email": settings.toc_email_delivery_configured, "wechat": settings.toc_wechat_configured,
    }


class LoginSettingsStore:
    def __init__(self, database: Database, settings: Settings):
        self.database = database
        self.base = settings
        self.key_file = database.path.parent / KEY_FILENAME

    def _cipher(self, *, create: bool = False) -> Fernet:
        try:
            if self.key_file.is_symlink():
                raise ValueError
            if create and not self.key_file.exists():
                flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
                with os.fdopen(os.open(self.key_file, flags, 0o600), "wb") as output:
                    output.write(Fernet.generate_key())
                    output.flush()
                    os.fsync(output.fileno())
            return Fernet(self.key_file.read_bytes().strip())
        except (ValueError, OSError):
            raise ApiError("登录配置密钥不可用，请恢复配套的 toc_login.key", 503, "login_key_unavailable") from None

    def _read(self, db: sqlite3.Connection) -> dict:
        documents = {}
        rows = db.execute("SELECT method,version,config_ciphertext FROM toc_login_settings").fetchall()
        if not rows:
            return documents
        cipher = self._cipher()
        try:
            for method, version, token in rows:
                doc = json.loads(cipher.decrypt(token))
                if doc["method"] != method or doc["version"] != version:
                    raise ValueError
                documents[method] = doc
        except (ValueError, TypeError, InvalidToken, KeyError):
            raise ApiError("登录配置解密失败，请核对备份和密钥", 503, "login_decryption_failed") from None
        return documents

    def _apply(self, docs: dict) -> Settings:
        if not docs:
            return self.base
        overrides = {}
        for method, doc in docs.items():
            for name, value in doc["values"].items():
                overrides[name] = SecretStr(value) if name in SECRET_FIELDS else value
            if method == "email":
                if not doc["enabled"]:
                    overrides["toc_email_smtp_host"] = ""
            else:
                name = "sms" if method == "phone" else method
                overrides[f"toc_{name}_enabled"] = doc["enabled"]
        return self.base.model_copy(update=overrides)

    def effective(self, db: sqlite3.Connection | None = None) -> Settings:
        if db is None:
            with self.database.connect() as connection:
                return self.effective(connection)
        return self._apply(self._read(db))

    def summary(self) -> dict:
        with self.database.connect() as db:
            docs = self._read(db)
        settings = self._apply(docs)
        # Show the saved sender even when its switch is off.
        sender = self._apply({"email": {**docs["email"], "enabled": True}}) if "email" in docs else self.base
        channels = {
            "username": {"enabled": settings.toc_username_enabled},
            "phone": {"enabled": settings.toc_sms_enabled, "account": settings.toc_sms_account,
                      "sign": settings.toc_sms_sign, "templateId": settings.toc_sms_template_id,
                      "variable": settings.toc_sms_template_variable, "dailyLimit": settings.toc_sms_daily_limit,
                      "hasCredentials": bool(_value(settings.toc_sms_access_key) and _value(settings.toc_sms_secret_key))},
            "email": {"enabled": bool(settings.toc_email_smtp_host), "sender": sender.toc_email_from,
                      "provider": _provider(sender), "hasCredentials": bool(_value(sender.toc_email_smtp_password))},
            "wechat": {"enabled": settings.toc_wechat_enabled, "siteKey": settings.toc_wechat_site_key,
                       "hasCredentials": bool(_value(settings.toc_wechat_site_secret))},
        }
        for name, ready in configured(settings).items():
            channels[name].update(version=docs.get(name, {}).get("version", 0), configured=ready)
        return {"methods": channels, "callbackUrl": settings.toc_public_base_url + CALLBACK_PATH
                if settings.toc_public_base_url else None}

    def update(self, change: LoginChange, principal, source_ip: str | None, user_agent: str | None) -> None:
        from .toc_wechat import wechat_key_matches
        method = change.method
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            docs = self._read(db)
            previous = docs.get(method, {})
            if change.version != previous.get("version", 0):
                raise ApiError("设置已由其他管理员更新，请刷新后再试", 409, "login_version_conflict")
            current = self._apply(docs)
            values = previous.get("values", {})
            if change.enabled:
                if isinstance(change, EmailChange):
                    sender = self._apply({"email": {**previous, "enabled": True}}) if previous else self.base
                    values = _email_values(change, sender)
                elif isinstance(change, SmsChange):
                    values = _sms_values(change, current)
                elif isinstance(change, WechatChange):
                    values = _wechat_values(change, current)
            doc = {"method": method, "version": change.version + 1, "enabled": change.enabled, "values": values}
            updated = self._apply({**docs, method: doc})
            if change.enabled and not configured(updated)[method]:
                raise ApiError("请核对工作台根地址和登录配置。微信要求 HTTPS 与安全 Cookie", 422, "login_config_incomplete")
            if method == "phone" and change.enabled and not sms_key_matches(db, updated):
                raise ApiError("短信身份密钥与已有账号不匹配", 409, "login_sms_key_mismatch")
            if method == "wechat" and change.enabled and not wechat_key_matches(db, updated):
                raise ApiError("站点或身份密钥与已有微信账号不匹配", 409, "login_wechat_key_mismatch")
            ciphertext = self._cipher(create=not docs).encrypt(json.dumps(doc).encode()).decode()
            db.execute("INSERT INTO toc_login_settings(method,version,config_ciphertext) VALUES (?,?,?) "
                       "ON CONFLICT(method) DO UPDATE SET version=excluded.version,config_ciphertext=excluded.config_ciphertext",
                       (method, doc["version"], ciphertext))
            if method == "wechat":
                db.execute("DELETE FROM toc_wechat_states")
            elif method == "phone":
                db.execute("UPDATE toc_sms_challenges SET code_digest=NULL WHERE code_digest IS NOT NULL")
            elif method == "email":
                db.execute("UPDATE toc_email_tokens SET consumed_at=CURRENT_TIMESTAMP WHERE consumed_at IS NULL")
            self.database.write_admin_audit(
                actor=principal.username, actor_id=principal.id, source_ip=source_ip, user_agent=user_agent,
                action="admin.customer_login.update", target_type="customer_login", target_id=method,
                before={"version": change.version, "configured": configured(current)[method]},
                after={"version": doc["version"], "enabled": change.enabled}, connection=db,
            )
