"""Business operators and personal Key owners can only change their own restrictions."""
from __future__ import annotations

import re
import sqlite3
import time
from datetime import UTC, datetime

from fastapi import APIRouter, Query, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, StrictBool, field_validator

from ..admin_auth import AdminPrincipal
from ..errors import ApiError
from ..network_policy import allowed, canonical_ip, normalize_networks, require_business_ip_policy
from ..schemas import CustomerRef
from ..security import BusinessAdminDependency, generate_api_key, hash_api_key

router = APIRouter(tags=["API Key 访问管理"])


class Version(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0, strict=True)


class Access(Version):
    allowedIps: list[str] = Field(max_length=64)
    expiresAt: AwareDatetime | None

    @field_validator("allowedIps")
    @classmethod
    def validate_ips(cls, values: list[str]) -> list[str]:
        return normalize_networks(values)


class VideoIpLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ip: str = Field(min_length=2, max_length=45)
    label: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")

    @field_validator("ip")
    @classmethod
    def normalize_ip(cls, value: str) -> str:
        return canonical_ip(value)

    @field_validator("label")
    @classmethod
    def check_label(cls, value: str) -> str:
        if value.lower().startswith(("vap_live_", "sk-", "sk_")) or re.search(r"\d{11}", re.sub("[-_]", "", value)):
            raise ValueError("请使用非敏感的出口编号")
        return value


class OperatorAccess(Access):
    confirmUnrestricted: StrictBool = False
    currentPassword: SecretStr = Field(min_length=1, max_length=256)
    customerRef: CustomerRef | None = None
    videoIpLabels: list[VideoIpLabel] | None = Field(default=None, max_length=256)


class OperatorRotation(Version):
    currentPassword: SecretStr = Field(min_length=1, max_length=256)


def _read(connection: sqlite3.Connection, key_id: str, owner: str | None) -> sqlite3.Row:
    row = connection.execute(
        "SELECT k.id,k.key_prefix,k.status,k.toc_account_id,k.customer_ref,k.bound_ip,p.operator_networks,p.operator_expiry,"
        "p.owner_networks,p.owner_expiry,COALESCE(p.revision,0) AS revision,project.ark_video_safety_required "
        "FROM api_keys k LEFT JOIN api_key_access p ON p.key_id=k.id "
        "LEFT JOIN projects project ON project.name=k.project_name COLLATE NOCASE "
        "WHERE k.id=? AND k.status!='deleted' AND (? IS NULL OR k.toc_account_id=?)",
        (key_id, owner, owner),
    ).fetchone()
    if not row:
        raise ApiError("API Key 不存在", 404, "api_key_not_found")
    return row


def _iso(value: int | None) -> str | None:
    return datetime.fromtimestamp(value, UTC).isoformat() if value is not None else None


def _view(connection: sqlite3.Connection, row: sqlite3.Row, scope: str) -> dict:
    networks = row[f"{scope}_networks"]
    expirations = [row[name] for name in ("operator_expiry", "owner_expiry") if row[name] is not None]
    other = "operator" if scope == "owner" else "owner"
    data = {
        "allowedIps": networks.split(",") if networks else [],
        "boundIp": row["bound_ip"],
        "expiresAt": _iso(row[f"{scope}_expiry"]),
        "effectiveExpiresAt": _iso(min(expirations)) if expirations else None,
        "hasIpLimits": bool(row["operator_networks"] or row["owner_networks"]),
        "otherRestrictions": bool(row[f"{other}_networks"] or row[f"{other}_expiry"]),
        "canRotate": row["status"] == "active" and (scope == "owner" or row["toc_account_id"] is None),
        "keyPrefix": row["key_prefix"],
        **({"customerRef": row["customer_ref"]} if scope == "operator" else {}),
        "revision": row["revision"],
    }
    if scope == "operator" and row["toc_account_id"] is None:
        data["arkVideoSafetyRequired"] = bool(row["ark_video_safety_required"])
        data["videoIpLabels"] = [dict(item) for item in connection.execute(
            "SELECT source_ip AS ip,label FROM ark_video_ip_labels WHERE key_id=? ORDER BY source_ip", (row["id"],)
        )]
    return data


def _save_video_labels(connection: sqlite3.Connection, key_id: str, change: OperatorAccess) -> None:
    # A label can describe an allowed host, but must never expand network access.
    networks = ",".join(change.allowedIps)
    if change.videoIpLabels is None:
        for row in connection.execute("SELECT source_ip FROM ark_video_ip_labels WHERE key_id=?", (key_id,)).fetchall():
            if not networks or not allowed(row["source_ip"], networks):
                connection.execute("DELETE FROM ark_video_ip_labels WHERE key_id=? AND source_ip=?", (key_id, row["source_ip"]))
        return
    labels = {item.ip: item.label for item in change.videoIpLabels}
    if len(labels) != len(change.videoIpLabels) or any(not networks or not allowed(ip, networks) for ip in labels):
        raise ApiError("请为白名单内的单个 IP 填写出口编号，同一地址只能登记一次", 422, "invalid_video_ip_label")
    connection.execute("DELETE FROM ark_video_ip_labels WHERE key_id=?", (key_id,))
    connection.executemany("INSERT INTO ark_video_ip_labels(key_id,source_ip,label) VALUES (?,?,?)",
                           [(key_id, ip, label) for ip, label in labels.items()])


def _access(request: Request, key_id: str, admin: AdminPrincipal | None = None,
            change: Version | None = None) -> dict:
    owner = None if admin else request.state.toc_principal.account_id
    scope = "operator" if admin else "owner"
    db = request.app.state.database
    source = request.client.host if request.client else None
    if change is None:
        with db.connect() as connection:
            connection.execute("BEGIN")
            return _view(connection, _read(connection, key_id, owner), scope)

    policy = isinstance(change, Access)
    action = "apikey.access" if policy else "apikey.rotate"
    if admin:
        assert isinstance(change, (OperatorAccess, OperatorRotation))
        request.app.state.admin_auth.verify_current_password(
            admin, change.currentPassword.get_secret_value(), source, request.headers.get("user-agent"), action
        )
    secret = None
    with db.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = _read(connection, key_id, owner)
        if change.revision != row["revision"]:
            raise ApiError("此 Key 已更改，请重新打开设置", 409, "api_key_revision_conflict")
        if isinstance(change, OperatorAccess) and row["toc_account_id"] is None:
            require_business_ip_policy(change.allowedIps, change.confirmUnrestricted)
        before = _view(connection, row, scope)
        connection.execute("INSERT OR IGNORE INTO api_key_access(key_id) VALUES (?)", (key_id,))
        if isinstance(change, Access):
            if isinstance(change, OperatorAccess) and change.customerRef:
                if row["toc_account_id"] or (row["customer_ref"] and row["customer_ref"] != change.customerRef):
                    raise ApiError("仅可为未登记客户的企业 Key 添加客户编号", 409, "customer_ref_fixed")
                connection.execute("UPDATE api_keys SET customer_ref=? WHERE id=?", (change.customerRef, key_id))
            expiry = int(change.expiresAt.timestamp()) if change.expiresAt is not None else None
            if expiry is not None and expiry <= int(time.time()) and expiry != row[f"{scope}_expiry"]:
                raise ApiError("到期时间必须晚于现在", 422, "invalid_key_expiry")
            # Column names are fixed by the authenticated route, never by request data.
            connection.execute(
                f"UPDATE api_key_access SET {scope}_networks=?, {scope}_expiry=?, revision=revision+1 WHERE key_id=?",
                (",".join(change.allowedIps), expiry, key_id),
            )
            if isinstance(change, OperatorAccess):
                if row["toc_account_id"] is not None and change.videoIpLabels is not None:
                    raise ApiError("个人 Key 无需登记视频出口编号", 422, "invalid_video_ip_label")
                if row["toc_account_id"] is None:
                    _save_video_labels(connection, key_id, change)
        else:
            if not before["canRotate"]:
                raise ApiError("仅允许持有人轮换启用中的 API Key", 409, "api_key_rotation_forbidden")
            secret = generate_api_key()
            db.remember_retirement(connection, key_id)
            connection.execute(
                "UPDATE api_keys SET key_hash=?,key_prefix=?,bound_ip=NULL WHERE id=?",
                (hash_api_key(secret), secret[:16] + "…", key_id),
            )
            connection.execute("UPDATE api_key_access SET revision=revision+1 WHERE key_id=?", (key_id,))
        result = _view(connection, _read(connection, key_id, owner), scope)
        if admin:
            db.write_admin_audit(
                actor=admin.username, actor_id=admin.id, source_ip=source, user_agent=request.headers.get("user-agent"),
                action=action, target_type="api_key", target_id=key_id,
                before=before, after=result, connection=connection,
            )
        if row["toc_account_id"]:
            event = "key.operator_access" if admin else "key.access" if policy else "key.rotated"
            db.record_customer_event(connection, row["toc_account_id"], event, None if admin else source, key_id)
    if secret:
        result["secret"] = secret
    return result


@router.get("/api/customer/keys/{key_id}/access")
def customer_access(request: Request, key_id: str) -> dict:
    return _access(request, key_id)


@router.put("/api/customer/keys/{key_id}/access")
def set_customer_access(request: Request, key_id: str, payload: Access) -> dict:
    return _access(request, key_id, change=payload)


@router.post("/api/customer/keys/{key_id}/rotate")
def rotate_customer_key(request: Request, key_id: str, payload: Version) -> dict:
    return _access(request, key_id, change=payload)


@router.get("/api/internal/apikey/{key_id}/access")
def admin_access(request: Request, key_id: str, admin: BusinessAdminDependency) -> dict:
    return _access(request, key_id, admin)


@router.put("/api/internal/apikey/{key_id}/access")
def set_admin_access(request: Request, key_id: str, payload: OperatorAccess, admin: BusinessAdminDependency) -> dict:
    return _access(request, key_id, admin, payload)


@router.post("/api/internal/apikey/{key_id}/rotate")
def rotate_admin_key(request: Request, key_id: str, payload: OperatorRotation, admin: BusinessAdminDependency) -> dict:
    return _access(request, key_id, admin, payload)


@router.get("/api/customer/security/events")
def customer_events(request: Request, before: int | None = Query(default=None, gt=0, lt=2**63)) -> dict:
    account = request.state.toc_principal.account_id
    with request.app.state.database.connect() as connection:
        rows = connection.execute(
            "SELECT e.id,e.action,e.created_at AS createdAt,e.source_ip AS sourceIp,"
            "k.name AS keyName FROM toc_security_events e LEFT JOIN api_keys k "
            "ON e.key_id=k.id AND e.account_id=k.toc_account_id "
            "WHERE e.account_id=? AND (? IS NULL OR e.id<?) ORDER BY e.id DESC LIMIT 21",
            (account, before, before),
        ).fetchall()
    return {"events": [dict(row) for row in rows[:20]], "hasMore": len(rows) > 20}
