"""Only the workspace can delegate a Key. The raw business Key never enters this module."""
import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import enterprise
from ..errors import ApiError
from ..security import ApiPrincipal, authenticate_identity
from . import catalog

router = APIRouter(prefix="/api/customer/mcp", include_in_schema=False)
Scope = Literal["catalog", "generate", "usage_read", "bill_export", "reference_upload"]
SCOPES = ("catalog", "generate", "usage_read", "bill_export", "reference_upload")
DAY = 86400


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def token(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


def origin(request: Request, *, oauth=False) -> str:
    settings = request.app.state.settings
    base = settings.toc_public_base_url
    if (not settings.mcp_enabled or (oauth and not settings.mcp_oauth_enabled)
            or not base.startswith("https://") or not urlsplit(base).hostname):
        raise ApiError("当前站点未开启此连接方式", 404, "mcp_disabled")
    return base


def peer(request: Request) -> str:
    return request.client.host if request.client else ""


def throttle(request: Request, purpose: str, limit: int) -> None:
    request.app.state.toc_auth.throttle("mcp:" + purpose, peer(request), limit)


def audit(request, db, account, action, key):
    request.app.state.database.record_customer_event(db, account, "mcp." + action, peer(request), key)


def invalid(request) -> ApiError:
    metadata = origin(request) + "/.well-known/oauth-protected-resource/mcp"
    return ApiError("请使用有效的 MCP 专用 Key 或重新授权", 401, "mcp_token_invalid",
                    headers={"WWW-Authenticate": f'Bearer resource_metadata="{metadata}"'})


@dataclass(frozen=True)
class Connection:
    id: str
    account: str
    enterprise: str | None
    scopes: frozenset[str]
    key: ApiPrincipal
    oauth: bool = False


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key_id: str = Field(min_length=1, max_length=100)
    scopes: list[Scope] = Field(default_factory=lambda: ["catalog"], min_length=1, max_length=len(SCOPES))


class GenerationAccess(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool


def options(request, db, account: str, key: str | None = None):
    # Owners only. A member's ability to use Studio is not a right to delegate.
    key_filter = "AND k.id=:key" if key is not None else ""
    rows = db.execute(f"""
        SELECT k.id,k.name,k.key_prefix,k.generation,k.customer_ref,k.toc_account_id,k.bound_ip,
               k.project_name AS projectName,p.display_name,p.ark_video_safety_required,
               e.id AS enterprise_id,e.revision AS enterprise_revision,
               ob.credential_ref AS onboarding_ref,COALESCE(x.revision,0) AS access_revision,
               x.operator_networks,x.operator_expiry,x.owner_networks,x.owner_expiry
          FROM api_keys k JOIN projects p ON p.name=k.project_name
          JOIN toc_account_profiles a ON a.id=:account AND a.status='active' AND a.identity_at IS NOT NULL
          LEFT JOIN api_key_access x ON x.key_id=k.id
          LEFT JOIN customer_onboardings ob ON ob.linked_project=k.project_name
          LEFT JOIN enterprise_key_grants g ON g.key_id=k.id AND g.project_name=k.project_name
          LEFT JOIN enterprise_workspaces e ON e.id=g.enterprise_id AND e.enabled=1
              AND e.email_normalized=lower(a.email) AND a.email_verified_at IS NOT NULL
         WHERE k.status='active' {key_filter}
           AND (x.operator_expiry IS NULL OR x.operator_expiry>unixepoch())
           AND (x.owner_expiry IS NULL OR x.owner_expiry>unixepoch())
           AND NOT EXISTS (SELECT 1 FROM enterprise_member_accounts m WHERE m.account_id=a.id)
           AND NOT EXISTS (SELECT 1 FROM enterprise_member_projects m WHERE m.email_normalized=lower(a.email))
           AND (k.toc_account_id=:account OR
               (k.toc_account_id IS NULL AND k.project_name!=:shared COLLATE NOCASE AND e.id IS NOT NULL))
         ORDER BY k.toc_account_id IS NULL,p.display_name,k.name,k.id
    """, {"account": account, "key": key, "shared": request.app.state.settings.toc_shared_project_name.strip()})
    return [dict(r) for r in rows]


def can_bill(db, row) -> bool:
    if row["toc_account_id"]:
        return True
    return bool(db.execute("""
        SELECT 1 FROM enterprise_projects WHERE enterprise_id=? AND project_name=? AND full_project=1
    """, (row["enterprise_id"], row["projectName"])).fetchone()) and enterprise.whole_project(
        db, row["enterprise_id"], row["projectName"])


def live(request, db, grant):
    if (not grant or grant["revoked"] is not None or grant["expires"] <= time.time()
            or grant["resource"] != origin(request) + "/mcp"
            or (grant["client_id"] and not request.app.state.settings.mcp_oauth_enabled)):
        return None
    rows = options(request, db, grant["account_id"], grant["key_id"])
    if not rows or rows[0]["projectName"] != grant["project"]:
        return None
    row = rows[0]
    if any(grant[k] != row[k] for k in ("generation", "customer_ref", "enterprise_id", "enterprise_revision")):
        return None
    return row


def cleanup(db, now):
    for table in ("mcp_consents", "mcp_quotes", "mcp_exports"):
        db.execute(f"DELETE FROM {table} WHERE expires<=?", (now,))
    db.execute("DELETE FROM mcp_connections WHERE expires<=? OR revoked<=?", (now, now - DAY))


def grant_connection(request, db, selection, *, consent=None):
    user = request.state.toc_principal
    now = int(time.time())
    cleanup(db, now)
    rows = options(request, db, user.account_id, selection.key_id)
    scopes = set(selection.scopes)
    if (not rows or "catalog" not in scopes or len(scopes) != len(selection.scopes)
            or ("reference_upload" in scopes and "generate" not in scopes)
            or (consent and not scopes <= set(consent["scopes"].split()))
            or ("bill_export" in scopes and not can_bill(db, rows[0]))):
        raise ApiError("当前账号不能授予这项权限", 403, "mcp_scope_denied")
    if db.execute("SELECT COUNT(*) FROM mcp_connections WHERE account_id=? AND revoked IS NULL",
                  (user.account_id,)).fetchone()[0] >= 30:
        raise ApiError("连接数量已达上限，请先断开旧连接", 409, "mcp_connection_limit")
    key = rows[0]
    ident = secrets.token_hex(16)
    raw = token("mcpc_" if consent else "vap_live_mcp_")
    db.execute("""
        INSERT INTO mcp_connections(id,account_id,key_id,generation,project,customer_ref,enterprise_id,
            enterprise_revision,scopes,resource,created,expires,secret_hash,client_id,code_hash,redirect,challenge)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (ident, user.account_id, key["id"], key["generation"], key["projectName"], key["customer_ref"],
          key["enterprise_id"], key["enterprise_revision"], " ".join(sorted(scopes)), origin(request) + "/mcp",
          now, now + (300 if consent else 90 * DAY), None if consent else digest(raw),
          consent["client_id"] if consent else None, digest(raw) if consent else None,
          consent["redirect"] if consent else None, consent["challenge"] if consent else None))
    audit(request, db, user.account_id, "authorize" if consent else "create", key["id"])
    return ident, raw


@router.get("/connections")
def connections(request: Request):
    base = origin(request)
    account = request.state.toc_principal.account_id
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        keys = [{"id": r["id"], "name": r["name"], "bound": bool(r["bound_ip"]),
                 "restricted": bool(r["operator_networks"] or r["owner_networks"]),
                 "project": (r["display_name"] or r["projectName"]) if r["enterprise_id"] else None,
                 "bill": can_bill(db, r)} for r in options(request, db, account)]
        rows = db.execute("""
            SELECT g.*,c.name AS client_name FROM mcp_connections g LEFT JOIN mcp_clients c ON c.id=g.client_id
            WHERE g.account_id=? AND g.revoked IS NULL AND g.expires>unixepoch() ORDER BY g.created DESC
        """, (account,))
        items = [{"id": r["id"], "keyId": r["key_id"], "client": r["client_name"],
                  "scopes": r["scopes"].split(), "expires": r["expires"], "active": bool(live(request, db, r)),
                  "redirect": r["redirect"]} for r in rows]
    return {"endpoint": base + "/mcp", "oauth": request.app.state.settings.mcp_oauth_enabled,
            "keys": keys, "connections": items}


@router.post("/connections", status_code=201)
def create(request: Request, selection: Selection):
    origin(request)
    throttle(request, "issue", 60)
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        ident, raw = grant_connection(request, db, selection)
    return {"id": ident, "secret": raw}


@router.get("/keys/{key_id}/generation")
def preview_generation(request: Request, key_id: str):
    """Workspace-only capability preview. Never authenticate or bind the browser as the API client."""
    origin(request)
    with request.app.state.database.connect() as db:
        rows = options(request, db, request.state.toc_principal.account_id, key_id)
    if not rows:
        raise ApiError("当前业务 Key 不可用", 403, "mcp_scope_denied")
    row = rows[0]
    key = ApiPrincipal(id=row["id"], project_name=row["projectName"], toc_account_id=row["toc_account_id"])
    return catalog.generation_info(request, key, catalog.available_for_key(request, key))


@router.put("/connections/{connection_id}/generation")
def update_generation(request: Request, connection_id: str, change: GenerationAccess):
    origin(request)
    account = request.state.toc_principal.account_id
    throttle(request, "generation_access", 60)
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        grant = db.execute("SELECT * FROM mcp_connections WHERE id=? AND account_id=?",
                           (connection_id, account)).fetchone()
        if not live(request, db, grant):
            raise ApiError("连接不可用，请刷新后核对。", 403, "mcp_scope_denied")
        if grant["client_id"] is not None:
            raise ApiError("请从 OAuth 应用重新发起授权。", 403, "mcp_oauth_reauthorize")
        scopes = set(grant["scopes"].split())
        if change.enabled != ("generate" in scopes):
            if change.enabled:
                scopes.add("generate")
            else:
                scopes.remove("generate")
                scopes.discard("reference_upload")
                db.execute("DELETE FROM mcp_quotes WHERE connection_id=? AND submitted IS NULL", (connection_id,))
            db.execute("UPDATE mcp_connections SET scopes=? WHERE id=?", (" ".join(sorted(scopes)), connection_id))
            audit(request, db, account, "generation_on" if change.enabled else "generation_off", grant["key_id"])
    return {"enabled": change.enabled}


@router.delete("/connections/{connection_id}")
def disconnect(request: Request, connection_id: str):
    account = request.state.toc_principal.account_id
    with request.app.state.database.connect() as db:
        row = db.execute("""UPDATE mcp_connections SET revoked=unixepoch()
            WHERE id=? AND account_id=? AND revoked IS NULL RETURNING key_id""", (connection_id, account)).fetchone()
        if row:
            audit(request, db, account, "disconnect", row["key_id"])
    return {"disconnected": True}


def authenticate(request: Request) -> Connection:
    origin(request)
    headers = request.headers.getlist("authorization")
    if len(headers) != 1 or len(headers[0]) > 128 or headers[0][:7].lower() != "bearer ":
        raise invalid(request)
    raw = headers[0][7:]
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        if raw.startswith("vap_live_mcp_"):
            grant = db.execute("SELECT * FROM mcp_connections WHERE secret_hash=?", (digest(raw),)).fetchone()
        elif raw.startswith("mcpa_"):
            grant = db.execute("""SELECT c.* FROM mcp_tokens t JOIN mcp_connections c ON c.id=t.connection_id
                                WHERE t.access_hash=? AND t.rotated IS NULL AND t.expires>unixepoch()""",
                               (digest(raw),)).fetchone()
        else:
            raise invalid(request)
        row = live(request, db, grant)
        if not row:
            raise invalid(request)
        scopes = set(grant["scopes"].split())
        if "bill_export" in scopes and not can_bill(db, row):
            scopes.remove("bill_export")
    principal = authenticate_identity(request, row)
    return Connection(grant["id"], grant["account_id"], grant["enterprise_id"], frozenset(scopes),
                      principal, grant["client_id"] is not None)
