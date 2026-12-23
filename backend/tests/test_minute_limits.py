import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import httpx
import pytest

from app.database import Database
from app.errors import ApiError
from app.minute_limits import ModelMinute
from app.quota import QuotaManager, SHANGHAI
from conftest import ADMIN_HEADERS, create_key
from test_provider_relay import provision, relay_client

MODEL = "glm-5.2"
PROJECT = "relay_project"
MINUTES = "/api/internal/model-rate/minutes"


@pytest.fixture(autouse=True)
def fixed_window(monkeypatch):
    now = datetime.now(SHANGHAI)
    minute = now.replace(second=0, microsecond=0)
    monkeypatch.setattr(QuotaManager, "_windows", staticmethod(lambda: (
        minute.isoformat(), now.date().isoformat(), minute + timedelta(minutes=1), now + timedelta(days=1)
    )))


def configure(client, key=None, rpm=None, tpm=None, status=200):
    body = dict(projectName=PROJECT, keyId=key, model=MODEL, rpm=rpm, tpm=tpm)
    response = client.put(MINUTES, headers=ADMIN_HEADERS, json=body)
    assert response.status_code == status, response.text
    return body


def chat(client, secret, **fields):
    return client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {secret}"},
                       json={"safety_identifier": "test-user", "model": MODEL, "messages": [], **fields})


def setup(client):
    return provision(client, provider="volcengine_ark", alias=MODEL, upstream_model="ignored")


def test_project_model_shared_rpm_and_independent_key_limit(tmp_path):
    with relay_client(tmp_path) as client:
        key, secret, _ = setup(client)
        _, other = create_key(client, PROJECT, "second")
        calls = []

        def upstream(request):
            calls.append(1)
            return httpx.Response(200, json={"id": "ok", "choices": []})

        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        shared = configure(client, rpm=2, tpm=1000)
        assert client.put(MINUTES, json=shared).status_code == 403
        configure(client, key, rpm=3, status=422)
        configure(client, key, rpm=True, status=422)
        configure(client, "missing", rpm=1, status=404)
        configure(client, key, rpm=1)
        data = client.get("/api/internal/model-rate/settings", headers=ADMIN_HEADERS).json()
        assert shared in data["minuteLimits"]
        assert chat(client, secret).status_code == 200
        rejected = chat(client, secret)
        assert rejected.status_code == 429 and rejected.json()["error"]["code"] == "rpm_limit_exceeded"
        assert int(rejected.headers["Retry-After"]) > 0
        assert chat(client, other).status_code == 200
        assert chat(client, other).status_code == 429
        assert len(calls) == 2
        configure(client, key)
        configure(client)
        assert chat(client, secret).status_code == 200
        with client.app.state.database.connect() as db:
            assert db.execute("SELECT count(*) FROM admin_audit_logs WHERE action='model_rate.minutes'").fetchone()[0] == 4


@pytest.mark.parametrize("stream", [True, False])
def test_tpm_counts_real_usage_and_releases_unused_capacity(tmp_path, stream):
    with relay_client(tmp_path) as client:
        key, secret, _ = setup(client)
        calls = []

        def upstream(request):
            calls.append(1)
            if stream:
                return httpx.Response(200, content='data: {"choices":[],"usage":{"total_tokens":98}}\n\ndata: [DONE]\n\n')
            return httpx.Response(200, json={"id": "ok", "choices": [],
                                            "usage": {"prompt_tokens": 88, "completion_tokens": 10}})

        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        project = dict(projectName=PROJECT, enabled=True, tpm=200, writeQpm=3)
        assert client.put("/api/internal/project/quota", headers=ADMIN_HEADERS, json=project).is_success
        assert client.put("/api/internal/apikey/quota", headers=ADMIN_HEADERS, json=dict(keyId=key, tpm=201)).status_code == 400
        assert client.put("/api/internal/apikey/quota", headers=ADMIN_HEADERS, json=dict(keyId=key, tpm=150)).is_success
        configure(client, tpm=120, rpm=10)
        configure(client, key, tpm=100)
        assert chat(client, secret, max_tokens=101).status_code == 429
        assert chat(client, secret, stream=stream, max_tokens=90).status_code == 200
        rejected = chat(client, secret, max_tokens=10)
        assert rejected.status_code == 429 and rejected.json()["error"]["code"] == "tpm_limit_exceeded"
        assert len(calls) == 1
        with client.app.state.database.connect() as db:
            rows = db.execute("SELECT value,reserved FROM quota_usage_windows WHERE metric='tpm'").fetchall()
            assert [tuple(row) for row in rows] == [(98, 0)] * 4
            assert db.execute("SELECT value FROM quota_usage_windows WHERE metric='rpm'").fetchone()[0] == 1
            assert not db.execute("SELECT * FROM quota_reservations").fetchall()
        project.pop("tpm")
        updated = client.put("/api/internal/project/quota", headers=ADMIN_HEADERS, json=project)
        assert updated.json()["quota"]["tpm"] == 200


def test_failed_request_and_missing_usage(tmp_path):
    with relay_client(tmp_path) as client:
        key, secret, _ = setup(client)
        configure(client, key, tpm=100)
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(400, json={}))
        assert chat(client, secret, max_tokens=75).is_error
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"choices": [], "id": "ok"}))
        assert chat(client, secret, max_tokens=75).status_code == 200
        assert chat(client, secret, max_tokens=75).status_code == 429
        with client.app.state.database.connect() as db:
            assert db.execute("SELECT total_tokens FROM inference_usage WHERE status='succeeded'").fetchone()[0] is None


def test_concurrent_holds_and_restart_recovery(tmp_path):
    path = tmp_path / "quota.db"
    db = Database(path)
    db.initialize()
    db.create_project(PROJECT, "project", "")
    quota = QuotaManager(db)
    quota.set_project_quota(dict(project_name=PROJECT, enabled=True, tpm=100), None)

    def compete(index):
        try:
            quota.consume_qpm(PROJECT, str(index), write=True,
                              model=ModelMinute(str(index), MODEL, "chat", {}, amount=10))
            return 1
        except ApiError as exc:
            assert exc.code == "tpm_limit_exceeded"
            return 0

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(compete, range(30))) == 10
    for _ in range(2):
        db.initialize()
        with db.connect() as c:
            assert tuple(c.execute("SELECT reserved,value FROM quota_usage_windows WHERE metric='tpm'").fetchone()) == (0, 0)
            assert c.execute("SELECT count(*) FROM quota_reservations").fetchone()[0] == 0

    async def cancel():
        with pytest.raises(asyncio.CancelledError):
            async with quota.request_slot(PROJECT, "other", write=True, model=ModelMinute("cancel", MODEL, "chat", {})):
                raise asyncio.CancelledError()

    asyncio.run(cancel())
    assert quota.usage(PROJECT)["usage"]["tpm"] == 0


def test_old_quotas_migrate_without_changing_rpm(tmp_path):
    db = Database(tmp_path / "old.db")
    db.initialize()
    db.create_project(PROJECT, "project", "")
    with db.connect() as c:
        c.execute("INSERT INTO project_quotas(project_name,enabled,write_qpm) VALUES (?,1,34)", (PROJECT,))
        for table in ("project_quotas", "api_key_quotas"):
            c.execute(f"ALTER TABLE {table} DROP COLUMN tpm")
        c.execute("DROP TABLE model_minute_limits")
    db.initialize()
    db.initialize()
    quota = QuotaManager(db).project_quota(PROJECT)
    assert quota["tpm"] is None and quota["writeQpm"] == 34


@pytest.mark.parametrize("path,alias", [
    ("responses", MODEL),
    ("embeddings", "doubao-embedding-vision"),
    ("embeddings/multimodal", "doubao-embedding-vision"),
])
def test_minute_check_precedes_dispatch(tmp_path, path, alias):
    with relay_client(tmp_path) as client:
        key, secret, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: pytest.fail("unexpected upstream"))
        body = dict(projectName=PROJECT, keyId=key, model=alias, rpm=None, tpm=1)
        assert client.put(MINUTES, headers=ADMIN_HEADERS, json=body).is_success
        response = client.post("/v1/" + path, headers={"Authorization": f"Bearer {secret}"},
                               json={"safety_identifier": "test-user", "model": alias, "input": "hello world"})
        assert response.status_code == 429 and response.json()["error"]["code"] == "tpm_limit_exceeded"


def test_crash_after_usage_commit_settles_once(tmp_path):
    with relay_client(tmp_path) as client:
        key, _, channel = setup(client)
        configure(client, key, tpm=500)
        client.app.state.quota.consume_qpm(
            PROJECT, key, write=True, model=ModelMinute("recover", MODEL, "chat", {}, amount=300)
        )
        database = client.app.state.database
        with database.connect() as db:
            db.execute("INSERT INTO inference_usage(id,request_id,api_key_id,project_name,model_alias,"
                       "channel_id,status,total_tokens) VALUES('id','recover',?,?,?,?,'succeeded',123)",
                       (key, PROJECT, MODEL, channel["id"]))
    for _ in range(2):
        database.initialize()
        with database.connect() as db:
            assert tuple(db.execute("SELECT value,reserved FROM quota_usage_windows WHERE metric='tpm'").fetchone()) == (123, 0)
            assert db.execute("SELECT count(*) FROM quota_reservations").fetchone()[0] == 0
