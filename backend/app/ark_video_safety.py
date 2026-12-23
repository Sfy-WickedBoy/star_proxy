"""End-user identifiers for domestic Ark video submissions only."""

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from .database import BUILTIN_MODEL_CATALOG
from .errors import ApiError
from .security import ApiPrincipal, check_key_access, has_enterprise_ip_allowlist


ARK_VIDEO_MODELS = frozenset(
    row[0] for row in BUILTIN_MODEL_CATALOG if row[2:4] == ("volcengine_ark", "video")
)
_IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PHONE = re.compile(r"(?:^|[_-])(?:86[_-]?)?1[3-9][0-9][_-]?[0-9]{4}[_-]?[0-9]{4}(?:$|[_-])")
_UPSTREAM_ECHO = re.compile(r"safety[_ -]?identifier|[a-f0-9]{64}", re.IGNORECASE)


def source_hash(identifier: str) -> str:
    return hashlib.sha256(f"ark-video-log:v1:{identifier}".encode()).hexdigest()


def echoes_identifier(value: Any) -> bool:
    # A task query may echo only the digest in an error, without the field.
    # Detect the fixed wire format without retaining it for later comparison.
    return value is not None and _UPSTREAM_ECHO.search(str(value)) is not None


def validate_identifier(payload: dict[str, Any], *, required: bool) -> None:
    if "safety_identifier" not in payload:
        if required:
            raise ApiError(
                "缺少抽卡师脱敏 ID。请在请求体顶层补充 safety_identifier，使用平台为当前用户分配的固定脱敏 ID。"
                "如未获得，请联系平台管理员。补齐后重新提交，本次未创建视频任务。",
                422, "safety_identifier_required", details={"param": "safety_identifier"},
            )
        return
    value = payload["safety_identifier"]
    if not isinstance(value, str) or not value.strip():
        reason = "请填写当前抽卡师的固定脱敏 ID，使用非空字符串。"
    elif len(value) > 64:
        reason = "脱敏 ID 不能超过 64 个字符。请核对平台分配的编码，不要自行截短。"
    elif ("@" in value or _PHONE.search(value) or "vap_live_" in value.lower()
          or value.lower().startswith(("sk-", "sk_"))):
        reason = "请使用平台分配的脱敏 ID，勿填写姓名、手机号、邮箱或密钥。"
    elif not _IDENTIFIER.fullmatch(value) or not value.strip("_-"):
        reason = "仅可使用英文字母、数字、下划线或连字符，至少包含一个字母或数字。请检查空格和特殊字符。"
    else:
        return
    raise ApiError(
        f"请求体顶层的 safety_identifier 无效。{reason}如有疑问，请联系平台管理员。核对后重新提交，本次未创建视频任务。",
        422, "safety_identifier_invalid", details={"param": "safety_identifier"},
    )


@dataclass(frozen=True)
class ArkVideoSource:
    kind: str
    identifier: str = field(repr=False)

    def log_metadata(self) -> dict[str, str]:
        tag = source_hash(self.identifier)
        return {"kind": self.kind, "fingerprint": "av_" + tag[:16]}


def resolve_source(principal: ApiPrincipal, metadata: dict[str, Any]) -> ArkVideoSource:
    # Check the actual channel as well as the public route. Never silently use a
    # group identity for a project that requires an end-user identity.
    validate_identifier(metadata, required=principal.ark_video_safety_required)
    user = metadata.get("safety_identifier")
    owner: str | tuple[str, str]
    if principal.toc_account_id:
        # Keep the existing personal-account digest even when a client supplies
        # an identifier. The original body still participates in idempotency.
        scope, owner, user = "account", principal.toc_account_id, None
    elif user is None and principal.ark_video_source_ip:
        # Legacy enterprise clients without an end-user ID retain the exact
        # verified address mapping. A supplied ID takes precedence across IPs.
        identity = json.dumps([
            "ark-video-ip:v1", principal.project_name, principal.customer_ref,
            principal.id, principal.ark_video_source_ip,
        ], separators=(",", ":"))
        return ArkVideoSource("ip", hashlib.sha256(identity.encode()).hexdigest())
    elif principal.customer_ref:
        # Customer references, like the existing cross-key risk records, are
        # scoped to their project. Unrelated projects can reuse the same code.
        scope, owner = "customer", (principal.project_name, principal.customer_ref)
    elif user is not None:
        # A project can issue multiple keys to one platform. Explicit user
        # mappings should survive key rotation and use across those keys.
        scope, owner = "project", principal.project_name
    else:
        # Legacy keys do not identify their owners. Their immutable database ID
        # survives secret rotation and keeps unrelated users of a project apart.
        scope, owner = "key", principal.id
    # Typed, unambiguous components keep fallback and explicit namespaces distinct.
    identity = json.dumps(["ark-video:v1", scope, owner, user], separators=(",", ":"))
    return ArkVideoSource("end_user" if user is not None else scope, hashlib.sha256(identity.encode()).hexdigest())


def record_attribution(connection: sqlite3.Connection, task_id: str, principal: ApiPrincipal,
                       metadata: dict[str, Any]) -> None:
    # Media probing may outlast a change of allowlist. Read the current policy
    # and label in the same transaction that inserts the new task.
    row = connection.execute(
        """SELECT a.operator_networks,a.operator_expiry,a.owner_networks,a.owner_expiry,
                  k.toc_account_id,k.bound_ip,p.ark_video_safety_required,l.label
           FROM api_keys k JOIN projects p ON p.name=k.project_name COLLATE NOCASE
           LEFT JOIN api_key_access a ON a.key_id=k.id
           LEFT JOIN ark_video_ip_labels l ON l.key_id=k.id AND l.source_ip=?
           WHERE k.id=? AND k.status='active' AND k.project_name=? AND k.customer_ref IS ?
             AND k.toc_account_id IS ?""",
        (principal.ark_video_source_ip, principal.id, principal.project_name,
         principal.customer_ref, principal.toc_account_id),
    ).fetchone()
    ip = principal.ark_video_source_ip
    if (not row or bool(row["ark_video_safety_required"]) != principal.ark_video_safety_required
            or bool(ip) != has_enterprise_ip_allowlist(row)):
        raise ApiError("视频来源配置已变更，请重新核对后提交", 409, "video_source_changed")
    if ip:
        check_key_access(row, ip)
    source = resolve_source(principal, metadata)
    # A verified address still gates access for an explicit user, but only
    # IP-attributed tasks carry an address and label in the source ledger.
    address = (ip, row["label"]) if source.kind == "ip" else (None, None)
    connection.execute(
        """INSERT INTO ark_video_task_sources(task_id,source_kind,source_hash,customer_ref,source_ip,ip_label)
           VALUES (?,?,?,?,?,?)""",
        (task_id, source.kind, source_hash(source.identifier), principal.customer_ref, *address),
    )
