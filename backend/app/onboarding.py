"""Validated, non-secret customer provisioning data and atomic issuance."""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, StrictBool, field_validator, model_validator

from .ark_endpoints import validate_endpoints
from .database import Database
from .deepseek_flash import release_info
from .errors import ApiError
from .model_rate_limit import rate_policy
from .network_policy import covers_all_addresses, normalize_networks
from .onboarding_archive import TXT_PREFIX
from .provider_relay import ProviderRelay
from .quota import PROJECT_METRICS
from .schemas import CustomerRef, PROJECT_NAME_PATTERN, to_camel
from .security import generate_api_key, generate_key_id, hash_api_key


class StrictForm(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class AccessPolicy(StrictForm):
    mode: Literal["pending", "allowlist", "unrestricted"]
    allowedIps: list[str] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def check_ips(self):
        self.allowedIps = normalize_networks(self.allowedIps)
        if (self.mode == "allowlist") != bool(self.allowedIps) or covers_all_addresses(self.allowedIps):
            raise ValueError("指定来源须填写有限的 IP 或网段，其他策略不接受地址。每把 Key 仅绑定一个出口 IP")
        return self


Limit = Annotated[int, Field(strict=True, ge=1, le=2**53 - 1)]
Identifier = Annotated[str, Field(pattern=PROJECT_NAME_PATTERN, min_length=1, max_length=64)]


class Quotas(StrictForm):
    readQpm: Limit | None = None
    writeQpm: Limit | None = None
    tpm: Limit | None = None
    maxConcurrency: Limit | None = None
    dailyAssetCreates: Limit | None = None
    dailyUploadFiles: Limit | None = None
    dailyUploadBytes: Limit | None = None
    totalAssets: Limit | None = None
    totalStorageBytes: Limit | None = None


class OnboardingSpec(StrictForm):
    customerName: str = Field(min_length=1, max_length=64)
    customerRef: CustomerRef
    projectName: Identifier
    volcengineUsername: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._@-]{1,64}$")
    keyName: str = Field(min_length=1, max_length=100)
    models: list[Annotated[str, Field(min_length=1, max_length=128)]] = Field(min_length=1, max_length=100)
    arkEndpoints: dict[str, str] = Field(default_factory=dict, max_length=100, repr=False)
    qps: Limit | None = None
    quotas: Quotas = Field(default_factory=Quotas)
    expiresAt: AwareDatetime | None = None
    access: AccessPolicy

    @field_validator("customerName", "keyName", "projectName", "volcengineUsername")
    @classmethod
    def check_label(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value or not value.isprintable() or value.lower().startswith(("vap_live_", "aklt", "sk-")):
            raise ValueError("请填写名称，不得填写密钥")
        return value

    @field_validator("models")
    @classmethod
    def unique_models(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("同一模型只能选择一次")
        return values

    def stored_json(self) -> str:
        exclude = {"credentialRef"}
        if not self.arkEndpoints:
            exclude.add("arkEndpoints")
        return self.model_dump_json(exclude=exclude)


class Application(OnboardingSpec):
    credentialRef: Identifier


class Authorization(StrictForm):
    currentPassword: SecretStr = Field(min_length=1, max_length=128)
    totpCode: SecretStr = Field(min_length=6, max_length=6)


class Cancel(Authorization):
    stage: Literal["project", "channel", "issue"]


class IssueOptions(StrictForm):
    access: AccessPolicy | None = None
    confirmUnrestricted: StrictBool = False
    expiresAt: AwareDatetime | None = None


class Issue(IssueOptions):
    currentPassword: SecretStr = Field(min_length=1, max_length=128)


def catalog(connection: sqlite3.Connection) -> list[dict]:
    rows = connection.execute(
        "SELECT alias AS model,display_name AS displayName,modality FROM model_catalog "
        "WHERE enabled=1 AND provider='volcengine_ark' ORDER BY modality,alias"
    )
    result = []
    for row in rows:
        default, maximum = rate_policy(row["model"], row["modality"], "inference")
        result.append(dict(row, defaultQps=default, maxQps=maximum, **release_info(row["model"])))
    return result


def check_spec(
    connection: sqlite3.Connection, spec: OnboardingSpec, *, phase: Literal["submit", "project", "issue"] = "submit",
) -> None:
    models = {item["model"]: item for item in catalog(connection)}
    if not all(alias in models for alias in spec.models):
        raise ApiError("请选择当前可用的方舟模型", 422, "onboarding_model_invalid")
    validate_endpoints(spec.arkEndpoints, set(spec.models))
    if spec.qps is not None:
        maximum = min(models[alias]["maxQps"] for alias in spec.models)
        if spec.qps > maximum:
            raise ApiError(f"所选模型的统一推理 QPS 不能超过 {maximum}", 422, "onboarding_qps_invalid")
        if not connection.execute("SELECT enabled FROM model_rate_settings WHERE id=1").fetchone()[0]:
            raise ApiError("模型限流已全局关闭，无法应用指定 QPS", 409, "onboarding_rate_disabled")
    # A deadline may pass between submission and project confirmation. Only issuance can grant access.
    if phase != "project" and spec.expiresAt and int(spec.expiresAt.timestamp()) <= int(time.time()):
        raise ApiError("到期时间必须晚于现在", 422, "invalid_key_expiry")
    if phase != "issue" and connection.execute(
        "SELECT 1 FROM projects WHERE name=? COLLATE NOCASE", (spec.projectName,)
    ).fetchone():
        raise ApiError("项目已存在，不能覆盖原项目", 409, "project_exists")


def read_order(connection: sqlite3.Connection, order_id: str, expected: str) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM customer_onboardings WHERE id=?", (order_id,)).fetchone()
    if not row:
        raise ApiError("开通单不存在", 404, "onboarding_not_found")
    if row["stage"] != expected:
        raise ApiError("开通单已更新，请刷新核对进度。已签发的密钥无法再次显示", 409, "onboarding_conflict")
    return row


def view(row: sqlite3.Row, *, supervisor: bool) -> dict:
    spec = json.loads(row["spec_json"])
    archived = row["credential_ref"].startswith(TXT_PREFIX)
    if not supervisor:
        spec.pop("volcengineUsername", None)
        spec.pop("arkEndpoints", None)
    elif not archived:
        spec["credentialRef"] = row["credential_ref"]
    return {
        "id": row["id"], "stage": row["stage"], "spec": spec,
        "createdAt": row["created_at"], "updatedAt": row["updated_at"],
        "keyId": row["issued_key_id"], "channelId": row["channel_id"],
        **({"txtArchived": True} if supervisor and archived else {}),
    }


def issue_key(
    connection: sqlite3.Connection, relay: ProviderRelay, row: sqlite3.Row, spec: OnboardingSpec,
    change: IssueOptions, actor_id: str,
) -> tuple[str, str]:
    """Use the caller's transaction. Only the response to this call receives the bearer secret."""
    if spec.access.mode == "pending":
        if not change.access or change.access.mode == "pending":
            raise ApiError("请补充客户出口 IP 或明确选择不设白名单", 422, "onboarding_ip_pending")
        spec.access = change.access
    elif change.access is not None:
        raise ApiError("不能更改已确认的来源策略", 409, "onboarding_access_fixed")
    if spec.access.mode == "unrestricted" and not change.confirmUnrestricted:
        raise ApiError("请确认允许任意 IP 首次绑定", 422, "onboarding_unrestricted_unconfirmed")
    if change.expiresAt is not None:
        if not spec.expiresAt or spec.expiresAt.timestamp() > time.time():
            raise ApiError("仅能重新指定已过期的到期时间", 409, "onboarding_expiry_fixed")
        spec.expiresAt = change.expiresAt
    check_spec(connection, spec, phase="issue")
    project = spec.projectName
    if row["linked_project"] != project:
        raise ApiError("开通项目已变更", 409, "onboarding_project_changed")
    # Never silently merge with a manually changed project or inherit extra model access.
    if connection.execute(
        "SELECT 1 FROM project_model_bindings WHERE project_name=? UNION ALL "
        "SELECT 1 FROM project_quotas WHERE project_name=? UNION ALL "
        "SELECT 1 FROM api_keys WHERE project_name=?", (project, project, project)
    ).fetchone():
        raise ApiError("项目已有模型、额度或 Key，请核对并撤销冲突的开通单", 409, "onboarding_project_changed")
    for alias in spec.models:
        relay.write_model_channel_group(
            connection, project, alias, [{"channelId": row["channel_id"], "weight": 1}], True, 0, actor_id
        )
    quotas = spec.quotas.model_dump(exclude_none=True)
    if quotas:
        # Only constant, known column names are used in SQL.
        metrics = [metric for metric in PROJECT_METRICS if to_camel(metric) in quotas]
        connection.execute(
            f"INSERT INTO project_quotas(project_name,enabled,{','.join(metrics)}) "
            f"VALUES (?,1,{','.join('?' for _ in metrics)})",
            (project, *(quotas[to_camel(metric)] for metric in metrics)),
        )
    key_id, secret = generate_key_id(), generate_api_key()
    Database.insert_api_key(
        connection, key_id, spec.keyName, secret[:16] + "…", hash_api_key(secret), project, spec.customerRef
    )
    connection.execute(
        "INSERT INTO api_key_access(key_id,operator_networks,operator_expiry,revision) VALUES (?,?,?,1)",
        (key_id, ",".join(spec.access.allowedIps), int(spec.expiresAt.timestamp()) if spec.expiresAt else None),
    )
    if spec.qps is not None:
        connection.executemany(
            "INSERT INTO model_rate_overrides(api_key_id,model_alias,operation,qps) VALUES (?,?,'inference',?)",
            [(key_id, alias, spec.qps) for alias in spec.models],
        )
    connection.execute(
        "UPDATE customer_onboardings SET stage='complete',spec_json=?,issued_key_id=?,updated_at=CURRENT_TIMESTAMP "
        "WHERE id=?", (spec.stored_json(), key_id, row["id"])
    )
    return key_id, secret
