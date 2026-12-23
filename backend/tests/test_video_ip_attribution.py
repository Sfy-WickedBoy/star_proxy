"""Domestic Ark video attribution with no additional client credential."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import ADMIN_HEADERS, create_key, create_project
from test_admin_auth import INITIAL_PASSWORD, bootstrap, change_initial_password, login
from test_ark_video_safety import BODY, PROJECT, TASKS, headers, record_submissions, set_policy
from test_key_risk import PASSWORD
from test_provider_relay import provision, relay_client
from test_toc_model_requests import _configure_toc_video


TRACE = "/api/internal/video-attribution"
MODEL = "doubao-seedance-2.0"
NETWORKS = ["192.0.2.0/24", "2001:db8::/64"]
FIRST = "192.0.2.1"
SECOND = "192.0.2.2"
LABELS = [{"ip": FIRST, "label": "ART-1"}, {"ip": SECOND, "label": "ART-2"}]


def access(key):
    return f"/api/internal/apikey/{key}/access"


def set_ips(admin, key, networks=NETWORKS, labels=None, **overrides):
    revision = admin.get(access(key), headers=ADMIN_HEADERS).json()["revision"]
    change = {"revision": revision, "allowedIps": networks, "expiresAt": None, "currentPassword": PASSWORD}
    if labels is not None:
        change["videoIpLabels"] = labels
    return admin.put(access(key), headers=ADMIN_HEADERS, json={**change, **overrides})


def trace(admin, value):
    result = admin.post(TRACE, headers=ADMIN_HEADERS, json={"value": value})
    assert result.status_code == 200
    return result.json()["items"]


@contextmanager
def shared_key(tmp_path, *, labels=LABELS, **settings):
    with relay_client(tmp_path, trusted_proxy_cidrs="10.1.2.3", **settings) as admin, closing(
        TestClient(admin.app, client=("10.1.2.3", 8000))
    ) as gateway:
        key, secret, _ = provision(admin, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")
        assert set_policy(admin, False).status_code == 422
        assert set_ips(admin, key, labels=labels).status_code == 200
        yield admin, gateway, key, secret


def submit(gateway, token, ip, attempt, **fields):
    if attempt not in {"missing", "required"}:
        fields.setdefault("safety_identifier", "user-2" if ip == SECOND else "user-1")
    return gateway.post(TASKS, headers={**headers(token, attempt), "X-Real-IP": ip},
                        json={**BODY, "model": MODEL, **fields})


def test_new_enterprise_requires_distinct_user_identifiers_even_on_one_allowed_ip(mock_video_grant, tmp_path):
    with relay_client(tmp_path, trusted_proxy_cidrs="10.1.2.3") as admin, closing(
        TestClient(admin.app, client=("10.1.2.3", 8000))
    ) as gateway:
        key, secret, _ = provision(admin, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")
        assert set_ips(admin, key).json()["arkVideoSafetyRequired"] is True
        requests = record_submissions(admin)
        assert submit(gateway, secret, "198.51.100.1", "blocked", safety_identifier="artist_1").status_code == 403
        missing = submit(gateway, secret, FIRST, "missing")
        assert missing.status_code == 422 and missing.json()["error"]["code"] == "safety_identifier_required"
        assert not requests
        for i, user in enumerate(("artist_1", "artist_2", "artist_1")):
            task = submit(gateway, secret, FIRST, f"job-{i}", safety_identifier=user)
            assert task.status_code == 200
            assert trace(admin, task.json()["id"])[0]["kind"] == "end_user"
        first, second, repeated = [item["safety_identifier"] for item in requests]
        assert first == repeated and first != second


def test_explicit_user_precedes_ip_even_before_enforcement(mock_video_grant, tmp_path):
    with shared_key(tmp_path) as (admin, gateway, _, secret):
        submitted = record_submissions(admin)
        assert submit(gateway, secret, "198.51.100.1", "blocked", safety_identifier="artist_1").status_code == 403
        invalid = submit(gateway, secret, FIRST, "bad", safety_identifier="")
        assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "safety_identifier_invalid"
        assert not submitted
        _, sibling = create_key(admin, PROJECT, "another-server")
        tasks = []
        for index, (token, ip, user) in enumerate((
            (secret, FIRST, "artist_1"), (secret, FIRST, "artist_2"),
            (secret, FIRST, "artist_1"), (sibling, SECOND, "artist_1"),
        )):
            response = submit(gateway, token, ip, f"job-{index}", safety_identifier=user)
            assert response.status_code == 200
            entry = trace(admin, response.json()["id"])[0]
            assert entry["kind"] == "end_user" and entry["sourceIp"] is None and entry["ipLabel"] is None
            tasks.append(entry)
        first, other, repeated, another_key = [item["safety_identifier"] for item in submitted]
        assert first == repeated == another_key and first != other
        assert len({task["fingerprint"] for task in tasks}) == 2
        assert {r["taskId"] for r in trace(admin, first)} == {tasks[i]["taskId"] for i in (0, 2, 3)}
        assert submit(gateway, secret, FIRST, "job-0", safety_identifier="artist_2").status_code == 409
        assert set_policy(admin).status_code == 200
        assert submit(gateway, secret, FIRST, "missing").status_code == 422
        assert submit(gateway, secret, FIRST, "after", safety_identifier="artist_1").status_code == 200
        assert len(submitted) == 5 and submitted[-1]["safety_identifier"] == first
        with admin.app.state.database.connect() as db:
            assert all("artist_1" not in line and first not in line for line in db.iterdump())


def test_shared_key_exact_ip_and_history_with_client_identity(mock_video_grant, tmp_path):
    with shared_key(tmp_path) as (admin, gateway, key, secret):
        requests = record_submissions(admin)
        me = gateway.get("/api/auth/me", headers={**headers(secret), "X-Real-IP": FIRST})
        assert me.json() == {"authenticated": True, "apiKeyId": key, "videoAccess": True, "arkVideoSafetyRequired": True}
        first = submit(gateway, secret, FIRST, "a")
        assert first.status_code == 200 and set(first.json()) == {"id"}
        task = first.json()["id"]
        assert submit(gateway, secret, SECOND, "b").status_code == 403
        assert submit(gateway, secret, SECOND, "b", safety_identifier="artist_1").status_code == 403
        assert submit(gateway, secret, "2001:db8::3", "d").status_code == 403
        other, other_secret = create_key(admin, PROJECT, "second")
        assert set_ips(admin, other, labels=LABELS).status_code == 200
        second = submit(gateway, other_secret, SECOND, "b").json()["id"]
        third = submit(gateway, secret, "::ffff:192.0.2.1", "c").json()["id"]
        ipv6, ipv6_secret = create_key(admin, PROJECT, "ipv6")
        assert set_ips(admin, ipv6).status_code == 200
        fourth = submit(gateway, ipv6_secret, "2001:0db8:0:0::3", "d").json()["id"]
        requests_fifth = submit(gateway, ipv6_secret, "2001:db8::3", "e").json()["id"]
        ids = [r["safety_identifier"] for r in requests]
        assert len(ids) == 5 and ids[0] == ids[2] and ids[3] == ids[4] and len(set(ids)) == 2
        assert not any(v in str(requests) for v in (FIRST, SECOND, "ART-1", "2001:db8"))
        entry = trace(admin, task)[0]
        assert (entry["kind"], entry["sourceIp"], entry["ipLabel"]) == ("end_user", None, None)
        assert trace(admin, first.headers["x-request-id"]) == [entry]
        assert {item["taskId"] for item in trace(admin, ids[0])} == {task, third, fourth, requests_fifth}
        assert {item["taskId"] for item in trace(admin, entry["fingerprint"])} == {task, third, fourth, requests_fifth}
        assert trace(admin, second)[0]["ipLabel"] is None
        assert trace(admin, fourth)[0]["sourceIp"] is None
        assert trace(admin, fourth)[0]["ipLabel"] is None
        assert not trace(admin, "vid_" + "0" * 32)
        assert set_ips(admin, key, labels=[{"ip": FIRST, "label": "NEW-7"}]).status_code == 200
        after = submit(gateway, secret, FIRST, "new").json()["id"]
        assert trace(admin, after)[0]["ipLabel"] is None and requests[-1]["safety_identifier"] == ids[0]
        assert trace(admin, task) == [entry]
        db = admin.app.state.database
        db.initialize()
        db.initialize()
        with db.connect() as connection:
            assert not connection.execute("PRAGMA foreign_key_check").fetchall()
            assert not any(value in sql for sql in connection.iterdump() for value in ids)
            connection.execute("DELETE FROM request_logs")
        assert trace(admin, task) == [entry] and not trace(admin, first.headers["x-request-id"])
        admin.app.state.provider_relay.transport = httpx.MockTransport(
            lambda _: httpx.Response(200, json={"status": "running"}))
        assert gateway.get(TASKS + "/" + task, headers={**headers(secret), "X-Real-IP": SECOND}).status_code == 403
        public = gateway.get(TASKS + "/" + task, headers={**headers(secret), "X-Real-IP": FIRST})
        assert public.status_code == 200
        assert not any(v in public.text for v in (FIRST, "ART-1", ids[0], entry["fingerprint"], "sourceIp"))


def test_replay_and_rotation_preserve_original_ip_and_scope(mock_video_grant, tmp_path):
    with shared_key(tmp_path) as (admin, gateway, key, secret):
        requests = record_submissions(admin)
        first = submit(gateway, secret, FIRST, "same")
        assert submit(gateway, secret, SECOND, "same").status_code == 403
        replay = submit(gateway, secret, FIRST, "same")
        assert first.json() == replay.json() and len(requests) == 1
        assert submit(gateway, secret, FIRST, "same", duration=4).status_code == 409
        assert trace(admin, replay.headers["x-request-id"])[0]["sourceIp"] is None
        logs = admin.get("/api/internal/call-logs", headers=ADMIN_HEADERS,
                         params={"search": replay.headers["x-request-id"]}).json()["items"]
        assert logs[0]["sourceIp"] == FIRST and logs[0]["requestParams"]["videoTaskReplay"] is True
        original_id = requests[0]["safety_identifier"]
        other, other_secret = create_key(admin, PROJECT, "another-key")
        assert set_ips(admin, other).status_code == 200
        assert submit(gateway, other_secret, FIRST, "same").status_code == 200
        assert requests[-1]["safety_identifier"] == original_id
        rotated = admin.post(f"/api/internal/apikey/{key}/rotate", headers=ADMIN_HEADERS,
                             json={"revision": 1, "currentPassword": PASSWORD})
        assert rotated.status_code == 200 and rotated.json()["videoIpLabels"] == LABELS
        assert submit(gateway, secret, FIRST, "expired").status_code == 401
        submitted = submit(gateway, rotated.json()["secret"], FIRST, "new")
        assert submitted.status_code == 200 and requests[-1]["safety_identifier"] == original_id
        assert trace(admin, submitted.json()["id"])[0]["ipLabel"] is None


def test_concurrent_requests_cannot_swap_source_on_one_key(mock_video_grant, tmp_path, monkeypatch):
    with shared_key(tmp_path) as (admin, first_client, _, secret), closing(
        TestClient(admin.app, client=("10.1.2.3", 8001))
    ) as second_client:
        relay = admin.app.state.provider_relay
        bind = relay.database.bind_api_key_ip
        barrier = threading.Barrier(2)

        def overlap(*args):
            barrier.wait(timeout=10)
            return bind(*args)

        monkeypatch.setattr(relay.database, "bind_api_key_ip", overlap)
        submitted = record_submissions(admin)
        with ThreadPoolExecutor(max_workers=2) as workers:
            a = workers.submit(submit, first_client, secret, FIRST, "separate-a")
            b = workers.submit(submit, second_client, secret, SECOND, "separate-b")
            first, second = a.result(timeout=20), b.result(timeout=20)
            assert sorted([first.status_code, second.status_code]) == [200, 403]
            winner, loser, result, label = ((FIRST, SECOND, first, "ART-1") if first.status_code == 200
                                             else (SECOND, FIRST, second, "ART-2"))
            assert trace(admin, result.json()["id"])[0]["ipLabel"] is None
            assert submit(first_client, secret, loser, "shared").status_code == 403
            assert len(submitted) == 1
            a = workers.submit(submit, first_client, secret, winner, "shared")
            b = workers.submit(submit, second_client, secret, winner, "shared")
            left, right = a.result(timeout=20), b.result(timeout=20)
        assert left.status_code == right.status_code == 200 and left.json() == right.json()
        assert len(submitted) == 2
        created = trace(admin, left.json()["id"])[0]
        hits = trace(admin, submitted[-1]["safety_identifier"])
        assert {hit["sourceIp"] for hit in hits} == {created["sourceIp"]} and len(hits) == 2


def test_untrusted_headers_invalid_ip_unlisted_ip_and_policy_changes(mock_video_grant, tmp_path):
    with shared_key(tmp_path) as (admin, gateway, key, secret), closing(
        TestClient(admin.app, client=(SECOND, 8888))
    ) as direct:
        requests = record_submissions(admin)
        spoofed = direct.post(TASKS, headers={**headers(secret), "X-Real-IP": FIRST, "X-Forwarded-For": FIRST},
                              json={**BODY, "model": MODEL, "safety_identifier": "u1"})
        assert trace(admin, spoofed.json()["id"])[0]["sourceIp"] is None
        for ip in ("invalid", "198.51.100.1", "192.0.2.1,192.0.2.2"):
            assert submit(gateway, secret, ip, "no").status_code == 403
        assert gateway.post(TASKS, headers=headers(secret), json=BODY).status_code == 403
        assert len(requests) == 1
        assert set_policy(admin).status_code == 200
        assert submit(gateway, secret, SECOND, "required").status_code == 422
        explicit = submit(gateway, secret, SECOND, "explicit", safety_identifier="actor-7").json()["id"]
        assert trace(admin, explicit)[0]["kind"] == "end_user"
        assert set_policy(admin, False).status_code == 422
        assert set_ips(admin, key, networks=[], confirmUnrestricted=True).json()["videoIpLabels"] == []
        assert submit(gateway, secret, FIRST, "fallback").status_code == 403
        original = submit(gateway, secret, SECOND, "fallback").json()["id"]
        assert submit(gateway, secret, SECOND, "fallback2").status_code == 200
        assert trace(admin, original)[0]["kind"] == "end_user"
        assert requests[-1]["safety_identifier"] == requests[-2]["safety_identifier"]


def test_upstream_limit_points_to_user_by_request_or_report(mock_video_grant, tmp_path):
    with shared_key(tmp_path, model_channel_failure_threshold=1) as (admin, gateway, _, secret):
        reported = []

        def provider(request):
            identifier = json.loads(request.content)["safety_identifier"]
            if not reported:
                reported.append(identifier)
                return httpx.Response(429, json={"error": {"param": "safety_identifier", "message": identifier}})
            return httpx.Response(200, json={"id": "mock-allowed"})

        admin.app.state.provider_relay.transport = httpx.MockTransport(provider)
        denied = submit(gateway, secret, FIRST, "limited")
        assert denied.status_code == 429 and denied.json()["error"]["code"] == "safety_identifier_rate_limited"
        assert not any(value in denied.text for value in (reported[0], FIRST, "ART-1"))
        assert submit(gateway, secret, SECOND, "ok").status_code == 403
        other, token = create_key(admin, PROJECT, "second")
        assert set_ips(admin, other).status_code == 200
        assert submit(gateway, token, SECOND, "ok").status_code == 200
        hits = trace(admin, reported[0])
        assert len(hits) == 1 and hits[0]["sourceIp"] is None
        assert trace(admin, denied.headers["x-request-id"]) == trace(admin, hits[0]["fingerprint"]) == hits
        assert reported[0] not in str(hits)


def test_label_policy_validation_admin_only_and_history(mock_video_grant, tmp_path):
    with shared_key(tmp_path) as (admin, gateway, key, secret):
        record_submissions(admin)
        task = submit(gateway, secret, FIRST, "old").json()["id"]
        for labels in ([{"ip": "198.51.100.1", "label": "A"}], [{"ip": "not-ip", "label": "B"}],
                       [{"ip": FIRST, "label": "13800000000"}], [{"ip": FIRST, "label": secret}],
                       [LABELS[0], {"ip": "::ffff:192.0.2.1", "label": "DUPLICATE"}]):
            response = set_ips(admin, key, labels=labels)
            assert response.status_code == 422 and secret not in response.text
        assert set_ips(admin, key, labels=[], revision=0).status_code == 409
        assert set_ips(admin, key, labels=[], currentPassword="wrong").status_code == 401
        assert admin.get(access(key), headers=ADMIN_HEADERS).json()["videoIpLabels"] == LABELS
        assert set_ips(admin, key, networks=[SECOND]).json()["videoIpLabels"] == [LABELS[1]]
        assert trace(admin, task)[0]["ipLabel"] is None
        assert admin.post(TRACE, json={"value": task}).status_code == 403
        assert admin.post(TRACE, headers=ADMIN_HEADERS, json={"value": secret}).status_code == 422
        admin.cookies.clear()
        assert admin.post(TRACE, headers=headers(secret), json={"value": task}).status_code == 401
    with relay_client(tmp_path / "owner") as client:
        bootstrap(client.app)
        owner = change_initial_password(client, login(client, "owner", INITIAL_PASSWORD))
        csrf = {"X-CSRF-Token": owner["csrfToken"]}
        assert client.post(TRACE, headers=csrf, json={"value": task}).status_code == 403


@pytest.mark.parametrize("required,fields", [
    (False, {}), (False, {"safety_identifier": "artist_1"}), (True, {"safety_identifier": "artist_1"}),
])
def test_change_to_allowlist_during_media_probe_rolls_back_task_and_capacity(mock_video_grant, tmp_path, monkeypatch, required, fields):
    with shared_key(tmp_path) as (admin, gateway, key, secret):
        assert set_policy(admin, required).status_code == (200 if required else 422)
        requests = record_submissions(admin)
        relay = admin.app.state.provider_relay
        with relay.database.connect() as c:
            c.execute("UPDATE provider_channels SET max_concurrency=1 WHERE project_name=?", (PROJECT,))

        def revoke(*_):
            with relay.database.connect() as c:
                c.execute("UPDATE api_key_access SET operator_networks=? WHERE key_id=?", (SECOND, key))
            return {}, False

        monkeypatch.setattr(relay, "_measure_video_input_metrics", revoke)
        assert submit(gateway, secret, FIRST, "race", **fields).status_code == 403
        assert not requests
        with relay.database.connect() as c:
            assert not c.execute("SELECT 1 FROM inference_tasks").fetchone()
            assert not c.execute("SELECT 1 FROM ark_video_task_sources").fetchone()
        assert submit(gateway, secret, SECOND, "next", **fields).status_code == 403
        rotated = admin.post(f"/api/internal/apikey/{key}/rotate", headers=ADMIN_HEADERS,
                             json={"revision": 1, "currentPassword": PASSWORD})
        assert submit(gateway, rotated.json()["secret"], SECOND, "next", **fields).status_code == 200
        assert len(requests) == 1


def test_personal_and_overseas_channels_have_no_video_ip_attribution(historical_video_wallet, tmp_path):
    with relay_client(tmp_path, toc_shared_project_name="toc_shared", toc_public_base_url="https://api.example.test",
                      toc_cookie_secure=False) as admin, closing(TestClient(admin.app, client=(FIRST, 8080))) as direct:
        personal, personal_token, _, _ = _configure_toc_video(admin)
        assert set_ips(admin, personal, labels=LABELS).status_code == 422
        assert "videoIpLabels" not in set_ips(admin, personal).json()
        key, token, _ = provision(admin, provider="byteplus_modelark", alias="dreamina-seedance-2.0", upstream_model="ignored")
        assert set_ips(admin, key, labels=LABELS).status_code == 200
        requests = record_submissions(admin)
        result = submit(direct, token, FIRST, "overseas", model="dreamina-seedance-2.0")
        assert result.status_code == 200 and "safety_identifier" not in requests[0]
        assert trace(admin, result.json()["id"])[0]["kind"] is None
        personal_result = submit(direct, personal_token, FIRST, "personal", model=BODY["model"], duration=4, resolution="720p")
        assert personal_result.status_code == 200
        assert trace(admin, personal_result.json()["id"])[0]["kind"] == "account"


def test_existing_allowlist_migration_and_reassignment_are_safe(mock_video_grant, tmp_path):
    with shared_key(tmp_path, labels=None) as (admin, gateway, key, secret):
        db = admin.app.state.database
        requests = record_submissions(admin)
        original = submit(gateway, secret, FIRST, "before").json()["id"]
        # Existing installation with business Key, allowlist and tasks but no
        # source snapshots. An old task must not inherit a later IP label.
        with db.connect() as connection:
            connection.execute("DROP TRIGGER clear_reassigned_video_ip_labels")
            connection.execute("DROP TABLE ark_video_task_sources")
            connection.execute("DROP TABLE ark_video_ip_labels")
        db.initialize()
        db.initialize()
        assert trace(admin, original)[0]["sourceIp"] is None
        assert submit(gateway, secret, FIRST, "before").json() == {"id": original}
        assert trace(admin, original)[0]["sourceIp"] is None
        assert admin.get(access(key), headers=ADMIN_HEADERS).json()["allowedIps"] == NETWORKS
        settings = set_ips(admin, key, labels=LABELS).json()
        task = submit(gateway, secret, FIRST, "after").json()["id"]
        assert len(requests) == 2 and requests[0]["safety_identifier"] == requests[1]["safety_identifier"]
        create_project(admin, "next")
        assert db.bind_api_key_project(key, "next")
        assert set_ips(admin, key, labels=LABELS, revision=settings["revision"]).status_code == 409
        assert admin.get(access(key), headers=ADMIN_HEADERS).json()["videoIpLabels"] == []
        assert db.disable_api_key(key) and db.delete_api_key(key) == "deleted"
        hit = trace(admin, task)[0]
        assert hit["ipLabel"] is None and hit["projectName"] == PROJECT
