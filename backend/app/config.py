import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .errors import ApiError
from .network_policy import normalize_networks


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore",
                                      hide_input_in_errors=True)

    # Billing identity is separate from asset and inference credentials.
    volcengine_bill_accounts_json: SecretStr | None = Field(default=None, exclude=True, repr=False)
    volcengine_provision_accounts_json: SecretStr | None = Field(default=None, exclude=True, repr=False)
    volcengine_access_key: str = Field(default="", repr=False)
    volcengine_secret_key: str = Field(default="", repr=False)
    volcengine_project_encryption_key: SecretStr | None = None
    volcengine_asset_accounts_json: SecretStr | None = Field(default=None, exclude=True, repr=False)
    volcengine_onboarding_accounts_json: SecretStr | None = Field(default=None, exclude=True, repr=False)
    # Accepted only to warn existing deployments; it never controls routing.
    multi_provider_enabled: bool | str = False
    provider_credential_encryption_key: SecretStr | None = None
    tos_access_key: str = ""
    tos_secret_key: str = ""
    tos_endpoint: str = "tos-cn-beijing.volces.com"
    tos_region: str = "cn-beijing"
    tos_bucket: str = ""
    tos_public_base_url: str = ""
    upload_max_bytes: int = Field(default=200 * 1024 * 1024, gt=0, le=512 * 1024 * 1024)
    ffprobe_path: str = "ffprobe"
    admin_cookie_secure: bool = True
    admin_ip_allowlist: str = ""
    trusted_proxy_cidrs: str = ""

    key_risk_scan_seconds: int = Field(default=300, ge=30, le=3600)
    key_risk_networks: int = Field(default=5, ge=2, le=10000)
    key_risk_network_calls: int = Field(default=12, ge=2, le=1_000_000)
    key_risk_normal_countries: str = "CN"
    key_risk_similar_calls: int = Field(default=20, ge=2, le=256)
    key_risk_similar_percent: int = Field(default=85, ge=50, le=100)
    key_risk_similar_minutes: int = Field(default=10, ge=1, le=30)
    key_risk_denials: int = Field(default=8, ge=2, le=1_000_000)
    key_risk_burst_calls: int = Field(default=60, ge=2, le=1_000_000)
    key_risk_burst_tokens: int = Field(default=60_000, ge=1)
    key_risk_volume_calls: int = Field(default=240, ge=2, le=1_000_000)
    key_risk_volume_overrides: dict[str, int] = Field(default_factory=dict, repr=False)

    @field_validator("key_risk_volume_overrides", mode="before")
    @classmethod
    def validate_volume_overrides(cls, value):
        if not isinstance(value, dict) or any(
            not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", key)
            or type(limit) is not int or not 2 <= limit <= 1_000_000
            for key, limit in value.items()
        ):
            raise ValueError("调用量阈值须使用 Key ID 和 2 到 1000000 的整数")
        return value

    key_risk_daily_calls: int = Field(default=300, ge=2, le=10_000_000)
    key_risk_daily_tokens: int = Field(default=300_000, ge=1)
    key_risk_daily_hours: int = Field(default=6, ge=2, le=24)
    key_risk_webhook_url: str = Field(default="", repr=False)
    key_risk_webhook_secret: SecretStr | None = None

    @field_validator("key_risk_normal_countries")
    @classmethod
    def validate_risk_countries(cls, value: str) -> str:
        countries = [code.strip() for code in value.split(",")]
        if len(countries) > 250 or any(not re.fullmatch(r"[A-Za-z]{2}", code) for code in countries):
            raise ValueError("正常出口地区请使用逗号分隔的两位地区代码，例如 CN,SG")
        return ",".join(dict.fromkeys(code.upper() for code in countries))

    @model_validator(mode="after")
    def validate_key_risk_webhook(self):
        secret = self.key_risk_webhook_secret
        url = self.key_risk_webhook_url
        if not url and not secret:
            return self
        target = urlsplit(url)
        if (target.scheme != "https" or not target.hostname or target.username is not None
                or target.password is not None or target.query or target.fragment
                or target.port not in (None, 443) or "\\" in url or any(c.isspace() for c in url)):
            raise ValueError("风险通知需使用不含凭证、查询参数或片段的 HTTPS 地址")
        if not secret or len(secret.get_secret_value().strip()) < 32 or secret in (
            self.provider_credential_encryption_key, self.admin_totp_encryption_key, self.volcengine_project_encryption_key,
            self.toc_sms_hmac_key, self.toc_sms_secret_key, self.smtp_password, self.toc_email_smtp_password,
        ):
            raise ValueError("风险通知需配置独立且至少 32 位的签名密钥")
        return self

    @model_validator(mode="after")
    def validate_project_key(self):
        key = self.volcengine_project_encryption_key
        if key:
            from cryptography.fernet import Fernet
            try:
                Fernet(key.get_secret_value())
            except (TypeError, ValueError):
                raise ValueError("火山项目加密密钥须为有效的 Fernet 密钥") from None
            if key in (self.admin_totp_encryption_key, self.provider_credential_encryption_key):
                raise ValueError("火山项目加密密钥必须独立于 TOTP 和供应商密钥")
        return self

    @field_validator("admin_ip_allowlist", "trusted_proxy_cidrs")
    @classmethod
    def validate_networks(cls, value: str) -> str:
        return ",".join(normalize_networks(value.split(","))) if value.strip() else ""

    admin_session_idle_seconds: int = Field(default=30 * 60, ge=60, le=24 * 60 * 60)
    admin_session_absolute_seconds: int = Field(default=12 * 60 * 60, ge=300, le=7 * 24 * 60 * 60)
    admin_login_window_seconds: int = Field(default=15 * 60, ge=60, le=24 * 60 * 60)
    admin_login_lock_seconds: int = Field(default=15 * 60, ge=60, le=24 * 60 * 60)
    admin_login_max_failures: int = Field(default=5, ge=2, le=20)
    admin_argon2_time_cost: int = Field(default=3, ge=1, le=10)
    admin_argon2_memory_cost: int = Field(default=65536, ge=8192, le=262144)
    admin_argon2_parallelism: int = Field(default=4, ge=1, le=16)
    admin_totp_issuer: str = Field(default="Star Proxy", min_length=1, max_length=64)
    admin_totp_encryption_key: SecretStr | None = None
    admin_totp_valid_window: int = Field(default=1, ge=0, le=2)
    admin_backup_enabled: bool = True
    admin_backup_interval_seconds: int = Field(default=24 * 60 * 60, ge=60, le=7 * 24 * 60 * 60)
    admin_backup_retention: int = Field(default=30, ge=2, le=365)
    admin_backup_directory: Path | None = None
    system_monitor_enabled: bool = True
    system_monitor_path: Path | None = None
    system_monitor_sample_interval_seconds: int = Field(default=60, ge=10, le=3600)
    system_monitor_persist_interval_seconds: int = Field(default=5 * 60, ge=60, le=24 * 60 * 60)
    system_monitor_retention_days: int = Field(default=30, ge=1, le=365)
    # Legacy import only. After the first migration, the encrypted panel settings win.
    smtp_host: str = ""
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_from_email: str = ""
    alert_email_recipients: str = ""
    smtp_security: Literal["ssl", "starttls"] = "ssl"
    smtp_timeout_seconds: float = Field(default=10.0, gt=0, le=30)
    toc_shared_project_name: str = ""
    toc_public_base_url: str = ""
    mcp_enabled: bool = True
    mcp_assistant_model: str = ""
    mcp_assistant_reasoning_model: str = ""
    mcp_assistant_daily_turns: int = Field(default=60, ge=0, le=1000)
    mcp_assistant_free_turns: int = Field(default=0, ge=0, le=1000)
    mcp_assistant_sponsor_project: str = ""
    mcp_assistant_sponsor_key: SecretStr | None = Field(default=None, repr=False, exclude=True)
    mcp_oauth_enabled: bool = True
    mcp_export_ttl_seconds: int = Field(default=600, ge=60, le=1800)
    toc_cookie_secure: bool = True
    toc_username_enabled: bool = False
    toc_account_only_enabled: bool = False
    toc_key_creation_mode: Literal["self_service", "approval"] = "self_service"
    toc_wechat_enabled: bool = False
    toc_wechat_site_key: str = ""
    toc_wechat_site_secret: SecretStr | None = None
    toc_wechat_hmac_key: SecretStr | None = None
    toc_sms_enabled: bool = False
    toc_sms_access_key: SecretStr | None = None
    toc_sms_secret_key: SecretStr | None = None
    toc_sms_hmac_key: SecretStr | None = None
    toc_sms_account: str = ""
    toc_sms_sign: str = ""
    toc_sms_template_id: str = ""
    toc_sms_template_variable: str = Field(default="code", pattern=r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
    toc_sms_daily_limit: int = Field(default=500, ge=1, le=100000)
    toc_email_smtp_host: str = ""
    toc_email_smtp_port: int = Field(default=587, ge=1, le=65535)
    toc_email_smtp_username: str = ""
    toc_email_smtp_password: SecretStr | None = None
    toc_email_from: str = ""
    toc_email_smtp_security: Literal["ssl", "starttls"] = "starttls"
    toc_email_smtp_timeout_seconds: float = Field(default=10.0, gt=0, le=30)
    toc_login_window_seconds: int = Field(default=15 * 60, ge=60, le=24 * 60 * 60)
    toc_login_lock_seconds: int = Field(default=15 * 60, ge=60, le=24 * 60 * 60)
    toc_login_max_failures: int = Field(default=5, ge=2, le=20)
    toc_session_idle_seconds: int = Field(default=30 * 60, ge=60, le=24 * 60 * 60)
    toc_session_absolute_seconds: int = Field(default=12 * 60 * 60, ge=300, le=7 * 24 * 60 * 60)
    database_path: Path = Path("./data/avatar_proxy.db")
    cors_origins: str = (
        "http://localhost:3000,http://127.0.0.1:3000,"
        "http://localhost:3001,http://127.0.0.1:3001,"
        "http://localhost:3002,http://127.0.0.1:3002"
    )
    cors_origin_regex: str = ""
    enable_api_docs: bool = False
    upstream_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    # Model execution is not an ordinary metadata request. Never let a legacy
    # UPSTREAM_TIMEOUT_SECONDS=30 deployment truncate normal generation.
    model_connect_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    model_generation_timeout_seconds: float = Field(default=1800.0, gt=0, le=3600)
    model_stream_idle_timeout_seconds: float = Field(default=300.0, gt=0, le=3600)
    model_write_timeout_seconds: float = Field(default=120.0, gt=0, le=300)
    model_image_max_inflight: int = Field(default=16, ge=1, le=128)
    model_channel_failure_threshold: int = Field(default=3, ge=1, le=100)
    model_channel_cooldown_seconds: int = Field(default=60, ge=1, le=86400)

    @field_validator("volcengine_onboarding_accounts_json")
    @classmethod
    def validate_onboarding_accounts(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None or not value.get_secret_value().strip():
            return None
        try:
            accounts = json.loads(value.get_secret_value())
        except ValueError:
            raise ValueError("客户开通凭证配置必须是 JSON 对象") from None
        direct = {"project_name", "access_key_id", "secret_access_key"}
        registered = {"project_name", "credential_id"}
        if not isinstance(accounts, dict) or any(
            not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", ref)
            or not isinstance(account, dict) or account.keys() - {"ark_api_key"} not in (direct, registered)
            or any(not isinstance(item, str) or not item or item != item.strip() for item in account.values())
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", account["project_name"])
            or ("credential_id" in account and not re.fullmatch(r"[a-f0-9]{32}", account["credential_id"]))
            or ("ark_api_key" in account and not 8 <= len(account["ark_api_key"]) <= 4096)
            or any(account.get(key) in (ref, account["project_name"])
                   for key in ("access_key_id", "secret_access_key", "ark_api_key"))
            for ref, account in accounts.items()
        ):
            raise ValueError("客户开通凭证配置无效，请核对引用、项目及专用凭证")
        return value

    def onboarding_account(self, ref: str, project_name: str, *, require_ark: bool = False) -> dict[str, str]:
        configured = self.volcengine_onboarding_accounts_json
        account = json.loads(configured.get_secret_value()).get(ref) if configured else None
        if not account or account["project_name"] != project_name or (require_ark and "ark_api_key" not in account):
            raise ApiError("未配置匹配该项目的开通凭证，请联系超级管理员核对服务端配置",
                           503, "onboarding_account_unavailable")
        return account

    def onboarding_references(self) -> list[dict[str, str]]:
        configured = self.volcengine_onboarding_accounts_json
        accounts = json.loads(configured.get_secret_value()) if configured else {}
        return [{"ref": ref, "projectName": item["project_name"]}
                for ref, item in accounts.items() if "ark_api_key" in item and bool(self.volcengine_project_encryption_key) == ("credential_id" in item)]

    @field_validator("volcengine_asset_accounts_json")
    @classmethod
    def validate_asset_accounts(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None or not value.get_secret_value().strip():
            return None
        required = {"project_name", "access_key_id", "secret_access_key"}
        try:
            accounts = json.loads(value.get_secret_value())
        except ValueError:
            raise ValueError("火山素材账号配置不是有效 JSON") from None
        if not isinstance(accounts, dict) or any(
            not key_id.strip() or key_id.strip() != key_id
            or not isinstance(account, dict)
            or not required <= account.keys() <= required | {"inference_channel_id"}
            or not all(isinstance(field, str) and field.strip() for field in account.values())
            for key_id, account in accounts.items()
        ):
            raise ValueError("火山素材账号配置字段无效")
        return value

    def _asset_accounts(self) -> dict[str, dict[str, str]]:
        configured = self.volcengine_asset_accounts_json
        return json.loads(configured.get_secret_value()) if configured else {}

    def has_asset_mapping(self, project_name: str) -> bool:
        return any(account["project_name"] == project_name for account in self._asset_accounts().values())

    @staticmethod
    def _check_asset_project(account: dict[str, str] | None, project_name: str) -> None:
        if account is not None and account["project_name"] != project_name:
            raise ApiError("素材账号与当前项目不匹配", 503, "asset_account_scope_mismatch")

    def asset_account_for(self, key_id: str, project_name: str) -> dict[str, str] | None:
        account = self._asset_accounts().get(key_id)
        self._check_asset_project(account, project_name)
        return account

    def check_asset_channel(self, key_id: str, project_name: str, channel_id: str) -> None:
        """Validate a private resource against the project route without overriding it."""
        accounts = self._asset_accounts()
        if not accounts:
            return
        account = accounts.get(key_id)
        self._check_asset_project(account, project_name)
        expected = account.get("inference_channel_id") if account else None
        # Keys on the default account cannot submit assets to a dedicated account either.
        reserved = any(
            item["project_name"] == project_name and item.get("inference_channel_id") == channel_id
            for item in accounts.values()
        )
        if (expected and expected != channel_id) or (not expected and reserved):
            raise ApiError("素材账号与项目模型渠道不匹配，请核对素材归属或改用 HTTP(S) 素材 URL",
                           422, "provider_resource_route_ambiguous")

    @field_validator("system_monitor_path", mode="before")
    @classmethod
    def blank_system_monitor_path_uses_database_directory(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("toc_public_base_url")
    @classmethod
    def validate_toc_public_base_url(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        if not normalized:
            return ""
        parsed = urlsplit(normalized)
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.netloc
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
        ):
            raise ValueError("TOC_PUBLIC_BASE_URL 必须是仅包含协议、主机和可选端口的 HTTP(S) 根地址")
        return normalized

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_tos_access_key(self) -> str:
        return self.tos_access_key or self.volcengine_access_key

    @property
    def effective_tos_secret_key(self) -> str:
        return self.tos_secret_key or self.volcengine_secret_key

    @property
    def effective_system_monitor_path(self) -> Path:
        return self.system_monitor_path or self.database_path.parent

    @property
    def alert_email_recipient_list(self) -> list[str]:
        return [
            address.strip()
            for address in self.alert_email_recipients.replace(";", ",").split(",")
            if address.strip()
        ]

    @property
    def toc_username_configured(self) -> bool:
        return bool(self.toc_username_enabled and self.toc_public_base_url)

    @property
    def toc_wechat_configured(self) -> bool:
        origin = urlsplit(self.toc_public_base_url)
        site = self.toc_wechat_site_key
        key = self.toc_wechat_hmac_key
        secret = self.toc_wechat_site_secret
        return bool(
            self.toc_wechat_enabled and origin.scheme == "https" and origin.hostname
            and self.toc_cookie_secure and site and len(site) <= 128
            and all(c.isascii() and (c.isalnum() or c in "-_.") for c in site)
            and secret and secret.get_secret_value().strip()
            and key and len(key.get_secret_value().strip()) >= 32
            and key not in (secret, self.toc_sms_hmac_key, self.toc_sms_secret_key, self.key_risk_webhook_secret,
                            self.provider_credential_encryption_key, self.admin_totp_encryption_key,
                            self.smtp_password, self.toc_email_smtp_password)
        )

    @property
    def toc_sms_configured(self) -> bool:
        return bool(
            self.toc_sms_enabled and self.toc_public_base_url and self.toc_sms_account.strip()
            and self.toc_sms_sign.strip() and self.toc_sms_template_id.strip()
            and self.toc_sms_access_key and self.toc_sms_access_key.get_secret_value().strip()
            and self.toc_sms_secret_key and self.toc_sms_secret_key.get_secret_value().strip()
            and self.toc_sms_hmac_key and len(self.toc_sms_hmac_key.get_secret_value().strip()) >= 32
            and self.toc_sms_secret_key != self.toc_sms_hmac_key
        )

    @property
    def toc_email_delivery_configured(self) -> bool:
        public_url = self.toc_public_base_url.strip()
        has_smtp = bool(self.toc_email_smtp_host.strip() and self.toc_email_from.strip())
        has_auth_pair = bool(self.toc_email_smtp_username.strip()) == bool(
            self.toc_email_smtp_password and self.toc_email_smtp_password.get_secret_value()
        )
        return bool(public_url) and has_smtp and has_auth_pair


@lru_cache
def get_settings() -> Settings:
    return Settings()
