"""Business operators and personal Key owners can only change their own restrictions."""
from __future__ import annotations

import sqlite3
import time
from datetime import UTC, datetime

from fastapi import APIRouter, Query, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, field_validator

from ..admin_auth import AdminPrincipal
from ..errors import ApiError
from ..network_policy import normalize_networks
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


class OperatorAccess(Access):
    currentPassword: SecretStr = Field(min_length=1, max_length=256)
    customerRef: CustomerRef | None = None


class OperatorRotation(Version):
    currentPassword: SecretStr = Field(min_length=1, max_length=256)


def _read(connection: sqlite3.Connection, key_id: str, owner: str | None) -> sqlite3.Row:
    row = connection.execute(
        "SELECT k.id,k.key_prefix,k.status,k.toc_account_id,k.customer_ref,p.operator_networks,p.operator_expiry,"
        "p.owner_networks,p.owner_expiry,COALESCE(p.revision,0) AS revision "
        "FROM api_keys k LEFT JOIN api_key_access p ON p.key_id=k.id "
        "WHERE k.id=? AND k.status!='deleted' AND (? IS NULL OR k.toc_account_id=?)",
        (key_id, owner, owner),
    ).fetchone()
    if not row:
        raise ApiError("API Key 不存在", 404, "api_key_not_found")
    return row


def _iso(value: int | None) -> str | None:
    return datetime.fromtimestamp(value, UTC).isoformat() if value is not None else None


def _view(row: sqlite3.Row, scope: str) -> dict:
    networks = row[f"{scope}_networks"]
    expirations = [row[name] for name in ("operator_expiry", "owner_expiry") if row[name] is not None]
    other = "operator" if scope == "owner" else "owner"
    return {
        "allowedIps": networks.split(",") if networks else [],
        "expiresAt": _iso(row[f"{scope}_expiry"]),
        "effectiveExpiresAt": _iso(min(expirations)) if expirations else None,
        "hasIpLimits": bool(row["operator_networks"] or row["owner_networks"]),
        "otherRestrictions": bool(row[f"{other}_networks"] or row[f"{other}_expiry"]),
        "canRotate": row["status"] == "active" and (scope == "owner" or row["toc_account_id"] is None),
        "keyPrefix": row["key_prefix"],
        **({"customerRef": row["customer_ref"]} if scope == "operator" else {}),
        "revision": row["revision"],
    }


def _access(request: Request, key_id: str, admin: AdminPrincipal | None = None,
            change: Version | None = None) -> dict:
    owner = None if admin else request.state.toc_principal.account_id
    scope = "operator" if admin else "owner"
    db = request.app.state.database
    source = request.client.host if request.client else None
    if change is None:
        with db.connect() as connection:
            return _view(_read(connection, key_id, owner), scope)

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
        else:
            if not _view(row, scope)["canRotate"]:
                raise ApiError("仅允许持有人轮换启用中的 API Key", 409, "api_key_rotation_forbidden")
            secret = generate_api_key()
            db.remember_retirement(connection, key_id)
            connection.execute(
                "UPDATE api_keys SET key_hash=?,key_prefix=? WHERE id=?",
                (hash_api_key(secret), secret[:16] + "…", key_id),
            )
            connection.execute("UPDATE api_key_access SET revision=revision+1 WHERE key_id=?", (key_id,))
        result = _view(_read(connection, key_id, owner), scope)
        if admin:
            db.write_admin_audit(
                actor=admin.username, actor_id=admin.id, source_ip=source, user_agent=request.headers.get("user-agent"),
                action=action, target_type="api_key", target_id=key_id,
                before=_view(row, scope), after=result, connection=connection,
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
