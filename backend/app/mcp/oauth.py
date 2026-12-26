"""Public OAuth clients. No client secrets, implicit grants or external metadata fetches."""
import asyncio
import base64
import hashlib
import json
import re
import secrets
import time
from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict

from ..errors import ApiError
from .access import DAY, SCOPES, Selection, audit, digest, grant_connection, live, origin, throttle, token

router = APIRouter(include_in_schema=False)
GRANTS = ["authorization_code", "refresh_token"]
COOKIE = "__Host-star_mcp"
S256 = re.compile(r"[A-Za-z0-9_-]{43}")
VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}")


def error(code="invalid_request"):
    return JSONResponse({"error": code}, status_code=400)


def unique(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate")
    return values


def reject_constant(value):
    raise ValueError("Invalid numeric constant")


async def body(request, media_type, limit):
    types = request.headers.getlist("content-type")
    if len(types) != 1 or types[0].split(";")[0].strip().lower() != media_type:
        raise ApiError("请求类型无效", 415, "unsupported_media_type")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise ApiError("请求过大", 413, "request_too_large")
        data.extend(chunk)
    return data.decode("utf-8")


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
def resource_metadata(request: Request):
    base = origin(request)
    return {"resource": base + "/mcp", "bearer_methods_supported": ["header"],
            "authorization_servers": [base] if request.app.state.settings.mcp_oauth_enabled else [],
            "scopes_supported": SCOPES}


@router.get("/.well-known/oauth-authorization-server")
def server_metadata(request: Request):
    base = origin(request, oauth=True)
    return {"issuer": base, "registration_endpoint": base + "/oauth/register",
            "authorization_endpoint": base + "/oauth/authorize", "token_endpoint": base + "/oauth/token",
            "revocation_endpoint": base + "/oauth/revoke", "grant_types_supported": GRANTS,
            "token_endpoint_auth_methods_supported": ["none"], "revocation_endpoint_auth_methods_supported": ["none"],
            "response_types_supported": ["code"], "code_challenge_methods_supported": ["S256"],
            "scopes_supported": SCOPES}


def contains_credential(text):
    return re.search(r"(?i)(?:vap_live_|mcpa_|mcpr_|mcpc_|mcpb_|bearer\s)", text) is not None


def valid_redirect(uri):
    # Restrict the authority to unambiguous ASCII DNS names. Never fetch a submitted URL.
    if not isinstance(uri, str) or not re.fullmatch(r"https://[!-~]{1,1024}", uri) or contains_credential(uri) or any(
        c in uri for c in "\\#*"
    ):
        return False
    try:
        parsed = urlsplit(uri)
        if not re.fullmatch(r"(?:[a-zA-Z0-9][a-zA-Z0-9-]{0,62}\.)+[a-zA-Z]{2,63}(?::[0-9]{1,5})?", parsed.netloc):
            return False
        return parsed.port != 0 and not any(
            key.lower() in {"code", "state", "error", "iss", "client_secret", "access_token", "refresh_token",
                            "api_key", "token", "password", "authorization"} or contains_credential(value)
            for key, value in parse_qsl(parsed.query, keep_blank_values=True))
    except ValueError:
        return False


@router.post("/oauth/register", status_code=201)
async def register(request: Request):
    origin(request, oauth=True)
    await asyncio.to_thread(throttle, request, "register", 30)
    try:
        data = json.loads(await body(request, "application/json", 16384),
                          object_pairs_hook=unique, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        return error("invalid_client_metadata")
    return await asyncio.to_thread(register_client, request, data)


def register_client(request, data):
    if not isinstance(data, dict):
        return error("invalid_client_metadata")
    redirects = data.get("redirect_uris")
    if not isinstance(redirects, list) or not 1 <= len(redirects) <= 8 or not all(map(valid_redirect, redirects)):
        return error("invalid_redirect_uri")
    name = data.get("client_name", "MCP Client")
    grants = data.get("grant_types", GRANTS)
    scopes = data.get("scope", " ".join(SCOPES))
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not name.isprintable()
            or contains_credential(name) or "client_secret" in data or len(set(redirects)) != len(redirects)
            or not isinstance(grants, list) or "authorization_code" not in grants or any(g not in GRANTS for g in grants)
            or data.get("token_endpoint_auth_method", "none") != "none" or data.get("response_types", ["code"]) != ["code"]
            or not isinstance(scopes, str) or not set(scopes.split()) <= set(SCOPES) or "catalog" not in scopes.split()
            or len(scopes.split()) != len(set(scopes.split()))):
        return error("invalid_client_metadata")
    scopes = " ".join(scopes.split())
    now = int(time.time())
    client = token("mcpi_")
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT COUNT(*) FROM mcp_clients WHERE created>?", (now - DAY,)).fetchone()[0] >= 5000:
            return JSONResponse({"error": "temporarily_unavailable"}, 429)
        db.execute("INSERT INTO mcp_clients(id,name,redirects,scopes,allow_refresh,created) VALUES (?,?,?,?,?,?)",
                   (client, name, json.dumps(redirects), scopes, "refresh_token" in grants, now))
    return {"client_id": client, "client_id_issued_at": now, "client_name": name, "redirect_uris": redirects,
            "token_endpoint_auth_method": "none", "grant_types": grants, "response_types": ["code"], "scope": scopes}


@router.get("/oauth/authorize")
def authorize(request: Request):
    base = origin(request, oauth=True)
    throttle(request, "authorize", 120)
    try:
        q = unique(request.query_params.multi_items())
    except ValueError:
        return error()
    redirect = q.get("redirect_uri")
    challenge = q.get("code_challenge", "")
    state = q.get("state", "")
    if (q.get("response_type") != "code" or q.get("code_challenge_method") != "S256"
            or not S256.fullmatch(challenge) or not re.fullmatch(r"[!-~]{1,1024}", state)
            or q.get("resource") != base + "/mcp" or q.get("response_mode", "query") != "query"):
        return error()
    with request.app.state.database.connect() as db:
        client = db.execute("SELECT * FROM mcp_clients WHERE id=?", (q.get("client_id"),)).fetchone()
        if not client or redirect not in json.loads(client["redirects"]):
            return error()
        scopes = q.get("scope", client["scopes"]).split()
        if "catalog" not in scopes or not set(scopes) <= set(client["scopes"].split()) or len(scopes) != len(set(scopes)):
            return error("invalid_scope")
        pending = secrets.token_hex(16)
        # Bind the callback state to this browser without storing the raw state in SQLite or the login URL.
        cookie = token("") + "." + base64.urlsafe_b64encode(state.encode()).decode()
        db.execute("DELETE FROM mcp_consents WHERE expires<=unixepoch()")
        db.execute("""INSERT INTO mcp_consents(id,browser_hash,client_id,redirect,challenge,resource,scopes,expires)
                      VALUES (?,?,?,?,?,?,?,unixepoch()+600)""",
                   (pending, digest(cookie), client["id"], redirect, challenge, q["resource"], " ".join(scopes)))
    response = RedirectResponse(base + "/workspace/app/?view=mcp&request=" + pending, status_code=303)
    response.set_cookie(COOKIE, cookie, max_age=600, secure=True, httponly=True, samesite="lax", path="/")
    return response


def pending_consent(request, db, ident):
    cookie = request.cookies.get(COOKIE, "")
    row = db.execute("""SELECT p.*,c.name FROM mcp_consents p JOIN mcp_clients c ON c.id=p.client_id
                      WHERE p.id=? AND p.browser_hash=? AND p.resource=? AND p.expires>unixepoch()""",
                     (ident, digest(cookie), origin(request, oauth=True) + "/mcp")).fetchone()
    if not row:
        raise ApiError("授权请求已过期或浏览器不匹配，请从客户端重新连接", 400, "mcp_consent_expired")
    return row, base64.urlsafe_b64decode(cookie.split(".", 1)[1]).decode()


@router.get("/api/customer/mcp/consents/{ident}")
def consent_info(request: Request, ident: str):
    with request.app.state.database.connect() as db:
        row, _ = pending_consent(request, db, ident)
        return {"client": row["name"], "redirect": row["redirect"], "scopes": row["scopes"].split()}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selection: Selection | None


@router.post("/api/customer/mcp/consents/{ident}")
def consent(request: Request, ident: str, decision: Decision):
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row, state = pending_consent(request, db, ident)
        db.execute("DELETE FROM mcp_consents WHERE id=?", (ident,))
        if decision.selection is None:
            params = {"error": "access_denied"}
            audit(request, db, request.state.toc_principal.account_id, "deny", None)
        else:
            _, code = grant_connection(request, db, decision.selection, consent=row)
            params = {"code": code}
    url = row["redirect"] + ("&" if "?" in row["redirect"] else "?")
    response = JSONResponse({"redirect": url + urlencode(dict(params, state=state, iss=origin(request)))})
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="lax", path="/")
    return response


async def form(request):
    if "authorization" in request.headers:
        return {}
    try:
        raw = await body(request, "application/x-www-form-urlencoded", 8192)
        return unique(parse_qsl(raw, keep_blank_values=True, max_num_fields=16, errors="strict"))
    except ValueError:
        return {}


def revoke_grant(request, db, grant, action):
    db.execute("UPDATE mcp_connections SET revoked=unixepoch() WHERE id=?", (grant["id"],))
    audit(request, db, grant["account_id"], action, grant["key_id"])


@router.post("/oauth/token")
async def exchange(request: Request):
    resource = origin(request, oauth=True) + "/mcp"
    await asyncio.to_thread(throttle, request, "token", 360)
    return await asyncio.to_thread(issue_tokens, request, resource, await form(request))


def issue_tokens(request, resource, data):
    mode = data.get("grant_type")
    if mode not in GRANTS or not data.get("client_id") or "client_secret" in data:
        return error()
    if data.get("resource", resource if mode == "refresh_token" else "") != resource:
        return error("invalid_target")
    now = int(time.time())
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if mode == "authorization_code":
            grant = db.execute("SELECT * FROM mcp_connections WHERE code_hash=? AND client_id=?",
                               (digest(data.get("code", "")), data["client_id"])).fetchone()
            verifier = data.get("code_verifier", "")
            if (not live(request, db, grant) or grant["redirect"] != data.get("redirect_uri")
                    or not VERIFIER.fullmatch(verifier)):
                return error("invalid_grant")
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
            if not secrets.compare_digest(grant["challenge"], challenge):
                return error("invalid_grant")
            if grant["code_used"] is not None:
                revoke_grant(request, db, grant, "code_reuse")
                return error("invalid_grant")
            refreshable = db.execute("SELECT allow_refresh FROM mcp_clients WHERE id=?", (grant["client_id"],)).fetchone()[0]
            deadline = now + (30 * DAY if refreshable else 7200)
            db.execute("UPDATE mcp_connections SET code_used=?,expires=? WHERE id=?", (now, deadline, grant["id"]))
        else:
            old = digest(data.get("refresh_token", ""))
            grant = db.execute("""SELECT c.*,t.rotated FROM mcp_tokens t JOIN mcp_connections c ON c.id=t.connection_id
                                  WHERE t.refresh_hash=? AND c.client_id=?""", (old, data["client_id"])).fetchone()
            if not live(request, db, grant):
                return error("invalid_grant")
            if grant["rotated"] is not None:
                revoke_grant(request, db, grant, "refresh_reuse")
                return error("invalid_grant")
            if set(data.get("scope", grant["scopes"]).split()) != set(grant["scopes"].split()):
                return error("invalid_scope")
            db.execute("UPDATE mcp_tokens SET rotated=? WHERE refresh_hash=?", (now, old))
            deadline = grant["expires"]
            refreshable = True
        access = token("mcpa_")
        refresh = token("mcpr_") if refreshable else None
        expires = min(now + 7200, deadline)
        db.execute("INSERT INTO mcp_tokens(access_hash,refresh_hash,connection_id,expires) VALUES (?,?,?,?)",
                   (digest(access), digest(refresh) if refresh else None, grant["id"], expires))
    return {"access_token": access, "token_type": "Bearer", "expires_in": expires - now, "scope": grant["scopes"],
            **({"refresh_token": refresh} if refresh else {})}


@router.post("/oauth/revoke")
async def revoke(request: Request):
    origin(request, oauth=True)
    await asyncio.to_thread(throttle, request, "revoke", 180)
    return await asyncio.to_thread(revoke_tokens, request, await form(request))


def revoke_tokens(request, data):
    if not data.get("client_id") or not data.get("token") or "client_secret" in data:
        return error()
    hashed = digest(data["token"])
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT c.* FROM mcp_tokens t JOIN mcp_connections c ON c.id=t.connection_id
                         WHERE (t.access_hash=? OR t.refresh_hash=?) AND c.client_id=? AND c.revoked IS NULL""",
                         (hashed, hashed, data["client_id"])).fetchone()
        if row:
            revoke_grant(request, db, row, "revoke")
    return {}
