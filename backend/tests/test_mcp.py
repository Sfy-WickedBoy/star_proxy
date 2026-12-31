"""Remote connector transport, grant boundaries and real billing paths with local fixtures."""
import base64
import hashlib
import json
import secrets
from contextlib import closing
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app.mcp.access import SCOPES
from test_customer_bills import MONTH, bills, parse
from test_enterprises import activate, client, grant, invite
from test_provider_relay import relay_client
from test_toc_model_requests import _configure_toc_text, _successful_chat

ROOT = "/api/customer/mcp"
CONNECTIONS = ROOT + "/connections"


def csrf(c):
    return {"Origin": c.app.state.settings.toc_public_base_url, "X-CSRF-Token": c.cookies["toc_csrf"]}


def issue(c, key=None, scopes=SCOPES):
    response = c.post(CONNECTIONS, headers=csrf(c), json={"key_id": key or c.film, "scopes": scopes})
    assert response.status_code == 201
    return {"Authorization": "Bearer " + response.json()["secret"]}


def rpc(c, headers, method, **params):
    return c.post("/mcp", json={"jsonrpc": "2.0", "id": 5, "method": method, "params": params}, headers=headers)


def call(c, headers, name, fail=False, **args):
    reply = rpc(c, headers, "tools/call", name=name, arguments=args)
    assert reply.status_code == 200
    res = reply.json()["result"]
    assert res["isError"] is fail, res["structuredContent"].get("code")
    assert res["structuredContent"]["request_id"] == reply.headers["x-request-id"]
    return res["structuredContent"]


def tools(c, h):
    return {r["name"] for r in rpc(c, h, "tools/list").json()["result"]["tools"]}


@pytest.fixture
def owner(client):
    invite(client, grant(client.film, full=True))
    activate(client)
    return client


def test_studio_resources_are_authenticated_static_and_scoped(owner):
    c = owner
    h = issue(c, scopes=["catalog"])
    rich = issue(c, scopes=["catalog", "usage_read"])
    mime = "text/html;profile=mcp-app"
    caps = rpc(c, h, "initialize", clientInfo={}, protocolVersion="2025-11-25").json()["result"]["capabilities"]
    assert caps["extensions"]["io.modelcontextprotocol/ui"]["mimeTypes"] == [mime]
    assert caps["resources"]["listChanged"] is False
    assert rpc(c, {}, "resources/list").status_code == 401
    assert rpc(c, rich, "resources/templates/list").json()["result"]["resourceTemplates"] == []
    entries = {t["name"]: t["_meta"] for t in rpc(c, rich, "tools/list").json()["result"]["tools"] if "_meta" in t}
    assert set(entries) == {"open_studio", "get_usage"}
    assert {"type": "global"} in entries["open_studio"]["doubao/ui"]["entrypoints"]
    assert call(c, h, "open_studio")["generation"]["authorized"] is False
    assert call(c, h, "list_tasks", fail=True)["http_status"] == 403
    assert len(rpc(c, h, "resources/list").json()["result"]["resources"]) == 1
    assert len(rpc(c, rich, "resources/list").json()["result"]["resources"]) == 2
    assert rpc(c, h, "resources/read").json()["error"]["code"] == -32602
    for uri in ("ui://star/../access.py", entries["get_usage"]["ui"]["resourceUri"]):
        assert rpc(c, h, "resources/read", uri=uri).json()["error"]["code"] == -32002
    for name, meta in entries.items():
        assert meta["doubao/ui"]["preferredModelDisplayMode"] == "fullscreen"
        assert meta["doubao/presentation"]["chatInput"]["hide"] is True
        uri = meta["ui"]["resourceUri"]
        res = rpc(c, rich, "resources/read", uri=uri).json()["result"]["contents"][0]
        assert res["uri"] == uri and res["mimeType"] == mime
        assert "fullscreen" in res["_meta"]["doubao/ui"]["availableDisplayModes"]
        assert "inline" in res["_meta"]["doubao/ui"]["availableDisplayModes"]
        assert res["_meta"]["doubao/ui"]["preferredDisplayMode"] == "fullscreen"
        assert res["_meta"]["doubao/ui"]["inlineExpansion"] == "fullscreen"
        assert res["_meta"]["ui"]["csp"] == {"connectDomains": [], "resourceDomains": []}
        html = res["text"]
        start = "create" if name == "open_studio" else "billing"
        assert f'data-start="{start}"' in html and "ui/initialize" in html
        assert "data:image/avif;base64," in html and "{{artwork}}" not in html
        assert not any(x in html for x in ("{{script}}", "fetch(", "innerHTML", "localStorage", "vap_live_", c.film))


def test_reference_files_scopes_isolation_integrity_and_replay(owner, monkeypatch):
    from app.mcp import references
    from conftest import PNG
    from test_storage_deep import SuccessfulTosClient

    c = owner
    tos = SuccessfulTosClient()
    tos.uploads = []
    monkeypatch.setattr(c.app.state.storage, "_client", lambda: tos)
    assert c.post(CONNECTIONS, headers=csrf(c), json={
        "key_id": c.film, "scopes": ["catalog", "reference_upload"]}).status_code == 403
    old = issue(c, scopes=["catalog", "generate"])
    name = "upload_reference"
    init = {"content_type": "image/png", "size": len(PNG)}
    assert name not in tools(c, old)
    assert call(c, old, name, fail=True, **init)["http_status"] == 403
    first, second = issue(c), issue(c)
    defs = rpc(c, first, "tools/list").json()["result"]["tools"]
    assert next(d for d in defs if d["name"] == name)["_meta"]["ui"]["visibility"] == ["app"]
    monkeypatch.setattr(references, "CHUNK", len(PNG) - 12)
    start = call(c, first, name, **init)
    tid, size = start["transfer"], start["chunk_bytes"]
    header = {"transfer": tid, "data": base64.b64encode(PNG[:size]).decode()}
    assert call(c, second, name, fail=True, **header)["http_status"] == 409
    assert call(c, first, name, fail=True, transfer=tid, data="!")["http_status"] == 422
    assert call(c, first, name, **header)["offset"] == size
    assert call(c, first, name, fail=True, **header)["http_status"] == 409
    tail = {"transfer": tid, "offset": size, "data": base64.b64encode(PNG[size:]).decode()}
    result = call(c, first, name, **tail)
    assert result["url"].startswith("https://") and result["asset_type"] == "Image"
    assert call(c, first, name, fail=True, **tail)["http_status"] == 409
    assert len(tos.uploads) == 1 and tos.uploads[0][2] == PNG
    assert call(c, first, "list_reference_uploads")["items"][0]["url"] == result["url"]
    assert call(c, old, "list_reference_uploads", fail=True)["http_status"] == 403
    with c.app.state.database.connect() as db:
        db.execute("UPDATE asset_records SET api_key_id=? WHERE source_url=?", (c.ads, result["url"]))
        assert not db.execute("SELECT 1 FROM request_logs WHERE instr(request_params_json,?)", (header["data"],)).fetchone()
    assert not call(c, first, "list_reference_uploads")["items"]
    bad = call(c, first, name, content_type="image/jpeg", size=3)["transfer"]
    assert call(c, first, name, fail=True, transfer=bad, data="YWJj")["http_status"] == 400
    assert len(tos.uploads) == 1
    cancelled = call(c, first, name, **init)["transfer"]
    assert call(c, first, name, transfer=cancelled, abort=True)["aborted"]
    assert not c.app.state.mcp_transfers


def test_mcp_workspace_csrf_and_business_key_isolation(owner):
    c = owner
    db = c.app.state.database
    db.initialize()
    db.initialize()
    assert c.post(CONNECTIONS, json={"key_id": c.film}).status_code == 403
    assert c.post(CONNECTIONS, headers=csrf(c), json={"key_id": c.ads}).status_code == 403
    assert c.post(CONNECTIONS, headers=csrf(c), json={"key_id": c.film, "scopes": ["unknown"]}).status_code == 422
    assert c.post(CONNECTIONS, headers=csrf(c), json={"key_id": c.film, "scopes": ["generate"]}).status_code == 403
    h = issue(c, scopes=["catalog"])
    secret = h["Authorization"][7:]
    listing = c.get(CONNECTIONS)
    assert secret not in listing.text and "no-store" in listing.headers["cache-control"]
    assert [k["id"] for k in listing.json()["keys"]] == [c.film]
    assert c.get("/v1/models", headers=h).status_code == 401
    for headers in ({}, {"Authorization": "Bearer vap_live_invalid"}, {"Authorization": "Bearer mcpa_unknown"}):
        denied = rpc(c, headers, "ping")
        assert denied.status_code == 401
        assert "resource_metadata=" in denied.headers["www-authenticate"]
    assert c.post("/mcp", headers=[*h.items(), *h.items()], json={}).status_code == 401
    assert rpc(c, {**h, "Origin": "https://bad.invalid"}, "ping").status_code == 403
    assert rpc(c, {**h, "MCP-Protocol-Version": "old"}, "ping").status_code == 400
    assert c.get("/mcp").status_code == c.delete("/mcp").status_code == 405
    assert c.post("/mcp", headers=h, content=b"x").status_code == 415
    for bad in (b"{", b'{"id":1,"id":2}', b"[]", b"{}", b"\xff"):
        assert c.post("/mcp", content=bad, headers={**h, "content-type": "application/json"}).status_code == 400
    assert c.post("/mcp", content=b" " * 262145, headers={**h, "content-type": "application/json"}).status_code == 413
    assert rpc(c, h, "initialize").json()["error"]["code"] == -32602
    for version in ("2025-06-18", "unknown"):
        result = rpc(c, h, "initialize", clientInfo={}, protocolVersion=version).json()["result"]
        assert result["protocolVersion"] == (version if version != "unknown" else "2025-11-25")
    assert c.post("/mcp", headers=h, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    assert rpc(c, h, "ping").json()["result"] == {}
    assert rpc(c, h, "missing").json()["error"]["code"] == -32601
    assert rpc(c, h, "tools/call", name="missing").json()["error"]["code"] == -32602
    assert tools(c, h) == {"list_models", "recommend_models", "get_model_details", "get_account_status", "open_studio"}
    assert call(c, h, "get_usage", fail=True)["http_status"] == 403
    assert call(c, h, "get_account_status")["balance_available_yuan"] is None
    assert call(c, h, "list_models", summary_only=True)["summary"]["total"] == 0
    assert call(c, h, "list_models", scope="public", kind="video")["items"] == []
    assert call(c, h, "get_model_details", fail=True, model="unlisted")["http_status"] == 404
    assert call(c, h, "list_models", fail=True, project=c.ads)["http_status"] == 422
    with closing(TestClient(c.app, client=("192.0.2.21", 3344))) as other:
        assert rpc(other, h, "ping").status_code == 403
    with db.connect() as sql:
        assert sql.execute("SELECT secret_hash FROM mcp_connections").fetchone()[0] != secret
        assert not sql.execute("SELECT 1 FROM request_logs WHERE request_params_json LIKE ?", ("%"+secret+"%",)).fetchone()
    connection = listing.json()["connections"][0]["id"]
    assert c.delete(CONNECTIONS + "/" + connection).status_code == 403
    assert c.delete(CONNECTIONS + "/" + connection, headers=csrf(c)).status_code == 200
    assert rpc(c, h, "ping").status_code == 401
    assert not c.get(CONNECTIONS).json()["connections"]


@pytest.mark.parametrize("query", [
    "UPDATE api_keys SET generation=generation+1",
    "UPDATE api_keys SET status='disabled'; UPDATE api_keys SET status='active'",
    "DELETE FROM enterprise_key_grants",
    "UPDATE enterprise_workspaces SET enabled=0",
    "UPDATE toc_accounts SET status='disabled'",
])
def test_mcp_live_revocation(owner, query):
    h = issue(owner)
    assert rpc(owner, h, "ping").status_code == 200
    with owner.app.state.database.connect() as db:
        db.executescript(query)
    assert rpc(owner, h, "ping").status_code == 401


def test_mcp_export_scope_expiry_and_usage(bills):
    c = bills
    h = issue(c)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE inference_usage SET created_at=? WHERE id='text-1'", (MONTH+"-01 16:00:00",))
        db.execute("UPDATE inference_usage SET created_at=? WHERE id='text-2'", (MONTH+"-01 15:59:59",))
    assert call(c, h, "get_account_status")["account_type"] == "enterprise"
    info = call(c, h, "get_usage", period=MONTH, group_by="day", detail=True)
    assert info["succeeded"] == 2 and info["series"][1]["tokens"] == 1834
    assert info["billing"][0]["totalYuan"] == "0.800001"
    assert info["total_cost_yuan"] == "0.800001" and info["billing_status"] == "confirmed"
    assert len(info["records"]) == 2 and c.ads not in str(info)
    assert call(c, h, "get_usage", period=MONTH, model="glm-5.2")["models"][0]["calls"] == 2
    assert call(c, h, "get_usage", period="today", group_by="key")["scope"] == "current_key"
    assert call(c, h, "get_usage", period="7d", group_by="detail")["records"] == []
    assert call(c, issue(c, c.ads), "get_usage", period=MONTH)["total_cost_yuan"] is None
    assert call(c, h, "get_usage", fail=True, project_name="ads")["http_status"] == 422
    assert call(c, h, "export_bill", fail=True, month="9999-09")["http_status"] == 422

    def ticket():
        data = call(c, h, "export_bill", month=MONTH)
        assert data["statement"]["item_count"] == 2
        return {"ticket": urlsplit(data["download"]["url"]).fragment.split("=")[1]}

    download = ROOT + "/download"
    payload = ticket()
    assert c.post(download, json=payload).status_code == 403
    with closing(TestClient(c.app)) as other:
        assert other.post(download, json=payload, headers=h).status_code == 401
    response = c.post(download, json=payload, headers=csrf(c))
    assert len(parse(response.content)) == 2 and "' @unsafe" in response.content.decode()
    assert b"private" not in response.content and c.ads.encode() not in response.content
    assert c.post(download, json=payload, headers=csrf(c)).status_code == 404
    payload = ticket()
    with c.app.state.database.connect() as db:
        db.execute("UPDATE mcp_exports SET expires=0")
    assert c.post(download, json=payload, headers=csrf(c)).status_code == 404
    payload = ticket()
    with c.app.state.database.connect() as db:
        db.execute("UPDATE enterprise_projects SET full_project=0")
    assert c.post(download, json=payload, headers=csrf(c)).status_code == 403
    assert "export_bill" not in tools(c, h)
    assert call(c, h, "get_usage", period=MONTH)["billing"] == []


def register_client(c):
    metadata = c.get("/.well-known/oauth-protected-resource/mcp").json()
    assert c.get("/.well-known/oauth-protected-resource").json() == metadata
    server = c.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == metadata["authorization_servers"][0]
    assert server["code_challenge_methods_supported"] == ["S256"]
    redirect = "https://client.example.test/callback?source=local"
    result = c.post("/oauth/register", json={"client_name": "模拟连接器", "redirect_uris": [redirect]})
    assert result.status_code == 201 and "client_secret" not in result.json()
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    q = {"response_type": "code", "client_id": result.json()["client_id"], "redirect_uri": redirect,
         "code_challenge": challenge, "code_challenge_method": "S256", "state": secrets.token_urlsafe(24),
         "resource": metadata["resource"], "scope": "catalog usage_read"}
    return q, verifier


def authorize(c, q, denied=False):
    response = c.get("/oauth/authorize", params=q, follow_redirects=False)
    assert response.status_code == 303 and "HttpOnly" in response.headers["set-cookie"]
    pending = parse_qs(urlsplit(response.headers["location"]).query)["request"][0]
    url = ROOT + "/consents/" + pending
    assert c.get(url).status_code == 400  # secure cookie is not sent over HTTP
    url = "https://testserver" + url
    assert c.get(url).json()["redirect"] == q["redirect_uri"]
    assert c.post(url, json={"selection": None}).status_code == 403
    selection = {"key_id": c.film, "scopes": ["catalog", "generate"]}
    assert c.post(url, json={"selection": selection}, headers=csrf(c)).status_code == 403
    selection["scopes"] = ["catalog"]
    result = c.post(url, json={"selection": None if denied else selection}, headers=csrf(c))
    assert result.status_code == 200
    assert c.post(url, json={"selection": selection}, headers=csrf(c)).status_code == 400
    params = parse_qs(urlsplit(result.json()["redirect"]).query)
    assert params["source"] == ["local"] and params["state"] == [q["state"]]
    if denied:
        assert params["error"] == ["access_denied"]
    else:
        return params["code"][0]


def test_mcp_oauth_input_validation(owner):
    c = owner
    for uri in ("https://example.test/#x", "http://example.test/", "https://other@example.test/cb",
                "https://*.example.test", "https://example.test:99999/cb", "https://example.test/cb?code=a"):
        assert c.post("/oauth/register", json={"redirect_uris": [uri]}).status_code == 400
    for data in ([], {"client_name": []}, {"grant_types": ["password"]}, {"token_endpoint_auth_method": "client_secret_post"}):
        if isinstance(data, dict):
            data.update(redirect_uris=["https://example.test"])
        assert c.post("/oauth/register", json=data).status_code == 400
    q, _ = register_client(c)
    for bad in ({"resource": "https://wrong.test"}, {"code_challenge_method": "plain"}, {"state": ""},
                {"redirect_uri": q["redirect_uri"]+"x"}, {"client_id": "unknown"}, {"scope": "catalog admin"}):
        assert c.get("/oauth/authorize", params={**q, **bad}).status_code == 400
    assert c.get("/oauth/authorize?state=x&state=y").status_code == 400
    assert c.post("/oauth/token", data={"grant_type": "password"}).status_code == 400
    assert c.post("/oauth/revoke", data={"client_id": "wrong"}).status_code == 400
    authorize(c, q, denied=True)


def test_mcp_preview_and_edit_manual_grant_without_reconfiguring(owner):
    c = owner
    h = issue(c, scopes=["catalog", "usage_read"])
    entry = c.get(CONNECTIONS).json()["connections"][0]
    url = CONNECTIONS + "/" + entry["id"] + "/generation"
    preview = ROOT + "/keys/{}/generation"
    assert c.get(preview.format(c.ads)).status_code == 403
    data = c.get(preview.format(c.film))
    assert data.status_code == 200 and data.json()["model_counts"] == {"text": 0, "image": 0, "video": 0}
    assert "no-store" in data.headers["cache-control"]
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT bound_ip FROM api_keys WHERE id=?", (c.film,)).fetchone()[0] is None
    before = call(c, h, "get_account_status")
    assert before["connection_suffix"] == entry["id"][-6:]
    assert set(before["tools"]) == tools(c, h) and len(before["tools"]) == 6
    assert not before["generation"]["authorized"] and "开启生成" in before["generation"]["next_action"]
    params = {"kind": "text", "prompt": "mock"}
    denied = call(c, h, "generate", fail=True, **params)
    assert denied["code"] == "mcp_scope_denied" and denied["workspace_url"].endswith("?view=mcp")
    assert c.put(url, json={"enabled": True}).status_code == 403
    for invalid in ({"enabled": "true"}, {"enabled": 1}, {"enabled": True, "key_id": c.ads}, {}):
        assert c.put(url, json=invalid, headers=csrf(c)).status_code == 422
    assert c.put(CONNECTIONS + "/unknown/generation", headers=csrf(c), json={"enabled": True}).status_code == 403
    for _ in range(2):
        assert c.put(url, json={"enabled": True}, headers=csrf(c)).json() == {"enabled": True}
    after = call(c, h, "get_account_status")
    assert after["generation"]["authorized"] and not after["generation"]["ready"]
    assert set(after["tools"]) == set(before["tools"]) | {"generate", "studio_assistant", "get_studio_context"}
    assert call(c, h, "generate", fail=True, **params)["code"] == "mcp_no_available_model"
    unavailable = call(c, h, "generate_image", fail=True, model="missing", prompt="mock")
    assert unavailable["code"] == "mcp_no_available_model" and "available_models" not in unavailable
    assert c.get(CONNECTIONS).json()["connections"][0]["expires"] == entry["expires"]
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM toc_security_events WHERE action='mcp.generation_on'").fetchone()[0] == 1
    assert c.delete(url.removesuffix("/generation"), headers=csrf(c)).status_code == 200
    assert c.put(url, json={"enabled": True}, headers=csrf(c)).status_code == 403


def test_mcp_oauth_cannot_gain_generation_through_manual_controls(owner):
    c = owner
    q, verifier = register_client(c)
    code = authorize(c, q)
    form = {"grant_type": "authorization_code", "client_id": q["client_id"], "redirect_uri": q["redirect_uri"],
            "resource": q["resource"], "code": code, "code_verifier": verifier}
    h = {"Authorization": "Bearer " + c.post("/oauth/token", data=form).json()["access_token"]}
    entry = c.get(CONNECTIONS).json()["connections"][0]
    url = CONNECTIONS + "/" + entry["id"] + "/generation"
    assert c.put(url, headers=csrf(c), json={"enabled": True}).status_code == 403
    assert "OAuth" in call(c, h, "get_account_status")["generation"]["next_action"]
    assert "generate" not in tools(c, h)


@pytest.mark.parametrize("end", ["code", "refresh", "revoked", "disabled"])
def test_mcp_pkce_refresh_and_replay(owner, end):
    c = owner
    q, verifier = register_client(c)
    code = authorize(c, q)
    form = {"grant_type": "authorization_code", "client_id": q["client_id"], "redirect_uri": q["redirect_uri"],
            "resource": q["resource"], "code": code, "code_verifier": verifier}
    for bad in ({"code_verifier": "x" * 60}, {"code": "wrong"}, {"client_id": "unknown"},
                {"redirect_uri": "https://wrong.test"}, {"resource": "https://wrong.test"}):
        assert c.post("/oauth/token", data={**form, **bad}).status_code == 400
    response = c.post("/oauth/token", data=form)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    tokens = response.json()
    assert tokens["scope"] == "catalog"
    h = {"Authorization": "Bearer " + tokens["access_token"]}
    assert "get_usage" not in tools(c, h)
    assert c.get("/v1/models", headers=h).status_code == 401
    refresh = {"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"], "client_id": q["client_id"]}
    assert c.post("/oauth/token", data={**refresh, "scope": "generate"}).status_code == 400
    assert c.post("/oauth/token", data={**refresh, "client_id": "wrong"}).status_code == 400
    rotated = c.post("/oauth/token", data=refresh).json()
    assert rpc(c, h, "ping").status_code == 401
    fresh = {"Authorization": "Bearer " + rotated["access_token"]}
    assert rpc(c, fresh, "ping").status_code == 200
    if end == "revoked":
        data = {"token": rotated["refresh_token"], "client_id": q["client_id"]}
        assert c.post("/oauth/revoke", data=data).status_code == 200
        assert c.post("/oauth/revoke", data=data).status_code == 200
    elif end == "disabled":
        c.app.state.settings.mcp_oauth_enabled = False
        assert c.get("/.well-known/oauth-authorization-server").status_code == 404
    else:
        assert c.post("/oauth/token", data=form if end == "code" else refresh).status_code == 400
    assert rpc(c, fresh, "ping").status_code == 401


def login(c):
    state = c.app.state
    with state.database.connect() as db:
        session = state.toc_auth._create_session_in_connection(
            db, "toc-request-account", "toc-request@example.test", int(state.toc_auth.clock()))
    c.cookies.set("toc_session", session["sessionToken"])
    c.cookies.set("toc_csrf", session["csrfToken"])


def test_mcp_personal_chat_quote_wallet_and_idempotency(tmp_path):
    calls = []

    def upstream(request):
        calls.append(json.loads(request.content))
        assert not request.headers.get("cookie") and not request.headers.get("x-csrf-token")
        return _successful_chat(request)

    with relay_client(tmp_path, toc_shared_project_name="toc_shared",
                      toc_public_base_url="https://api.example.test", toc_cookie_secure=False) as c:
        first, raw, second, _ = _configure_toc_text(c)
        login(c)
        state = c.app.state
        state.provider_relay.transport = httpx.MockTransport(upstream)
        h, other = issue(c, first), issue(c, second)
        assert rpc(c, {"Authorization": "Bearer " + raw}, "ping").status_code == 401
        assert "chat_model" in tools(c, h) and "generate_video" not in tools(c, h)
        assert call(c, h, "get_account_status")["balance_available_yuan"] == "1.000000"
        assert call(c, h, "list_models", kind="text")["items"][0]["pricing"]
        assert call(c, h, "list_models", sort="price_asc", fail=True)["http_status"] == 422
        assert call(c, h, "recommend_models", required_capabilities=["chat"])["items"][0]["number"] == 1
        args = {"model": "glm-5.2", "messages": [{"role": "user", "content": "mock private text"}]}
        assert call(c, h, "get_model_details", model=args["model"])["items"][0]["available"]
        assert call(c, h, "chat_model", fail=True, **args, safety_identifier="override")["http_status"] == 422
        quote = call(c, h, "chat_model", **args)
        assert quote["status"] == "awaiting_confirmation" and not calls
        args["confirm_quote"] = quote["quote_id"]
        for headers, body in ((other, args), (h, {**args, "max_tokens": 5})):
            assert call(c, headers, "chat_model", fail=True, **body)["http_status"] == 409
        answer = call(c, h, "chat_model", **args)
        assert answer["content"] == "ok" and answer["usage"]["total_tokens"] == 150
        assert answer["cost_yuan"] == "0.000600" and answer["billing_status"] == "settled"
        assert call(c, h, "chat_model", fail=True, **args)["http_status"] == 409
        assert len(calls) == 1 and calls[0]["stream"] is False
        assert call(c, h, "get_usage", detail=True)["records"][0]["billedYuan"] == "0.000600"
        empty = call(c, other, "get_usage")
        assert empty["request_count"] == 0 and empty["total_cost_yuan"] is None
        with state.database.connect() as db:
            assert db.execute("SELECT count(*) FROM toc_usage_reservations").fetchone()[0] == 1
            logged = db.execute("SELECT * FROM request_logs WHERE request_id=?", (answer["request_id"],)).fetchone()
            assert logged["api_key_id"] == first and logged["is_model_call"] == 1
            assert "mock private text" not in str(dict(logged)) and "clientChannel" in logged["request_params_json"]
