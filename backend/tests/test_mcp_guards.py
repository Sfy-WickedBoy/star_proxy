"""Additional denial, concurrency and recovery tests. Only local databases and transports."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import secrets
from types import SimpleNamespace
from urllib.parse import urlsplit

import httpx

from app.billing import current_month
from app.database import Database
from app.mcp.finance import receipt
from app.mcp.access import Connection
from app.errors import ApiError
from app.mcp.transport import DEFINITIONS, tool_definitions, tool_error
from test_mcp import (CONNECTIONS, ROOT, authorize, bills, call, client, csrf, issue,
                      login, owner, register_client, rpc)
from test_customer_bills import MONTH
from test_provider_relay import relay_client
from test_toc_migrations import create_legacy_database
from test_toc_model_requests import _configure_toc_text, _successful_chat


def test_mcp_old_db_repeat_initialize_and_recover(owner, tmp_path):
    path = tmp_path / "historic.db"
    create_legacy_database(path)
    old = Database(path)
    old.initialize()
    old.initialize()
    with old.connect() as db:
        assert db.execute("SELECT status FROM api_keys WHERE id='legacy-key'").fetchone()[0] == "active"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE 'mcp_%'").fetchone()[0] == 8
        assert not db.execute("SELECT * FROM mcp_connections").fetchall()
    c = owner
    h = issue(c)
    q, _ = register_client(c)
    assert c.get("/oauth/authorize", params=q, follow_redirects=False).status_code == 303
    manager = c.app.state.backup
    # The project fixture converts its bootstrap account to a business admin.
    # A restorable backup must contain exactly one enabled security administrator.
    with c.app.state.database.connect() as db:
        db.execute("UPDATE admin_users SET role='super_admin' WHERE username_normalized='test-admin'")
    snapshot = manager.run_backup()["lastRun"]["backupId"]
    assert rpc(c, h, "ping").status_code == 200
    asyncio.run(manager.restore_backup(snapshot, actor="test-admin", source_ip=None))
    assert c.get(CONNECTIONS).status_code == 401
    assert rpc(c, h, "ping").status_code == 401
    with c.app.state.database.connect() as db:
        assert not db.execute("SELECT 1 FROM mcp_consents").fetchone()
        assert not db.execute("SELECT 1 FROM mcp_connections WHERE revoked IS NULL").fetchone()


def test_mcp_bad_payloads_and_disable(owner):
    c = owner
    h = issue(c)
    headers = {**h, "Content-Type": "application/json"}
    for b in (b'{"id":NaN}', b'{"id":1e1000}', b'{"id":"\\ud800"}', b'{"id":true,"jsonrpc":"2.0"}'):
        assert c.post("/mcp", headers=headers, content=b).status_code == 400
    version = ("MCP-Protocol-Version", "2025-11-25")
    assert c.post("/mcp", headers=[*h.items(), version, version], json={}).status_code == 400
    assert c.post("/mcp?token=fixture", json={}, headers=h).status_code == 400
    assert c.post("/mcp", json={"jsonrpc": "2.0", "id": 4, "result": {}}, headers=h).status_code == 202
    assert c.post("/mcp", json={"jsonrpc": "2.0", "id": 4, "method": "ping", "params": []}, headers=h).status_code == 400
    assert call(c, h, "export_bill", month=current_month(), fail=True)["code"] == "mcp_bill_unavailable"
    assert c.post(CONNECTIONS, headers=csrf(c), json={"key_id": c.film, "scopes": ["catalog", "catalog"]}).status_code == 403
    c.app.state.settings.mcp_enabled = False
    for path in ("/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource", CONNECTIONS):
        assert c.get(path).status_code == 404
    assert rpc(c, h, "ping").status_code == 404
    c.app.state.settings.mcp_enabled = True
    c.app.state.settings.toc_public_base_url = "http://localhost"
    assert rpc(c, h, "ping").status_code == 404


def test_mcp_oauth_rejects_credential_fields_and_expired_grant(owner):
    c = owner
    for body in (b"{", b'{"a":1,"a":2}', b'{"x":NaN}'):
        assert c.post("/oauth/register", content=body, headers={"content-type": "application/json"}).status_code == 400
    redirect = "https://site.example.test/oauth"
    for meta in ({"redirect_uris": [redirect + "?access_token=private"]}, {"redirect_uris": [redirect, redirect]},
                 {"client_name": "Bearer private"}, {"client_secret": "private"}, {"scope": "catalog catalog"}):
        assert c.post("/oauth/register", json={"redirect_uris": [redirect], **meta}).status_code == 400
    assert c.post("/oauth/token", data={}, headers={"Authorization": "Basic invalid"}).status_code == 400
    assert c.post("/oauth/revoke", content="token=1&token=2",
                  headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 400
    assert c.post("/oauth/register", content="{}").status_code == 415
    q, verifier = register_client(c)
    code = authorize(c, q)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE mcp_connections SET expires=unixepoch()-1")
    form = {"client_id": q["client_id"], "code": code, "redirect_uri": q["redirect_uri"], "resource": q["resource"],
            "grant_type": "authorization_code", "code_verifier": verifier}
    assert c.post("/oauth/token", data=form).json()["error"] == "invalid_grant"
    manual = issue(c)
    assert rpc(c, manual, "ping").status_code == 200
    service = c.app.state.toc_auth
    with c.app.state.database.connect() as db:
        user = db.execute("SELECT account_id FROM mcp_connections").fetchone()[0]
        service._apply_password_reset(db, user, "fixture", service.password_hasher.hash(secrets.token_urlsafe()), None)
    assert rpc(c, manual, "ping").status_code == 401


def test_mcp_ledger_permissions_and_download_race(bills):
    c = bills
    h = issue(c)
    data = call(c, h, "export_bill", month=MONTH)
    ticket = urlsplit(data["download"]["url"]).fragment.split("=")[1]
    headers = csrf(c)
    with ThreadPoolExecutor(2) as pool:
        def download(_):
            return c.post(ROOT + "/download", json={"ticket": ticket}, headers=headers).status_code

        assert sorted(pool.map(download, range(2))) == [200, 404]

    with c.app.state.database.connect() as db:
        grant = db.execute("SELECT * FROM mcp_connections").fetchone()
        source = db.execute("SELECT request_id FROM inference_usage WHERE id='text-1'").fetchone()[0]
    req = SimpleNamespace(app=c.app, state=SimpleNamespace(request_id=source))
    conn = Connection(grant["id"], grant["account_id"], grant["enterprise_id"], frozenset({"usage_read"}),
                      SimpleNamespace(id=c.film, project_name="drama_prod"))
    assert receipt(req, conn, None) == {"amount_yuan": "0.800001", "state": "confirmed"}
    assert receipt(req, conn, "missing") is None
    with c.app.state.database.connect() as db:
        db.execute("UPDATE enterprise_projects SET full_project=0")
    assert receipt(req, conn, None) is None
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_keys SET generation=generation+1")
    assert receipt(req, conn, None) is None


def test_mcp_quote_price_change_expiration_and_race(tmp_path):
    with relay_client(tmp_path, toc_shared_project_name="toc_shared",
                      toc_public_base_url="https://api.example.test", toc_cookie_secure=False) as c:
        key, *_ = _configure_toc_text(c)
        login(c)
        calls = []

        def upstream(request):
            calls.append(request.method)
            return _successful_chat(request)

        c.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        h = issue(c, key)
        args = dict(model="glm-5.2", messages=[{"role": "user", "content": "fixture"}])
        for update in ("UPDATE mcp_quotes SET expires=0",
                       "UPDATE billing_sales_rates SET unit_price_micros=unit_price_micros+1 WHERE model_alias='glm-5.2'"):
            quote = call(c, h, "chat_model", **args)["quote_id"]
            with c.app.state.database.connect() as db:
                db.execute(update)
            assert call(c, h, "chat_model", fail=True, confirm_quote=quote, **args)["code"] == "mcp_quote_invalid"
        assert not calls
        quote = call(c, h, "chat_model", **args)["quote_id"]

        def pay(_):
            response = rpc(c, h, "tools/call", name="chat_model", arguments=dict(args, confirm_quote=quote))
            return response.json()["result"]["structuredContent"].get("http_status", 200)

        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(pay, range(2))) == [200, 409]
        assert calls == ["POST"]


def test_mcp_model_choices_are_per_connection_and_per_tool():
    def schemas(image_id):
        models = [
            {"id": image_id, "modality": "image", "capabilities": {"generations": True}},
            {"id": "no-generation", "modality": "image", "capabilities": {}},
            {"id": "text-model", "modality": "text", "capabilities": {"responses": True}},
            {"id": "approved-video", "modality": "video", "capabilities": {}},
        ]
        names = {"generate", "generate_image", "chat_model", "generate_video"}
        return {t["name"]: t["inputSchema"]["properties"]["model"] for t in tool_definitions(models, names)}

    first = schemas("image-a")
    second = schemas("image-b")
    assert first["generate_image"]["enum"] == ["image-a"]
    assert second["generate_image"]["enum"] == ["image-b"]
    assert first["chat_model"]["enum"] == ["text-model"]
    assert first["generate_video"]["enum"] == ["approved-video"]
    assert "enum" not in first["generate"]
    assert all("enum" not in t["inputSchema"]["properties"].get("model", {}) for t in DEFINITIONS)


def test_mcp_errors_are_public_and_do_not_recommend_unsafe_retries():
    req = SimpleNamespace(state=SimpleNamespace(mcp_tool="chat_model", request_id="local-test"))
    for status, expected in ((401, 502), (504, 504), (429, 429)):
        err = ApiError("private message", status, "provider_internal", headers={"retry-after": "8"})
        raw = tool_error(req, err)
        assert "private" not in json.dumps(raw) and "provider_internal" not in json.dumps(raw)
        public = raw["structuredContent"]
        assert public["http_status"] == expected and not public["retryable"]
        assert public["retry_after_seconds"] == 8
