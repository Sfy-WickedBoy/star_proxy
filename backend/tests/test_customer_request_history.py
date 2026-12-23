"""Customer requests count logical failures, independently of billable usage."""

import json
from decimal import Decimal

import httpx
import pytest

from app.model_rate_limit import RateLimiter
from conftest import create_key
from test_enterprises import DETAIL, USAGE, activate, client, grant, invite
from test_provider_relay import provision
from test_toc_wallet import ready_customer_client, seed_customer_session


VIDEO = "/api/v3/contents/generations/tasks"
MINI = "doubao-seedance-2.0-mini"
FAST = "doubao-seedance-2.0-fast"


def _video(model):
    return {"model": model, "duration": 4, "resolution": "480p", "safety_identifier": "test_artist",
            "content": [{"type": "text", "text": "waves"}]}


def test_rejected_video_and_success_share_chart_without_billing_replay_or_poll_duplicates(mock_video_grant, client, monkeypatch):
    c = client
    key_id, secret, channel = provision(c, provider="volcengine_ark", alias=MINI, upstream_model="ignored")
    relay = c.app.state.provider_relay
    relay.set_model_channel_group("relay_project", FAST, [{"channelId": channel["id"], "weight": 1}],
                                  True, 0, "admin")
    other_id, other_secret = create_key(c, "relay_project", "another customer")
    invite(c, grant(key_id, name="relay_project"))
    activate(c)
    attempts = []

    def upstream(request):
        attempts.append(request.method)
        if request.method == "POST":
            if "mini" in json.loads(request.content)["model"]:
                return httpx.Response(403, json={"error": {"code": "AccessDenied", "message": "private reason"}})
            return httpx.Response(200, json={"id": "mock-upstream"})
        return httpx.Response(200, json={
            "status": "succeeded", "resolution": "480p", "duration": 4,
            "content": {"video_url": "https://video-result.tos-cn-beijing.volces.com/result.mp4"},
            "usage": {"completion_tokens": 40594, "total_tokens": 40594},
        })

    relay.transport = httpx.MockTransport(upstream)
    clock = [0.0]
    c.app.state.model_rate.limiter = RateLimiter(clock=lambda: clock[0])
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *a, **kw: Decimal("4.042"))
    monkeypatch.setattr("app.provider_relay.count_segmented_tokens", lambda _: 44)
    headers = {"Authorization": "Bearer " + secret, "Idempotency-Key": "mini-rejected"}
    failed = c.post(VIDEO, headers=headers, json={"safety_identifier": "test-user", **_video(MINI)})
    assert failed.status_code == 403
    # Both a rate-limited replay and a cached reply refer to the same failure.
    assert c.post(VIDEO, headers=headers, json={"safety_identifier": "test-user", **_video(MINI)}).status_code == 429
    clock[0] = 2.0
    assert c.post(VIDEO, headers=headers, json={"safety_identifier": "test-user", **_video(MINI)}).status_code == 200
    assert c.post(VIDEO, headers={**headers, "Authorization": "Bearer " + other_secret},
                  json={"safety_identifier": "test-user", **_video(MINI)}).status_code == 403
    headers["Idempotency-Key"] = "fast-success"
    success = c.post(VIDEO, headers=headers, json={"safety_identifier": "test-user", **_video(FAST)})
    assert success.status_code == 200
    for _ in range(2):
        response = c.get(VIDEO + "/" + success.json()["id"], headers=headers)
        assert response.json()["usage"]["total_tokens"] == 40594
    assert attempts == ["POST", "POST", "POST", "GET"]

    params = {"projectName": "relay_project"}
    response = c.get(USAGE, params=params)
    assert "private reason" not in response.text and other_id not in response.text
    report = response.json()
    assert len(report["usage"]) == 2
    failed_item = next(i for i in report["usage"] if i["model"] == MINI)
    assert failed_item["requestId"] == failed.headers["X-Request-Id"]
    assert failed_item["taskId"].startswith("vid_")
    assert failed_item["status"] == "failed" and failed_item["usageStatus"] == "unknown"
    assert all(value is None for value in failed_item["usage"].values())
    stats = report["statistics"]
    assert c.get(USAGE, params=dict(params, limit=1)).json()["statistics"] == stats
    assert sum(row["requests"] for row in stats["series"]) == 2
    assert sum(row["calls"] for row in stats["series"]) == sum(row["failed"] for row in stats["series"]) == 1
    models = {m["model"]: m for m in stats["models"]}
    assert models[FAST]["tokens"] == 40594 and models[FAST]["videoSeconds"] == 4
    assert models[MINI]["failed"] == 1 and models[MINI]["calls"] == 0
    assert models[MINI]["tokens"] is None and models[MINI]["videoSeconds"] is None
    day = failed_item["createdAt"][:10]
    only = c.get(USAGE, params=dict(params, keyId=key_id, model=MINI, startDate=day, endDate=day)).json()
    assert only["usage"] == [failed_item]
    assert only["statistics"]["series"][int(failed_item["createdAt"][11:13])]["failed"] == 1
    assert c.get(USAGE, params=dict(params, keyId=other_id)).status_code == 404
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM inference_usage").fetchone()[0] == 1
        assert not db.execute("SELECT 1 FROM billing_usage_items WHERE model_alias=?", (MINI,)).fetchone()
    assert [m["model"] for m in c.get(DETAIL, params=params).json()["usage"]] == [FAST]
    with c.app.state.database.connect() as db:
        db.execute("DROP TABLE failed_model_requests")
        db.execute("DELETE FROM app_migrations WHERE id='failed-model-requests-v1'")
    c.app.state.database.initialize()
    assert c.get(USAGE, params=params).json() == report


@pytest.mark.parametrize("provider,alias,path,fields,prefix", [
    ("volcengine_ark", "doubao-seedream-5.0-pro", "/v1/images/generations", {"prompt": "wave"}, "img_"),
    ("volcengine_speech", "doubao-seedasr-2.0", "/v1/audio/transcriptions",
     {"url": "https://cdn.example/a.mp3"}, "asr_"),
])
def test_pre_task_and_provider_rejections_without_duplicate_replays(
    client, monkeypatch, provider, alias, path, fields, prefix,
):
    c = client
    key_id, secret, _ = provision(c, provider=provider, alias=alias, upstream_model="ignored")
    invite(c, grant(key_id, name="relay_project"))
    activate(c)
    calls = []

    def reject(request):
        calls.append(request.method)
        return httpx.Response(403, json={"error": {"code": "AccessDenied", "message": "rejected"}})

    c.app.state.provider_relay.transport = httpx.MockTransport(reject)
    c.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *a, **kw: Decimal("2.5"))
    headers = {"Authorization": "Bearer " + secret}
    invalid = c.post(path, headers=headers, json={"safety_identifier": "test-user", "model": alias})
    assert invalid.status_code == 422
    headers["Idempotency-Key"] = "rejected-task"
    payload = {"safety_identifier": "test-user", "model": alias, **fields}
    failed = c.post(path, headers=headers, json=payload)
    assert failed.status_code >= 400
    c.post(path, headers=headers, json=payload)
    assert c.post(path, headers=headers, json=payload).status_code == 429
    assert calls == ["POST"]
    report = c.get(USAGE, params={"projectName": "relay_project"}).json()
    assert report["statistics"]["models"][0]["failed"] == 2
    tasks = {item["requestId"]: item["taskId"] for item in report["usage"]}
    assert tasks.pop(invalid.headers["X-Request-Id"]) is None
    assert tasks.pop(failed.headers["X-Request-Id"]).startswith(prefix)
    assert not tasks


def test_sync_rejection_survives_log_expiry_and_migration_without_duplicate_or_cross_key(client):
    c = client
    key_id, secret, _ = provision(c, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
    invite(c, grant(key_id, name="relay_project"))
    activate(c)
    c.app.state.provider_relay.transport = httpx.MockTransport(
        lambda _: httpx.Response(403, json={"error": {"message": "denied"}}))
    reply = c.post("/v1/chat/completions", headers={"Authorization": "Bearer " + secret},
                   json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "messages": [{"role": "user", "content": "hello"}]})
    assert reply.status_code >= 400
    params = {"projectName": "relay_project"}
    report = c.get(USAGE, params=params).json()
    assert report["statistics"]["models"][0]["failed"] == 1
    assert report["usage"][0]["requestId"] == reply.headers["X-Request-Id"]
    database = c.app.state.database
    with database.connect() as db:
        # Simulate a database created before failure history was added.
        db.execute("DROP TABLE failed_model_requests")
        db.execute("DELETE FROM app_migrations WHERE id='failed-model-requests-v1'")
    database.initialize()
    with database.connect() as db:
        db.execute("DELETE FROM request_logs")
    database.initialize()
    assert c.get(USAGE, params=params).json() == report


def test_personal_terminal_failure_unknown_and_existing_usage_are_disjoint(tmp_path, client_factory):
    with ready_customer_client(tmp_path / "wallet.db", client_factory) as c:
        cookie = seed_customer_session(c, "owner", "owner@example.test")
        other = seed_customer_session(c, "other", "other@example.test")
        with c.app.state.database.connect() as db:
            db.execute("INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id) "
                       "VALUES ('k','name','prefix','hash','toc_shared','owner')")
            db.execute("INSERT INTO provider_channels(id,project_name,name,provider) "
                       "VALUES ('ch','toc_shared','test','volcengine_ark')")
            db.execute("INSERT INTO provider_credentials(id,channel_id,secret_ciphertext,secret_hint) "
                       "VALUES ('cred','ch','unused','masked')")
            for task, status in [("reject","failed"), ("unknown","failed"), ("recorded","failed"),
                                 ("cancel","canceled"), ("pending","running")]:
                db.execute("""INSERT INTO inference_tasks(id,api_key_id,project_name,model_alias,channel_id,
                              credential_id,upstream_model,operation,status,request_hash,metadata_json,created_at)
                              VALUES (?,'k','toc_shared',?,'ch','cred','mock','video',?,'hash',?,
                                      unixepoch('2026-05-01 23:59:59'))""",
                           (task, MINI, status, json.dumps({"outcomeUnknown": task == "unknown"})))
            db.execute("""INSERT INTO inference_usage(id,request_id,task_id,api_key_id,project_name,
                          model_alias,channel_id,status,created_at) VALUES
                          ('u','original','recorded','k','toc_shared',?,'ch','failed','2026-05-02 00:00:00')""",
                       (MINI,))
        url = "/api/customer/usage"
        report = c.get(url, headers={"Cookie": cookie}).json()
        assert {i["taskId"]: i["status"] for i in report["usage"]} == {
            "reject": "failed", "unknown": "unknown", "recorded": "failed",
        }
        assert all(i["billedYuan"] is None for i in report["usage"])
        assert [row["failed"] for row in report["statistics"]["series"]] == [1, 1]
        assert c.get(url, headers={"Cookie": other}).json()["statistics"] is None
