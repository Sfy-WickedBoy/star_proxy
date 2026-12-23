"""End-to-end local credit drills. No real provider, SMTP or Webhook."""
import asyncio
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from types import SimpleNamespace

import httpx
import pytest

from app.billing import current_month, previous_month
from app.credit_pricing import measured_cost, quote
from app.enterprise_credit import day_start
from app.errors import ApiError
from app.key_risk import review
from app.key_risk_delivery import deliver_one
from app.security import ApiPrincipal
from scripts.platform_setup import check_enterprise_credit
from conftest import ADMIN_HEADERS, create_key, create_project
from test_billing import PASSWORD
from test_key_risk import decide, enterprise_key, get
from test_provider_relay import provision, relay_client
from test_toc_admin import setup_super_admin

ADMIN = "/api/internal/billing/credits"
VIDEO = "/api/v3/contents/generations/tasks"
IMAGE = "/v1/images/generations"
MODEL = "doubao-seedance-2.0"
STILL = "doubao-seedream-4.0"
BODY = {"model": MODEL, "content": [{"type": "text", "text": "private movie prompt"}],
        "resolution": "720p", "duration": 5, "safety_identifier": "credit_artist_17"}
PHOTO = {"safety_identifier": "test-user", "model": STILL, "prompt": "private picture prompt"}
PROJECT = "drama_prod"
SCOPE = {"projectName": PROJECT}


def policy(**values):
    return dict({"name": "测试企业", "enabled": True, "limitYuan": "10", "openingYuan": "0",
                 "dailyPlanYuan": "100", "peakTenMinutesYuan": "20", "revision": 0,
                 "scopes": [SCOPE], "currentPassword": PASSWORD}, **values)


def create(client, **changes):
    response = client.post(ADMIN, headers=ADMIN_HEADERS, json=policy(**changes))
    assert response.status_code == 201, response.text
    return ADMIN + "/" + response.json()["id"]


def account(client):
    result = client.get(ADMIN, headers=ADMIN_HEADERS)
    assert result.status_code == 200, result.text
    return result.json()["accounts"][0]


def entries(client, url, **params):
    result = client.get(url + "/entries", headers=ADMIN_HEADERS, params=params)
    assert result.status_code == 200, result.text
    return result.json()["items"]


def headers(key, idem=None):
    return {"Authorization": "Bearer " + key, **({"Idempotency-Key": idem} if idem else {})}


def setup(client, name=PROJECT):
    key, secret, channel = provision(client, project_name=name, provider="volcengine_ark", alias=MODEL,
                                     upstream_model="mock")
    for model in (STILL, "glm-5.2"):
        client.app.state.provider_relay.set_model_channel_group(
            name, model, [{"channelId": channel["id"], "weight": 1}], True, 0, "operator")
    return key, secret


@pytest.fixture
def enterprise(tmp_path):
    with relay_client(tmp_path, toc_shared_project_name="personal") as c:
        c.kid, c.token = setup(c)
        c.calls = []
        c.query = {"status": "succeeded", "usage": {"completion_tokens": 100_000}, "resolution": "720p"}
        c.output = {"data": [{"b64_json": "b2s="}]}

        def upstream(request):
            c.calls.append((request.method, request.url.path))
            if request.method == "GET":
                return httpx.Response(200, json=c.query)
            if request.method == "DELETE":
                return httpx.Response(204)
            if request.url.path.endswith(IMAGE[3:]):
                return httpx.Response(200, json=c.output)
            if request.url.path.endswith("completions"):
                return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}],
                                                "usage": {"prompt_tokens": 100, "completion_tokens": 500}})
            return httpx.Response(200, json={"id": f"mock-{len(c.calls)}"})

        c.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        yield c


def test_policy_is_opt_in_business_admin_only_and_atomic(mock_video_grant, enterprise):
    c = enterprise
    assert c.get(ADMIN, headers=ADMIN_HEADERS).json()["accounts"] == []
    assert c.post(ADMIN, json=policy()).status_code == 403
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=policy(currentPassword="wrong")).status_code == 401
    for change in ({"dailyPlanYuan": "0"}, {"peakTenMinutesYuan": "0"}, {"limitYuan": "-5"},
                   {"limitYuan": "1.0000001"}, {"name": " "}, {"limitYuan": 3}, {"enabled": 1},
                   {"scopes": []}, {"scopes": [{"projectName": "missing"}]}, {"extra": True}):
        rejected = c.post(ADMIN, headers=ADMIN_HEADERS, json=policy(**change))
        assert rejected.status_code == 422 and PASSWORD not in rejected.text
    create_project(c, "personal")
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=policy(scopes=[{"projectName": "personal"}])).status_code == 422
    url = create(c, enabled=False)
    assert c.post(VIDEO, headers=headers(c.token), json=BODY).is_success
    assert not entries(c, url)
    assert c.put(url, headers=ADMIN_HEADERS, json=policy()).status_code == 409
    assert c.put(url, headers=ADMIN_HEADERS, json=policy(revision=1, scopes=[SCOPE, SCOPE])).status_code == 409
    assert account(c)["revision"] == 1 and not account(c)["enabled"]
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=policy(name="重叠", scopes=[
        dict(SCOPE, customerRef="C-01")])).status_code == 409
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=policy()).status_code == 409
    updated = c.put(url, headers=ADMIN_HEADERS, json=policy(revision=1, openingYuan="10"))
    assert updated.is_success and updated.json()["availableYuan"] == "0.000000"
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).status_code == 402
    assert len(c.calls) == 1
    assert c.put(ADMIN + "/not-found", headers=ADMIN_HEADERS, json=policy()).status_code == 404
    assert c.get(ADMIN + "/not-found/entries", headers=ADMIN_HEADERS).status_code == 404
    with c.app.state.database.connect() as db:
        rows = db.execute("SELECT * FROM admin_audit_logs WHERE target_type='enterprise_credit'").fetchall()
        assert len(rows) == 2 and PASSWORD not in str([tuple(row) for row in rows])


def test_super_admin_and_anonymous_cannot_change_credit(tmp_path):
    with relay_client(tmp_path) as client:
        assert client.get(ADMIN).status_code == 401
        admin = setup_super_admin(client)
        assert client.get(ADMIN).status_code == 403
        assert client.post(ADMIN, json=policy(), headers={"X-CSRF-Token": admin["csrfToken"]}).status_code == 403


def test_former_personal_project_is_not_a_credit_target(enterprise):
    from test_toc_model_requests import _seed_toc_account

    c = enterprise
    create_project(c, "personal")
    create_project(c, "toc_shared")
    create_project(c, "next_company")
    _seed_toc_account(c)  # Historical personal keys after the shared project setting changed.
    available = {p["name"] for p in c.get(ADMIN, headers=ADMIN_HEADERS).json()["projects"]}
    assert {"next_company", PROJECT} <= available
    assert not available.intersection({"toc_shared", "personal"})

    former = {"projectName": "toc_shared", "customerRef": "C-01"}
    rejected = c.post(ADMIN, headers=ADMIN_HEADERS, json=policy(scopes=[former]))
    assert rejected.status_code == 422 and rejected.json()["error"]["code"] == "credit_project_invalid"
    url = create(c, scopes=[SCOPE, {"projectName": "next_company"}])
    before = account(c)
    rejected = c.put(url, headers=ADMIN_HEADERS, json=policy(revision=1, scopes=[SCOPE, {"projectName": "toc_shared"}]))
    assert rejected.status_code == 422 and account(c) == before


def test_personal_wallet_and_enterprise_credit_are_isolated_for_one_login(tmp_path):
    from test_enterprises import grant, invite
    from test_studio import studio_headers
    from test_toc_model_requests import _configure_toc_text, _successful_chat

    with relay_client(tmp_path, toc_shared_project_name="toc_shared",
                      toc_public_base_url="https://api.example.test", toc_cookie_secure=False) as c:
        state = c.app.state
        corporate, enterprise_token = setup(c)
        personal, personal_token, _, _ = _configure_toc_text(c)
        owner, email = "toc-request-account", "toc-request@example.test"
        invite(c, grant(corporate), email=email)
        rule = {"model": "glm-5.2", "unit": "request", "unitPriceYuan": "1", "reserveYuan": "1"}
        url = create(c, limitYuan="2", rules=[rule])
        state.toc_wallet.adjust(owner, "-1", source_id="reset-opening", reason="test", actor_admin_id="test-admin")
        with state.database.connect() as db:
            session = state.toc_auth._create_session_in_connection(db, owner, email, int(state.toc_auth.clock()))
        c.cookies.set("toc_session", session["sessionToken"])
        c.cookies.set("toc_csrf", session["csrfToken"])
        calls = []

        def upstream(request):
            calls.append(request.method)
            return _successful_chat(request)

        state.provider_relay.transport = httpx.MockTransport(upstream)
        chat = "/v1/chat/completions"
        studio = "/api/customer/studio" + chat
        body = {"model": "glm-5.2", "messages": [{"role": "user", "content": "hello"}]}
        for path, auth in [(chat, headers(personal_token)), (studio, studio_headers(c, personal))]:
            denied = c.post(path, headers=auth, json={"safety_identifier": "test-user", **body})
            assert denied.status_code == 402 and denied.json()["error"]["code"] == "toc_wallet_balance_insufficient"
        assert not calls and not entries(c, url)
        assert c.post(chat, headers=headers(enterprise_token), json={"safety_identifier": "test-user", **body}).is_success
        assert c.post(studio, headers=studio_headers(c, corporate), json={"safety_identifier": "test-user", **body}).is_success
        assert account(c)["unpaidYuan"] == "2.000000"
        assert state.toc_wallet.get_wallet(owner)["availableMicros"] == "0"

        state.toc_wallet.grant(owner, "1", source_id="personal-grant", reason="test", actor_admin_id="test-admin")
        denied = c.post(studio, headers=studio_headers(c, corporate), json={"safety_identifier": "test-user", **body})
        assert denied.status_code == 402 and denied.json()["error"]["code"] == "enterprise_credit_exceeded"
        assert state.toc_wallet.get_wallet(owner)["availableMicros"] == "1000000"
        assert c.post(studio, headers=studio_headers(c, personal), json={"safety_identifier": "test-user", **body}).is_success
        assert int(state.toc_wallet.get_wallet(owner)["availableMicros"]) < 1_000_000
        assert len(calls) == 3 and len(entries(c, url)) == 2
        with state.database.connect() as db:
            assert {row[0] for row in db.execute("SELECT api_key_id FROM enterprise_credit_entries")} == {corporate}
            assert {row[0] for row in db.execute("SELECT api_key_id FROM toc_usage_reservations")} == {personal}


def test_whole_project_credit_only_applies_to_business_keys_in_a_legacy_mixed_project(historical_video_wallet, enterprise):
    from test_toc_model_requests import _configure_toc_video

    c = enterprise
    _, personal_token, _, _ = _configure_toc_video(c)
    _, business_token = create_key(c, "toc_shared")
    projects = c.get(ADMIN, headers=ADMIN_HEADERS).json()["projects"]
    project = next(p for p in projects if p["name"] == "toc_shared")
    assert sum(group["count"] for group in project["keyGroups"]) == 1
    url = create(c, scopes=[{"projectName": "toc_shared"}], limitYuan="0")
    body = dict(BODY, model="doubao-seedance-2.5", duration=10)
    denied = c.post(VIDEO, headers=headers(business_token, "video"), json={"safety_identifier": "test-user", **body})
    assert denied.status_code == 402 and denied.json()["error"]["code"] == "enterprise_credit_exceeded"
    assert not c.calls
    c.query["duration"] = 8
    accepted = c.post(VIDEO, headers=headers(personal_token, "video"), json={"safety_identifier": "test-user", **body})
    assert accepted.status_code == 200
    done = c.get(VIDEO + "/" + accepted.json()["id"], headers=headers(personal_token))
    assert done.json()["status"] == "succeeded"
    assert c.app.state.toc_wallet.get_wallet("toc-request-account")["availableMicros"] == "600000"
    assert not entries(c, url) and account(c)["usedYuan"] == "0.000000"


def test_old_credit_scope_cannot_fund_new_calls_on_current_personal_project(mock_video_grant, enterprise, monkeypatch):
    c = enterprise
    url = create(c)
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).is_success
    before = account(c)
    monkeypatch.setattr(c.app.state.settings, "toc_shared_project_name", PROJECT.upper())
    assert PROJECT not in {p["name"] for p in c.get(ADMIN, headers=ADMIN_HEADERS).json()["projects"]}
    refused = c.post(VIDEO, headers=headers(c.token), json=BODY)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "invalid_project_binding"
    assert len(c.calls) == len(entries(c, url)) == 1
    assert account(c) == before
    removed = c.put(url, headers=ADMIN_HEADERS, json=policy(enabled=False, scopes=[], revision=1))
    assert removed.is_success and removed.json()["unpaidYuan"] == before["unpaidYuan"]


def test_shared_projects_new_keys_scope_and_concurrent_last_slot(mock_video_grant, enterprise):
    c = enterprise
    _, second = setup(c, "postprod")
    url = create(c, limitYuan="8.832", scopes=[dict(SCOPE, customerRef="C-BATCH"), {"projectName": "postprod"}])
    _, first = enterprise_key(c, "C-BATCH")
    gate = threading.Barrier(2)

    def submit(token):
        gate.wait(timeout=5)
        return c.post(VIDEO, headers=headers(token, "same-id"), json=BODY)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, (first, second)))
    assert sorted(r.status_code for r in results) == [200, 402]
    assert len(c.calls) == 1
    winner = (first, second)[next(i for i, r in enumerate(results) if r.is_success)]
    accepted = next(r for r in results if r.is_success).json()["id"]
    denied = next(r for r in results if r.status_code == 402).json()["error"]
    assert denied["code"] == "enterprise_credit_exceeded" and not denied["automaticRetry"]
    assert not any(value in str(denied) for value in ["测试企业", "8.832", winner])
    assert c.post(VIDEO, headers=headers(winner, "same-id"), json=BODY).json()["id"] == accepted
    assert c.post(VIDEO, headers=headers(winner, "same-id"), json={"safety_identifier": "test-user", **dict(BODY, duration=6)}).status_code == 409
    assert c.post(IMAGE, headers=headers(winner, "same-id"), json=PHOTO).status_code == 402
    assert len(entries(c, url)) == len(c.calls) == 1
    assert account(c)["reservedYuan"] == "8.832000"
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).is_success  # separate customer on shared project
    assert c.delete(VIDEO + "/" + accepted, headers=headers(winner)).status_code == 204
    assert account(c)["availableYuan"] == "8.832000"
    assert c.post(IMAGE, headers=headers(winner, "same-id"), json=PHOTO).is_success
    assert account(c)["unpaidYuan"] == "0.200000"
    assert len(get(c, rule="credit_blocked")["items"]) == 1
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM inference_tasks").fetchone()[0] == 3


def test_concurrent_reordered_video_replay_reserves_last_credit_only_once(mock_video_grant, enterprise, monkeypatch):
    c = enterprise
    url = create(c, limitYuan="8.832")
    relay = c.app.state.provider_relay
    original = relay._measure_video_input_metrics
    gate = threading.Barrier(2)

    def measure(*args):
        gate.wait(timeout=10)
        return original(*args)

    monkeypatch.setattr(relay, "_measure_video_input_metrics", measure)
    auth = headers(c.token, "same-video")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda body: c.post(VIDEO, headers=auth, json={"safety_identifier": "test-user", **body}),
                                [BODY, dict(reversed(list(BODY.items())))]))
    assert [r.status_code for r in results] == [200, 200]
    assert results[0].json()["id"] == results[1].json()["id"]
    assert c.post(VIDEO, headers=auth, json={"safety_identifier": "test-user", **dict(BODY, duration=6)}).status_code == 409
    assert len(c.calls) == len(entries(c, url)) == 1
    assert account(c)["reservedYuan"] == "8.832000"


def test_video_inflight_success_terminal_replay_and_pricing_snapshot(mock_video_grant, enterprise):
    c = enterprise
    url = create(c, openingYuan="1")
    task = c.post(VIDEO, headers=headers(c.token, "v"), json=BODY).json()["id"]
    assert account(c)["availableYuan"] == "0.168000"
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).status_code == 402
    assert c.put(url, headers=ADMIN_HEADERS, json=policy(revision=1, openingYuan="1", costBps=5000)).is_success
    for _ in range(2):
        assert c.get(VIDEO + "/" + task, headers=headers(c.token)).json()["status"] == "succeeded"
    assert c.calls[1:] == [("GET", c.calls[1][1])]
    assert account(c)["reservedYuan"] == "0.000000" and account(c)["unpaidYuan"] == "4.600000"
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).is_success
    assert account(c)["usedYuan"] == "5.700000"
    assert len(entries(c, url, state="unpaid")) == 2
    assert len(entries(c, url, offset=1, limit=1)) == 1


def test_image_sequence_cost_alert_throttle_replay_and_rearm(enterprise):
    c = enterprise
    url = create(c, limitYuan="1", dailyPlanYuan="0.6", peakTenMinutesYuan="0.2")
    body = dict(PHOTO, sequential_image_generation="auto", sequential_image_generation_options={"max_images": 4})
    assert c.post(IMAGE, headers=headers(c.token, "photo"), json={"safety_identifier": "test-user", **body}).status_code == 200
    assert c.post(IMAGE, headers=headers(c.token, "photo"), json={"safety_identifier": "test-user", **body}).is_success
    assert c.post(IMAGE, headers=headers(c.token), json={"safety_identifier": "test-user", **dict(PHOTO, sequential_image_generation="auto")}).status_code == 402
    assert len(c.calls) == 1
    # Snapshot of the upper bound includes the full batch. Only one delivered image was paid.
    assert entries(c, url)[0]["reserveYuan"] == "0.800000"
    assert account(c)["unpaidYuan"] == "0.200000"
    cases = get(c)["items"]
    assert {row["rule"] for row in cases} == {"credit_peak", "credit_daily", "credit_limit", "credit_blocked"}
    assert all(case["delivery"] == "off" for case in cases)
    assert all("private" not in str(case) and c.token not in str(case) for case in cases)
    assert get(c, rule="credit_daily")["items"][0]["severity"] == "review"
    assert c.put(url, headers=ADMIN_HEADERS, json=policy(revision=1, throttle=True,
                                                          peakTenMinutesYuan="0.1")).is_success
    limited = c.post(IMAGE, headers=headers(c.token, "retry-after-window"), json=PHOTO)
    assert limited.status_code == 429 and limited.json()["error"]["code"] == "enterprise_credit_peak_limited"
    assert len(get(c, rule="credit_peak")["items"]) == 1
    assert decide(c, get(c, rule="credit_peak")["items"][0], "resolve").status_code == 200
    with c.app.state.database.connect() as db:
        db.execute("UPDATE enterprise_credit_entries SET created_at=unixepoch()-600")
    assert c.post(IMAGE, headers=headers(c.token, "retry-after-window"), json=PHOTO).is_success
    assert len(c.calls) == 2
    assert account(c)["lastTenMinutesYuan"] == "0.200000"


def test_dropped_incident_insert_does_not_open_the_gate(enterprise):
    c = enterprise
    create(c, limitYuan="0.1")
    with c.app.state.database.connect() as db:
        db.execute("""CREATE TRIGGER break_incident BEFORE INSERT ON key_risk_incidents
                       BEGIN SELECT RAISE(ABORT,'test_failure'); END""")
    result = c.post(IMAGE, headers=headers(c.token), json=PHOTO)
    assert result.status_code == 402 and not c.calls
    assert account(c)["usedYuan"] == "0.000000"


def test_monthly_credit_stops_a_retry_loop_even_if_call_logging_fails(enterprise, monkeypatch):
    c = enterprise
    url = create(c, limitYuan="0.6", dailyPlanYuan="0.4", peakTenMinutesYuan="0.2")
    _, other = enterprise_key(c)
    with c.app.state.database.connect() as db:
        db.execute("INSERT INTO project_billing_terms(id,project_name,effective_month,enabled,discount_bps,updated_by)"
                   " VALUES ('test',?,?,1,10000,'test')", (PROJECT, current_month()))

    def broken_log(**_):
        raise sqlite3.OperationalError("simulated call log failure")

    monkeypatch.setattr(c.app.state.database, "log_api_call", broken_log)
    for index in range(12):
        # The faulty application rotates keys and invents a new idempotency key for each retry.
        result = c.post(IMAGE, headers=headers(other if index % 2 else c.token, f"attempt-{index}"), json=PHOTO)
        assert result.status_code == (200 if index < 3 else 402)
    assert len(c.calls) == len(entries(c, url)) == 3
    assert account(c)["usedYuan"] == "0.600000"
    assert c.get("/health").json()["status"] == "ok"
    summary = c.get("/api/internal/key-risks/summary", headers=ADMIN_HEADERS).json()
    assert summary["degraded"] and summary["logGaps"] == 12
    assert {case["rule"] for case in get(c)["items"]} == {
        "credit_daily", "credit_peak", "credit_limit", "credit_blocked",
    }


def test_stalled_reservation_warns_without_submitting_again_or_releasing(mock_video_grant, enterprise):
    c = enterprise
    url = create(c, limitYuan="9")
    task = c.post(VIDEO, headers=headers(c.token), json=BODY).json()["id"]
    now = int(time.time())
    service = c.app.state
    with service.database.connect() as db:
        db.execute("UPDATE enterprise_credit_entries SET created_at=?", (now - 86_400,))
    assert review(service.database, service.settings, now - 1) == 0
    assert review(service.database, service.settings, now) == 1
    assert review(service.database, service.settings, now + 1) == 0
    case, = get(c, rule="credit_stalled")["items"]
    assert case["evidence"]["requestId"] == task and case["evidence"]["amountYuan"] == "8.832000"
    assert decide(c, case, "resolve", reason="cost_verified").is_success
    assert review(service.database, service.settings, now + 700) == 0
    assert entries(c, url)[0]["state"] == "reserved"
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).status_code == 402
    assert len(c.calls) == 1
    assert c.get(VIDEO + "/" + task, headers=headers(c.token)).json()["status"] == "succeeded"
    assert account(c)["unpaidYuan"] == "4.600000" and account(c)["reservedYuan"] == "0.000000"


def test_manual_video_rate_reserves_at_least_requested_or_smart_duration(mock_video_grant, enterprise):
    c = enterprise
    rule = {"model": MODEL, "unit": "video_second", "unitPriceYuan": "2", "reserveYuan": "1"}
    url = create(c, rules=[rule])
    for duration in (-1, 6):
        assert c.post(VIDEO, headers=headers(c.token), json={"safety_identifier": "test-user", **dict(BODY, duration=duration)}).status_code == 402
    assert not c.calls
    task = c.post(VIDEO, headers=headers(c.token), json=BODY).json()["id"]
    assert entries(c, url)[0]["reserveYuan"] == "10.000000"
    c.query["duration"] = 4
    assert c.get(VIDEO + "/" + task, headers=headers(c.token)).is_success
    assert account(c)["unpaidYuan"] == "8.000000"


@pytest.mark.parametrize(("result", "review"), [("rejected", False), ("connect", False),
                                                 ("read", True), ("malformed", True)])
def test_definite_failure_releases_unknown_holds_and_audited_resolution(mock_video_grant, enterprise, result, review):
    c = enterprise
    url = create(c)

    def fail(request):
        if result == "rejected":
            return httpx.Response(400, json={"message": "rejected"})
        if result == "malformed":
            return httpx.Response(200, json={})
        error = httpx.ConnectTimeout if result == "connect" else httpx.ReadTimeout
        raise error("test", request=request)

    c.app.state.provider_relay.transport = httpx.MockTransport(fail)
    assert not c.post(VIDEO, headers=headers(c.token, "first"), json=BODY).is_success
    entry, = entries(c, url)
    assert entry["state"] == ("review" if review else "released")
    assert account(c)["reviewCount"] == int(review)
    if review:
        assert c.post(VIDEO, headers=headers(c.token), json=BODY).status_code == 402
        resolve = url + "/entries/" + entry["requestId"] + "/resolve"
        body = {"action": "no_charge", "currentPassword": PASSWORD}
        assert c.post(resolve, json=body).status_code == 403
        assert c.post(resolve, headers=ADMIN_HEADERS, json=body).json() == {"state": "released"}
        assert c.post(resolve, headers=ADMIN_HEADERS, json=body).status_code == 409
    assert account(c)["availableYuan"] == "10.000000"


def test_unknown_usage_later_cost_manual_receipt_and_overrun(mock_video_grant, enterprise):
    c = enterprise
    url = create(c)
    c.query.pop("usage")
    task = c.post(VIDEO, headers=headers(c.token), json=BODY).json()["id"]
    assert c.get(VIDEO + "/" + task, headers=headers(c.token)).is_success
    assert account(c)["reservedYuan"] == "8.832000" and account(c)["reviewCount"] == 1
    path = url + "/entries/" + task + "/resolve"
    confirm = {"action": "confirm_cost", "currentPassword": PASSWORD}
    assert c.post(path, headers=ADMIN_HEADERS, json=confirm).status_code == 422
    assert c.post(path, headers=ADMIN_HEADERS, json=dict(confirm, costYuan="4.2")).json()["state"] == "unpaid"
    assert account(c)["availableYuan"] == "5.800000"
    assert entries(c, url)[0]["canRegisterPayment"]
    paid = dict(confirm, action="external_payment")
    assert c.post(path, headers=ADMIN_HEADERS, json=paid).json()["state"] == "paid"
    assert c.post(path, headers=ADMIN_HEADERS, json=paid).status_code == 409
    assert account(c)["availableYuan"] == "10.000000"
    c.query["usage"] = {"completion_tokens": 400000}
    task = c.post(VIDEO, headers=headers(c.token), json=BODY).json()["id"]
    assert c.get(VIDEO + "/" + task, headers=headers(c.token)).is_success
    assert account(c)["unpaidYuan"] == "18.400000"
    assert get(c, rule="credit_review")["items"][0]["evidence"]["reason"] == "overrun"
    assert account(c)["availableYuan"] == "0.000000"
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).status_code == 402


def test_monthly_payment_frees_only_included_procurement_costs(enterprise):
    c = enterprise
    url = create(c, openingYuan="1.5")
    older = previous_month(current_month())
    with c.app.state.database.connect() as db:
        db.execute("INSERT INTO project_billing_terms(id,project_name,effective_month,enabled,discount_bps,updated_by)"
                   " VALUES ('test',?,?,1,5000,'test')", (PROJECT, older))
        db.execute("INSERT INTO billing_sales_rates(id,model_alias,metric,dimension,effective_month,unit_size,"
                   "unit_price_micros,created_by) VALUES ('test',?,'image','',?,1,3000000,'test')", (STILL, older))
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).is_success
    with c.app.state.database.connect() as db:
        db.execute("UPDATE inference_usage SET created_at=?", (older + "-10 05:00:00",))
        db.execute("UPDATE enterprise_credit_entries SET created_at=unixepoch()-35*86400")
    assert account(c)["usedYuan"] == "1.700000" and account(c)["todayYuan"] == "0.000000"
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).is_success
    assert account(c)["usedYuan"] == "1.900000"
    monthly = c.get("/api/internal/billing/preview", headers=ADMIN_HEADERS,
                    params={"projectName": PROJECT, "month": older}).json()["statement"]
    assert monthly["totalYuan"] == "1.500000"
    bill = "/api/internal/billing/statements/" + monthly["id"]
    confirm = {"currentPassword": PASSWORD}
    assert c.post(bill + "/confirm", headers=ADMIN_HEADERS, json=confirm).is_success
    assert account(c)["usedYuan"] == "1.900000"
    for item in entries(c, url):
        assert not item["canRegisterPayment"]
        receipt = url + "/entries/" + item["requestId"] + "/resolve"
        assert c.post(receipt, headers=ADMIN_HEADERS, json=dict(confirm, action="external_payment")).status_code == 409
    assert c.post(bill + "/mark-paid", headers=ADMIN_HEADERS, json={"currentPassword": "wrong"}).status_code == 401
    assert account(c)["usedYuan"] == "1.900000"
    assert c.post(bill + "/mark-paid", headers=ADMIN_HEADERS, json=confirm).is_success
    assert c.post(bill + "/mark-paid", headers=ADMIN_HEADERS, json=confirm).status_code == 409
    assert account(c)["usedYuan"] == "1.700000"
    assert entries(c, url, state="paid")[0]["statementId"] == monthly["id"]
    assert len(entries(c, url, state="unpaid")) == 1


def test_custom_text_price_fail_closed_before_stream_and_real_usage(enterprise):
    c = enterprise
    url = create(c)
    text = "/v1/chat/completions"
    body = {"model": "glm-5.2", "messages": [{"role": "user", "content": "ok"}]}
    response = c.post(text, headers=headers(c.token), json={"safety_identifier": "test-user", **dict(body, stream=True)})
    assert response.status_code == 403 and not c.calls
    assert response.json()["error"]["code"] == "enterprise_cost_unconfigured"
    rule = {"model": "glm-5.2", "unit": "tokens", "unitPriceYuan": "10", "inputPriceYuan": "1", "reserveYuan": "1"}
    for invalid in (dict(rule, reserveYuan="0"), dict(rule, model="missing"), dict(rule, unit="image"),
                    dict(rule, inputPriceYuan=None)):
        assert c.put(url, headers=ADMIN_HEADERS, json=policy(revision=1, rules=[invalid])).status_code == 422
    assert c.put(url, headers=ADMIN_HEADERS, json=policy(revision=1, limitYuan="1", rules=[rule])).is_success
    assert c.post(text, headers=headers(c.token), json={"safety_identifier": "test-user", **body}).is_success
    assert account(c)["unpaidYuan"] == "0.005100"
    blocked = c.post(text, headers=headers(c.token), json={"safety_identifier": "test-user", **dict(body, stream=True)})
    assert blocked.status_code == 402 and blocked.json()["error"]["details"]["automaticRetry"] is False
    assert len(c.calls) == 1
    assert c.put(url, headers=ADMIN_HEADERS, json=policy(revision=2, rules=[rule])).is_success
    c.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(400, json={}))
    assert not c.post(text, headers=headers(c.token), json={"safety_identifier": "test-user", **body}).is_success
    assert account(c)["reservedYuan"] == "0.000000"
    assert c.post(text, headers=headers(c.token), json={"safety_identifier": "test-user", **dict(body, stream=True)}).is_success
    assert account(c)["reservedYuan"] == "0.000000"

    def stream(_):
        data = {'choices': [{'delta': {'content': 'hi'}}], 'usage': {'prompt_tokens': 1, 'completion_tokens': 2}}
        return httpx.Response(200, text="data: " + json.dumps(data) + "\n\ndata: [DONE]\n\n",
                              headers={"content-type": "text/event-stream"})

    c.app.state.provider_relay.transport = httpx.MockTransport(stream)
    assert c.post(text, headers=headers(c.token), json={"safety_identifier": "test-user", **dict(body, stream=True)}).is_success
    assert account(c)["unpaidYuan"] == "0.005121"
    assert account(c)["reservedYuan"] == "0.000000"


def test_migration_restart_snapshot_and_pending_recovery(mock_video_grant, enterprise):
    c = enterprise
    manager = c.app.state.provider_relay
    database = manager.database
    # Simulate a populated pre-credit schema, including old reference prices.
    with database.connect() as db:
        db.executescript("""
            DROP TABLE enterprise_credit_entries;
            DROP TABLE enterprise_credit_scopes;
            DROP TABLE enterprise_credit_accounts;
            DELETE FROM billing_reference_rates WHERE effective_month='2026-12' AND model_alias LIKE 'doubao-seedance%';
        """)
    database.initialize()
    database.initialize()
    assert not c.get(ADMIN, headers=ADMIN_HEADERS).json()["accounts"]
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).is_success
    for model, old, latest, dimension in ((MODEL+"-fast","27.750000","37.000000","720p:no_video"),
                                          (MODEL+"-mini","5.600000","14.000000","480p:video"),
                                          ("doubao-seedance-2.5","55.440000","77.000000","1080p:no_video")):
        for month, price in (("2026-09", old), ("2026-12", latest)):
            rate = c.app.state.billing.get_rate(model, month)
            assert not rate["configured"]
            assert [p["unitPriceYuan"] for p in rate["referenceRates"] if p["dimension"] == dimension
                    and p["source"].startswith("system:volcengine:")] == [price]
    url = create(c, limitYuan="20")
    principal = ApiPrincipal(c.kid, PROJECT, ark_video_safety_required=True)
    manager._create_task(principal, manager.resolve(principal, STILL), "image", PHOTO, "interrupted")
    queued, _ = manager._create_task(principal, manager.resolve(principal, MODEL), "video",
                                     {"metadata": BODY, "duration": 5}, "no-response")
    pending = c.delete(VIDEO + "/" + queued["id"], headers=headers(c.token))
    assert pending.status_code == 409 and pending.json()["error"]["code"] == "idempotency_request_in_progress"
    assert pending.json()["error"]["outcomeUnknown"] is True
    assert pending.json()["error"]["automaticRetry"] is False
    live = c.post(VIDEO, headers=headers(c.token), json=BODY).json()["id"]
    database.initialize()
    manager.recover_interrupted_images()
    manager.recover_interrupted_video_submissions()
    manager.credit.recover()
    manager.credit.recover()
    assert len(entries(c, url, state="review")) == 2
    assert manager.get_local_task(principal, queued["id"])["status"] == "failed"
    assert entries(c, url, state="reserved")[0]["requestId"] == live
    assert account(c)["reservedYuan"] == "17.864000" and len(c.calls) == 2
    c.query = {"status": "failed"}
    assert c.get(VIDEO + "/" + live, headers=headers(c.token)).is_success
    assert account(c)["reservedYuan"] == "9.032000"
    with database.connect() as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_transaction_rolls_back_and_releases_channel_capacity(enterprise):
    c = enterprise
    url = create(c)
    state = c.app.state
    with state.database.connect() as db:
        db.execute("UPDATE provider_channels SET max_concurrency=1")
        db.execute("""CREATE TRIGGER break_task BEFORE INSERT ON inference_tasks
                       BEGIN SELECT RAISE(ABORT,'broken_task_insert'); END""")
    relay = state.provider_relay
    p = ApiPrincipal(c.kid, PROJECT)
    with pytest.raises(sqlite3.IntegrityError, match="broken_task_insert"):
        relay._create_task(p, relay.resolve(p, STILL), "image", PHOTO, "rollback")
    assert account(c)["reservedYuan"] == "0.000000" and entries(c, url) == []
    with state.database.connect() as db:
        db.execute("DROP TRIGGER break_task")
    assert c.post(IMAGE, headers=headers(c.token, "rollback"), json=PHOTO).is_success
    assert len(c.calls) == 1


def test_beijing_day_and_rolling_window_do_not_refill_credit(enterprise):
    c = enterprise
    create(c, limitYuan="0.2")
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).is_success
    now = int(time.time())
    start = day_start(now)
    assert start <= now < start + 86400 and start % 86400 == 16 * 3600
    with c.app.state.database.connect() as db:
        db.execute("UPDATE enterprise_credit_entries SET created_at=?", (start - 601,))
    view = account(c)
    assert view["lastTenMinutesYuan"] == view["todayYuan"] == view["availableYuan"] == "0.000000"
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).status_code == 402
    assert len(c.calls) == 1


def test_monthly_sizing_example_crosses_month_and_blocks_next_image(enterprise, monkeypatch):
    """Replay the operator's example at ledger level, with two Keys and no receipts."""
    c = enterprise
    create(c, limitYuan="5000", dailyPlanYuan="557", peakTenMinutesYuan="50")
    enterprise_key(c)
    credit = c.app.state.provider_relay.credit
    start = int(datetime.fromisoformat("2026-11-24T08:00:00+08:00").timestamp())
    tick = start
    monkeypatch.setattr("app.enterprise_credit.time", SimpleNamespace(time=lambda: tick))
    with c.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        keys = [ApiPrincipal(row[0], PROJECT, customer_ref=row[1]) for row in db.execute(
            "SELECT id,customer_ref FROM api_keys WHERE project_name=? AND status='active'", (PROJECT,))]
        assert len(keys) == 2
        channel = db.execute("SELECT id FROM provider_channels WHERE project_name=?", (PROJECT,)).fetchone()[0]
        for day in range(9):
            # 100 videos at 4.60 and 485 images at 0.20. On day 9 only 420 images fit.
            for i in range(585 if day < 8 else 520):
                tick = start + day * 86_400 + i * 60
                principal, ident = keys[i % 2], f"sample_{day}_{i}"
                video = i < 100
                model = MODEL if video else STILL
                meta = {"requestedDuration": 5, "resolution": "720p"} if video else {"inputImageCount": 0}
                assert credit.reserve(db, principal, ident, model, "video" if video else "image",
                                      {}, meta, "volcengine_ark") is None
                db.execute("""
                    INSERT INTO inference_usage(id,request_id,api_key_id,project_name,model_alias,channel_id,
                        status,output_tokens,generated_images,created_at)
                    VALUES (?,?,?,?,?,?,'succeeded',?,?,datetime(?,'unixepoch'))
                """, (ident, ident, principal.id, PROJECT, model, channel,
                      100_000 if video else None, None if video else 1, tick))
                credit.finish(db, ident)
            held, owed = db.execute("SELECT reserved_micros,unpaid_micros FROM enterprise_credit_accounts").fetchone()
            assert held == 0 and owed == min(5000, (day + 1) * 557) * 1_000_000
            rules = {r[0] for r in db.execute("SELECT rule FROM key_risk_incidents WHERE status='open'")}
            assert rules == ({"credit_limit"} if day >= 7 else set())
    # Check the public endpoint after the simulation commits, including the no-upstream guarantee.
    assert c.post(IMAGE, headers=headers(c.token, "image-421"), json=PHOTO).status_code == 402
    assert not c.calls and account(c)["availableYuan"] == "0.000000"


def test_read_only_preflight_reports_uncovered_monthly_keys_and_missing_guard(mock_video_grant, enterprise):
    c = enterprise
    manager = c.app.state.database
    with manager.connect() as db:
        assert not check_enterprise_credit(db)["unprotectedMonthlyKeys"]
        db.execute("INSERT INTO project_billing_terms(id,project_name,effective_month,enabled,discount_bps,updated_by)"
                   " VALUES ('test',?,?,1,5000,'test')", (PROJECT, current_month()))
    _, secret = enterprise_key(c, "C-COVER")
    url = create(c, scopes=[dict(SCOPE, customerRef="C-COVER")], enabled=False)
    with manager.connect() as db:
        assert check_enterprise_credit(db) == {
            "enabledAccounts": 0, "pendingReviews": 0, "unprotectedMonthlyKeys": 2,
        }
    assert c.put(url, headers=ADMIN_HEADERS, json=policy(revision=1, scopes=[dict(SCOPE, customerRef="C-COVER")])).is_success
    assert c.post(IMAGE, headers=headers(secret), json=PHOTO).is_success
    c.query.pop("usage")
    task = c.post(VIDEO, headers=headers(secret), json=BODY).json()["id"]
    assert c.get(VIDEO + "/" + task, headers=headers(secret)).is_success
    with manager.connect() as db:
        changes = db.total_changes
        assert check_enterprise_credit(db) == {
            "enabledAccounts": 1, "pendingReviews": 1, "unprotectedMonthlyKeys": 1,
        }
        assert changes == db.total_changes
        db.execute("UPDATE enterprise_credit_accounts SET unpaid_micros=0")
        with pytest.raises(ValueError, match="明细不一致"):
            check_enterprise_credit(db)
        db.execute("DROP TRIGGER enterprise_credit_transition")
        with pytest.raises(ValueError, match="结算触发器"):
            check_enterprise_credit(db)


def test_cost_history_includes_prior_night_same_second_and_paid_activity(mock_video_grant, enterprise):
    c = enterprise
    url = create(c)
    assert c.get(ADMIN + "/missing/days", headers=ADMIN_HEADERS).status_code == 404
    assert c.get(url + "/days", headers=ADMIN_HEADERS).json() == {"items": []}
    first = day_start(int(time.time())) - 13 * 86_400
    for i, offset in enumerate((-600, -599, -590, 0, 0, 600)):
        assert c.post(IMAGE, headers=headers(c.token, f"img-{i}"), json=PHOTO).is_success
        with c.app.state.database.connect() as db:
            db.execute("UPDATE enterprise_credit_entries SET created_at=? WHERE request_id="
                       "(SELECT id FROM inference_tasks WHERE idempotency_key=?)", (first + offset, f"img-{i}"))
    payment = entries(c, url)[1]["requestId"]
    assert c.post(url + "/entries/" + payment + "/resolve", headers=ADMIN_HEADERS,
                  json={"action": "external_payment", "currentPassword": PASSWORD}).is_success
    first_task = c.post(VIDEO, headers=headers(c.token), json=BODY).json()["id"]
    assert c.delete(VIDEO + "/" + first_task, headers=headers(c.token)).is_success
    assert c.post(VIDEO, headers=headers(c.token), json=BODY).is_success
    recent, old = c.get(url + "/days", headers=ADMIN_HEADERS).json()["items"]
    assert old["requests"] == 3 and old["costYuan"] == "0.600000"
    assert old["peakTenMinutesYuan"] == "0.800000"
    assert recent["requests"] == 1 and recent["pendingYuan"] == "8.832000"
    assert recent["costYuan"] == "0.000000" and recent["peakTenMinutesYuan"] == "8.832000"


def test_alert_identity_cannot_suspend_a_different_key_and_webhook_minimizes_data(mock_video_grant, enterprise, monkeypatch):
    c = enterprise
    create(c, limitYuan="0")
    _, second = enterprise_key(c)
    monitor = c.app.state.key_risk
    from pydantic import SecretStr
    # The real delivery loop has already exited. Supply only a simulated client.
    monkeypatch.setattr(monitor.settings, "key_risk_webhook_url", "https://mock.invalid/events")
    monkeypatch.setattr(monitor.settings, "key_risk_webhook_secret", SecretStr("test-webhook"))
    assert c.post(IMAGE, headers=headers(c.token), json=PHOTO).status_code == 402
    original, = get(c)["items"]
    assert c.post(VIDEO, headers=headers(second), json=BODY).status_code == 402
    latest, = get(c)["items"]
    assert original["apiKeyId"] != latest["apiKeyId"] and latest["id"] == original["id"]
    assert decide(c, original, "suspend").status_code == 409
    assert latest["delivery"] == "pending" and not c.calls
    deliveries = []

    def receiver(request):
        deliveries.append(json.loads(request.content))
        return httpx.Response(503 if len(deliveries) == 1 else 204)

    async def send():
        async with httpx.AsyncClient(transport=httpx.MockTransport(receiver)) as client:
            return await deliver_one(monitor, client)

    assert asyncio.run(send())
    assert not asyncio.run(send())
    with c.app.state.database.connect() as db:
        db.execute("UPDATE key_risk_incidents SET next_attempt=0")
        assert db.execute("SELECT COUNT(*) FROM api_keys WHERE status='disabled'").fetchone()[0] == 0
    assert asyncio.run(send()) and not asyncio.run(send())
    assert len(deliveries) == 2 and deliveries[0] == deliveries[1]
    assert set(deliveries[0]) == {"eventId", "incidentId", "rule", "severity", "openedAt"}
    assert get(c)["items"][0]["delivery"] == "sent"


def test_rollback_on_image_usage_failure_and_no_repeat(enterprise):
    c = enterprise
    url = create(c)
    dbm = c.app.state.database
    with dbm.connect() as db:
        db.execute("""CREATE TRIGGER fail_real_usage BEFORE INSERT ON inference_usage
                       BEGIN SELECT RAISE(ABORT,'usage_unavailable'); END""")
    relay = c.app.state.provider_relay
    principal = ApiPrincipal(c.kid, PROJECT)
    with pytest.raises(sqlite3.IntegrityError, match="usage_unavailable"):
        asyncio.run(relay.generate_image(principal, STILL, PHOTO, "crash"))
    assert account(c)["reservedYuan"] == "0.200000"
    failed, = entries(c, url)
    assert failed["state"] == "review" and failed["reason"] == "interrupted"
    assert relay.get_local_task(principal, failed["requestId"])["status"] == "failed"
    replay = c.post(IMAGE, headers=headers(c.token, "crash"), json=PHOTO)
    assert replay.status_code == 409 and len(c.calls) == 1
    with dbm.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM inference_usage").fetchone()[0] == 0


def test_threaded_sqlite_admission_replay_and_key_rebinding(enterprise):
    c = enterprise
    url = create(c, limitYuan="0.2")
    manager = c.app.state.provider_relay
    p = ApiPrincipal(c.kid, PROJECT)
    gate = threading.Barrier(8)

    def create_local(i):
        route = manager.resolve(p, STILL)
        gate.wait(timeout=15)
        try:
            task, created = manager._create_task(p, route, "image", PHOTO, "single" if i < 7 else "other")
            return task["id"], created
        except ApiError as error:
            assert error.code == "enterprise_credit_exceeded"
            return None, False
        finally:
            manager._release_capacity_reservation(route)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(create_local, range(8)))
    assert len(set(task for task, _ in results)) == 2  # one winner and the denied attempt(s)
    assert sum(created for _, created in results) == 1
    assert len(entries(c, url)) == 1 and account(c)["reservedYuan"] == "0.200000"
    with manager.database.connect() as db:
        db.execute("UPDATE api_keys SET status='disabled' WHERE id=?", (p.id,))
        with pytest.raises(ApiError, match="归属"):
            manager.credit.reserve(db, p, "moved", STILL, "image", PHOTO)
        personal = ApiPrincipal(p.id, PROJECT, toc_account_id="personal")
        assert manager.credit.reserve(db, personal, "individual", STILL, "image", PHOTO) is None
        assert not manager.credit.reserve_sync(personal, "other", STILL, "image")


def test_automatic_quotes_preserve_resolution_input_variant_and_full_image_batch():
    card = {"rules_json": "{}", "cost_bps": 10000}
    provider = "volcengine_ark"
    assert quote(card, MODEL, "video", {}, {}, "other") is None
    assert quote(card, STILL, "video", {}, {}, provider) is None
    video = {"requestedDuration": 5, "resolution": "720p", "containsVideoInput": True}
    maximum, snap = quote(card, MODEL, "video", {}, video, provider)
    assert maximum == 18_816_000
    assert measured_cost(snap, {"output_tokens": 100000}, {}) == 2_800_000
    assert measured_cost(snap, {"output_tokens": 100000}, {"resolution": "1080p"}) == 3_100_000
    assert measured_cost(snap, {"output_tokens": None}, {}) is None
    large, inline = quote(card, MODEL, "video", {"prompt": "clip --dur 15"}, video, provider)
    assert large > maximum and measured_cost(inline, {"output_tokens": 10}, {}) is None
    assert "clip" not in str(inline)
    full, snap = quote(card, MODEL + "-mini", "video", {}, {}, provider)
    assert full == 11_776_000 and measured_cost(snap, {"output_tokens": 1}, {}) == 23
    assert measured_cost(snap, {"output_tokens": 1}, {"resolution": "4k"}) is None
    pro = "doubao-seedream-5.0-pro"
    bound, snap = quote(card, pro, "image", {}, {"inputImageCount": 3, "requestedSize": "2K"}, provider)
    assert bound == 640_000
    assert measured_cost(snap, {"generated_images": 1}, {"response": {"data": [{}]}}) == 340_000
    assert measured_cost(snap, {"generated_images": 1}, {"response": {"data": [{"size": "4K"}]}}) == bound
    assert measured_cost(snap, {"generated_images": None}, {}) is None
    assert measured_cost(snap, {"generated_images": 1}, {}) is None
    payload = {"sequential_image_generation": "auto"}
    group, _ = quote(card, STILL, "image", payload, {"inputImageCount": 4}, provider)
    assert group == 2_200_000


def test_manual_prices_require_known_units_and_never_truncate_costs():
    def custom(unit, payload=None):
        rule = {"unit": unit, "reserveYuan": "0.9", "unitPriceYuan": "0.25"}
        policy = {"rules_json": json.dumps({"test": rule})}
        return quote(policy, "test", "image", payload or {}, {}, None)

    assert custom("image", {"n": 7})[0] == 1_750_000
    assert custom("image", {"n": 0})[0] == 3_750_000
    assert custom("image", {"sequential_image_generation": "auto",
                            "sequential_image_generation_options": "bad"})[0] == 3_750_000
    assert measured_cost(custom("request")[1], {}, {}) == 250_000
    assert measured_cost(custom("tokens")[1], {"input_tokens": 2, "output_tokens": None}, {}) is None
    assert measured_cost(custom("input_tokens")[1], {"input_tokens": 3}, {}) == 1
    assert measured_cost(custom("audio_second")[1], {"audio_seconds": 0.01}, {}) == 2_500
    assert measured_cost(custom("characters")[1], {"input_characters": 2}, {}) == 500_000
    for seconds in (0, None, "NaN"):
        assert measured_cost(custom("video_second")[1], {"video_seconds": seconds}, {}) is None
