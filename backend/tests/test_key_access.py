import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import create_app
from app.network_policy import allowed, normalize_networks, resolve_client
from conftest import ADMIN_HEADERS, create_key, create_project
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


def test_business_key_policy_reauth_expiry_rotation_and_audit(settings_factory, tmp_path):
    settings = settings_factory(tmp_path / "business.db", trusted_proxy_cidrs="10.30.0.2")
    with TestClient(create_app(settings), client=("10.30.0.2", 8000)) as client:
        create_project(client)
        key, original = create_key(client)
        path = "/api/internal/apikey/" + key
        current = client.get(path + "/access", headers=ADMIN_HEADERS).json()
        assert current["allowedIps"] == [] and current["canRotate"] and current["revision"] == 0
        auth = {"Authorization": "Bearer " + original}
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
        for ip in ("203.0.113.3", "2001:db8::1"):
            assert client.get("/api/auth/me", headers={**auth, "X-Real-IP": ip}).status_code == 200
        rotated = client.post(path + "/rotate", headers=ADMIN_HEADERS,
                              json={"revision": 1, "currentPassword": payload["currentPassword"]})
        assert rotated.status_code == 200 and rotated.headers["cache-control"] == "no-store"
        secret = rotated.json()["secret"]
        assert secret != original and rotated.json()["allowedIps"] == payload["allowedIps"]
        assert client.get("/api/auth/me", headers=auth).status_code == 401
        auth = {"Authorization": "Bearer " + secret, "X-Real-IP": "203.0.113.3"}
        assert client.get("/api/auth/me", headers=auth).json()["apiKeyId"] == key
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
