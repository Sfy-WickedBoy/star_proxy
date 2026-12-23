"""Offline drills for enterprise keys. All usage and prices are synthetic."""
import asyncio
import json
import os
import sqlite3
import time
from datetime import timedelta
from itertools import count

import httpx
import pytest

from app import key_risk as risk
from app.billing import current_month
from app.database import Database
from app.model_rate_limit import RateLimiter
from conftest import ADMIN_HEADERS, create_key
from test_billing import _enable_project, _put_text_rate
from test_key_risk import PATH, decide, get, record, scan, seed
from test_provider_relay import provision, relay_client


@pytest.fixture(autouse=True)
def risk_defaults(monkeypatch):
    # Exercise the shipped thresholds and never inherit a webhook destination.
    for name in list(os.environ):
        if name.lower().startswith("key_risk_"):
            monkeypatch.delenv(name)


@pytest.fixture
def enterprise(tmp_path):
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        key_id, secret, _ = provision(
            client, project_name="drama_prod", provider="volcengine_ark",
            alias="glm-5.2", upstream_model="mock",
        )
        # Advance the QPS clock by one second per attempt without wall-clock sleeps.
        client.app.state.model_rate.limiter = RateLimiter(clock=count().__next__)
        submissions = []

        def upstream(request):
            submissions.append(request.url.path)
            return httpx.Response(200, json={
                "id": f"mock-{len(submissions)}", "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 1000, "total_tokens": 1020},
            })

        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)

        def generate(credential=secret):
            return client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + credential},
                               json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "test"}]})

        yield client, key_id, generate, submissions


def test_default_burst_warns_but_monthly_estimate_grows_until_suspension(enterprise):
    client, key_id, generate, submissions = enterprise
    month = current_month()
    _put_text_rate(client, month, "0", "10")
    assert _enable_project(client, month).status_code == 200

    def estimate():
        response = client.get("/api/internal/billing/preview", headers=ADMIN_HEADERS,
                              params={"projectName": "drama_prod", "month": month})
        assert response.status_code == 200
        return response.json()["statement"]["totalYuan"]

    for _ in range(19):
        assert generate().status_code == 200
    assert scan(client)["pending"] == 0
    assert generate().status_code == 200
    assert scan(client)["pending"] == 1
    similar, = get(client)["items"]
    assert similar["rule"] == "similar_requests" and similar["evidence"]["samples"] == 20
    assert similar["evidence"]["meanPercent"] == 100
    for _ in range(39):
        response = generate()
        assert response.status_code == 200 and "X-Account-Risk" not in response.headers
    assert scan(client)["pending"] == 1
    assert get(client, rule="bulk_generation")["total"] == 0
    client.portal.call(client.app.state.key_risk.notify.clear)
    assert generate().status_code == 200
    # Let the live worker detect the burst without another operator scan.
    client.portal.call(asyncio.wait_for, client.app.state.key_risk.notify.wait(), 8)
    case, = get(client, rule="bulk_generation")["items"]
    assert get(client)["total"] == 2
    assert case["apiKeyId"] == key_id and case["rule"] == "bulk_generation"
    assert case["severity"] == "high" and case["delivery"] == "off"
    assert case["evidence"]["samples"] == 60 and case["evidence"]["sampleTokens"] == 60_000
    assert estimate() == "0.600000"
    assert generate().status_code == 200
    assert estimate() == "0.610000"
    assert decide(client, case, "suspend", reason="pending_review").status_code == 200
    assert generate().status_code == 401
    assert len(submissions) == 61 and estimate() == "0.610000"


def test_log_failure_leaves_health_green_but_enabled_quotas_still_block(enterprise, monkeypatch):
    client, key_id, generate, submissions = enterprise
    services = client.app.state
    _, other = create_key(client, name="second")
    window = services.quota._windows()
    monkeypatch.setattr(services.quota, "_windows", lambda: window)
    assert client.put("/api/internal/apikey/quota", headers=ADMIN_HEADERS,
                      json={"keyId": key_id, "writeQpm": 1}).status_code == 200
    # Key sublimits are inactive until project quota enforcement is enabled.
    for _ in range(2):
        assert generate().status_code == 200
    assert client.put("/api/internal/project/quota", headers=ADMIN_HEADERS, json={
        "projectName": "drama_prod", "enabled": True, "writeQpm": 2,
    }).status_code == 200

    def broken_log(**kwargs):
        raise sqlite3.OperationalError("simulated call log write failure")

    monkeypatch.setattr(services.database, "log_api_call", broken_log)
    assert generate().status_code == 200
    key_limited = generate()
    assert generate(other).status_code == 200
    project_limited = generate(other)
    for response in (key_limited, project_limited):
        assert response.status_code == 429 and response.json()["error"]["code"] == "quota_exceeded"
    assert len(submissions) == 4
    assert client.get("/health").json()["status"] == "ok"
    summary = client.get(PATH + "/summary", headers=ADMIN_HEADERS).json()
    assert summary["degraded"] and summary["logGaps"] == 4 and summary["pending"] == 0
    with services.database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 4
        assert db.execute("SELECT COUNT(*) FROM request_logs WHERE log_type='http'").fetchone()[0] == 2
    # A new minute allows more spending even if the logging fault persists.
    minute = window[2]
    window = (minute.isoformat(), minute.date().isoformat(), minute + timedelta(minutes=1),
              minute.replace(hour=0, minute=0) + timedelta(days=1))
    assert generate().status_code == 200
    assert len(submissions) == 5 and services.key_risk.summary()["logGaps"] == 5


@pytest.mark.parametrize(("retry", "expected_tasks"), [("stable", 1), ("missing", 3), ("changed", 3)])
def test_serial_video_retries_with_one_http_slot(mock_video_grant, tmp_path, retry, expected_tasks):
    submitted = 0

    def upstream(request):
        nonlocal submitted
        if request.method == "POST":
            submitted += 1
            return httpx.Response(200, json={"id": f"mock-video-{submitted}"})
        return httpx.Response(200, json={"status": "running"})

    with relay_client(tmp_path, model_rate_enabled=True) as client:
        model = "doubao-seedance-2.0"
        _, secret, _ = provision(client, provider="volcengine_ark", alias=model, upstream_model="mock")
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        client.app.state.model_rate.limiter = RateLimiter(clock=count().__next__)
        assert client.put("/api/internal/project/quota", headers=ADMIN_HEADERS, json={
            "projectName": "relay_project", "enabled": True, "maxConcurrency": 1,
        }).status_code == 200
        headers = {"Authorization": "Bearer " + secret}
        body = {"model": model, "safety_identifier": "drill_artist_17", "content": [{"type": "text", "text": "test"}]}
        tasks = set()
        for attempt in range(3):
            if retry != "missing":
                headers["Idempotency-Key"] = "job" if retry == "stable" else f"job-{attempt}"
            result = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **body})
            assert result.status_code == 200
            tasks.add(result.json()["id"])
        assert len(tasks) == submitted == expected_tasks
        assert scan(client)["pending"] == 0
        with client.app.state.database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM inference_tasks").fetchone()[0] == expected_tasks
            assert db.execute("SELECT SUM(text_calls) FROM key_risk_minutes").fetchone()[0] == 0


def test_full_day_of_regular_calls_can_go_unnoticed(tmp_path, settings_factory):
    settings = settings_factory(tmp_path / "day.db")
    database = Database(settings.database_path)
    seed(database)
    now = int(time.time())
    # Replay the same cadence for two separate customers with different output sizes.
    with database.connect() as db:
        for minute in range(1440):
            at = now - (1439 - minute) * 60
            record(db, 2 * minute, at, key="a", subject="customer:C-A1", output_tokens=100)
            record(db, 2 * minute + 1, at, key="b", subject="customer:C-B2", output_tokens=1000)
    through = risk.latest(database)
    processed = 0
    while True:
        size, opened = risk.consume(database, settings, now, through)
        assert opened == 0
        processed += size
        if size < risk.BATCH:
            break
    assert processed == 2880
    assert risk.review(database, settings, now) == 1
    with database.connect() as db:
        totals = db.execute("SELECT SUM(samples),SUM(sample_tokens) FROM key_risk_minutes WHERE api_key_id='a'")
        assert tuple(totals.fetchone()) == (1440, 144_000)
        case, = db.execute("SELECT * FROM key_risk_incidents").fetchall()
        assert case["rule"] == "sustained_generation" and case["subject"] == "customer:C-B2"
        assert json.loads(case["evidence_json"])["sampleTokens"] == 1_440_000
