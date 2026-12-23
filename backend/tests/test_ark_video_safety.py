"""Project policy, per-user attribution and privacy at the Ark video boundary."""

import json
import re
import sqlite3

import httpx
import pytest

from app.ark_video_safety import resolve_source
from app.database import Database
from app.security import ApiPrincipal
from conftest import ADMIN_HEADERS, UNRESTRICTED_KEY, create_key, create_project
from test_admin_auth import INITIAL_PASSWORD, bootstrap, change_initial_password, login
from test_key_risk import PASSWORD as OPERATOR_TEST_PASSWORD
from test_provider_relay import provision, relay_client
from test_toc_model_requests import _configure_toc_video


TASKS = "/api/v3/contents/generations/tasks"
POLICY = "/api/internal/project/ark-video-safety"
PROJECT = "relay_project"
MODEL = "doubao-seedance-2.5"
BODY = {"model": MODEL, "content": [{"type": "text", "text": "a paper boat"}]}
USER = "userid-7f2a94bc51e8"
# Fixed mock vector to catch accidental changes to the mapping across releases.
MAPPED_USER = "7988197a101473a560fc0ae1ab33691e0126a35411b69efc7403a57f60461a93"


def headers(secret, key=None):
    result = {"Authorization": "Bearer " + secret}
    if key:
        result["Idempotency-Key"] = key
    return result


def set_policy(client, required=True, project=PROJECT):
    return client.put(POLICY, headers=ADMIN_HEADERS, json={"projectName": project, "required": required})


def record_submissions(client):
    submitted = []

    def handler(request):
        assert request.method == "POST"
        submitted.append(json.loads(request.content))
        task_id = f"mock-video-{len(submitted)}"
        return httpx.Response(200, json={"id": task_id, "task_id": task_id})

    client.app.state.provider_relay.transport = httpx.MockTransport(handler)
    return submitted


def test_old_project_migrates_to_compatible_mode_and_preserves_choice(tmp_path):
    db = Database(tmp_path / "old.db")
    with db.connect() as c:
        c.execute("CREATE TABLE projects(name TEXT PRIMARY KEY,display_name TEXT NOT NULL,"
                  "description TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        c.execute("INSERT INTO projects(name,display_name) VALUES ('old','Old project')")
    db.initialize()
    assert db.list_projects()[0]["arkVideoSafetyRequired"] is False
    with db.connect() as c:
        c.execute("UPDATE projects SET ark_video_safety_required=1 WHERE name='old'")
    db.initialize()
    db.initialize()
    assert db.list_projects()[0]["arkVideoSafetyRequired"] is True
    assert db.list_projects()[0]["displayName"] == "Old project"
    with db.connect() as c, pytest.raises(sqlite3.IntegrityError):
        c.execute("UPDATE projects SET ark_video_safety_required=2")


def test_policy_requires_business_admin_csrf_and_audited_atomic_change(tmp_path, monkeypatch):
    with relay_client(tmp_path) as client:
        body = {"projectName": PROJECT, "required": False}
        assert client.put(POLICY, json=body).status_code == 401
        create_project(client, PROJECT)
        db = client.app.state.database
        assert client.put(POLICY, json=body).status_code == 403
        assert set_policy(client, "false").status_code == 422
        assert set_policy(client, project="missing").status_code == 404
        assert client.put(POLICY, headers=ADMIN_HEADERS, json={**body, "keyId": "only-one"}).status_code == 422
        assert db.list_projects()[0]["arkVideoSafetyRequired"] is True
        for _ in range(2):
            changed = set_policy(client, False, project=PROJECT.upper())
            assert changed.json() == {"projectName": PROJECT, "arkVideoSafetyRequired": False}
        projects = client.get("/api/internal/project/list", headers=ADMIN_HEADERS).json()["projects"]
        assert projects[0]["arkVideoSafetyRequired"] is False
        with db.connect() as c:
            events = c.execute("SELECT * FROM admin_audit_logs WHERE action='project.ark_video_safety'").fetchall()
        assert len(events) == 1 and events[0]["target_id"] == PROJECT
        assert json.loads(events[0]["before_json"]) == {"arkVideoSafetyRequired": True}
        assert json.loads(events[0]["after_json"]) == {"arkVideoSafetyRequired": False}

        def failed_audit(**kwargs):
            raise RuntimeError("simulated audit failure")

        monkeypatch.setattr(db, "write_admin_audit", failed_audit)
        with pytest.raises(RuntimeError, match="simulated audit failure"):
            set_policy(client, True)
        assert db.list_projects()[0]["arkVideoSafetyRequired"] is False


def test_new_project_defaults_and_existing_choice_survive_restart_and_key_issuance(tmp_path):
    with relay_client(tmp_path, toc_shared_project_name="Personal") as client:
        create_project(client, "personal")
        create_project(client, PROJECT)
        projects = client.get("/api/internal/project/list", headers=ADMIN_HEADERS).json()["projects"]
        assert {p["name"]: p["arkVideoSafetyRequired"] for p in projects} == {"personal": False, PROJECT: True}
        assert set_policy(client, False).status_code == 200
    with relay_client(tmp_path, toc_shared_project_name="Personal") as client:
        _, secret = create_key(client, PROJECT, "additional-key")
        me = client.get("/api/auth/me", headers=headers(secret))
        assert me.status_code == 200 and "arkVideoSafetyRequired" not in me.json()


def test_super_admin_cannot_change_video_policy(tmp_path):
    with relay_client(tmp_path) as client:
        bootstrap(client.app)
        owner = change_initial_password(client, login(client, "owner", INITIAL_PASSWORD))
        response = client.put(POLICY, headers={"X-CSRF-Token": owner["csrfToken"]},
                              json={"projectName": PROJECT, "required": True})
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "super_admin_security_only"


def test_project_enforcement_covers_every_key_and_idempotency_includes_identifier(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")
        _, other, _ = provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored",
                                project_name="other")
        submitted = record_submissions(client)
        assert set_policy(client, False, project="other").status_code == 200
        _, sibling = create_key(client, PROJECT, "new-key")
        assert client.post(TASKS, json=BODY).status_code == 401
        for secret in (key, sibling):
            me = client.get("/api/auth/me", headers=headers(secret)).json()
            assert me["arkVideoSafetyRequired"] is True
            rejected = client.post(TASKS, headers=headers(secret, "first"), json=BODY)
            assert rejected.status_code == 422
            error = rejected.json()["error"]
            assert error["code"] == "safety_identifier_required" and error["param"] == "safety_identifier"
            assert "请求体顶层补充 safety_identifier" in error["message"]
            assert "平台管理员" in error["message"] and "本次未创建视频任务" in error["message"]
        assert not submitted
        with client.app.state.database.connect() as c:
            assert c.execute("SELECT COUNT(*) FROM inference_tasks").fetchone()[0] == 0
        first = {**BODY, "safety_identifier": USER}
        second = {**BODY, "safety_identifier": "U_" + "a" * 62}
        created = client.post(TASKS, headers=headers(key, "first"), json=first)
        assert created.status_code == 200 and set(created.json()) == {"id"}
        replay = client.post(TASKS, headers=headers(key, "first"), json=first)
        assert replay.json() == created.json()
        conflict = client.post(TASKS, headers=headers(key, "first"), json=second)
        assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "idempotency_key_conflict"
        assert client.post(TASKS, headers=headers(sibling, "first"), json=first).status_code == 200
        assert client.post(TASKS, headers=headers(key, "second"), json=second).status_code == 200
        assert [item["safety_identifier"] for item in submitted[:2]] == [MAPPED_USER, MAPPED_USER]
        assert submitted[2]["safety_identifier"] not in {MAPPED_USER, second["safety_identifier"]}
        assert client.post(TASKS, headers=headers(other), json=first).status_code == 200
        assert submitted[-1]["safety_identifier"] != MAPPED_USER
        logs = client.get("/api/internal/call-logs", headers=ADMIN_HEADERS, params={"projectName": PROJECT})
        sources = [item["requestParams"]["arkVideoSource"] for item in logs.json()["items"]
                   if "arkVideoSource" in item["requestParams"]]
        assert len(sources) == 3 and sources[1] == sources[2] and sources[0] != sources[1]
        assert sources[1]["kind"] == "end_user" and re.fullmatch(r"av_[a-f0-9]{16}", sources[1]["fingerprint"])
        filtered = client.get("/api/internal/call-logs", headers=ADMIN_HEADERS,
                              params={"search": sources[1]["fingerprint"]})
        assert filtered.json()["total"] == 2
        assert client.post(TASKS, headers=headers(other), json=BODY).status_code == 200
        assert set_policy(client, False).status_code == 200
        assert client.post(TASKS, headers=headers(key), json=BODY).status_code == 200
        assert submitted[-1]["safety_identifier"] != submitted[-2]["safety_identifier"]
        with client.app.state.database.connect() as c:
            assert all(USER not in sql and MAPPED_USER not in sql and second["safety_identifier"] not in sql
                       for sql in c.iterdump())


def test_malformed_identifier_is_never_coerced_logged_or_replaced(mock_video_grant, tmp_path):
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")
        submitted = record_submissions(client)
        for value in (None, True, 5, [], {}, "", "  ", "---", "a" * 65, "前缀", USER + " ", "\n" + USER,
                      "x/y", "user@example.test", "13800000000", "id-13800000000", "86-138-0000-0000",
                      "id_138_0000_0000", "sk-mock-key", secret):
            rejected = client.post(TASKS, headers=headers(secret), json={**BODY, "safety_identifier": value})
            assert rejected.status_code == 422
            error = rejected.json()["error"]
            assert error["code"] == "safety_identifier_invalid" and error["param"] == "safety_identifier"
            assert "重新提交" in error["message"] and "本次未创建视频任务" in error["message"]
            if value == "a" * 65:
                assert "64 个字符" in error["message"] and "不要自行截短" in error["message"]
            elif value in ("user@example.test", "13800000000", secret):
                assert "勿填写" in error["message"]
            elif value == "x/y":
                assert "特殊字符" in error["message"]
            elif not value:
                assert "非空字符串" in error["message"]
            if isinstance(value, str) and len(value) > 5:
                assert value not in rejected.text
        set_policy(client)
        missing = client.post(TASKS, headers=headers(secret), json=BODY)
        assert missing.status_code == 422 and not submitted
        # A rejected request must leave the key's one-per-second budget available.
        assert client.post(TASKS, headers=headers(secret), json={**BODY, "safety_identifier": "Z"}).status_code == 200
        with client.app.state.database.connect() as c:
            dump = "\n".join(c.iterdump())
            assert secret not in dump and "13800000000" not in dump and "user@example.test" not in dump
            assert c.execute("SELECT COUNT(*) FROM inference_tasks").fetchone()[0] == 1


def test_compatible_mode_separates_unassigned_keys_and_keeps_group_replays_stable(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        _, secret, _ = provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")
        assert set_policy(client, False).status_code == 200
        _, unassigned = create_key(client, PROJECT, "old-key")
        submitted = record_submissions(client)
        secrets = [secret, unassigned]
        for i, ref in enumerate(("C-GROUP1", "C-GROUP1", "C-GROUP2")):
            response = client.post("/api/internal/apikey/create", headers=ADMIN_HEADERS,
                                   json={**UNRESTRICTED_KEY, "projectName": PROJECT, "name": f"app-{i}", "customerRef": ref})
            secrets.append(response.json()["secret"])
        for token in secrets:
            assert client.post(TASKS, headers=headers(token, "order"), json=BODY).status_code == 200
        values = [item["safety_identifier"] for item in submitted]
        assert all(re.fullmatch(r"[a-f0-9]{64}", value) for value in values)
        assert values[0] != values[1] and values[2] == values[3] and len(set(values)) == 4
        assert client.post(TASKS, headers=headers(unassigned, "another-order"), json=BODY).status_code == 200
        assert submitted[-1]["safety_identifier"] == values[1]
        with client.app.state.database.connect() as c:
            c.execute("UPDATE api_keys SET customer_ref='C-GROUP1' WHERE name='old-key'")
            assert not any(value in line for line in c.iterdump() for value in values)
        # Metadata changes do not change the hash of an existing client request.
        assert client.post(TASKS, headers=headers(unassigned, "order"), json=BODY).status_code == 200
        assert len(submitted) == 6
        for token in secrets[2:]:
            assert client.post(TASKS, headers=headers(token), json={**BODY, "safety_identifier": USER}).status_code == 200
        scoped = [item["safety_identifier"] for item in submitted[6:]]
        assert scoped[0] == scoped[1] and scoped[0] != scoped[2]
        assert not set(scoped).intersection([*values, MAPPED_USER])
        provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored",
                  project_name="other")
        assert set_policy(client, False, project="other").status_code == 200
        other = client.post("/api/internal/apikey/create", headers=ADMIN_HEADERS,
                            json={**UNRESTRICTED_KEY, "projectName": "other", "name": "same-code", "customerRef": "C-GROUP1"})
        for body, previous in [(BODY, values[2]), ({**BODY, "safety_identifier": USER}, scoped[0])]:
            assert client.post(TASKS, headers=headers(other.json()["secret"]), json=body).status_code == 200
            assert submitted[-1]["safety_identifier"] != previous


def test_secret_rotation_preserves_fallback_and_end_user_identity(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        key_id, original, _ = provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")
        assert set_policy(client, False).status_code == 200
        submitted = record_submissions(client)
        bodies = (BODY, {**BODY, "safety_identifier": USER})
        for payload in bodies:
            assert client.post(TASKS, headers=headers(original), json=payload).status_code == 200
        rotated = client.post(
            f"/api/internal/apikey/{key_id}/rotate", headers=ADMIN_HEADERS,
            json={"revision": 0, "currentPassword": OPERATOR_TEST_PASSWORD},
        )
        assert rotated.status_code == 200
        assert client.post(TASKS, headers=headers(original), json=BODY).status_code == 401
        for payload in bodies:
            assert client.post(TASKS, headers=headers(rotated.json()["secret"]), json=payload).status_code == 200
        values = [item["safety_identifier"] for item in submitted]
        assert len(values) == 4 and values[:2] == values[2:] and values[0] != values[1]


def test_personal_identifier_cannot_split_one_account_or_override_validation(historical_video_wallet, tmp_path):
    with relay_client(tmp_path, toc_shared_project_name="toc_shared", toc_public_base_url="https://api.example.test",
                      toc_cookie_secure=False) as client:
        _, first, _, second = _configure_toc_video(client)
        submitted = record_submissions(client)
        body = {**BODY, "duration": 4, "resolution": "720p"}
        for index, (token, fields) in enumerate((
            (first, {}), (first, {"safety_identifier": USER}), (second, {"safety_identifier": "different-user"}),
        )):
            response = client.post(TASKS, headers=headers(token, f"job-{index}"), json={**body, **fields})
            assert response.status_code == 200
        invalid = client.post(TASKS, headers=headers(first, "bad"), json={**body, "safety_identifier": ""})
        assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "safety_identifier_invalid"
        changed = client.post(TASKS, headers=headers(first, "job-1"), json={**body, "safety_identifier": "another"})
        assert changed.status_code == 409
        expected = resolve_source(ApiPrincipal("k", "toc_shared", toc_account_id="toc-request-account"), {})
        assert [item["safety_identifier"] for item in submitted] == [expected.identifier] * 3
        with client.app.state.database.connect() as db:
            sources = db.execute("SELECT source_kind,source_hash FROM ark_video_task_sources").fetchall()
            assert len(sources) == 3 and {s["source_kind"] for s in sources} == {"account"}
            assert len({s["source_hash"] for s in sources}) == 1
            assert all(USER not in line and expected.identifier not in line for line in db.iterdump())


def test_personal_account_fallback_spans_keys_and_rejection_precedes_wallet(historical_video_wallet, tmp_path):
    with relay_client(tmp_path, toc_shared_project_name="toc_shared", toc_public_base_url="https://api.example.test",
                      toc_cookie_secure=False) as client:
        _, first, _, second = _configure_toc_video(client)
        submitted = record_submissions(client)
        body = {**BODY, "duration": 4, "resolution": "720p"}
        for token in (first, second):
            assert client.post(TASKS, headers=headers(token, "personal"), json=body).status_code == 200
        value = submitted[0]["safety_identifier"]
        assert value == submitted[1]["safety_identifier"]
        assert value == resolve_source(ApiPrincipal("k", "toc_shared", toc_account_id="toc-request-account"), {}).identifier
        assert value != resolve_source(ApiPrincipal("k", "toc_shared", toc_account_id="another-account"), {}).identifier
        assert set_policy(client, project="toc_shared").status_code == 200
        assert client.post(TASKS, headers=headers(first, "bad"), json=body).status_code == 422
        with client.app.state.database.connect() as c:
            assert c.execute("SELECT COUNT(*) FROM toc_usage_reservations").fetchone()[0] == 2
        assert len(submitted) == 2


@pytest.mark.parametrize("provider,alias", [("byteplus_modelark", "dreamina-seedance-2.5"), ("minimax", "minimax-h3")])
def test_other_providers_neither_require_nor_receive_identifier(mock_video_grant, tmp_path, provider, alias):
    with relay_client(tmp_path) as client:
        _, secret, _ = provision(client, provider=provider, alias=alias, upstream_model="ignored")
        assert set_policy(client).status_code == 200
        submitted = record_submissions(client)
        body = {**BODY, "model": alias}
        rejected = client.post(TASKS, headers=headers(secret), json={**body, "safety_identifier": USER})
        assert rejected.status_code == 422 and rejected.json()["error"]["code"] == "video_parameter_unsupported"
        assert "移除该字段" in rejected.json()["error"]["message"]
        assert not submitted
        created = client.post(TASKS, headers=headers(secret), json=body)
        assert created.status_code == 200, created.text
        assert len(submitted) == 1 and "safety_identifier" not in submitted[0]


def test_safe_connection_failover_preserves_user_and_query_does_not_expose_it(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        _, secret, first = provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name=PROJECT, name="backup", provider="volcengine_ark",
                                      config={}, secret="mock-secondary-credential", actor_id="admin")
        relay.set_model_channel_group(PROJECT, MODEL, [
            {"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1},
        ], True, 1, "admin")
        assert set_policy(client).status_code == 200
        calls = []

        def handler(request):
            if request.method == "GET":
                assert not request.content and not request.url.query
                return httpx.Response(200, json={
                    "status": "failed", "usage": {"safety_identifier": MAPPED_USER},
                    "error": {"message": f"rejected {MAPPED_USER}", "code": f"denied_{MAPPED_USER}"},
                })
            calls.append(json.loads(request.content)["safety_identifier"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated connection failure", request=request)
            return httpx.Response(200, json={"id": "mock-retry"})

        relay.transport = httpx.MockTransport(handler)
        response = client.post(TASKS, headers=headers(secret, "retry"), json={**BODY, "safety_identifier": USER})
        assert response.status_code == 200 and calls == [MAPPED_USER, MAPPED_USER]
        result = client.get(TASKS + "/" + response.json()["id"], headers=headers(secret))
        assert result.json()["status"] == "failed" and MAPPED_USER not in result.text
        assert result.json()["error"]["code"] == "video_generation_failed"
        with relay.database.connect() as c:
            task = c.execute("SELECT error_code,error_message FROM inference_tasks WHERE id=?",
                             (response.json()["id"],)).fetchone()
            assert tuple(task) == ("provider_task_failed", "视频生成失败")
            assert not any(USER in line or MAPPED_USER in line for line in c.iterdump())


def test_only_explicit_user_rate_limits_are_isolated_from_channel_health(mock_video_grant, tmp_path):
    with relay_client(tmp_path, model_channel_failure_threshold=1) as client:
        _, secret, _ = provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")
        calls = []

        def handler(request):
            identifier = json.loads(request.content)["safety_identifier"]
            calls.append(identifier)
            if identifier == MAPPED_USER:
                return httpx.Response(429, json={"error": {"param": "safety_identifier", "message": identifier}})
            if len(calls) == 2:
                return httpx.Response(200, json={"id": "mock-success"})
            return httpx.Response(429, json={"error": {"message": f"rate limit for {identifier}"}})

        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(handler)

        def submit(identifier):
            return client.post(TASKS, headers=headers(secret), json={**BODY, "safety_identifier": identifier})

        limited = submit(USER)
        assert limited.status_code == 429 and limited.json()["error"]["code"] == "safety_identifier_rate_limited"
        assert "保留原脱敏 ID" in limited.json()["error"]["message"] and "稍后再试" in limited.json()["error"]["message"]
        assert limited.headers["X-Account-Risk"] == "warning"
        assert submit(USER).headers["X-Account-Risk"] == "warning"
        blocked = submit(USER)
        assert blocked.status_code == 429 and blocked.json()["error"]["code"] == "account_risk_limited"
        assert blocked.headers["X-Account-Risk"] == "limited"
        assert calls.pop() == MAPPED_USER
        assert MAPPED_USER not in limited.text and submit("user-B").status_code == 200
        generic = submit("user-C")
        assert generic.status_code == 429 and calls[-1] not in generic.text
        assert submit("user-B").status_code == 503
        assert len(calls) == len(set(calls)) == 3
        with relay.database.connect() as c:
            assert not any(identifier in line for line in c.iterdump() for identifier in calls)
