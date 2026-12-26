"""Local abuse detection, containment and notification. No live upstream calls."""
from __future__ import annotations

import asyncio
import hmac
import json
import secrets
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import key_risk as risk
from app.database import Database
from app.key_risk_delivery import RETRY_SECONDS, deliver_one
from app.main import create_app
from app.maintenance import MaintenanceGate
from app.routers.openai_compat import _single_turn
from conftest import ADMIN_HEADERS, UNRESTRICTED_KEY, create_key, create_project
from test_admin_auth import INITIAL_PASSWORD, bootstrap, change_initial_password, login
from test_provider_relay import provision, relay_client
from test_toc_api_keys import customer_headers, ready_client, seed_customer_session

PATH = "/api/internal/key-risks"
PASSWORD = "Test-admin-password!2026"
ALIAS = "deepseek-v4.1-flash"


def get(client, **params):
    response = client.get(PATH, params=params, headers=ADMIN_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


def scan(client):
    response = client.post(PATH + "/scan", headers=ADMIN_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


def decide(client, case, action, **changes):
    return client.post(f'{PATH}/{case["id"]}/decision', headers=ADMIN_HEADERS, json={
        "apiKeyId": case["apiKeyId"], "generation": case["generation"],
        "action": action, "currentPassword": PASSWORD, **changes,
    })


def call(client, secret, ip, status=200):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer " + secret, "X-Real-IP": ip})
    assert response.status_code == status
    return response.headers["x-request-id"]


def enterprise_key(client, ref="C-ACME"):
    result = client.post("/api/internal/apikey/create", headers=ADMIN_HEADERS,
                         json={**UNRESTRICTED_KEY, "projectName": "drama_prod", "name": "Company App", "customerRef": ref})
    assert result.status_code == 201, result.text
    return result.json()["apiKey"], result.json()["secret"]


def gateway(settings_factory, tmp_path, **overrides):
    settings = settings_factory(tmp_path / "gateway.db", trusted_proxy_cidrs="10.1.2.3",
                                key_risk_networks=2, key_risk_network_calls=3, key_risk_denials=2, **overrides)
    return TestClient(create_app(settings), client=("10.1.2.3", 8080))


def test_live_network_detection_with_no_browser_and_reauthenticated_isolated_suspend(tmp_path, settings_factory):
    with gateway(settings_factory, tmp_path) as client:
        create_project(client)
        key, secret = enterprise_key(client)
        other, untouched = create_key(client, name="unrelated")
        # Successful traffic from before single-IP binding must still be
        # reviewed alongside the first authenticated request after upgrade.
        with client.app.state.database.connect() as db:
            for ip in ("192.0.2.2", "::ffff:192.0.2.101", "192.0.2.45"):
                db.execute("""
                    INSERT INTO request_logs(api_key_id,project_name,action,status_code,duration_ms,log_type,
                        request_id,method,route_template,success,source_ip,key_generation,key_prefix,subject)
                    VALUES (?,'drama_prod','auth',200,1,'http',?,'GET','/api/auth/me',1,?,1,?,'customer:C-ACME')
                """, (key["id"], "legacy-" + ip, ip, key["keyPrefix"]))
        call(client, untouched, "198.51.100.23")
        assert scan(client)["pending"] == 0
        request_id = call(client, secret, "2001:db8:4:abc::5")
        # Do not issue any monitoring requests until the background worker has run.
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            with client.app.state.database.connect() as db:
                if db.execute("SELECT COUNT(*) FROM key_risk_incidents").fetchone()[0]:
                    break
            time.sleep(.05)
        summary = client.get(PATH + "/summary", headers=ADMIN_HEADERS).json()
        assert summary["pending"] == summary["high"] == 1
        assert summary["history"][0]["mode"] == "manual" and summary["history"][0]["success"]
        assert not summary["degraded"] and not summary["webhook"] and summary["lastScanAt"]
        incident, = get(client, rule="network_spread", search="C-ACME")["items"]
        assert incident["apiKeyId"] == key["id"] and incident["subject"] == "customer:C-ACME"
        assert incident["keyPrefix"] == key["keyPrefix"] and incident["delivery"] == "off"
        assert incident["canSuspend"] and incident["generation"] == 1
        evidence = incident["evidence"]
        assert evidence["calls"] == 4 and evidence["networks"] == 2
        assert evidence["examples"] == ["2001:db8:4::/48", "192.0.2.0/24"]
        assert evidence["requestId"] == request_id
        assert secret not in json.dumps(incident) and "192.0.2.45" not in json.dumps(incident)
        logs = client.get("/api/internal/call-logs", params={"search": request_id}, headers=ADMIN_HEADERS).json()
        assert logs["total"] == 1 and logs["items"][0]["sourceIp"] == "2001:db8:4:abc::5"
        assert get(client, search="unknown")["total"] == 0
        assert client.get(PATH, params={"rule": "invalid"}, headers=ADMIN_HEADERS).status_code == 422
        assert client.post(PATH + "/scan").status_code == 403
        assert client.post(f'{PATH}/{incident["id"]}/decision', json={
            "apiKeyId": key["id"], "generation": 1, "currentPassword": PASSWORD, "action": "suspend",
        }).status_code == 403
        assert decide(client, incident, "suspend", currentPassword="incorrect").status_code == 401
        assert decide(client, incident, "suspend", apiKeyId=other).status_code == 409
        assert decide(client, incident, "suspend", generation=2).status_code == 409
        assert decide(client, incident, "retry").status_code == 409
        assert decide(client, {**incident, "id": 9999}, "resolve").status_code == 404
        call(client, secret, "2001:db8:4:abc::5")
        assert scan(client)["opened"] == 0
        assert get(client)["items"][0]["evidence"]["calls"] == 5
        assert decide(client, incident, "suspend", reason="authorized_usage").status_code == 422
        assert decide(client, incident, "resolve", reason="payment_verified").status_code == 422
        rejected = decide(client, incident, "dismiss", reason="sensitive-text")
        assert rejected.status_code == 422 and "sensitive-text" not in rejected.text
        assert decide(client, incident, "suspend", reason="possible_leak").json()["status"] == "suspended"
        assert decide(client, incident, "dismiss").status_code == 409
        call(client, secret, "192.0.2.3", 401)
        call(client, untouched, "198.51.100.23")
        assert get(client)["total"] == 0
        closed, = get(client, status="closed")["items"]
        assert closed["closedBy"] == "test-admin" and not closed["canSuspend"]
        assert closed["closedReason"] == "possible_leak"
        with client.app.state.database.connect() as db:
            audit, = db.execute("SELECT * FROM admin_audit_logs WHERE action='key_risk.suspend'").fetchall()
            assert audit["target_type"] == "api_key" and audit["target_id"] == key["id"]
            assert json.loads(audit["after_json"])["apiKeyId"] == key["id"]
            assert json.loads(audit["after_json"])["reason"] == "possible_leak"
            assert secret not in str(tuple(audit)) and PASSWORD not in str(tuple(audit))


def test_denied_attempts_stale_incident_and_one_time_customer_assignment(tmp_path, settings_factory):
    with gateway(settings_factory, tmp_path) as client:
        create_project(client)
        key_id, secret = create_key(client)
        call(client, secret, "192.0.2.1")
        path = "/api/internal/apikey/" + key_id
        policy = {"revision": 0, "allowedIps": ["192.0.2.1"], "expiresAt": None,
                  "currentPassword": PASSWORD, "customerRef": "C-TEST01"}
        invalid = client.put(path + "/access", headers=ADMIN_HEADERS, json={**policy, "customerRef": secret})
        assert invalid.status_code == 422 and secret not in invalid.text
        assert client.put(path + "/access", headers=ADMIN_HEADERS, json=policy).status_code == 200
        assert client.put(path + "/access", headers=ADMIN_HEADERS,
                          json={**policy, "revision": 1, "customerRef": "C-ALT"}).status_code == 409
        for ip in ("203.0.113.1", "198.51.100.1"):
            call(client, secret, ip, 403)
        assert scan(client)["pending"] == 1
        case, = get(client)["items"]
        assert case["rule"] == "access_denied" and case["evidence"]["denials"] == 2
        assert case["generation"] == 2 and case["subject"] == "customer:C-TEST01"
        assert case["evidence"]["errorCode"] == "api_key_ip_denied"
        changed = client.post(path + "/rotate", headers=ADMIN_HEADERS, json={"revision": 1, "currentPassword": PASSWORD})
        replacement = changed.json()["secret"]
        assert not get(client)["items"][0]["canSuspend"]
        assert decide(client, case, "suspend").status_code == 409
        call(client, replacement, "192.0.2.1")
        assert decide(client, case, "dismiss").json()["status"] == "dismissed"
        assert scan(client)["pending"] == 0
        logs = client.get("/api/internal/call-logs", headers=ADMIN_HEADERS).json()["items"]
        assert [row["keyGeneration"] for row in logs] == [3, 2, 2, 1]
        assert logs[0]["apiKeyPrefix"] != logs[-1]["apiKeyPrefix"] == case["keyPrefix"]
        assert logs[-1]["subject"] == "key:" + key_id
        assert secret not in str(logs) and replacement not in str(logs)


def test_retired_credential_can_only_identify_denied_requests_until_expiry(tmp_path, settings_factory):
    from app.security import hash_api_key

    with gateway(settings_factory, tmp_path) as client:
        create_project(client)
        key, original = enterprise_key(client)
        key_id = key["id"]
        path = "/api/internal/apikey/" + key_id
        database = client.app.state.database
        response = client.post(path + "/rotate", headers=ADMIN_HEADERS,
                               json={"revision": 0, "currentPassword": PASSWORD})
        replacement = response.json()["secret"]
        assert database.find_api_key(hash_api_key(original)) is None
        assert database.find_api_key_any_status(hash_api_key(original)) is None
        with database.connect() as db:
            marker, = db.execute("SELECT * FROM key_risk_retired").fetchall()
            assert len(marker["marker"]) == 32 and marker["marker"].hex() != hash_api_key(original)
            assert original not in str(tuple(marker)) and hash_api_key(original) not in str(tuple(marker))
        # A 404 without an authentication check is not evidence of a rejected credential.
        assert client.get("/v1/missing", headers={"Authorization": "Bearer " + original}).status_code == 404
        call(client, original, "192.0.2.1", 401)
        old = client.get("/v1/models", headers={"Authorization": "Bearer " + original})
        unknown = client.get("/v1/models", headers={"Authorization": "Bearer " + secrets.token_hex()})
        assert old.status_code == unknown.status_code == 401
        assert old.json()["error"] == unknown.json()["error"]
        assert scan(client)["pending"] == 1
        case, = get(client)["items"]
        assert case["subject"] == "customer:C-ACME" and case["apiKeyId"] == key_id
        assert case["generation"] == 1 and case["keyPrefix"] == key["keyPrefix"]
        assert not case["canSuspend"] and case["evidence"]["denials"] == 2
        assert decide(client, case, "suspend").status_code == 409
        call(client, replacement, "192.0.2.3")
        with database.connect() as db:
            db.execute("UPDATE key_risk_retired SET expires_at='2000-01-01 00:00:00'")
        call(client, original, "192.0.2.5", 401)
        scan(client)
        with database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM key_risk_retired").fetchone()[0] == 0
        logs = client.get("/api/internal/call-logs", headers=ADMIN_HEADERS).json()
        assert logs["total"] == 3
        assert [item["keyGeneration"] for item in logs["items"]] == [2, 1, 1]
        assert original not in str(logs) and replacement not in str(logs)


def test_failed_rotation_rolls_back_marker_and_deleted_key_remains_identifiable(tmp_path, settings_factory):
    with gateway(settings_factory, tmp_path) as client:
        create_project(client)
        key, secret = enterprise_key(client)
        call(client, secret, "192.0.2.3")
        database = client.app.state.database
        with database.connect() as db:
            db.execute("""CREATE TRIGGER fail_rotate BEFORE INSERT ON admin_audit_logs
                          WHEN NEW.action='apikey.rotate' BEGIN SELECT RAISE(ABORT,'offline'); END""")
        path = "/api/internal/apikey/" + key["id"]
        with pytest.raises(sqlite3.IntegrityError):
            client.post(path + "/rotate", headers=ADMIN_HEADERS, json={"revision": 0, "currentPassword": PASSWORD})
        with database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM key_risk_retired").fetchone()[0] == 0
            db.execute("DROP TRIGGER fail_rotate")
        call(client, secret, "192.0.2.4", 403)
        call(client, secret, "192.0.2.3")
        assert database.disable_api_key(key["id"]) and database.delete_api_key(key["id"]) == "deleted"
        for _ in range(2):
            call(client, secret, "192.0.2.3", 401)
        scan(client)
        case, = get(client)["items"]
        assert case["apiKeyId"] == key["id"] and case["generation"] == 1 and not case["canSuspend"]


def test_denied_first_use_after_physical_deletion_retains_auditable_export(tmp_path, settings_factory):
    with gateway(settings_factory, tmp_path) as client:
        create_project(client)
        key, secret = enterprise_key(client)
        database = client.app.state.database
        assert database.disable_api_key(key["id"]) and database.delete_api_key(key["id"]) == "deleted"
        with database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM api_keys WHERE id=?", (key["id"],)).fetchone()[0] == 0
        request_id = call(client, secret, "192.0.2.1", 401)
        params = {"apiKeyId": key["id"]}
        export = client.get("/api/internal/call-logs/export.csv", params=params, headers=ADMIN_HEADERS)
        assert export.status_code == 200 and request_id in export.text and secret not in export.text
        assert "customer:C-ACME" in export.text and "已删除 Key" in export.text
        response = client.get("/api/internal/call-logs", params={**params, "search": request_id}, headers=ADMIN_HEADERS)
        row, = response.json()["items"]
        assert row["requestId"] == request_id and row["keyGeneration"] == 1


def test_untrusted_forwarded_addresses_and_unknown_keys_do_not_trigger(tmp_path, client_factory):
    with client_factory(tmp_path / "untrusted.db", key_risk_networks=2, key_risk_network_calls=2) as client:
        create_project(client)
        _, secret = create_key(client)
        for ip in ("203.0.113.3", "192.0.2.7"):
            call(client, secret, ip)
            call(client, "unknown", ip, 401)
        assert scan(client)["pending"] == 0
        assert client.get("/api/internal/call-logs", headers=ADMIN_HEADERS).json()["total"] == 2
        assert risk._network(None) is None


def test_admin_boundaries(tmp_path, settings_factory):
    settings = settings_factory(tmp_path / "roles.db", admin_totp_encryption_key=Fernet.generate_key().decode())
    with TestClient(create_app(settings)) as client:
        assert client.get(PATH).status_code == 401
        assert client.get(PATH + "/summary", headers={"Authorization": "Bearer invalid"}).status_code == 401
        bootstrap(client.app)
        user = change_initial_password(client, login(client, "owner", INITIAL_PASSWORD))
        headers = {"X-CSRF-Token": user["csrfToken"]}
        for result in (client.get(PATH), client.get(PATH + "/summary"), client.post(PATH+"/scan", headers=headers),
                       client.post(PATH + "/1/decision", headers=headers, json={
                           "action": "dismiss", "apiKeyId": "key", "generation": 1, "currentPassword": "unused",
                       })):
            assert result.status_code == 403
            assert result.json()["error"]["code"] == "super_admin_security_only"


def test_personal_account_association_and_suspension_notices(tmp_path, client_factory):
    with ready_client(tmp_path / "portal.db", client_factory) as client:
        client.app.state.settings.key_risk_denials = 2
        auth = seed_customer_session(client, account_id="acct-A", email="person@example.test")
        customer = customer_headers(auth, write=True)
        assert client.get(PATH, headers=customer).status_code == 401
        result = client.post("/api/customer/keys", headers=customer, json={"name": "first"}).json()
        key = result["apiKey"]["id"]
        policy = {"allowedIps": ["192.0.2.1"], "revision": 0, "expiresAt": None, "currentPassword": PASSWORD}
        path = "/api/internal/apikey/" + key + "/access"
        assert client.put(path, headers=ADMIN_HEADERS, json={**policy, "customerRef": "C-X1"}).status_code == 409
        assert client.put(path, headers=ADMIN_HEADERS, json=policy).status_code == 200
        for _ in range(2):
            call(client, result["secret"], "192.0.2.1", 403)
        scan(client)
        case, = get(client)["items"]
        assert case["subject"] == "account:acct-A" and "person@example.test" not in json.dumps(case)
        assert decide(client, case, "suspend").status_code == 200
        events = client.get("/api/customer/security/events", headers=customer).json()["events"]
        assert events[0]["action"] == "key.operator_disabled"
        assert client.post("/api/customer/keys/" + key + "/rotate", headers=customer,
                           json={"revision": 1}).status_code == 409


def test_warn_before_account_hold_and_release_after_review(tmp_path):
    with relay_client(tmp_path, key_risk_volume_calls=2) as client:
        first, secret, _ = provision(client, provider="volcengine_ark", alias=ALIAS, upstream_model="up-model")
        second, sibling = create_key(client, "relay_project", "sibling")
        _, other = create_key(client, "relay_project", "other")
        with client.app.state.database.connect() as db:
            db.execute("UPDATE api_keys SET customer_ref='C-RISK' WHERE id IN (?,?)", (first, second))
        calls = []

        def upstream(request):
            calls.append(1)
            return httpx.Response(200, json={"id": "mock", "choices": [{"message": {"content": "ok"}}]})

        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)

        def chat(token):
            return client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + token},
                               json={"safety_identifier": "test-user", "model": ALIAS, "messages": [{"role": "user", "content": "hello"}]})

        assert chat(secret).status_code == 200
        # Operator-only investigations must neither signal the customer nor
        # interfere with a separate account hold and its eventual release.
        now = int(time.time())
        with client.app.state.database.connect() as db:
            index = db.execute("SELECT MAX(id) FROM request_logs WHERE api_key_id=?", (first,)).fetchone()[0]
            for rule, evidence in (("unexpected_country", {"country": "US", "calls": 1, "successfulCalls": 1,
                                                            "denials": 0}), ("similar_requests", {"kind": "text"})):
                assert risk._incident(db, client.app.state.settings, rule, index, evidence, now // 60, now)
        assert len(get(client)["items"]) == 2
        quiet = chat(secret)
        assert quiet.status_code == 200 and "X-Account-Risk" not in quiet.headers
        scan(client)
        warning = chat(secret)
        assert warning.status_code == 200 and warning.headers["X-Account-Risk"] == "warning"
        scan(client)
        scan(client)
        case, = get(client, rule="bulk_generation")["items"]
        assert case["warned"] and case["limitedAt"] is None
        assert chat(secret).status_code == 200
        scan(client)
        case, = get(client, rule="bulk_generation")["items"]
        assert case["limitedAt"]
        blocked = chat(sibling)
        assert blocked.status_code == 429 and blocked.json()["error"]["code"] == "account_risk_limited"
        status = client.get("/api/auth/me", headers={"Authorization": "Bearer " + sibling})
        assert status.status_code == 200 and status.headers["X-Account-Risk"] == "limited"
        assert len(calls) == 4
        assert chat(other).status_code == 200
        assert decide(client, case, "resolve", currentPassword="wrong").status_code == 401
        assert chat(secret).status_code == 429
        assert decide(client, case, "resolve").status_code == 200
        resumed = chat(sibling)
        assert resumed.status_code == 200 and "X-Account-Risk" not in resumed.headers
        assert {item["rule"] for item in get(client)["items"]} == {"unexpected_country", "similar_requests"}


def test_burst_joins_actual_model_usage_and_excludes_multiturn_unknown_and_failures(tmp_path):
    results = iter([True, True, False, True, True, True])

    def upstream(request):
        result = {"id": "up-id", "model": "up-model"}
        response_api = request.url.path.endswith("/responses")
        if response_api:
            result["output"] = []
        else:
            result["choices"] = [{"message": {"content": "private answer"}}]
        if next(results):
            result["usage"] = ({"input_tokens": 24, "output_tokens": 45, "total_tokens": 69} if response_api
                               else {"prompt_tokens": 24, "completion_tokens": 45, "total_tokens": 69})
        return httpx.Response(200, json=result)

    with relay_client(tmp_path, key_risk_burst_calls=2, key_risk_burst_tokens=80,
                      key_risk_volume_calls=6) as client:
        key, secret, _ = provision(client, provider="volcengine_ark", alias=ALIAS, upstream_model="up-model")
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        user = {"role": "user", "content": "private prompt"}
        auth = {"Authorization": "Bearer " + secret}
        chat = "/v1/chat/completions"
        assert client.post(chat, headers=auth, json={"safety_identifier": "test-user", "model": ALIAS, "messages": [user]}).status_code == 200
        assert scan(client)["pending"] == 0
        last = client.post(chat, headers=auth, json={"safety_identifier": "test-user",
            "model": ALIAS, "messages": [{"role": "system", "content": "private system"}, user],
        })
        assert last.status_code == 200
        assert scan(client)["pending"] == 1
        case, = get(client)["items"]
        assert case["apiKeyId"] == key and case["rule"] == "bulk_generation"
        evidence = case["evidence"]
        assert evidence["samples"] == 2 and evidence["sampleTokens"] == 90 and evidence["unmeasured"] == 0
        assert evidence["requestId"] == last.headers["x-request-id"] and evidence["model"] == ALIAS
        log, = client.get("/api/internal/call-logs", params={
            "search": evidence["requestId"]}, headers=ADMIN_HEADERS).json()["items"]
        assert log["inputTokens"] == 24 and log["outputTokens"] == 45
        assert "private" not in str(case)
        assert decide(client, case, "resolve").status_code == 200
        second, credential = create_key(client, project_name="relay_project")
        auth = {"Authorization": "Bearer " + credential}
        assert client.post(chat, headers=auth, json={"safety_identifier": "test-user", "model": ALIAS, "messages": [user]}).status_code == 200
        assert client.post(chat, headers=auth, json={"safety_identifier": "test-user", "model": ALIAS, "messages": [user, {
            "role": "assistant", "content": "private answer"}, user]}).status_code == 200
        for _ in range(2):
            response = client.post("/v1/responses", headers=auth, json={"safety_identifier": "test-user", "model": ALIAS, "input": "private"})
            assert response.status_code == 200
        assert client.post(chat, headers=auth, json={"safety_identifier": "test-user", "model": ALIAS, "provider": "forbidden"}).status_code == 422
        assert scan(client)["pending"] == 0
        with client.app.state.database.connect() as db:
            row = db.execute("SELECT SUM(text_calls),SUM(measured),SUM(samples),SUM(sample_tokens) "
                             "FROM key_risk_minutes WHERE api_key_id=?", (second,)).fetchone()
            assert tuple(row) == (4, 3, 2, 90)
        # Stricter settings must apply to already accumulated minutes on a full scan.
        client.app.state.settings.key_risk_volume_calls = 4
        assert scan(client)["pending"] == 1
        case, = get(client)["items"]
        assert case["evidence"]["trigger"] == "volume" and case["evidence"]["unmeasured"] == 1
        assert case["apiKeyId"] == second


@pytest.mark.parametrize("payload", [
    {"input": [], "previous_response_id": "previous"},
    {"input": "text", "conversation": "ongoing"}, {"input": []}, {"input": ["text"]},
    {"input": [{"role": "assistant"}]}, {"input": [{"role": "user"}, {"role": "user"}]},
])
def test_no_sample_for_continuations_or_unsupported_shapes(payload):
    assert not _single_turn(payload, "responses")


def seed(database):
    database.initialize()
    database.create_project("acct", "Test Project", "")
    with database.connect() as db:
        for key in ("a", "b", "c"):
            db.execute("INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name) VALUES (?,?,?,?,'acct')",
                       (key, key, "masked_" + key, "mock_hash_" + key))
        db.execute("INSERT INTO provider_channels(id,project_name,name,provider) "
                   "VALUES ('test','acct','mock','volcengine_ark')")


def record(db, index, epoch, key="a", subject="customer:C-A1", *, status="succeeded",
           success=True, input_tokens=100, output_tokens=2200, usage_key=None, generation=1):
    created = datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%d %H:%M:%S")
    db.execute("""
        INSERT INTO request_logs(api_key_id,project_name,action,status_code,duration_ms,log_type,request_id,method,
            route_template,model_alias,success,source_ip,is_model_call,key_generation,key_prefix,subject,single_turn,created_at)
        VALUES (?,'acct','chat',?,5,'http',?,'POST','/v1/chat/completions','glm-5.2',?,'192.0.2.5',1,?,?,?,1,?)
    """, (key, 200 if success else 500, "test-request-" + str(index), success, generation, "masked_" + key, subject, created))
    db.execute("""
        INSERT INTO inference_usage(id,request_id,api_key_id,project_name,model_alias,channel_id,status,
                                    input_tokens,output_tokens,created_at)
        VALUES (?,?,?,'acct','glm-5.2','test',?,?,?,?)
    """, ("usage-" + str(index), "test-request-" + str(index), usage_key or key, status,
          input_tokens, output_tokens, created))


def test_periodic_detection_aggregates_same_subject_only_and_is_replayable(settings_factory, tmp_path):
    now = int(time.time())
    settings = settings_factory(tmp_path / "daily.db", key_risk_daily_calls=4, key_risk_daily_tokens=8000,
                                key_risk_daily_hours=3)
    database = Database(settings.database_path)
    seed(database)
    with database.connect() as db:
        record(db, 0, now-90000)
        record(db, 1, now-6*3600)
        record(db, 2, now-5*3600, key="c", subject="account:another")
        record(db, 3, now-4*3600, key="b")
        record(db, 4, now-3*3600)
    assert risk.consume(database, settings, now, risk.latest(database)) == (5, 0)
    assert risk.review(database, settings, now) == 0
    with database.connect() as db:
        record(db, 5, now-3600, key="b")
        record(db, 6, now, key="a", success=False)
    assert risk.consume(database, settings, now, risk.latest(database)) == (2, 0)
    assert risk.review(database, settings, now) == 1
    database.initialize()
    assert risk.consume(database, settings, now, risk.latest(database)) == (0, 0)
    assert risk.review(database, settings, now) == 0
    with database.connect() as db:
        case, = db.execute("SELECT * FROM key_risk_incidents").fetchall()
        evidence = json.loads(case["evidence_json"])
        assert case["rule"] == "sustained_generation" and case["subject"] == "customer:C-A1"
        assert evidence["samples"] == 4 and evidence["sampleTokens"] == 8800 and evidence["hours"] == 4
        assert evidence["requestId"] == "test-request-5" and case["api_key_id"] == "b"
        assert {entry["keyId"] for entry in evidence["contributors"]} == {"a", "b"}
        assert risk.KeyRiskMonitor(database, settings, MaintenanceGate()).summary()["scannedSubjects"] == 2
        db.execute("UPDATE key_risk_incidents SET status='resolved',closed_at=?,closed_through=last_log_id", (now,))
    assert risk.review(database, settings, now+601) == 0
    with database.connect() as db:
        record(db, 7, now+602, key="b")
    risk.consume(database, settings, now+602, risk.latest(database))
    assert risk.review(database, settings, now+602) == 1
    risk.review(database, settings, now+91*86400)
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM key_risk_minutes").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM key_risk_networks").fetchone()[0] == 0
        assert db.execute("SELECT status FROM key_risk_incidents").fetchone()[0] == "open"


def test_periodic_review_batches_multiple_customers_without_one_connection_per_customer(
    tmp_path, settings_factory, monkeypatch,
):
    settings = settings_factory(tmp_path / "many-customers.db")
    database = Database(settings.database_path)
    seed(database)
    now = int(time.time())
    with database.connect() as db:
        for index in range(144):
            key = f"k{index}"
            db.execute("INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name) VALUES (?,?,?,?,'acct')",
                       (key, key, "prefix-" + key, "mock-hash-" + key))
            record(db, index, now, key=key, subject=f"customer:C-AC{index // 2}")
    assert risk.consume(database, settings, now, risk.latest(database)) == (144, 0)
    # A threshold change during a scheduled review should discover every pair.
    settings.key_risk_burst_calls = 2
    settings.key_risk_burst_tokens = 1000
    connect, opens = database.connect, []

    def counted():
        opens.append(1)
        return connect()

    monkeypatch.setattr(database, "connect", counted)
    assert risk.review(database, settings, now) == 72
    assert len(opens) < 10
    assert risk.review(database, settings, now) == 0
    with database.connect() as db:
        assert db.execute("SELECT count(DISTINCT subject) FROM key_risk_incidents "
                          "WHERE rule='split_generation' AND status='open'").fetchone()[0] == 72


def test_cursor_atomicity_failures_concurrency_and_ineligible_usage(tmp_path, settings_factory):
    now = int(time.time())
    settings = settings_factory(tmp_path / "replay.db", key_risk_volume_calls=10)
    database = Database(settings.database_path)
    seed(database)
    with database.connect() as db:
        record(db, 0, now, status="failed")
        record(db, 1, now, success=False)
        record(db, 2, now, input_tokens=1025)
        record(db, 3, now, usage_key="c")
        record(db, 4, now, output_tokens=None)
        for index in range(5, risk.BATCH + 20):
            record(db, index, now, output_tokens=5)
        db.execute("""CREATE TRIGGER test_rollback BEFORE INSERT ON key_risk_incidents
                      BEGIN SELECT RAISE(ABORT, 'rollback'); END""")
    high = risk.latest(database)
    with pytest.raises(sqlite3.IntegrityError):
        risk.consume(database, settings, now, high)
    with database.connect() as db:
        assert db.execute("SELECT cursor FROM key_risk_state").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM key_risk_minutes").fetchone()[0] == 0
        db.execute("DROP TRIGGER test_rollback")
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(lambda _: risk.consume(database, settings, now, high), range(4)))
    assert sum(row[0] for row in results) == risk.BATCH + 20
    assert sum(row[1] for row in results) == 1
    with database.connect() as db:
        total = risk.BATCH + 20
        totals, = db.execute("SELECT * FROM key_risk_minutes").fetchall()
        assert totals["text_calls"] == total - 1 and totals["measured"] == total - 4
        assert totals["samples"] == total - 5 and totals["sample_tokens"] == (total-5)*5
        assert db.execute("SELECT cursor FROM key_risk_state").fetchone()[0] == high
        assert db.execute("SELECT COUNT(*) FROM key_risk_incidents").fetchone()[0] == 1
        db.execute("UPDATE key_risk_incidents SET status='dismissed',closed_at=?,closed_through=?", (now, high))
        record(db, 999, now+10)
    assert risk.consume(database, settings, now+10, risk.latest(database)) == (1, 0)


@pytest.mark.parametrize("url", [
    "http://collector.example.test/", "https://name:pass@collector.example.test",
    "https://collector.example.test?token=unsafe", "https://collector.example.test:9090",
    "https://collector.example.test/#fragment", "https://collector.example.test\\@remote",
])
def test_webhook_rejects_unsafe_configuration(settings_factory, tmp_path, url):
    value = secrets.token_hex(32)
    with pytest.raises(ValidationError) as error:
        settings_factory(tmp_path/"config.db", key_risk_webhook_url=url, key_risk_webhook_secret=value)
    assert value not in str(error.value)


def test_webhook_requires_dedicated_key(settings_factory, tmp_path):
    value = secrets.token_hex(32)
    for secret in (None, "too-short", value):
        with pytest.raises(ValidationError):
            settings_factory(tmp_path/"config.db", key_risk_webhook_url="https://collector.example.test/risk",
                             key_risk_webhook_secret=secret, admin_totp_encryption_key=value)


@pytest.mark.asyncio
async def test_notification_is_signed_minimal_deduplicated_and_retained_on_failure(tmp_path, settings_factory):
    url = "https://collector.example.test/risk"
    secret = secrets.token_hex(32)
    settings = settings_factory(tmp_path / "alert.db", key_risk_webhook_url=url, key_risk_webhook_secret=secret,
                                key_risk_volume_calls=2)
    assert secret not in repr(settings)
    database = Database(settings.database_path)
    seed(database)
    monitor = risk.KeyRiskMonitor(database, settings, MaintenanceGate())
    now = int(time.time())
    with database.connect() as db:
        for index in range(4):
            record(db, index, now, key="a" if index < 2 else "b")
    assert await monitor.check(full=False) == 2 and monitor.summary()["queued"] == 2
    requests = []

    def receiver(request):
        assert request.method == "POST" and str(request.url) == url
        message = request.headers["x-star-timestamp"].encode() + b"." + request.content
        assert request.headers["x-star-signature"] == "sha256=" + hmac.digest(secret.encode(), message, "sha256").hex()
        body = json.loads(request.content)
        assert set(body) == {"eventId", "incidentId", "rule", "severity", "openedAt"}
        assert body["rule"] == "bulk_generation" and body["severity"] == "high"
        requests.append(body["eventId"])
        if len(requests) == 1:
            return httpx.Response(302, headers={"location": "https://other.example.test"})
        if len(requests) == 2:
            return httpx.Response(204)
        raise httpx.ConnectTimeout("simulated")

    async with httpx.AsyncClient(transport=httpx.MockTransport(receiver), follow_redirects=True) as mock:
        assert await deliver_one(monitor, mock)
        assert await deliver_one(monitor, mock)
        assert not await deliver_one(monitor, mock)
        assert monitor.summary()["queued"] == 1
        database.initialize()
        for _ in RETRY_SECONDS:
            with database.connect() as db:
                db.execute("UPDATE key_risk_incidents SET next_attempt=0 WHERE delivery='pending'")
            assert await deliver_one(monitor, mock)
        assert not await deliver_one(monitor, mock)
        assert monitor.summary()["degraded"] and monitor.summary()["failedDeliveries"] == 1
        assert requests[1] != requests[0] and all(event == requests[0] for event in requests[2:])
        assert await monitor.check(full=True) == 0 and monitor.summary()["queued"] == 0
        with database.connect() as db:
            assert secret not in " ".join(db.iterdump())


def test_failed_delivery_can_be_retried_and_decision_is_atomic(tmp_path, settings_factory, monkeypatch):
    with gateway(settings_factory, tmp_path) as client:
        create_project(client)
        key, secret = enterprise_key(client)
        call(client, secret, "192.0.2.1")
        for ip in ("192.0.2.2", "198.51.100.1"):
            call(client, secret, ip, 403)
        scan(client)
        # The lifespan worker was created without a webhook endpoint. Only
        # exercise the offline requeue operation here, never send a real request.
        services = client.app.state
        with services.database.connect() as db:
            db.execute("UPDATE key_risk_incidents SET delivery='failed',attempts=5")
        case, = get(client, status="failed")["items"]
        assert decide(client, case, "retry").status_code == 409
        services.settings.key_risk_webhook_url = "https://collector.example.test"
        assert decide(client, case, "retry").status_code == 200
        assert get(client)["items"][0]["delivery"] == "pending"
        with services.database.connect() as db:
            db.execute("""CREATE TRIGGER deny_audit BEFORE INSERT ON admin_audit_logs
                          WHEN NEW.action='key_risk.suspend'
                          BEGIN SELECT RAISE(ABORT,'offline'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            decide(client, case, "suspend")
        call(client, secret, "192.0.2.1")
        assert get(client)["items"][0]["canSuspend"]
        with services.database.connect() as db:
            db.execute("DROP TRIGGER deny_audit")
        assert decide(client, case, "dismiss").status_code == 200
        assert get(client, status="closed")["items"][0]["delivery"] == "cancelled"


def test_logging_and_scanner_faults_are_visible_without_replaying_requests(tmp_path, settings_factory, monkeypatch, caplog):
    with gateway(settings_factory, tmp_path) as client:
        create_project(client)
        _, secret = create_key(client)
        services = client.app.state
        scan(client)

        def broken(*args, **kwargs):
            raise RuntimeError("unsafe-internal-fault")

        with monkeypatch.context() as patch:
            patch.setattr(services.database, "log_api_call", broken)
            call(client, secret, "192.0.2.4")
            assert services.key_risk.summary()["logGaps"] == 1
            patch.setattr(risk, "review", broken)
            result = client.post(PATH + "/scan", headers=ADMIN_HEADERS)
            assert result.status_code == 503 and "unsafe-internal-fault" not in result.text
        assert "unsafe-internal-fault" not in caplog.text and secret not in caplog.text
        checks = services.key_risk.summary()["checksLastDay"]
        assert checks["manual"] >= 1 and checks["failures"] == 1 and checks["lastFailureAt"]
        assert services.key_risk.summary()["degraded"] and services.key_risk.failed
        assert services.key_risk.summary()["history"][0]["success"] is False
        scan(client)
        assert not services.key_risk.failed and services.key_risk.summary()["logGaps"] == 1
        assert services.key_risk.summary()["history"][0]["logGaps"] == 1


def test_legacy_log_body_hidden_in_list_csv_and_overview_after_repeated_migration(tmp_path, settings_factory):
    settings = settings_factory(tmp_path/"legacy.db")
    with sqlite3.connect(settings.database_path) as db:
        db.executescript("""
            CREATE TABLE projects(name TEXT PRIMARY KEY,display_name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO projects(name,display_name) VALUES ('legacy','Legacy');
            CREATE TABLE api_keys(id TEXT PRIMARY KEY,name TEXT NOT NULL,key_prefix TEXT NOT NULL,key_hash TEXT NOT NULL UNIQUE,
                project_name TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,last_used_at TEXT);
            INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name) VALUES ('old','Old','masked','dummy','legacy');
            CREATE TABLE request_logs(id INTEGER PRIMARY KEY AUTOINCREMENT,api_key_id TEXT,project_name TEXT,action TEXT,
                status_code INTEGER,duration_ms INTEGER,log_type TEXT,request_params_json TEXT,response_summary_json TEXT,
                path TEXT,route_template TEXT,user_agent TEXT,error_message TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO request_logs(api_key_id,project_name,action,status_code,duration_ms,log_type,request_params_json,
                response_summary_json,path,route_template,user_agent,error_message)
            VALUES ('old','legacy','sensitive-action',200,10,'http','{"body":"sensitive-in"}','{"body":"sensitive-out"}',
                '/sensitive-url','/sensitive-url','sensitive-ua','sensitive-error');
        """)
    with TestClient(create_app(settings)) as client:
        database = client.app.state.database
        database.initialize()
        database.initialize()
        for path in ("call-logs", "call-logs/export.csv?apiKeyId=old", "overview"):
            response = client.get("/api/internal/"+path, headers=ADMIN_HEADERS)
            assert response.status_code == 200 and "sensitive-" not in response.text
        assert risk.latest(database) == 0
        with database.connect() as db:
            assert db.execute("SELECT generation FROM api_keys").fetchone()[0] == 1
            assert "sensitive-in" in db.execute("SELECT request_params_json FROM request_logs").fetchone()[0]


@pytest.mark.asyncio
async def test_logged_request_waking_monitor_during_shutdown_does_not_swallow_cancel(
    tmp_path, settings_factory, monkeypatch,
):
    settings = settings_factory(tmp_path / "shutdown.db")
    monitor = risk.KeyRiskMonitor(Database(settings.database_path), settings, MaintenanceGate())
    checks = []

    async def last_request(*, full):
        checks.append(full)
        if len(checks) == 1:
            # The last HTTP / MCP audit write wakes the worker just as the
            # lifespan cancels it. Both signals arrive on the same loop turn.
            monitor.wake()
            asyncio.get_running_loop().call_soon(worker.cancel)

    monkeypatch.setattr(monitor, "check", last_request)
    worker = asyncio.create_task(monitor.run())
    try:
        done, _ = await asyncio.wait({worker}, timeout=1)
        assert worker in done and worker.cancelled()
        assert checks == [True]
    finally:
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)


@pytest.mark.asyncio
async def test_startup_replays_backlog_after_exclusive_restore_and_timed_sweep(tmp_path, settings_factory, monkeypatch):
    settings = settings_factory(tmp_path / "startup.db", key_risk_volume_calls=2)
    settings.key_risk_scan_seconds = .15  # deterministic, accelerated test clock
    database = Database(settings.database_path)
    seed(database)
    now = int(time.time())
    with database.connect() as db:
        for i in range(risk.BATCH+1):
            record(db, i, now-90)
    gate = MaintenanceGate()
    monitor = risk.KeyRiskMonitor(database, settings, gate)
    calls = []
    actual = risk.review

    def observe(*args):
        calls.append(actual(*args))
        return calls[-1]

    monkeypatch.setattr(risk, "review", observe)
    async with gate.exclusive_restore():
        task = asyncio.create_task(monitor.run())
        await asyncio.sleep(.05)
        assert monitor.summary()["pending"] == 0 and monitor.summary()["catchingUp"]
        assert monitor.summary()["lagSeconds"] >= 90 and monitor.summary()["degraded"]
    try:
        async with asyncio.timeout(10):
            while len(calls) < 2:
                await asyncio.sleep(.05)
        assert monitor.summary()["pending"] == 1 and not monitor.summary()["catchingUp"]
        assert monitor.summary()["lagSeconds"] == 0 and monitor.summary()["checksLastDay"]["scheduled"] >= 2
        assert not monitor.summary()["degraded"]
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


@pytest.mark.asyncio
async def test_shutdown_does_not_lose_cancellation_when_new_request_wakes_worker():
    waiting = asyncio.Event()

    class Wake(asyncio.Event):
        async def wait(self):
            waiting.set()
            return await super().wait()

    async def check(*, full):
        pass

    monitor = SimpleNamespace(_event=Wake(), gate=MaintenanceGate(), check=check,
                              settings=SimpleNamespace(key_risk_scan_seconds=60))
    task = asyncio.create_task(risk.KeyRiskMonitor.run(monitor))
    try:
        async with asyncio.timeout(3):
            await waiting.wait()
        monitor._event.set()
        asyncio.get_running_loop().call_soon(task.cancel)
        done, _ = await asyncio.wait([task], timeout=1)
        assert task in done and task.cancelled()
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def test_idle_administrator_is_not_kept_logged_in_by_polling(tmp_path, client_factory):
    with client_factory(tmp_path / "idle.db", admin_session_idle_seconds=60) as client:
        now = int(time.time())
        client.app.state.admin_auth.clock = lambda: now
        create_project(client)
        polls = {"X-Console-Poll": "1"}
        now += 45
        assert client.get(PATH + "/summary", headers=polls).status_code == 200
        assert client.get(PATH, headers=polls).status_code == 200
        assert client.get("/api/internal/call-logs", headers=polls).status_code == 200
        now += 16
        expired = client.get(PATH, headers=polls)
        assert expired.status_code == 401 and expired.json()["error"]["code"] == "admin_session_expired"


@pytest.mark.asyncio
async def test_background_notification_loop_uses_mock_only_and_recovers(monkeypatch, tmp_path, settings_factory):
    from app import key_risk_delivery as delivery

    settings = settings_factory(tmp_path/"loop.db", key_risk_volume_calls=2,
                                key_risk_webhook_url="https://collector.example.test",
                                key_risk_webhook_secret=secrets.token_hex(32))
    db = Database(settings.database_path)
    seed(db)
    monitor = risk.KeyRiskMonitor(db, settings, MaintenanceGate())
    with db.connect() as conn:
        for index in range(2):
            record(conn, index, int(time.time()))
    await monitor.check(full=True)
    calls = []

    def handler(request):
        calls.append(request.url.host)
        return httpx.Response(201)

    real = httpx.AsyncClient
    monkeypatch.setattr(delivery.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    load = delivery._next
    tries = 0

    def transient(*args):
        nonlocal tries
        tries += 1
        if tries == 1:
            raise sqlite3.OperationalError("temporary")
        return load(*args)

    monkeypatch.setattr(delivery, "_next", transient)
    task = asyncio.create_task(delivery.delivery_loop(monitor))
    try:
        async with asyncio.timeout(8):
            while not monitor.delivery_failed:
                await asyncio.sleep(.02)
            monitor.notify.set()
            while monitor.summary()["queued"] or monitor.delivery_failed:
                await asyncio.sleep(.02)
        assert calls == ["collector.example.test"]
        assert not monitor.summary()["degraded"]
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    settings.key_risk_webhook_url = ""
    async with real(transport=httpx.MockTransport(handler)) as mock:
        assert not await delivery.deliver_one(monitor, mock)


@pytest.mark.asyncio
async def test_failed_scan_is_retried_and_worker_drains_on_cancel(tmp_path, settings_factory, monkeypatch):
    import threading

    settings = settings_factory(tmp_path / "stopped.db")
    database = Database(settings.database_path)
    seed(database)
    monitor = risk.KeyRiskMonitor(database, settings, MaintenanceGate())
    previous = risk.latest
    entered = threading.Event()
    finished = threading.Event()
    release = threading.Event()

    def blocked():
        entered.set()
        release.wait(4)
        finished.set()

    def fail_once(*args):
        monkeypatch.setattr(risk, "latest", previous)
        raise sqlite3.OperationalError("temporary")

    monkeypatch.setattr(risk, "latest", fail_once)
    worker = asyncio.create_task(monitor.run())
    try:
        async with asyncio.timeout(8):
            while not monitor.failed:
                await asyncio.sleep(.03)
            # The SQLite worker commits lastScanAt before the event loop can
            # mark the retry successful. Wait for both sides of that handoff.
            while monitor.failed or not monitor.summary()["lastScanAt"]:
                await asyncio.sleep(.05)
        assert not monitor.failed
        assert monitor.summary()["lastScanAt"]
    finally:
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker
    task = asyncio.create_task(risk.run_db(blocked))
    assert await asyncio.to_thread(entered.wait, 4)
    task.cancel()
    await asyncio.sleep(.01)
    assert not task.done()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert finished.is_set()


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["interrupted", "error", "disconnect", "private-code"])
async def test_incomplete_stream_never_counts_as_success_or_retains_content(outcome):
    from types import SimpleNamespace
    from app.call_logging import ApiCallLoggingMiddleware

    logged = []

    async def provider(scope, receive, send):
        await receive()
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-type", b"text/event-stream")]})
        await send({"type": "http.response.body", "body": b"data: private-stream-content\n\n",
                    "more_body": outcome != "private-code"})
        if outcome == "disconnect":
            raise asyncio.CancelledError()
        if outcome == "error":
            raise RuntimeError("private-exception")
        if outcome == "private-code":
            scope["state"]["call_error_code"] = "unsafe injected details"

    async def receive():
        return {"type": "http.request", "body": b"private-body"}

    async def send(_):
        pass

    service = SimpleNamespace(database=SimpleNamespace(log_api_call=lambda **kw: logged.append(kw)))
    scope = {
        "type": "http", "path": "/v1/chat/completions", "method": "POST",
        "app": SimpleNamespace(state=service), "headers": [(b"authorization", b"Bearer mock"),
                                                            (b"user-agent", b"curl/private-identity")],
        "state": {"api_key_identity": {"id": "k", "projectName": "p"}},
        "route": SimpleNamespace(path="/v1/chat/completions", name="chat"),
    }
    middleware = ApiCallLoggingMiddleware(provider)
    if outcome in ("disconnect", "error"):
        with pytest.raises(asyncio.CancelledError if outcome == "disconnect" else RuntimeError):
            await middleware(scope, receive, send)
    else:
        await middleware(scope, receive, send)
    assert not logged[0]["success"]
    assert logged[0]["user_agent"] == "curl"
    assert "private-" not in str(logged) and "unsafe injected" not in str(logged)
    assert logged[0]["error_code"] == {
        "disconnect": "client_disconnected", "error": "unhandled_exception",
        "private-code": "request_failed", "interrupted": "client_disconnected",
    }[outcome]


@pytest.mark.parametrize("volume", [False, True])
def test_split_text_load_detected_in_same_customer_only_and_without_individual_duplicates(
    tmp_path, settings_factory, volume,
):
    settings = settings_factory(tmp_path / "multiple.db", key_risk_burst_calls=4,
                                key_risk_burst_tokens=8000, key_risk_volume_calls=4)
    database = Database(settings.database_path)
    seed(database)
    now = int(time.time())
    with database.connect() as db:
        for index, key in enumerate(("a", "b", "a", "c")):
            record(db, index, now, key=key, subject="customer:C-A1" if key != "c" else "customer:C-Z9",
                   output_tokens=None if volume else 2200)
    assert risk.consume(database, settings, now, risk.latest(database)) == (4, 0)
    with database.connect() as db:
        record(db, 4, now, key="b")
    assert risk.consume(database, settings, now, risk.latest(database)) == (1, 1)
    assert risk.review(database, settings, now) == 0
    with database.connect() as db:
        row, = db.execute("SELECT * FROM key_risk_incidents").fetchall()
        assert row["rule"] == "split_generation" and row["subject"] == "customer:C-A1"
        evidence = json.loads(row["evidence_json"])
        assert evidence["trigger"] == ("volume" if volume else "single_turn")
        assert evidence["keyCount"] == 2 and evidence["textCalls"] == 4
        assert {entry["keyId"] for entry in evidence["contributors"]} == {"a", "b"}
        record(db, 5, now, key="a")
        record(db, 6, now, key="a")
    # Once one key independently exceeds a threshold, only that case is updated.
    assert risk.consume(database, settings, now, risk.latest(database)) == (2, 1)
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM key_risk_incidents").fetchone()[0] == 2
        assert db.execute("SELECT last_log_id FROM key_risk_incidents WHERE rule='split_generation'").fetchone()[0] == 5
