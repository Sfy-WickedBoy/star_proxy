"""Exercise client retries against the HTTP API and inspect local side effects only."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import httpx
import pytest
from fastapi.testclient import TestClient

from app.billing import current_month
from app.main import create_app
from app.model_rate_limit import RateLimiter
from app.security import ApiPrincipal
from test_billing import SUPER_ACTOR
from test_provider_relay import provision, relay_client
from test_toc_model_requests import _configure_toc_video, _seed_toc_account

VIDEO = "/api/v3/contents/generations/tasks"
IMAGE = "/v1/images/generations"
VIDEO_BODY = {
    "safety_identifier": "test-user",
    "model": "doubao-seedance-2.5", "duration": 10, "resolution": "720p",
    "content": [{"type": "text", "text": "waves"}],
}
ENTERPRISE_VIDEO_BODY = {**VIDEO_BODY, "safety_identifier": "artist_17"}
IMAGE_BODY = {"model": "doubao-seedream-5.0-pro", "prompt": "waves", "size": "1024x1024"}
IMAGE_OK = {"data": [{"url": "https://example.test/one.png", "size": "1024x1024"}],
            "usage": {"generated_images": 1}}
VIDEO_OK = {"id": "upstream", "status": "succeeded", "resolution": "720p", "duration": 8}
TOC = dict(toc_shared_project_name="toc_shared", toc_public_base_url="https://api.example.test",
           toc_cookie_secure=False)


def headers(secret, key="order-1"):
    result = {"Authorization": "Bearer " + secret}
    if key is not None:
        result["Idempotency-Key"] = key
    return result


def mock_video(client):
    calls = []

    def handle(request):
        calls.append(request.method)
        if request.method == "POST":
            return httpx.Response(200, json={"id": f"upstream-{calls.count('POST')}"})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(200, json=VIDEO_OK)
    client.app.state.provider_relay.transport = httpx.MockTransport(handle)
    return calls


def snapshot(client):
    with client.app.state.database.connect() as db:
        return {
            "tasks": [tuple(row) for row in db.execute(
                "SELECT operation,status,upstream_task_id IS NOT NULL,error_code FROM inference_tasks")],
            "usage": [row[0] for row in db.execute("SELECT status FROM inference_usage")],
            "wallet": [tuple(row) for row in db.execute(
                "SELECT available_micro,reserved_micro FROM toc_wallet_accounts")],
            "holds": [tuple(row) for row in db.execute(
                "SELECT status,actual_micro,review_reason FROM toc_usage_reservations")],
            "charges": [row[0] for row in db.execute(
                "SELECT amount_micro FROM toc_wallet_ledger WHERE entry_type='charge'")],
        }


def toc_image(client):
    state = client.app.state
    state.database.create_project("toc_shared", "ToC Shared", "")
    channel = state.provider_relay.create_channel(
        project_name="toc_shared", name="mock", provider="volcengine_ark", config={},
        secret="test-only-image-channel", actor_id="test-super-admin",
    )
    state.provider_relay.set_model_channel_group(
        "toc_shared", IMAGE_BODY["model"], [{"channelId": channel["id"], "weight": 1}],
        True, 0, "test-admin",
    )
    state.billing.set_rate(
        IMAGE_BODY["model"], current_month(),
        {"rules": [{"metric": "image", "dimension": "", "unitSize": 1, "unitPriceYuan": "0.200000"}]},
        SUPER_ACTOR,
    )
    return headers(_seed_toc_account(client)[1])


@pytest.mark.parametrize("key,expected", [(None, 2), ("order-1", 1)])
def test_lost_video_response_then_retry(mock_video_grant, tmp_path, key, expected):
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider="volcengine_ark", alias=VIDEO_BODY["model"], upstream_model="ignored")
        calls = mock_video(client)
        now = [0.0]
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: now[0])
        first = client.post(VIDEO, headers=headers(secret, key), json=ENTERPRISE_VIDEO_BODY)
        now[0] = 2.0
        second = client.post(VIDEO, headers=headers(secret, key), json=ENTERPRISE_VIDEO_BODY)
        assert first.status_code == second.status_code == 200
        ids = {first.json()["id"], second.json()["id"]}
        for task_id in ids:
            for _ in range(2):
                poll = client.get(f"{VIDEO}/{task_id}", headers=headers(secret, key))
                assert poll.json()["status"] == "succeeded"
        result = snapshot(client)
        assert calls.count("POST") == len(ids) == len(result["tasks"]) == expected
        assert result["usage"] == ["succeeded"] * expected


@pytest.mark.parametrize("initial_accepted", [True, False])
def test_toc_video_rate_limit_and_recovery(historical_video_wallet, tmp_path, initial_accepted):
    with relay_client(tmp_path, model_rate_enabled=True, **TOC) as client:
        key_id, secret, *_ = _configure_toc_video(client)
        h = headers(secret)
        calls = mock_video(client)
        now = [0.0]
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: now[0])
        if not initial_accepted:
            client.app.state.model_rate.check(
                ApiPrincipal(key_id, "toc_shared"),
                VIDEO_BODY["model"], "inference",
            )
        else:
            first = client.post(VIDEO, headers=h, json=VIDEO_BODY)
            assert first.status_code == 200
        limited = client.post(VIDEO, headers=h, json=VIDEO_BODY)
        assert limited.status_code == 429 and limited.json()["error"]["code"] == "model_rate_limited"
        middle = snapshot(client)
        now[0] += int(limited.headers["Retry-After"]) + 1
        replay = client.post(VIDEO, headers=h, json=VIDEO_BODY)
        assert replay.status_code == 200
        if initial_accepted:
            assert first.json() == replay.json()
        for _ in range(2):
            poll = client.get(VIDEO + "/" + replay.json()["id"], headers=h)
            assert poll.json()["status"] == "succeeded"
        final = snapshot(client)
        assert calls.count("POST") == 1 and final["usage"] == ["succeeded"]
        assert final["charges"] == [400000] and final["wallet"] == [(600000, 0)]
        assert middle["wallet"] == ([(500000, 500000)] if initial_accepted else [(1000000, 0)])


@pytest.mark.parametrize("mode", ["explicit", "default", "reordered"])
def test_toc_image_replay(tmp_path, mode):
    with relay_client(tmp_path, **TOC) as client:
        h = toc_image(client)
        calls = []
        client.app.state.provider_relay.transport = httpx.MockTransport(
            lambda req: calls.append(req.method) or httpx.Response(200, json=IMAGE_OK)
        )
        body = dict(IMAGE_BODY)
        if mode == "default":
            body.pop("size")
        first = client.post(IMAGE, headers=h, json={"safety_identifier": "test-user", **body})
        if mode == "reordered":
            body = dict(reversed(body.items()))
        second = client.post(IMAGE, headers=h, json={"safety_identifier": "test-user", **body})
        final = snapshot(client)
        assert first.status_code == second.status_code == 200 and first.json() == second.json()
        conflict = client.post(IMAGE, headers=h, json={"safety_identifier": "test-user", **body, "prompt": "different"})
        assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "idempotency_key_conflict"
        assert calls == ["POST"] and final["usage"] == ["succeeded"] and final["charges"] == [200000]


def test_toc_image_retry_during_generation(tmp_path):
    with relay_client(tmp_path, model_rate_enabled=True, **TOC) as client:
        h = toc_image(client)
        entered, release = Event(), Event()
        calls = []

        async def handle(request):
            calls.append(request.method)
            entered.set()
            assert await asyncio.to_thread(release.wait, 15)
            return httpx.Response(200, json=IMAGE_OK)
        client.app.state.provider_relay.transport = httpx.MockTransport(handle)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(client.post, IMAGE, headers=h, json={"safety_identifier": "test-user", **IMAGE_BODY})
            try:
                assert entered.wait(10)
                busy = client.post(IMAGE, headers=h, json={"safety_identifier": "test-user", **IMAGE_BODY})
                assert busy.status_code == 409 and busy.json()["error"]["code"] == "idempotency_request_in_progress"
                middle = snapshot(client)
            finally:
                release.set()
            assert future.result(timeout=10).status_code == 200
        final = snapshot(client)
        assert calls == ["POST"] and final["usage"] == ["succeeded"]
        assert final["charges"] == [200000] and middle["wallet"] == [(800000, 200000)]


@pytest.mark.parametrize("failure", ["read", "write", "no_id", "rejected", "connect"])
def test_toc_video_ambiguous_result(historical_video_wallet, tmp_path, failure):
    with relay_client(tmp_path, **TOC) as client:
        h = headers(_configure_toc_video(client)[1])
        calls = []

        def handle(request):
            calls.append(request.method)
            if failure == "read":
                raise httpx.ReadTimeout("lost response", request=request)
            if failure == "write":
                raise httpx.WriteTimeout("partial write", request=request)
            if failure == "connect":
                raise httpx.ConnectError("not sent", request=request)
            if failure == "no_id":
                return httpx.Response(200, json={"status": "queued"})
            return httpx.Response(400, json={"error": {"message": "bad parameter"}})
        client.app.state.provider_relay.transport = httpx.MockTransport(handle)
        first = client.post(VIDEO, headers=h, json=VIDEO_BODY)
        second = client.post(VIDEO, headers=h, json=VIDEO_BODY)
        assert second.status_code == 200
        poll = client.get(VIDEO + "/" + second.json()["id"], headers=h)
        final = snapshot(client)
        assert calls == ["POST"] and final["charges"] == [] and poll.json()["status"] == "failed"
        if failure in {"rejected", "connect"}:
            assert first.status_code == (400 if failure == "rejected" else 502)
            assert final["wallet"] == [(1000000, 0)]
        else:
            assert first.status_code >= 500 and first.json()["error"]["outcomeUnknown"]
            assert "核对" in poll.json()["error"]["message"]
            assert final["wallet"] == [(500000, 500000)] and final["holds"][0][0] == "pending_review"


def test_duplicate_cancel_is_local(historical_video_wallet, tmp_path):
    with relay_client(tmp_path, **TOC) as client:
        h = headers(_configure_toc_video(client)[1])
        calls = mock_video(client)
        created = client.post(VIDEO, headers=h, json=VIDEO_BODY)
        path = VIDEO + "/" + created.json()["id"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(lambda _: client.delete(path, headers=h), range(2)))
        assert [reply.status_code for reply in replies] == [204, 204]
        assert client.delete(path, headers=h).status_code == 204
        assert snapshot(client)["wallet"] == [(1000000, 0)]
        assert calls == ["POST", "DELETE"]


def test_restart_with_missing_upstream_id(historical_video_wallet, tmp_path):
    with relay_client(tmp_path, **TOC) as client:
        h = headers(_configure_toc_video(client)[1])
        mock_video(client)
        created = client.post(VIDEO, headers=h, json=VIDEO_BODY)
        task_id = created.json()["id"]
        settings = client.app.state.settings
        # Crash between sending a POST and persisting the provider's response.
        with client.app.state.database.connect() as db:
            db.execute("UPDATE inference_tasks SET upstream_task_id=NULL WHERE id=?", (task_id,))
    with TestClient(create_app(settings)) as restarted:
        calls = mock_video(restarted)
        replay = restarted.post(VIDEO, headers=h, json=VIDEO_BODY)
        assert replay.json() == created.json()
        poll = restarted.get(VIDEO + "/" + task_id, headers=h)
        assert calls == []
        final = snapshot(restarted)
        assert poll.json()["status"] == "failed"
        assert final["holds"][0][0] == "pending_review"
        assert final["wallet"] == [(500000, 500000)] and final["charges"] == []


def test_legacy_image_digest_replays_without_loosening_conflict_check(tmp_path):
    import hashlib
    import json

    with relay_client(tmp_path, **TOC) as client:
        h = toc_image(client)
        calls = []
        client.app.state.provider_relay.transport = httpx.MockTransport(
            lambda req: calls.append(req.method) or httpx.Response(200, json=IMAGE_OK)
        )
        payload = dict(reversed(IMAGE_BODY.items()))
        first = client.post(IMAGE, headers=h, json={"safety_identifier": "test-user", **payload})
        from app.ark_video_safety import source_hash
        legacy = json.dumps({"operation": "image", "payload": {**payload, "safety_identifier": source_hash("test-user")}}, ensure_ascii=False, separators=(",", ":"))
        with client.app.state.database.connect() as db:
            db.execute("UPDATE inference_tasks SET request_hash=?", (hashlib.sha256(legacy.encode()).hexdigest(),))
        replay = client.post(IMAGE, headers=h, json={"safety_identifier": "test-user", **payload})
        assert replay.status_code == first.status_code == 200 and replay.json() == first.json()
        conflict = client.post(IMAGE, headers=h, json={"safety_identifier": "test-user", **payload, "prompt": "different"})
        assert conflict.status_code == 409
        assert calls == ["POST"]


def test_concurrent_toc_retry_before_task_is_saved(historical_video_wallet, tmp_path):
    with relay_client(tmp_path, **TOC) as client:
        key_id, secret, *_ = _configure_toc_video(client)
        catalog = client.app.state.toc_model_catalog.get_model("toc_shared", VIDEO_BODY["model"])
        wallet = client.app.state.toc_wallet
        owner = wallet.reserve_model_request(key_id, "original", catalog, "video", VIDEO_BODY,
                                             request_bytes=200, idempotency_key="order-1")
        calls = mock_video(client)
        replay = client.post(VIDEO, headers=headers(secret), json=VIDEO_BODY)
        assert replay.status_code == 409 and replay.json()["error"]["code"] == "idempotency_request_in_progress"
        assert snapshot(client)["wallet"] == [(500000, 500000)]
        wallet.finish_request(owner["reservationId"], outcome="unknown")
        replay = client.post(VIDEO, headers=headers(secret), json=VIDEO_BODY)
        assert replay.status_code == 409 and replay.json()["error"]["code"] == "idempotency_outcome_unknown"
        assert calls == [] and snapshot(client)["wallet"] == [(500000, 500000)]


def test_concurrent_video_retry_releases_unused_channel_slot(mock_video_grant, tmp_path, monkeypatch):
    with relay_client(tmp_path) as client:
        _, secret, channel = provision(client, provider="volcengine_ark", alias=VIDEO_BODY["model"], upstream_model="ignored")
        relay = client.app.state.provider_relay
        gate = Barrier(2)
        measure = relay._measure_video_input_metrics

        def concurrent_measure(*args):
            gate.wait(timeout=10)
            return measure(*args)

        monkeypatch.setattr(relay, "_measure_video_input_metrics", concurrent_measure)
        calls = mock_video(client)
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(lambda _: client.post(VIDEO, headers=headers(secret), json=ENTERPRISE_VIDEO_BODY), range(2)))
        assert [reply.status_code for reply in replies] == [200, 200]
        assert replies[0].json() == replies[1].json() and calls == ["POST"]
        # A new one-slot operation must be possible immediately after both requests finish.
        slot = relay.channel_capacity.reserve_specific(channel["id"], max_qps=None, max_concurrency=1)
        slot.release()


def test_cancel_during_video_submit_keeps_original_reservation(historical_video_wallet, tmp_path):
    with relay_client(tmp_path, **TOC) as client:
        h = headers(_configure_toc_video(client)[1])
        entered, release = Event(), Event()
        calls = []

        async def handle(request):
            calls.append(request.method)
            entered.set()
            assert await asyncio.to_thread(release.wait, 15)
            return httpx.Response(200, json={"id": "upstream-video"})

        client.app.state.provider_relay.transport = httpx.MockTransport(handle)
        with ThreadPoolExecutor(max_workers=1) as pool:
            submit = pool.submit(client.post, VIDEO, headers=h, json=VIDEO_BODY)
            try:
                assert entered.wait(10)
                replay = client.post(VIDEO, headers=h, json=VIDEO_BODY)
                path = VIDEO + "/" + replay.json()["id"]
                cancel = client.delete(path, headers=h)
                assert cancel.status_code == 409
                assert snapshot(client)["wallet"] == [(500000, 500000)]
            finally:
                release.set()
            assert submit.result(timeout=10).json() == replay.json()
        assert calls == ["POST"]
        assert client.delete(path, headers=h).status_code == 204
        assert calls == ["POST", "DELETE"]
        assert snapshot(client)["wallet"] == [(1000000, 0)]
