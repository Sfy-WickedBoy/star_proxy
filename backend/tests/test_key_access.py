import json
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.errors import ApiError
from app.main import create_app
from app.network_policy import allowed, normalize_networks, resolve_client
from app.security import hash_api_key
from conftest import ADMIN_HEADERS, UNRESTRICTED_KEY, create_key, create_project
from test_toc_api_keys import customer_headers, ready_client, seed_customer_session


def test_ip_configuration_and_direct_peer(settings_factory, tmp_path):
    for option in ("admin_ip_allowlist", "trusted_proxy_cidrs"):
        with pytest.raises(ValidationError):
            settings_factory(tmp_path / "bad.db", **{option: "not-a-network"})
    assert normalize_networks(["192.0.2.1", "::ffff:192.0.2.1", "2001:db8::/32"]) == [
        "192.0.2.1", "2001:db8::/32",
    ]
    for invalid in ([""], ["192.0.2.3/24"], ["::ffff:192.0.2.0/120"], ["::1%eth0"], ["::1"] * 65):
        with pytest.raises(ValueError):
            normalize_networks(invalid)
    assert allowed("::ffff:192.0.2.5", "192.0.2.0/24")
    assert not allowed("::1%eth0", "::1")
    assert not allowed(None, "192.0.2.5")
    for trusted, scheme in (("10.30.0.2", "https"), ("10.30.0.3", "http")):
        scope = {"client": ("10.30.0.2", 8000), "scheme": "http", "headers": [
            (b"x-forwarded-proto", b"https"), (b"x-real-ip", b"192.0.2.5")
        ]}
        resolve_client(scope, trusted)
        assert scope["scheme"] == scheme
    settings = settings_factory(
        tmp_path / "access.db", admin_ip_allowlist="192.0.2.0/24, 2001:db8:1::/48",
        trusted_proxy_cidrs="10.30.0.2",
    )
    path = "/api/internal/auth/login"
    headers = {"X-Forwarded-For": "192.0.2.5", "X-Real-IP": "192.0.2.5"}
    with TestClient(create_app(settings), client=("198.51.100.4", 8000)) as client:
        denied = client.post(path, json={}, headers=headers)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "admin_ip_denied"
        assert client.get("/api/internal/project/list", headers=headers).status_code == 403
        assert client.get("/health").status_code == 200
    with TestClient(create_app(settings), client=("10.30.0.2", 8000)) as client:
        assert client.post(path, json={}, headers=headers).status_code == 422
        assert client.post(path, json={}, headers={"X-Real-IP": "2001:db8:1::1"}).status_code == 422
        for malformed in ({}, {"X-Real-IP": "bad"}, {"X-Real-IP": "192.0.2.5,10.0.0.1"},
                          [("X-Real-IP", "192.0.2.5"), ("X-Real-IP", "198.51.100.4")]):
            assert client.post(path, json={}, headers=malformed).status_code == 403


def test_first_ip_persists_across_endpoints_reactivation_and_restart(settings_factory, tmp_path):
    settings = settings_factory(tmp_path / "bind.db", trusted_proxy_cidrs="10.30.0.2")
    first, other = "192.0.2.5", "192.0.2.6"
    with TestClient(create_app(settings), client=("10.30.0.2", 8000)) as client:
        create_project(client)
        key, token = create_key(client)
        path = f"/api/internal/apikey/{key}/access"
        auth = {"Authorization": "Bearer " + token}
        for values in ([], ["bad"], [first, other], [first + "," + other]):
            headers = [*auth.items(), ("X-Forwarded-For", first), *(("X-Real-IP", ip) for ip in values)]
            assert client.get("/api/auth/me", headers=headers).status_code == 403
        assert client.get(path, headers=ADMIN_HEADERS).json()["boundIp"] is None
        assert client.get("/v1/models", headers={**auth, "X-Real-IP": "::ffff:" + first}).status_code == 200
        assert client.get(path, headers=ADMIN_HEADERS).json()["boundIp"] == first
        db = client.app.state.database
        assert db.disable_api_key(key)
        assert db.enable_api_key(key)
        assert client.get("/api/auth/me", headers={**auth, "X-Real-IP": first}).status_code == 200
        for endpoint in ("/api/auth/me", "/api/asset-group/list", "/v1/models", "/v1/pricing"):
            denied = client.get(endpoint, headers={**auth, "X-Real-IP": other, "X-Forwarded-For": first})
            assert denied.status_code == 403 and denied.json()["error"]["code"] == "api_key_ip_denied"
            assert first not in denied.text
        with db.connect() as conn:
            assert not conn.execute("SELECT 1 FROM inference_usage").fetchone()
    with TestClient(create_app(settings), client=(other, 9000)) as direct:
        forged = {**auth, "X-Real-IP": first, "X-Forwarded-For": first}
        assert direct.get("/v1/models", headers=forged).status_code == 403
        assert direct.app.state.database.find_api_key(hash_api_key(token))["bound_ip"] == first


def test_stale_first_use_cannot_claim_new_policy_or_rotated_key(client_factory, tmp_path):
    with client_factory(tmp_path / "race.db") as client:
        create_project(client)
        key, token = create_key(client)
        db = client.app.state.database
        path = f"/api/internal/apikey/{key}"
        old = db.find_api_key(hash_api_key(token))
        payload = {**UNRESTRICTED_KEY, "revision": 0, "expiresAt": None}
        assert client.put(path + "/access", headers=ADMIN_HEADERS, json=payload).status_code == 200
        assert not db.bind_api_key_ip(key, old["generation"], old["access_revision"], "192.0.2.1")
        result = client.post(path + "/rotate", headers=ADMIN_HEADERS,
                             json={"currentPassword": payload["currentPassword"], "revision": 1}).json()
        assert not db.bind_api_key_ip(key, old["generation"], result["revision"], "192.0.2.1")
        assert db.find_api_key(hash_api_key(result["secret"]))["bound_ip"] is None


def test_business_issuance_requires_a_deliberate_source_policy_and_reauthentication(client_factory, tmp_path):
    with client_factory(tmp_path / "issue.db") as client:
        create_project(client)
        url = "/api/internal/apikey/create"
        base = {"name": "Enterprise", "projectName": "drama_prod"}
        secret = UNRESTRICTED_KEY["currentPassword"]
        valid = {**base, "currentPassword": secret, "allowedIps": ["192.0.2.3"]}
        assert client.post(url, json=valid).status_code == 403  # No CSRF header
        for payload, status in [
            (base, 422),
            ({**base, "currentPassword": secret}, 422),
            ({**base, "allowedIps": ["192.0.2.3"]}, 422),
            ({**valid, "currentPassword": "wrong"}, 401),
            ({**valid, "allowedIps": []}, 422),
            ({**valid, "allowedIps": [], "confirmUnrestricted": "true"}, 422),
            ({**valid, "allowedIps": [], "confirmUnrestricted": 1}, 422),
            ({**valid, "confirmUnrestricted": True}, 422),
            ({**valid, "allowedIps": ["192.0.2.3/24"]}, 422),
            ({**valid, "allowedIps": ["::/0"]}, 422),
            ({**valid, "allowedIps": ["0.0.0.0/0"]}, 422),
            ({**valid, "allowedIps": ["0.0.0.0/1", "128.0.0.0/1"]}, 422),
            ({**valid, "allowedIps": ["::/1", "8000::/1", "192.0.2.1"]}, 422),
            ({**valid, "allowedIps": ["192.0.2.1"] * 65}, 422),
            ({**valid, "models": ["glm-5.2"]}, 422),
        ]:
            response = client.post(url, headers=ADMIN_HEADERS, json=payload)
            assert response.status_code == status
            assert secret not in response.text
        db = client.app.state.database
        assert not db.list_api_keys()
        result = client.post(url, headers=ADMIN_HEADERS, json={**base, **UNRESTRICTED_KEY})
        assert result.status_code == 201 and result.headers["cache-control"] == "no-store"
        assert result.json()["apiKey"]["hasIpLimits"] is False
        assert client.get("/v1/models", headers={"Authorization": "Bearer " + result.json()["secret"]}).status_code == 200
        with db.connect() as conn:
            audit = conn.execute("SELECT after_json FROM admin_audit_logs WHERE action='apikey.create'").fetchall()
            assert len(audit) == 1 and json.loads(audit[0][0])["confirmUnrestricted"] is True
            assert secret not in audit[0][0] and result.json()["secret"] not in audit[0][0]


def test_key_creation_rolls_back_access_and_secret_if_audit_fails(client_factory, tmp_path, monkeypatch):
    with client_factory(tmp_path / "rollback.db") as client:
        create_project(client)
        db = client.app.state.database

        def fail(**fields):
            conn = fields["connection"]
            assert fields["action"] == "apikey.create"
            assert conn.execute("SELECT operator_networks FROM api_key_access WHERE key_id=?",
                                (fields["target_id"],)).fetchone()[0] == "192.0.2.1"
            raise ApiError("audit unavailable", 503, "test_audit_failure")

        monkeypatch.setattr(db, "write_admin_audit", fail)
        response = client.post("/api/internal/apikey/create", headers=ADMIN_HEADERS, json={
            "projectName": "drama_prod", "name": "Test", "allowedIps": ["192.0.2.1"],
            "currentPassword": UNRESTRICTED_KEY["currentPassword"],
        })
        assert response.status_code == 503 and "vap_live_" not in response.text
        with db.connect() as conn:
            assert not conn.execute("SELECT 1 FROM api_keys").fetchone()
            assert not conn.execute("SELECT 1 FROM api_key_access").fetchone()


def test_project_models_shared_but_networks_enforced_per_key_before_dispatch(settings_factory, tmp_path):
    settings = settings_factory(tmp_path / "two-keys.db", trusted_proxy_cidrs="10.30.0.2")
    with TestClient(create_app(settings), client=("10.30.0.2", 8000)) as client:
        create_project(client)
        relay = client.app.state.provider_relay
        calls = []

        def reply(request):
            calls.append(request.url.path)
            return httpx.Response(200, json={"id": "mock", "choices": [], "usage": {"total_tokens": 1}})

        relay.transport = httpx.MockTransport(reply)
        channel = relay.create_channel(project_name="drama_prod", name="test", provider="volcengine_ark",
                                       config={}, secret="synthetic-credential", actor_id="owner")
        members = [{"channelId": channel["id"], "weight": 1}]
        issued = []
        ips = ["192.0.2.3", "2001:db8::2"]
        for index, ip in enumerate(ips):
            response = client.post("/api/internal/apikey/create", headers=ADMIN_HEADERS, json={
                "projectName": "drama_prod", "name": f"service-{index}", "allowedIps": [ip, ip],
                "currentPassword": UNRESTRICTED_KEY["currentPassword"],
            })
            assert response.status_code == 201 and response.json()["apiKey"]["hasIpLimits"]
            key_id, token = response.json()["apiKey"]["id"], response.json()["secret"]
            policy = client.get(f"/api/internal/apikey/{key_id}/access", headers=ADMIN_HEADERS).json()
            assert policy["allowedIps"] == [ip]
            issued.append((key_id, {"Authorization": "Bearer " + token, "X-Real-IP": ip}))
            if index == 0:
                relay.set_model_channel_group("drama_prod", "glm-5.2", members, True, 0, "admin")
        with relay.database.connect() as conn:
            # A stale per-Key rule from an older database cannot override the project.
            conn.execute("INSERT INTO api_key_model_permissions(api_key_id,model_alias,enabled) VALUES (?,?,0)",
                         (issued[1][0], "glm-5.2"))
        chat = "/v1/chat/completions"
        payload = {"model": "glm-5.2", "messages": []}
        for index, (_, auth) in enumerate(issued):
            assert [m["id"] for m in client.get("/v1/models", headers=auth).json()["data"]] == ["glm-5.2"]
            assert client.post(chat, headers=auth, json={"safety_identifier": "test-user", **payload}).status_code == 200
            wrong = {**auth, "X-Real-IP": ips[1 - index], "X-Forwarded-For": ips[index]}
            for path in ("/api/auth/me", "/v1/models", "/v1/pricing"):
                assert client.get(path, headers=wrong).json()["error"]["code"] == "api_key_ip_denied"
            for path in (chat, "/v1/responses", "/v1/images/generations", "/api/v3/contents/generations/tasks"):
                result = client.post(path, headers=wrong, json={**payload, "safety_identifier": "valid-user-1"})
                assert result.status_code == 403 and result.json()["error"]["code"] == "api_key_ip_denied"
        with relay.database.connect() as conn:
            assert {row[0] for row in conn.execute("SELECT api_key_id FROM inference_usage")} == {k for k, _ in issued}
        relay.set_model_channel_group("drama_prod", "glm-5.2", members, False, 1, "admin")
        for _, auth in issued:
            assert client.get("/v1/models", headers=auth).json()["data"] == []
            assert client.post(chat, headers=auth, json={"safety_identifier": "test-user", **payload}).json()["error"]["code"] == "model_not_allowed"
        assert len(calls) == 2


def test_enterprise_allowlist_cannot_be_opened_implicitly(client_factory, tmp_path):
    with client_factory(tmp_path / "edit.db") as client:
        create_project(client)
        key, token = create_key(client)
        path = f"/api/internal/apikey/{key}/access"
        first = {**UNRESTRICTED_KEY, "revision": 0, "expiresAt": None, "allowedIps": ["192.0.2.1"],
                 "confirmUnrestricted": False}
        assert client.put(path, json=first, headers=ADMIN_HEADERS).status_code == 200
        for ips in ([], ["::/0"], ["0.0.0.0/0"], ["0.0.0.0/1", "128.0.0.0/1"]):
            denied = client.put(path, json={**first, "revision": 1, "allowedIps": ips}, headers=ADMIN_HEADERS)
            assert denied.status_code == 422
        auth = {"Authorization": "Bearer " + token}
        assert client.get("/v1/models", headers=auth).status_code == 403
        opened = client.put(path, json={**UNRESTRICTED_KEY, "revision": 1, "expiresAt": None}, headers=ADMIN_HEADERS)
        assert opened.status_code == 200 and not opened.json()["hasIpLimits"]
        assert client.get("/v1/models", headers=auth).status_code == 200


def test_business_key_policy_reauth_expiry_rotation_and_audit(settings_factory, tmp_path):
    settings = settings_factory(tmp_path / "business.db", trusted_proxy_cidrs="10.30.0.2")
    with TestClient(create_app(settings), client=("10.30.0.2", 8000)) as client:
        create_project(client)
        key, original = create_key(client)
        path = "/api/internal/apikey/" + key
        current = client.get(path + "/access", headers=ADMIN_HEADERS).json()
        assert current["allowedIps"] == [] and current["canRotate"] and current["revision"] == 0
        auth = {"Authorization": "Bearer " + original, "X-Real-IP": "203.0.113.3"}
        assert client.get("/api/auth/me", headers=auth).status_code == 200
        payload = {"revision": 0, "allowedIps": ["203.0.113.0/24", "2001:db8::1"],
                   "expiresAt": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                   "currentPassword": "Test-admin-password!2026"}
        for field, value, code in (("currentPassword", "wrong", 401), ("allowedIps", ["bad"], 422),
                                   ("expiresAt", "2001-01-01T00:00:00Z", 422), ("allowedIps", None, 422)):
            invalid = client.put(path + "/access", headers=ADMIN_HEADERS, json={**payload, field: value})
            assert invalid.status_code == code, invalid.text
            assert payload["currentPassword"] not in invalid.text
        update = client.put(path + "/access", headers=ADMIN_HEADERS, json=payload)
        assert update.status_code == 200 and update.json()["revision"] == 1
        assert client.put(path + "/access", headers=ADMIN_HEADERS, json=payload).status_code == 409
        bypass = {**auth, "X-Real-IP": "192.0.2.8", "X-Forwarded-For": "203.0.113.4"}
        for endpoint in ("/api/auth/me", "/v1/models", "/v1/pricing"):
            blocked = client.get(endpoint, headers=bypass)
            assert blocked.status_code == 403
            assert blocked.json()["error"]["code"] == "api_key_ip_denied"
        assert update.json()["boundIp"] == "203.0.113.3"
        assert client.get("/api/auth/me", headers=auth).status_code == 200
        assert client.get("/api/auth/me", headers={**auth, "X-Real-IP": "2001:db8::1"}).status_code == 403
        rotated = client.post(path + "/rotate", headers=ADMIN_HEADERS,
                              json={"revision": 1, "currentPassword": payload["currentPassword"]})
        assert rotated.status_code == 200 and rotated.headers["cache-control"] == "no-store"
        secret = rotated.json()["secret"]
        assert secret != original and rotated.json()["allowedIps"] == payload["allowedIps"]
        assert client.get("/api/auth/me", headers=auth).status_code == 401
        assert rotated.json()["boundIp"] is None
        auth = {"Authorization": "Bearer " + secret, "X-Real-IP": "2001:db8::1"}
        assert client.get("/api/auth/me", headers=auth).json()["apiKeyId"] == key
        assert client.get("/api/auth/me", headers={**auth, "X-Real-IP": "203.0.113.3"}).status_code == 403
        db = client.app.state.database
        db.initialize()
        with db.connect() as connection:
            audits = connection.execute(
                "SELECT action,before_json,after_json FROM admin_audit_logs WHERE target_id=? ORDER BY id", (key,)
            ).fetchall()
            assert [row["action"] for row in audits][-2:] == ["apikey.access", "apikey.rotate"]
            text = str([tuple(row) for row in audits])
            assert secret not in text and original not in text and payload["currentPassword"] not in text
            connection.execute("UPDATE api_key_access SET operator_expiry=? WHERE key_id=?", (int(time.time()), key))
        assert client.get("/v1/models", headers=auth).json()["error"]["code"] == "api_key_expired"


def test_personal_policies_are_scoped_and_cannot_remove_operator_limits(client_factory, tmp_path):
    with ready_client(tmp_path / "personal.db", client_factory) as client:
        owner = seed_customer_session(client, account_id="owner", email="owner@example.test")
        other = seed_customer_session(client, account_id="other", email="other@example.test")
        headers = customer_headers(owner, write=True)
        new = client.post("/api/customer/keys", headers=headers, json={"name": "Primary"}).json()
        key = new["apiKey"]["id"]
        path = "/api/customer/keys/" + key
        admin_path = "/api/internal/apikey/" + key
        access = {"revision": 0, "allowedIps": ["192.0.2.1"], "expiresAt": None}
        for method, suffix, payload in (("GET", "/access", None), ("PUT", "/access", access),
                                        ("POST", "/rotate", {"revision": 0})):
            forbidden = client.request(method, path + suffix, json=payload, headers=customer_headers(other, write=True))
            assert forbidden.status_code == 404
        assert client.put(path + "/access", headers=customer_headers(owner), json=access).status_code == 403
        assert client.put(path + "/access", headers=headers, json=access).json()["revision"] == 1
        operator = {"revision": 1, "currentPassword": "Test-admin-password!2026"}
        assert client.post(admin_path + "/rotate", headers=ADMIN_HEADERS, json=operator).status_code == 409
        assert client.put(admin_path + "/access", headers=ADMIN_HEADERS, json={**access, **operator}).status_code == 200
        assert client.get(path + "/access", headers=headers).json()["otherRestrictions"] is True
        clear = client.put(path + "/access", headers=headers, json={**access, "revision": 2, "allowedIps": []})
        assert clear.json()["allowedIps"] == [] and clear.json()["otherRestrictions"]
        changed = client.post(path + "/rotate", headers=headers, json={"revision": 3})
        assert changed.status_code == 200
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + changed.json()["secret"]}).status_code == 403
        assert client.put(path + "/disable", headers=headers).status_code == 200
        assert client.post(path + "/rotate", headers=headers, json={"revision": 4}).status_code == 409
        db = client.app.state.database
        assert not db.enable_api_key(key) and not db.delete_api_key(key)
        create_project(client)
        assert not db.bind_api_key_project(key, "drama_prod")
        events = client.get("/api/customer/security/events", headers=headers)
        assert [event["action"] for event in events.json()["events"]] == [
            "key.disabled", "key.rotated", "key.access", "key.operator_access", "key.access", "key.created",
        ]
        assert new["secret"] not in events.text and changed.json()["secret"] not in events.text
        assert client.get("/api/customer/security/events", headers=customer_headers(other)).json()["events"] == []


def test_operator_cannot_reassign_personal_keys_or_remove_account_history(client_factory, tmp_path):
    with ready_client(tmp_path / "bound.db", client_factory) as client:
        create_project(client)
        business, _ = create_key(client)
        projects = client.get("/api/internal/project/list", headers=ADMIN_HEADERS).json()["projects"]
        assert [item["name"] for item in projects if item.get("isPersonalWorkspace")] == ["toc_shared"]
        owner = seed_customer_session(client, account_id="owner", email="owner@example.test")
        headers = customer_headers(owner, write=True)
        created = client.post("/api/customer/keys", headers=headers, json={"name": "Keep"}).json()
        key = created["apiKey"]["id"]
        base = "/api/internal/apikey/"
        for key_id, project_name, status in (
            (key, "drama_prod", 404),
            (business, "missing", 404),
            (business, "TOC_SHARED", 409),
        ):
            response = client.post(base + "bind-project", headers=ADMIN_HEADERS,
                                   json={"projectName": project_name, "keyId": key_id})
            assert response.status_code == status
        assert client.get(f"/api/customer/keys/{business}/access", headers=headers).status_code == 404
        assert client.get(f"{base}{key}/access", headers=headers).status_code == 401
        response = client.put(base + "disable", json={"keyId": key}, headers=ADMIN_HEADERS)
        assert response.status_code == 200
        for method, action in (("PUT", "disable"), ("PUT", "enable"), ("DELETE", "delete")):
            assert client.request(method, base + action, json={"keyId": key}, headers=ADMIN_HEADERS).status_code == 404
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + created["secret"]}).status_code == 401
        view = client.get("/api/customer/keys", headers=headers).json()["apiKeys"][0]
        assert view["status"] == "disabled"
        history = "/api/customer/security/events"
        events = client.get(history, headers=headers).json()["events"]
        assert [event["action"] for event in events] == ["key.operator_disabled", "key.created"]
        assert events[0]["sourceIp"] is None and events[0]["keyName"] == "Keep"
        with client.app.state.database.connect() as connection:
            for _ in range(21):
                client.app.state.database.record_customer_event(connection, "owner", "login.email", "203.0.113.2")
        recent = client.get(history, headers=headers).json()
        assert len(recent["events"]) == 20 and recent["hasMore"]
        older = client.get(history, params={"before": recent["events"][-1]["id"]}, headers=headers).json()
        assert len(older["events"]) == 3 and not older["hasMore"]
        assert older["events"][1:] == events
        for invalid in ("0", "-1", str(2**64)):
            assert client.get(history, params={"before": invalid}, headers=headers).status_code == 422
