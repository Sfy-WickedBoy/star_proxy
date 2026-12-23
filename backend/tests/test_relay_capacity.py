"""Offline ASGI load probe with an isolated temporary database."""
import asyncio
import json
import os
import random
import time
import uuid
from collections import Counter
from math import ceil
from time import perf_counter
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app import key_risk
from app.call_logging import CallLogWriter
from app.database import Database
from app.maintenance import MaintenanceGate, MaintenanceMiddleware
from app.platform_tokenizer import platform_encoding
from app.relay_metrics import RelayMetrics
from conftest import ADMIN_HEADERS
from test_key_risk import record, seed
from test_provider_relay import provision, relay_client


def test_custom_volume_limit_only_changes_approved_key(tmp_path, settings_factory):
    key = str(uuid.uuid4())
    for invalid in ({"*": 20}, {key: True}, {key: 1}, {key: 1000001}):
        with pytest.raises(ValidationError):
            settings_factory(tmp_path / "invalid.db", key_risk_volume_overrides=invalid)
    settings = settings_factory(tmp_path / "risk.db", key_risk_volume_calls=4,
                                key_risk_volume_overrides={key: 8})
    db = Database(settings.database_path)
    seed(db)
    now = int(time.time())
    with db.connect() as conn:
        conn.execute("UPDATE api_keys SET id=? WHERE id='a'", (key,))
        for i, identity in enumerate([key] * 7 + ["b", "c"]):
            record(conn, i, now, key=identity, input_tokens=150000)
    assert key_risk.consume(db, settings, now, key_risk.latest(db)) == (9, 0)
    with db.connect() as conn:
        for i, identity in enumerate(["b", "c"], start=9):
            record(conn, i, now, key=identity, input_tokens=150000)
    assert key_risk.consume(db, settings, now, key_risk.latest(db)) == (2, 1)
    with db.connect() as conn:
        row = conn.execute("SELECT evidence_json FROM key_risk_incidents WHERE rule='split_generation'").fetchone()
        assert json.loads(row[0])["textCalls"] == 4
        record(conn, 11, now, key=key, input_tokens=150000)
    assert key_risk.consume(db, settings, now, key_risk.latest(db)) == (1, 1)
    with db.connect() as conn:
        row = conn.execute("SELECT evidence_json FROM key_risk_incidents WHERE rule='bulk_generation'").fetchone()
        assert json.loads(row[0])["volumeLimit"] == 8
    short = dict(text_calls=60, samples=60, measured=60, sample_tokens=60000)
    assert key_risk._generation_evidence(short, settings, daily=False, key_id=key)["trigger"] == "single_turn"


@pytest.mark.asyncio
async def test_maintenance_waits_for_final_body_and_audit():
    gate = MaintenanceGate()
    await gate.begin_request()  # restore request
    drained = asyncio.Event()
    headers_sent = asyncio.Event()
    resume = asyncio.Event()

    async def stream(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        headers_sent.set()
        await resume.wait()
        await send({"type": "http.response.body", "body": b"ok"})
        assert not drained.is_set()

    async def restore():
        async with gate.exclusive_restore():
            drained.set()

    messages = []

    async def send(message):
        messages.append(message)

    scope = dict(type="http", path="/v1/chat/completions",
                 app=SimpleNamespace(state=SimpleNamespace(maintenance_gate=gate)))
    middleware = MaintenanceMiddleware(stream)
    task = asyncio.create_task(middleware(scope, None, send))
    await asyncio.wait_for(headers_sent.wait(), 2)
    restoring = asyncio.create_task(restore())
    await asyncio.sleep(0)
    assert gate.active and not drained.is_set()
    await middleware(dict(scope, state={}), None, send)
    assert messages[1]["status"] == 503
    resume.set()
    await asyncio.wait_for(asyncio.gather(task, restoring), 2)
    await gate.finish_request()
    assert drained.is_set()


@pytest.mark.asyncio
async def test_writer_batches_and_isolates_failed_row(tmp_path, monkeypatch):
    database = Database(tmp_path / "batch.db")
    database.initialize()
    writer = CallLogWriter(database)
    connections = set()

    def insert(batch_connection, index):
        connections.add(batch_connection)
        batch_connection.execute("UPDATE api_call_totals SET requests_total=requests_total+1")
        if index == 1:
            raise ValueError("bad row")
        return True

    monkeypatch.setattr(database, "log_api_call", insert)
    results = await asyncio.gather(*(writer.write({"index": i}) for i in range(3)))
    assert results == [True, None, True] and len(connections) == 1
    with database.connect() as db:
        assert db.execute("SELECT requests_total FROM api_call_totals").fetchone()[0] == 2


def test_rolling_metrics_expire():
    now = [10]
    metrics = RelayMetrics(lambda: now[0])
    metrics.start()
    metrics.traffic(500, 100)
    metrics.database(.005)
    now[0] += 1
    assert metrics.snapshot() == dict(qps=.2, active=1, rxBytesPerSecond=100, txBytesPerSecond=20, dbMeanMs=5)
    metrics.finish()
    now[0] += 5
    assert metrics.snapshot() == dict(qps=0, active=0, rxBytesPerSecond=0, txBytesPerSecond=0, dbMeanMs=None)


def test_pooled_transport_isolates_cookies_and_closes_once(tmp_path, monkeypatch):
    seen = []

    class Pool(httpx.MockTransport):
        async def aclose(self):
            seen.append("close")

    def upstream(request):
        assert "cookie" not in request.headers
        seen.append("request")
        return httpx.Response(200, headers={"set-cookie": "probe=1; Path=/"},
                              json={"id": "ok", "choices": []})

    def factory(**kwargs):
        seen.append("open")
        return Pool(upstream)

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="")
        monkeypatch.setattr(httpx, "AsyncHTTPTransport", factory)
        for _ in range(2):
            response = client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {secret}"},
                                   json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []})
            assert response.status_code == 200
    assert seen == ["open", "request", "request", "close"]


def test_parallel_text_relay(tmp_path):
    count = int(os.environ.get("RELAY_PROBE_REQUESTS", 12))
    parallel = int(os.environ.get("RELAY_PROBE_PARALLEL", 6))
    tokens = int(os.environ.get("RELAY_PROBE_INPUT", 128))
    delay = float(os.environ.get("RELAY_PROBE_DELAY", .02))
    pace = float(os.environ.get("RELAY_PROBE_QPS", 0))
    assert count > 0 and parallel > 0 and tokens > 0 and delay >= 0 and pace >= 0
    usage = dict(prompt_tokens=tokens, completion_tokens=2, total_tokens=tokens + 2)
    calls = streams = peak = 0

    async def upstream(request):
        nonlocal calls, streams, peak
        calls += 1
        peak = max(peak, services.database.metrics.snapshot()["active"])
        await asyncio.sleep(delay)
        body = {"id": "ok", "choices": [], "usage": usage}
        if b'"stream":true' in request.content:
            streams += 1
            return httpx.Response(200, content=f"data: {json.dumps(body)}\n\ndata: [DONE]\n\n")
        return httpx.Response(200, json=body)

    with relay_client(tmp_path, model_rate_enabled=True) as client:
        assert client.get("/api/internal/model-rate/runtime").status_code == 401
        key, secret, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="")
        services = client.app.state
        services.provider_relay.transport = httpx.MockTransport(upstream)
        volume_limit = int(os.environ.get("RELAY_PROBE_VOLUME_LIMIT", 0))
        if volume_limit:
            services.settings.key_risk_volume_overrides = services.settings.validate_volume_overrides({key: volume_limit})
        services.model_rate.set_override(key, "glm-5.2", "text", "inference", 200, actor="probe")
        assert client.get("/api/internal/model-rate/runtime", headers=ADMIN_HEADERS).json()["active"] == 0
        rates = client.get("/api/internal/model-rate/settings", headers=ADMIN_HEADERS).json()
        assert rates["volumeLimits"][key] == (volume_limit or services.settings.key_risk_volume_calls)
        words = [" hello", " world", " time", " space", " in", " under", " first", " new"]
        content = "".join(random.Random(42).choices(words, k=tokens))
        payload = dict(safety_identifier="test-user", model="glm-5.2",
                       messages=[dict(role="user", content=content)])
        bodies = [json.dumps(dict(payload, stream=stream)).encode() for stream in (False, True)]
        platform_encoding()
        latencies = []
        statuses = Counter()
        errors = Counter()
        jobs = iter(range(count))

        async def worker(session):
            for i in jobs:
                if pace:
                    await asyncio.sleep(max(0, started + i / pace - perf_counter()))
                start = perf_counter()
                response = await session.post("/v1/chat/completions", content=bodies[i % 2],
                                              headers={"Content-Type": "application/json"})
                latencies.append((perf_counter() - start) * 1000)
                statuses[response.status_code] += 1
                if response.is_error:
                    errors[response.json()["error"]["code"]] += 1

        async def run():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),
                                         base_url="http://testserver",
                                         headers={"Authorization": f"Bearer {secret}"}) as session:
                await asyncio.gather(*(worker(session) for _ in range(parallel)))

        started = perf_counter()
        client.portal.call(run)
        elapsed = perf_counter() - started
        print(dict(requests=count, parallel=parallel, peak=peak, input=tokens, bodyBytes=len(bodies[0]), statuses=dict(statuses), errors=dict(errors),
                   qps=round(count / elapsed, 2), p95Ms=round(sorted(latencies)[ceil(.95 * count) - 1], 2)))
        assert statuses == {200: count}
        assert calls == count and streams == count // 2
        with services.database.connect() as db:
            assert tuple(db.execute("SELECT count(*),sum(input_tokens),sum(output_tokens) FROM inference_usage "
                                    "WHERE status='succeeded'").fetchone()) == (count, count * tokens, count * 2)
            assert db.execute("SELECT count(*) FROM request_logs WHERE is_model_call=1").fetchone()[0] == count
        assert services.database.metrics.snapshot()["active"] == 0
