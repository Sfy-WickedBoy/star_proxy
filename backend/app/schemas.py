from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, StrictInt, field_validator, model_validator

from .network_policy import normalize_networks
from .provider_capacity import MAX_CHANNEL_CAPACITY


PROJECT_NAME_PATTERN = r"^[A-Za-z0-9._-]+$"


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")


ADMIN_USERNAME_PATTERN = r"^[A-Za-z0-9._-]+$"


class AdminLogin(ApiModel):
    username: str = Field(min_length=3, max_length=64, pattern=ADMIN_USERNAME_PATTERN)
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=6, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, min_length=16, max_length=32, pattern=r"^[A-Za-z2-7-]+$")


class AdminPasswordChange(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=14, max_length=128)


class AdminUserCreate(ApiModel):
    username: str = Field(min_length=3, max_length=64, pattern=ADMIN_USERNAME_PATTERN)
    display_name: str = Field(min_length=1, max_length=64)
    current_password: str = Field(min_length=1, max_length=128)


class AdminSensitiveAction(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)


class AdminTocAccountDisable(ApiModel):
    current_password: SecretStr
    totp_code: SecretStr

    @field_validator("current_password")
    @classmethod
    def validate_current_password(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value()) <= 128:
            raise ValueError("当前管理员密码长度无效")
        return value

    @field_validator("totp_code")
    @classmethod
    def validate_totp_code(cls, value: SecretStr) -> SecretStr:
        code = value.get_secret_value()
        if len(code) != 6 or not code.isascii() or not code.isdecimal():
            raise ValueError("请输入6位数字动态验证码")
        return value


class TocApiKeyCreate(ApiModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Key 名称不能为空")
        return normalized


class TocWalletSensitiveOperation(ApiModel):
    reason: str = Field(min_length=1, max_length=500)
    current_password: SecretStr

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("额度原因不能为空")
        return normalized

    @field_validator("current_password")
    @classmethod
    def validate_current_password(cls, value: SecretStr) -> SecretStr:
        if not 1 <= len(value.get_secret_value()) <= 128:
            raise ValueError("当前管理员密码长度无效")
        return value


class TocWalletSourceOperation(TocWalletSensitiveOperation):
    source_id: str = Field(min_length=1, max_length=160)

    @field_validator("source_id")
    @classmethod
    def validate_source_id(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("幂等来源不能为空")
        return normalized


class TocWalletGrant(TocWalletSourceOperation):
    amount_yuan: str = Field(min_length=1, max_length=40)


class TocWalletAdjustment(TocWalletSourceOperation):
    delta_yuan: str = Field(min_length=1, max_length=40)


class AdminProviderChannelCreate(ApiModel):
    project_name: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)
    name: str = Field(min_length=1, max_length=100)
    provider: str = Field(pattern=r"^(openai|linkcredit|linkcredit_us|deepseek|modeltop|volcengine_ark|byteplus_modelark|volcengine_speech|aliyun_bailian|minimax|vega)$")
    config: dict[str, Any] = Field(default_factory=dict)
    secret: str = Field(min_length=8, max_length=4096)
    max_qps: StrictInt | None = Field(default=None, ge=1, le=MAX_CHANNEL_CAPACITY)
    max_concurrency: StrictInt | None = Field(default=None, ge=1, le=MAX_CHANNEL_CAPACITY)
    current_password: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminProviderChannelRename(ApiModel):
    name: str = Field(min_length=1, max_length=100)


class ArkBillMapping(ApiModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    channel_id: str = Field(min_length=1, max_length=160)
    resource_ids: list[str] = Field(min_length=1, max_length=500)


class ArkBillAction(ApiModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    action: Literal["create", "update", "enable", "disable", "delete", "test"]
    revision: str = Field(min_length=1, max_length=64)
    owner_id: str = Field(pattern=r"^[1-9][0-9]{0,18}$")
    ak: SecretStr | None = Field(default=None, min_length=1, max_length=256)
    sk: SecretStr | None = Field(default=None, min_length=1, max_length=256)
    mappings: list[ArkBillMapping] | None = Field(default=None, max_length=500)
    enabled: StrictBool | None = None
    current_password: SecretStr = Field(min_length=1, max_length=128)
    totp_code: SecretStr = Field(min_length=6, max_length=6)


class AdminArkEndpointsUpdate(ApiModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    project_name: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)
    version: StrictInt = Field(ge=0, le=2**53 - 1)
    endpoints: dict[str, str] = Field(max_length=100)
    current_password: SecretStr = Field(min_length=1, max_length=128)
    totp_code: SecretStr = Field(min_length=6, max_length=6)


class AdminProviderChannelCapacityUpdate(ApiModel):
    max_qps: StrictInt | None = Field(default=None, ge=1, le=MAX_CHANNEL_CAPACITY)
    max_concurrency: StrictInt | None = Field(default=None, ge=1, le=MAX_CHANNEL_CAPACITY)
    current_password: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminProviderSecretRotate(ApiModel):
    secret: str = Field(min_length=8, max_length=4096)
    current_password: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminProviderStatusUpdate(ApiModel):
    enabled: bool
    current_password: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminProviderDelete(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminTotpConfirm(ApiModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminTotpRotationStart(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)


class AdminTotpRotationConfirm(ApiModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class AdminLoginPolicyUpdate(ApiModel):
    login_totp_bypass: bool
    current_password: SecretStr = Field(min_length=1, max_length=128)
    totp_code: SecretStr = Field(min_length=6, max_length=6)

    @field_validator("totp_code")
    @classmethod
    def validate_totp_code(cls, value: SecretStr) -> SecretStr:
        code = value.get_secret_value()
        if not code.isascii() or not code.isdigit():
            raise ValueError("请输入6位数字动态验证码")
        return value


class AdminSecurityAlertAck(ApiModel):
    alert_id: int = Field(ge=1)


class AdminDatabaseRestore(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    confirmation: str = Field(min_length=1, max_length=32)


class AdminSystemMonitorSettingsUpdate(ApiModel):
    enabled: bool
    warning_percent: float = Field(ge=1, le=99)
    critical_percent: float = Field(ge=1, le=99)
    emergency_percent: float = Field(ge=1, le=100)
    recovery_percent: float = Field(ge=0, le=98)
    current_password: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def validate_threshold_order(self) -> "AdminSystemMonitorSettingsUpdate":
        if not (
            self.recovery_percent < self.warning_percent
            < self.critical_percent
            < self.emergency_percent
        ):
            raise ValueError("恢复、预警、严重和紧急阈值必须依次递增")
        return self


class AdminMonitorEmailAccount(ApiModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    provider: Literal["qq", "163", "126", "yeah", "custom"] = "custom"
    host: str = Field(default="", max_length=253)
    port: int = Field(default=465, ge=1, le=65535)
    username: str = Field(default="", max_length=320)
    password: SecretStr | None = Field(default=None, max_length=4096)
    clear_password: bool = False
    from_email: str = Field(default="", max_length=320)
    security: Literal["ssl", "starttls"] = "ssl"
    timeout_seconds: float = Field(default=10, gt=0, le=30)


class AdminMonitorEmailSettingsUpdate(ApiModel):
    enabled: bool
    accounts: list[AdminMonitorEmailAccount] | None = Field(default=None, max_length=10)
    active_account_id: str | None = Field(default=None, max_length=80)
    host: str = Field(default="", max_length=253)
    port: int = Field(default=465, ge=1, le=65535)
    username: str = Field(default="", max_length=320)
    password: SecretStr | None = Field(default=None, max_length=4096)
    clear_password: bool = False
    from_email: str = Field(default="", max_length=320)
    recipients: list[str] = Field(default_factory=list, max_length=50)
    security: Literal["ssl", "starttls"] = "ssl"
    timeout_seconds: float = Field(default=10, gt=0, le=30)
    current_password: SecretStr = Field(min_length=1, max_length=128)


class BillingRateUpdate(ApiModel):
    effective_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    prices: dict[str, Any]
    current_password: str = Field(min_length=1, max_length=128)


class PlatformMeterCutover(ApiModel):
    effective_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    current_password: str = Field(min_length=1, max_length=128)


class PlatformMeterOperationControl(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=256)


class ProjectBillingUpdate(ApiModel):
    effective_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    enabled: bool
    discount_bps: int = Field(default=10000, ge=0, le=10000)
    current_password: str = Field(min_length=1, max_length=128)


class BillingSensitiveAction(ApiModel):
    current_password: str = Field(min_length=1, max_length=128)


class BillingAdjustmentCreate(BillingSensitiveAction):
    amount_yuan: str = Field(min_length=1, max_length=40)
    reason: str = Field(min_length=1, max_length=500)


class BillingUsageResolution(BillingSensitiveAction):
    evidence: str = Field(min_length=1, max_length=500)
    measurements: list[dict[str, Any]] = Field(min_length=1, max_length=20)


class BillingPaymentCreate(BillingSensitiveAction):
    paid_at: str | None = Field(default=None, max_length=40)
    reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class ProjectCreate(ApiModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)
    credential_id: str | None = Field(default=None, pattern="^[0-9a-f]{32}$")
    revision: int | None = Field(default=None, gt=0, strict=True)
    display_name: str | None = Field(default=None, min_length=1, max_length=64)
    description: str = Field(default="", max_length=128)

    @model_validator(mode="after")
    def validate_source(self):
        if bool(self.name) == bool(self.credential_id) or bool(self.credential_id) != bool(self.revision):
            raise ValueError("请选择唯一的火山项目来源")
        return self

    @field_validator("display_name", mode="before")
    @classmethod
    def validate_display_name(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        stripped = value.strip()
        return stripped or None


class ProjectDelete(ApiModel):
    name: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)


class ProjectCredentialAction(ApiModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(gt=0, strict=True)
    current_password: SecretStr = Field(min_length=1, max_length=128)
    totp_code: SecretStr = Field(min_length=6, max_length=6)


class ProjectMigrate(ProjectDelete):
    model_config = ConfigDict(extra="forbid")
    credential_id: str = Field(pattern="^[0-9a-f]{32}$")
    revision: int = Field(gt=0, strict=True)
    current_password: SecretStr = Field(min_length=1, max_length=128)


class VideoSourceLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: SecretStr = Field(min_length=1, max_length=64)


class ProjectArkVideoSafetyUpdate(ApiModel):
    model_config = ConfigDict(extra="forbid")

    project_name: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)
    required: bool = Field(strict=True)


CustomerRef = Annotated[str, Field(pattern=r"^C-[A-Z0-9]{2,24}$")]


class ApiKeyCreate(ApiModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    name: str = Field(min_length=1, max_length=100)
    project_name: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)
    customer_ref: CustomerRef | None = None
    current_password: SecretStr = Field(min_length=1, max_length=256)
    allowed_ips: list[str] = Field(max_length=64)
    confirm_unrestricted: StrictBool = False

    @field_validator("allowed_ips")
    @classmethod
    def validate_ips(cls, values: list[str]) -> list[str]:
        return normalize_networks(values)


class ApiKeyDisable(ApiModel):
    key_id: str = Field(min_length=1)


class ApiKeyEnable(ApiModel):
    key_id: str = Field(min_length=1)


class ApiKeyDelete(ApiModel):
    key_id: str = Field(min_length=1)


class ApiKeyBindProject(ApiModel):
    key_id: str = Field(min_length=1)
    project_name: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)


class ProjectModelBinding(ApiModel):
    model: str = Field(min_length=1, max_length=128)
    channel_id: str = Field(min_length=1, max_length=80)
    # Kept temporarily for backward-compatible internal clients. The service
    # deliberately ignores this value and always uses model_catalog.upstream_model.
    upstream_model: str | None = Field(default=None, max_length=256)
    enabled: bool = True


class ProjectModelsUpdate(ApiModel):
    bindings: list[ProjectModelBinding] = Field(default_factory=list, max_length=100)


class ProjectModelChannel(ApiModel):
    channel_id: str = Field(min_length=1, max_length=80)
    weight: int = Field(ge=1, le=10000, strict=True)


class ProjectModelChannelsUpdate(ApiModel):
    version: int = Field(ge=0, strict=True)
    enabled: bool = Field(strict=True)
    routing_mode: Literal['manual', 'automatic'] | None = None
    channels: list[ProjectModelChannel] = Field(min_length=1, max_length=100)


class ProjectQuotaUpdate(ApiModel):
    project_name: str = Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)
    enabled: bool = False
    read_qpm: int | None = Field(default=None, ge=1)
    write_qpm: int | None = Field(default=None, ge=1)
    tpm: int | None = Field(default=None, strict=True, ge=1, le=2**53 - 1)
    max_concurrency: int | None = Field(default=None, ge=1)
    daily_asset_creates: int | None = Field(default=None, ge=1)
    daily_upload_files: int | None = Field(default=None, ge=1)
    daily_upload_bytes: int | None = Field(default=None, ge=1)
    total_assets: int | None = Field(default=None, ge=1)
    total_storage_bytes: int | None = Field(default=None, ge=1)


class ApiKeyQuotaUpdate(ApiModel):
    key_id: str = Field(min_length=1)
    read_qpm: int | None = Field(default=None, ge=1)
    write_qpm: int | None = Field(default=None, ge=1)
    tpm: int | None = Field(default=None, strict=True, ge=1, le=2**53 - 1)
    max_concurrency: int | None = Field(default=None, ge=1)
    daily_asset_creates: int | None = Field(default=None, ge=1)
    daily_upload_files: int | None = Field(default=None, ge=1)
    daily_upload_bytes: int | None = Field(default=None, ge=1)


class QuotaEventAck(ApiModel):
    event_id: int = Field(ge=1)


class AssetGroupCreate(ApiModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=1000)


class AssetGroupUpdate(ApiModel):
    group_id: str = Field(min_length=1)
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_change(self) -> "AssetGroupUpdate":
        if self.name is None and self.description is None:
            raise ValueError("name 和 description 至少提供一个")
        return self


class AssetType(str, Enum):
    IMAGE = "Image"
    VIDEO = "Video"
    AUDIO = "Audio"


class AssetCreate(ApiModel):
    group_id: str = Field(min_length=1)
    url: str = Field(min_length=1, max_length=2048, pattern=r"^https?://")
    asset_type: AssetType = AssetType.IMAGE
    name: str | None = Field(default=None, max_length=64)
    upload_id: str | None = Field(default=None, min_length=1, max_length=64)


class AssetUpdate(ApiModel):
    asset_id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=64)
