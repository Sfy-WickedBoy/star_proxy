import json
import time
from contextlib import closing

import httpx
from fastapi.testclient import TestClient

from conftest import ADMIN_HEADERS, FakeVolcengine, create_key, create_project
from test_enterprises import activate, change, client, grant, invite  # noqa: F401
from test_provider_relay import relay_client
from test_toc_api_keys import customer_headers, ready_client, seed_customer_session
from test_toc_model_requests import _configure_toc_video

PREFIX = "/api/customer/studio"
KEYS = PREFIX + "/keys"
ME = PREFIX + "/api/auth/me"
TASKS = PREFIX + "/api/v3/contents/generations/tasks"


def studio_headers(c, key):
    return {"X-Studio-Key-Id": key, "X-CSRF-Token": c.cookies["toc_csrf"],
            "Origin": c.app.state.settings.toc_public_base_url}


def test_only_authorized_keys_and_never_a_public_authentication_shortcut(client):
    c = client
    other, secret = create_key(c, name="unselected")
    invite(c, grant(c.film))
    assert c.get(KEYS, headers=ADMIN_HEADERS).status_code == 401
    assert c.get(ME, headers={"Authorization": f"Bearer {secret}"}).status_code == 401
    activate(c)
    headers = studio_headers(c, c.film)
    choices = c.get(KEYS)
    assert "no-store" in choices.headers["cache-control"]
    assert choices.json()["keys"] == [{
        "id": c.film, "name": "production", "project": "短剧生产", "scope": "enterprise",
        "keyPrefix": choices.json()["keys"][0]["keyPrefix"], "unavailableReason": None,
    }]
    assert choices.json()["keys"][0]["keyPrefix"].endswith("…")
    assert "unselected" not in choices.text and "key_hash" not in choices.text
    assert c.get(ME, headers=headers).json() == {
        "authenticated": True, "apiKeyId": c.film,
    }
    assert c.get(ME, headers={"X-Studio-Key-Id": c.film}).status_code == 403
    assert c.get(ME, headers={"X-CSRF-Token": c.cookies["toc_csrf"]}).status_code == 400
    for key in (other, c.ads, "not-a-real-key"):
        result = c.get(ME, headers=studio_headers(c, key))
        assert result.status_code == 404 and result.json()["error"]["code"] == "studio_key_unavailable"
    assert c.get(ME, headers={**headers, "Authorization": f"Bearer {secret}"}).status_code == 400
    for path in ("/api/auth/me", "/v1/models", "/api/asset-group/list"):
        assert c.get(path, headers=headers).status_code == 401
    assert c.get("/api/auth/me", headers={"Authorization": f"Bearer {secret}"}).json()["apiKeyId"] == other
    for path in ("/api/customer/keys", "/api/internal/project/list", "/v1/media/test", "/v1/images/tasks/x", "/v1/pricing"):
        assert c.get(PREFIX + path, headers=headers).status_code == 404
    denied = c.get(PREFIX + "/v1/models", headers=studio_headers(c, c.ads))
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "studio_key_unavailable"
    assert c.get(PREFIX + "/v1/models", headers=headers).status_code == 200


def test_studio_picker_does_not_claim_ip_and_shares_binding_with_bearer(client):
    key, secret = create_key(client, name="server")
    invite(client, grant(client.film, key))
    activate(client)
    assert all(not item["unavailableReason"] for item in client.get(KEYS).json()["keys"])
    bearer = {"Authorization": "Bearer " + secret}
    with closing(TestClient(client.app, client=("192.0.2.5", 8888))) as server:
        assert server.get("/v1/models", headers=bearer).status_code == 200
        assert server.get("/api/auth/me", headers=bearer).status_code == 200
    option = next(item for item in client.get(KEYS).json()["keys"] if item["id"] == key)
    assert "绑定 IP" in option["unavailableReason"] and "192.0.2.5" not in str(option)
    denied = client.get(ME, headers=studio_headers(client, key))
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "api_key_ip_denied"


def test_customer_write_csrf_live_grant_quota_and_source(client):
    c = client
    url = invite(c, grant(c.film))
    _, account = activate(c)
    c.app.state.volcengine = FakeVolcengine()
    path = PREFIX + "/api/asset-group/create"
    headers = studio_headers(c, c.film)
    body = {"name": "studio-sample", "projectName": "ads"}
    for bad in ({"Origin": "https://wrong.invalid"}, {"X-CSRF-Token": "wrong"}, {"Origin": ""}):
        assert c.post(path, headers={**headers, **bad}, json=body).status_code == 403
    with c.app.state.database.connect() as db:
        db.execute("INSERT INTO project_quotas(project_name,enabled,write_qpm) VALUES ('drama_prod',1,10)")
        db.execute("INSERT INTO api_key_quotas(api_key_id,write_qpm) VALUES (?,1)", (c.film,))
    created = c.post(path, headers=headers, json=body)
    assert created.status_code == 200 and created.json()["projectName"] == "drama_prod"
    assert c.post(path, headers=headers, json=body).status_code == 429
    with c.app.state.database.connect() as db:
        logs = db.execute("SELECT * FROM request_logs WHERE api_key_id=? AND log_type='http' ORDER BY id",
                          (c.film,)).fetchall()
        assert [r["status_code"] for r in logs] == [200, 429]
        assert all(r["route_template"] == "/api/asset-group/create" for r in logs)
        assert json.loads(logs[0]["request_params_json"])["studioAccountId"] == account["id"]
        assert headers["X-CSRF-Token"] not in logs[0]["request_params_json"]
    assert c.put(url, headers=ADMIN_HEADERS, json=change(grant(c.ads, name="ads"), revision=1)).status_code == 200
    assert c.post(path, headers=headers, json=body).status_code == 401


def test_selection_rechecks_status_policy_and_ownership(client):
    c = client
    invite(c, grant(c.film))
    activate(c)
    headers = studio_headers(c, c.film)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_key_access SET operator_expiry=? WHERE key_id=?", (int(time.time())-60, c.film))
    assert c.get(ME, headers=headers).status_code == 401
    assert "到期" in c.get(KEYS).json()["keys"][0]["unavailableReason"]
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_key_access SET operator_expiry=NULL,owner_networks='192.0.2.0/24'")
    assert c.get(ME, headers=headers).status_code == 403
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_keys SET status='disabled' WHERE id=?", (c.film,))
    assert c.get(KEYS).json()["keys"][0]["unavailableReason"] == "已停用"
    assert c.get(ME, headers=headers).status_code == 404
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_keys SET status='active' WHERE id=?", (c.film,))
        db.execute("DELETE FROM enterprise_key_grants WHERE key_id=?", (c.film,))
    assert c.get(ME, headers=headers).status_code == 404
    assert c.get(KEYS).json()["keys"] == []


def test_personal_and_enterprise_in_same_picker(tmp_path, client_factory):
    with ready_client(tmp_path / "mixed.db", client_factory) as c:
        create_project(c)
        film, _ = create_key(c)
        invite(c, grant(film))
        user = seed_customer_session(c, account_id="owner", email="business@example.test")
        other = seed_customer_session(c, account_id="other", email="other@example.test")
        h = customer_headers(user, write=True)
        key = c.post("/api/customer/keys", headers=h, json={"name": "personal"}).json()
        own = key["apiKey"]["id"]
        choices = c.get(KEYS, headers=h)
        assert choices.json()["accountId"] == "owner"
        assert key["secret"] not in choices.text and "toc_shared" not in choices.text
        assert [(k["scope"], k["id"]) for k in choices.json()["keys"]] == [
            ("personal", own), ("enterprise", film)]
        assert c.get(ME, headers={**h, "X-Studio-Key-Id": own}).json()["apiKeyId"] == own
        with closing(TestClient(c.app, client=("192.0.2.5", 8888))) as server:
            bearer = {"Authorization": "Bearer " + key["secret"]}
            assert server.get("/api/auth/me", headers=bearer).status_code == 403
            path = f"/api/customer/keys/{own}"
            access = c.get(path + "/access", headers=h).json()
            assert access["boundIp"] == "127.0.0.1"
            rotated = c.post(path + "/rotate", headers=h, json={"revision": access["revision"]}).json()
            assert rotated["boundIp"] is None
            assert server.get("/api/auth/me", headers={"Authorization": "Bearer " + rotated["secret"]}).status_code == 200
            assert c.get(ME, headers={**h, "X-Studio-Key-Id": own}).status_code == 403
        assert c.get(KEYS, headers=customer_headers(other)).json()["keys"] == []
        for kid in (film, own):
            assert c.get(ME, headers={**customer_headers(other, write=True), "X-Studio-Key-Id": kid}).status_code == 404
        assert c.put("/api/customer/keys/" + own + "/disable", headers=h).status_code == 200
        assert c.get(ME, headers={**h, "X-Studio-Key-Id": own}).status_code == 404


def test_video_reuses_real_key_for_idempotency_quota_and_settlement(historical_video_wallet, tmp_path, monkeypatch):
    from app.toc_wallet import TocWalletService

    # Keep this test's explicit GET in charge of settling the queued task.
    monkeypatch.setattr(TocWalletService, "_unfinished_reservations", lambda self: [])
    calls = []

    def upstream(request):
        calls.append(request.method)
        assert "x-studio-key-id" not in request.headers and "cookie" not in request.headers
        assert "x-csrf-token" not in request.headers
        if request.method == "POST":
            return httpx.Response(200, json={"id": "mock-video", "status": "queued"})
        return httpx.Response(200, json={"id": "mock-video", "status": "succeeded", "resolution": "720p", "duration": 8})

    with relay_client(tmp_path, toc_shared_project_name="toc_shared",
                      toc_public_base_url="https://api.example.test", toc_cookie_secure=False) as c:
        first, secret, other, _ = _configure_toc_video(c)
        state = c.app.state
        state.provider_relay.transport = httpx.MockTransport(upstream)
        with state.database.connect() as db:
            session = state.toc_auth._create_session_in_connection(
                db, "toc-request-account", "toc-request@example.test", int(state.toc_auth.clock()))
            db.execute("UPDATE toc_wallet_accounts SET available_micro=500000")
        c.cookies.set("toc_session", session["sessionToken"])
        c.cookies.set("toc_csrf", session["csrfToken"])
        h = {**studio_headers(c, first), "Idempotency-Key": "once"}
        body = {"model": "doubao-seedance-2.5", "duration": 10, "resolution": "720p",
                "content": [{"type": "text", "text": "paper plane"}]}
        created = c.post(TASKS, json={"safety_identifier": "test-user", **body}, headers=h)
        assert created.status_code == 200
        task = created.json()["id"]
        assert c.post(TASKS, json={"safety_identifier": "test-user", **body}, headers=h).json()["id"] == task
        assert c.post(TASKS.removeprefix(PREFIX), json={"safety_identifier": "test-user", **body}, headers={
            "Authorization": f"Bearer {secret}", "Idempotency-Key": "once"}).json()["id"] == task
        assert c.post(TASKS, json={"safety_identifier": "test-user", **body, "duration": 9}, headers=h).status_code == 409
        assert c.post(TASKS, json={"safety_identifier": "test-user", **body}, headers={**h, "Idempotency-Key": "another"}).status_code == 402
        assert next(k for k in c.get(KEYS).json()["keys"] if k["id"] == first)["availableYuan"] == "0.000000"
        assert c.get(f"{TASKS}/{task}", headers=studio_headers(c, other)).status_code == 404
        assert c.get(f"{TASKS}/{task}", headers=h).json()["status"] == "succeeded"
        assert calls == ["POST", "GET"]
        assert state.toc_wallet.get_wallet("toc-request-account")["availableMicros"] == "100000"
        with state.database.connect() as db:
            assert db.execute("SELECT api_key_id FROM inference_usage WHERE task_id=?", (task,)).fetchone()[0] == first
            assert db.execute("SELECT count(*) FROM toc_usage_reservations").fetchone()[0] == 1
            row = db.execute("SELECT * FROM request_logs WHERE request_id=?", (created.headers["x-request-id"],)).fetchone()
            assert row["api_key_id"] == first and row["is_model_call"] == 1
            assert row["route_template"] == TASKS.removeprefix(PREFIX)
