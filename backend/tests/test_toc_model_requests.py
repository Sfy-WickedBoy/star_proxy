from __future__ import annotations

import asyncio
import json
from contextlib import AsyncExitStack
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.billing import current_month
from app.security import ApiPrincipal
from app.security import hash_api_key
from app.routers.openai_compat import _text
from app.toc_wallet import TocWalletService
from test_billing import SUPER_ACTOR
from test_provider_relay import provision, relay_client


def _seed_toc_account(client: TestClient) -> tuple[str, str, str, str]:
    first_id, first_secret = "toc-key-one", "vap_live_toc-model-request-one"
    second_id, second_secret = "toc-key-two", "vap_live_toc-model-request-two"
    with client.app.state.database.connect() as connection:
        connection.execute(
            "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status,email_verified_at) "
            "VALUES ('toc-request-account','toc-request@example.test','toc-request@example.test','hash','active',CURRENT_TIMESTAMP)"
        )
        connection.execute("INSERT INTO toc_wallet_accounts(account_id) VALUES ('toc-request-account')")
        connection.executemany(
            "INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id,status) "
            "VALUES (?,?, 'vap_live_toc',?,'toc_shared','toc-request-account','active')",
            [
                (first_id, "first key", hash_api_key(first_secret)),
                (second_id, "second key", hash_api_key(second_secret)),
            ],
        )
    client.app.state.toc_wallet.grant(
        "toc-request-account", "1.000000", source_id="test-opening-credit",
        reason="测试额度", actor_admin_id="test-admin",
    )
    return first_id, first_secret, second_id, second_secret


def _configure_toc_text(client: TestClient) -> tuple[str, str, str, str]:
    client.app.state.database.create_project("toc_shared", "ToC Shared", "")
    channel = client.app.state.provider_relay.create_channel(
        project_name="toc_shared", name="mock-ark", provider="volcengine_ark",
        config={}, secret="secret-volcengine-ark-abcdefgh", actor_id="test-super-admin",
    )
    client.app.state.provider_relay.set_model_channel_group(
        "toc_shared", "glm-5.2", [{"channelId": channel["id"], "weight": 1}],
        True, 0, "test-admin",
    )
    client.app.state.billing.set_rate(
        "glm-5.2",
        current_month(),
        {"rules": [
            {"metric": "input_tokens", "dimension": "", "unitSize": 1_000_000, "unitPriceYuan": "2.000000"},
            {"metric": "output_tokens", "dimension": "", "unitSize": 1_000_000, "unitPriceYuan": "8.000000"},
        ]},
        SUPER_ACTOR,
    )
    return _seed_toc_account(client)


def _configure_toc_video(client: TestClient) -> tuple[str, str, str, str]:
    client.app.state.database.create_project("toc_shared", "ToC Shared", "")
    channel = client.app.state.provider_relay.create_channel(
        project_name="toc_shared", name="mock-video-ark", provider="volcengine_ark",
        config={}, secret="secret-volcengine-video-abcdefgh", actor_id="test-super-admin",
    )
    client.app.state.provider_relay.set_model_channel_group(
        "toc_shared", "doubao-seedance-2.5", [{"channelId": channel["id"], "weight": 1}],
        True, 0, "test-admin",
    )
    client.app.state.billing.set_rate(
        "doubao-seedance-2.5",
        current_month(),
        {"rules": [{
            "metric": "video_second", "dimension": "720p", "unitSize": 1,
            "unitPriceYuan": "0.050000",
        }]},
        SUPER_ACTOR,
    )
    return _seed_toc_account(client)


def _successful_chat(request: httpx.Request) -> httpx.Response:
    payload = json.loads(request.content)
    return httpx.Response(
        200,
        headers={"x-request-id": "mock-chat-request"},
        json={
            "id": "chatcmpl-mock",
            "model": payload["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        },
    )


def test_toc_sync_and_stream_requests_share_balance_and_settle_once(tmp_path: Path) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        calls.append("stream" if payload.get("stream") else "sync")
        if not payload.get("stream"):
            return _successful_chat(request)
        body = (
            'data: {"id":"stream-1","model":"mock-glm-5.2","choices":[{"index":0,"delta":{"content":"ok"}}]}\n\n'
            'data: {"id":"stream-1","model":"mock-glm-5.2","choices":[],"usage":{"prompt_tokens":100,"completion_tokens":50,"total_tokens":150}}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    with relay_client(
        tmp_path,
        toc_shared_project_name="toc_shared",
        toc_public_base_url="https://api.example.test",
        toc_cookie_secure=False,
    ) as client:
        first_key_id, first_secret, second_key_id, second_secret = _configure_toc_text(client)
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        sync = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {first_secret}"},
            json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "hello"}]},
        )
        stream = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {second_secret}"},
            json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "hello"}], "stream": True},
        )
        with client.app.state.database.connect() as connection:
            reservations = connection.execute(
                "SELECT id,api_key_id,status,actual_micro FROM toc_usage_reservations ORDER BY created_at,id"
            ).fetchall()
            usage_count = connection.execute(
                "SELECT COUNT(*) FROM inference_usage WHERE status='succeeded' AND input_tokens=100 AND output_tokens=50"
            ).fetchone()[0]

        assert sync.status_code == 200, sync.text
        assert stream.status_code == 200, stream.text
        assert "data: [DONE]" in stream.text
        assert calls == ["sync", "stream"]
        assert usage_count == 2
        assert {row["api_key_id"] for row in reservations} == {first_key_id, second_key_id}
        assert all(row["status"] == "settled" and row["actual_micro"] == 600 for row in reservations)
        before = client.app.state.toc_wallet.get_wallet("toc-request-account")
        assert before["availableMicros"] == "998800"
        assert before["reservedMicros"] == "0"

        reservation_id = reservations[0]["id"]
        client.app.state.toc_wallet.finish_request(reservation_id)
        after = client.app.state.toc_wallet.get_wallet("toc-request-account")
        with client.app.state.database.connect() as connection:
            charge_count = connection.execute(
                "SELECT COUNT(*) FROM toc_wallet_ledger WHERE entry_type='charge'"
            ).fetchone()[0]

    assert after == before
    assert charge_count == 2


def test_toc_rejection_releases_but_unknown_upstream_result_keeps_reservation(tmp_path: Path) -> None:
    def reject(_: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "rejected before acceptance"}})

    with relay_client(
        tmp_path,
        toc_shared_project_name="toc_shared",
        toc_public_base_url="https://api.example.test",
        toc_cookie_secure=False,
    ) as client:
        _, secret, _, _ = _configure_toc_text(client)
        client.app.state.provider_relay.transport = httpx.MockTransport(reject)
        headers = {"Authorization": f"Bearer {secret}"}
        rejected = client.post(
            "/v1/chat/completions", headers=headers,
            json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "reject"}]},
        )
        after_rejection = client.app.state.toc_wallet.get_wallet("toc-request-account")
        assert rejected.status_code == 400
        assert after_rejection["availableMicros"] == "1000000"
        assert after_rejection["reservedMicros"] == "0"

        def timeout_after_dispatch(_: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("response lost after request dispatch")

        client.app.state.provider_relay.transport = httpx.MockTransport(timeout_after_dispatch)
        unknown = client.post(
            "/v1/chat/completions", headers=headers,
            json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "unknown"}]},
        )
        wallet = client.app.state.toc_wallet.get_wallet("toc-request-account")
        with client.app.state.database.connect() as connection:
            rows = connection.execute(
                "SELECT status,review_reason,reserved_micro FROM toc_usage_reservations ORDER BY created_at,id"
            ).fetchall()

    assert unknown.status_code >= 500
    assert len(rows) == 2
    released = next(row for row in rows if row["status"] == "released")
    pending = next(row for row in rows if row["status"] == "pending_review")
    assert released["reserved_micro"] > 0
    assert pending["review_reason"] == "provider_outcome_unknown"
    assert int(wallet["reservedMicros"]) == pending["reserved_micro"] > 0


def test_toc_client_disconnect_keeps_stream_reservation_pending(tmp_path: Path) -> None:
    with relay_client(
        tmp_path,
        toc_shared_project_name="toc_shared",
        toc_public_base_url="https://api.example.test",
        toc_cookie_secure=False,
    ) as client:
        _, secret, _, _ = _configure_toc_text(client)
        relay = client.app.state.provider_relay
        relay.require_enabled = lambda: None
        relay.validate_text_operation = lambda *_args, **_kwargs: object()
        relay.validate_deepseek_text_payload = lambda *_args, **_kwargs: None

        async def hanging_stream(*_args, **_kwargs):
            yield b"data: {\"choices\":[{\"delta\":{\"content\":\"partial\"}}]}\n\n"
            await asyncio.Event().wait()

        relay.text_stream = hanging_stream
        principal = ApiPrincipal(id="toc-key-one", project_name="toc_shared")
        payload = {
            "safety_identifier": "test-user",
            "model": "glm-5.2",
            "messages": [{"role": "user", "content": "hello"}],
            "stream": True,
        }
        raw_body = json.dumps(payload).encode("utf-8")

        async def cancel_consumer() -> None:
            async with AsyncExitStack() as stack:
                scope = {
                    "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                    "method": "POST", "scheme": "https", "path": "/v1/chat/completions",
                    "raw_path": b"/v1/chat/completions", "query_string": b"",
                    "headers": [
                        (b"authorization", f"Bearer {secret}".encode()),
                        (b"content-type", b"application/json"),
                    ],
                    "server": ("api.example.test", 443), "client": ("test", 1234),
                    "app": client.app,
                    "state": {"model_quota_stack": stack, "request_id": "req-toc-client-disconnect"},
                }
                delivered = False

                async def receive():
                    nonlocal delivered
                    if delivered:
                        return {"type": "http.disconnect"}
                    delivered = True
                    return {"type": "http.request", "body": raw_body, "more_body": False}

                request = Request(scope, receive)
                response = await _text("chat", request, principal, payload)
                iterator = response.body_iterator
                first = await anext(iterator)
                assert b"partial" in first
                consumer = asyncio.create_task(anext(iterator))
                await asyncio.sleep(0)
                consumer.cancel()
                try:
                    await consumer
                except asyncio.CancelledError:
                    pass
                await asyncio.sleep(0.05)

        client.portal.call(cancel_consumer)
        wallet = client.app.state.toc_wallet.get_wallet("toc-request-account")
        with client.app.state.database.connect() as connection:
            reservation = connection.execute(
                "SELECT status,review_reason,reserved_micro FROM toc_usage_reservations "
                "WHERE source_request_id='req-toc-client-disconnect'"
            ).fetchone()

    assert reservation["status"] == "pending_review"
    assert reservation["review_reason"] == "provider_outcome_unknown"
    assert int(wallet["reservedMicros"]) == reservation["reserved_micro"] > 0


def test_toc_video_task_settles_real_usage_and_releases_confirmed_failure(historical_video_wallet, tmp_path: Path) -> None:
    upstream_status = {"value": "succeeded"}
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if request.method == "POST":
            return httpx.Response(200, json={"id": "ark-video-task", "status": "queued"})
        if request.method == "DELETE":
            return httpx.Response(200, json={"id": "ark-video-task", "status": "cancelled"})
        if upstream_status["value"] == "failed":
            return httpx.Response(
                200,
                json={"id": "ark-video-task", "status": "failed", "error": {"code": "provider_task_failed", "message": "failed"}},
            )
        return httpx.Response(
            200,
            json={
                "id": "ark-video-task", "status": "succeeded",
                "resolution": "720p", "duration": 8,
            },
        )

    with relay_client(
        tmp_path,
        toc_shared_project_name="toc_shared",
        toc_public_base_url="https://api.example.test",
        toc_cookie_secure=False,
    ) as client:
        _, secret, _, _ = _configure_toc_video(client)
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}", "Idempotency-Key": "video-success-1"}
        body = {
            "model": "doubao-seedance-2.5", "duration": 10, "resolution": "720p",
            "content": [{"type": "text", "text": "A short generated video"}],
        }
        created = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **body})
        task_id = created.json()["id"]
        assert created.status_code == 200, created.text
        assert client.app.state.toc_wallet.get_wallet("toc-request-account")["reservedMicros"] == "500000"

        repeated = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **body})
        assert repeated.status_code == 200
        assert repeated.json()["id"] == task_id
        assert calls == ["POST"]

        completed = client.get(f"/api/v3/contents/generations/tasks/{task_id}", headers=headers)
        assert completed.status_code == 200, completed.text
        wallet_after_success = client.app.state.toc_wallet.get_wallet("toc-request-account")
        assert wallet_after_success["availableMicros"] == "600000"
        assert wallet_after_success["reservedMicros"] == "0"
        with client.app.state.database.connect() as connection:
            completed_reservation = connection.execute(
                "SELECT status,actual_micro FROM toc_usage_reservations WHERE idempotency_key='video-success-1'"
            ).fetchone()
            completed_usage = connection.execute(
                "SELECT status,video_seconds FROM inference_usage WHERE task_id=?", (task_id,)
            ).fetchone()
        assert completed_reservation["status"] == "settled"
        assert completed_reservation["actual_micro"] == 400_000
        assert completed_usage["status"] == "succeeded"
        assert completed_usage["video_seconds"] == 8

        upstream_status["value"] = "failed"
        failure_headers = {
            "Authorization": f"Bearer {secret}", "Idempotency-Key": "video-failed-1",
        }
        failed_create = client.post(
            "/api/v3/contents/generations/tasks", headers=failure_headers,
            json={"safety_identifier": "test-user", **body, "content": [{"type": "text", "text": "A failing generated video"}]},
        )
        failed_id = failed_create.json()["id"]
        failed_poll = client.get(f"/api/v3/contents/generations/tasks/{failed_id}", headers=failure_headers)
        assert failed_poll.status_code == 200, failed_poll.text
        wallet_after_failure = client.app.state.toc_wallet.get_wallet("toc-request-account")
        with client.app.state.database.connect() as connection:
            failed_reservation = connection.execute(
                "SELECT status,actual_micro FROM toc_usage_reservations WHERE idempotency_key='video-failed-1'"
            ).fetchone()
        assert failed_reservation["status"] == "released"
        assert failed_reservation["actual_micro"] == 0
        assert wallet_after_failure == wallet_after_success

        cancel_headers = {
            "Authorization": f"Bearer {secret}", "Idempotency-Key": "video-canceled-1",
        }
        canceled_create = client.post(
            "/api/v3/contents/generations/tasks", headers=cancel_headers,
            json={"safety_identifier": "test-user", **body, "content": [{"type": "text", "text": "A canceled generated video"}]},
        )
        canceled_id = canceled_create.json()["id"]
        canceled = client.delete(
            f"/api/v3/contents/generations/tasks/{canceled_id}", headers=cancel_headers,
        )
        wallet_after_cancel = client.app.state.toc_wallet.get_wallet("toc-request-account")
        with client.app.state.database.connect() as connection:
            canceled_reservation = connection.execute(
                "SELECT status,actual_micro FROM toc_usage_reservations WHERE idempotency_key='video-canceled-1'"
            ).fetchone()
        assert canceled.status_code == 204
        assert canceled_reservation["status"] == "released"
        assert canceled_reservation["actual_micro"] == 0
        assert wallet_after_cancel == wallet_after_success


def test_toc_video_submit_timeout_keeps_unknown_reservation(historical_video_wallet, tmp_path: Path) -> None:
    def timeout(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("submit response lost")

    with relay_client(
        tmp_path,
        toc_shared_project_name="toc_shared",
        toc_public_base_url="https://api.example.test",
        toc_cookie_secure=False,
    ) as client:
        _, secret, _, _ = _configure_toc_video(client)
        client.app.state.provider_relay.transport = httpx.MockTransport(timeout)
        response = client.post(
            "/api/v3/contents/generations/tasks",
            headers={"Authorization": f"Bearer {secret}", "Idempotency-Key": "video-timeout-1"},
            json={"safety_identifier": "test-user",
                "model": "doubao-seedance-2.5", "duration": 10, "resolution": "720p",
                "content": [{"type": "text", "text": "A video with unknown submit result"}],
            },
        )
        wallet = client.app.state.toc_wallet.get_wallet("toc-request-account")
        with client.app.state.database.connect() as connection:
            reservation = connection.execute(
                "SELECT status,review_reason,reserved_micro,provider_task_id FROM toc_usage_reservations "
                "WHERE idempotency_key='video-timeout-1'"
            ).fetchone()

    assert response.status_code >= 500
    assert reservation["status"] == "pending_review"
    assert reservation["review_reason"] == "provider_outcome_unknown"
    assert reservation["provider_task_id"] is not None
    assert int(wallet["reservedMicros"]) == reservation["reserved_micro"] > 0


def test_toc_video_usage_is_recovered_after_wallet_service_restart(historical_video_wallet, tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"id": "ark-recovery-task", "status": "queued"})
        return httpx.Response(
            200,
            json={"id": "ark-recovery-task", "status": "succeeded", "resolution": "720p", "duration": 8},
        )

    with relay_client(
        tmp_path,
        toc_shared_project_name="toc_shared",
        toc_public_base_url="https://api.example.test",
        toc_cookie_secure=False,
    ) as client:
        key_id, secret, _, _ = _configure_toc_video(client)
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(handler)
        created = client.post(
            "/api/v3/contents/generations/tasks",
            headers={"Authorization": f"Bearer {secret}", "Idempotency-Key": "video-recovery-1"},
            json={"safety_identifier": "test-user",
                "model": "doubao-seedance-2.5", "duration": 10, "resolution": "720p",
                "content": [{"type": "text", "text": "A recoverable video"}],
            },
        )
        task_id = created.json()["id"]
        principal = ApiPrincipal(id=key_id, project_name="toc_shared")

        # Simulate a crash after the provider usage row is committed but before
        # the wallet transaction can settle its reservation.
        client.portal.call(relay.refresh_video, principal, task_id)
        with client.app.state.database.connect() as connection:
            assert connection.execute(
                "SELECT status FROM toc_usage_reservations WHERE idempotency_key='video-recovery-1'"
            ).fetchone()[0] == "reserved"
            assert connection.execute(
                "SELECT status FROM inference_usage WHERE task_id=?", (task_id,)
            ).fetchone()[0] == "succeeded"

        restarted_wallet = TocWalletService(client.app.state.database, client.app.state.billing)

        async def run_recovery_once() -> None:
            worker = asyncio.create_task(restarted_wallet.maintenance_loop(relay))
            await asyncio.sleep(0.1)
            worker.cancel()
            try:
                await worker
            except asyncio.CancelledError:
                pass

        client.portal.call(run_recovery_once)
        wallet = restarted_wallet.get_wallet("toc-request-account")
        with client.app.state.database.connect() as connection:
            reservation = connection.execute(
                "SELECT status,actual_micro FROM toc_usage_reservations WHERE idempotency_key='video-recovery-1'"
            ).fetchone()

    assert reservation["status"] == "settled"
    assert reservation["actual_micro"] == 400_000
    assert wallet["availableMicros"] == "600000"
    assert wallet["reservedMicros"] == "0"


def test_existing_tob_model_calls_bypass_toc_wallet_reservations(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="mock-glm-5.2",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(_successful_chat)
        client.app.state.toc_wallet.account_for_key = lambda _api_key_id: None

        def fail_if_reserved(*_args, **_kwargs):
            raise AssertionError("ToB requests must not enter the ToC wallet reservation path")

        client.app.state.toc_wallet.reserve_model_request = fail_if_reserved
        response = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "ToB"}]},
        )
        with client.app.state.database.connect() as connection:
            toc_reservations = connection.execute("SELECT COUNT(*) FROM toc_usage_reservations").fetchone()[0]

    assert response.status_code == 200, response.text
    assert toc_reservations == 0


def test_personal_key_cannot_submit_even_with_legacy_video_channel(tmp_path):
    with relay_client(tmp_path, toc_shared_project_name="toc_shared") as client:
        _, token, _, _ = _configure_toc_video(client)
        headers = {"Authorization": "Bearer " + token, "Idempotency-Key": "blocked"}
        assert "seedance" not in client.get("/v1/models", headers=headers).text
        assert "seedance" not in client.get("/v1/pricing", headers=headers).text
        response = client.post("/api/v3/contents/generations/tasks", headers=headers, json={
            "model": "doubao-seedance-2.5", "safety_identifier": "test-user",
            "content": [{"type": "text", "text": "paper boat"}]})
        assert response.status_code == 403
        with client.app.state.database.connect() as db:
            assert not db.execute("SELECT 1 FROM toc_usage_reservations").fetchone()
