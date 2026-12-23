from app.channel_health import ChannelHealth
from app.security import ApiPrincipal
import httpx
import json
import pytest
import asyncio
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from test_vega_image_vl import _configured_tokenhub_client
from test_provider_relay import provision, relay_client


def two_channels(client, provider, alias):
    _, key, first = provision(client, provider=provider, alias=alias, upstream_model="ignored")
    relay = client.app.state.provider_relay
    second = relay.create_channel(project_name="relay_project", name="second", provider=provider,
                                  config={}, secret="second-placeholder-secret", actor_id="admin")
    group = next(item for item in relay.project_models("relay_project") if item["model"] == alias)
    relay.set_model_channel_group("relay_project", alias,
                                  [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}],
                                  True, group["version"], "admin")
    return key, relay, first, second


def test_resilient_selection_skips_open_and_previously_attempted_channels(tmp_path):
    with relay_client(tmp_path) as client:
        key_id, _, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark", config={}, secret="placeholder-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "glm-5.2")
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": first["id"], "weight": 99}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin")
        relay.routing_random = lambda: 0
        principal = ApiPrincipal(key_id, "relay_project")
        expected = relay.resolve(principal, "glm-5.2", operation="chat")
        other = second["id"] if expected.channel_id == first["id"] else first["id"]
        alternative = relay.resolve(principal, "glm-5.2", operation="chat", resilient=True, excluded_channels={expected.channel_id})
        assert alternative.channel_id == other
        health = ChannelHealth(relay.database, threshold=1, cooldown_seconds=60)
        health.failure(health.acquire("relay_project", "glm-5.2", expected.channel_id), "connect")
        assert relay.resolve(principal, "glm-5.2", operation="chat", resilient=True).channel_id == other


def test_provider_unauthorized_opens_channel_without_replaying_and_routes_next_request(tmp_path):
    with relay_client(tmp_path) as client:
        key, relay, _, _ = two_channels(client, "volcengine_ark", "glm-5.2")
        relay.routing_random = lambda: 0
        relay.channel_health.threshold = 1
        key_id = client.app.state.database
        with key_id.connect() as connection:
            principal_id = connection.execute("SELECT id FROM api_keys WHERE project_name='relay_project'").fetchone()[0]
        principal = ApiPrincipal(principal_id, "relay_project")
        broken = relay.resolve(principal, "glm-5.2", operation="chat")
        attempts = []

        def handle(request):
            attempts.append(request.headers["authorization"])
            if request.headers["authorization"] == "Bearer " + broken.secret:
                return httpx.Response(401, json={"error": {"message": "invalid upstream credential"}})
            return httpx.Response(200, json={"id": "ok", "model": "upstream", "choices": [], "usage": {"total_tokens": 1}})

        relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key}
        payload = {"model": "glm-5.2", "messages": []}
        rejected = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert rejected.status_code == 502
        assert rejected.json()["error"]["code"] == "model_service_unavailable"
        assert len(attempts) == 1
        with relay.database.connect() as connection:
            health = connection.execute("SELECT state,failure_count,last_error_class FROM channel_health WHERE project_name=? AND model_alias=? AND channel_id=?", ("relay_project", "glm-5.2", broken.channel_id)).fetchone()
            assert tuple(health) == ("open", 1, "authentication")
        next_request = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert next_request.status_code == 200
        assert len(attempts) == 2 and attempts[-1] != attempts[0]


@pytest.mark.parametrize("path,payload", [
    ("/v1/chat/completions", {"model": "glm-5.2", "messages": []}),
    ("/v1/responses", {"model": "glm-5.2", "input": "hello"}),
])
def test_text_connect_failure_switches_once_but_read_timeout_never_replays(tmp_path, path, payload):
    for error_type, expected_status, expected_calls in ((httpx.ConnectError, 200, 2), (httpx.ReadTimeout, 504, 1)):
        with relay_client(tmp_path / error_type.__name__) as client:
            key_id, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
            relay = client.app.state.provider_relay
            second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark", config={}, secret="second-secret", actor_id="admin")
            group = next(item for item in relay.project_models("relay_project") if item["model"] == "glm-5.2")
            relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin", "automatic")
            relay.routing_random = lambda: 0
            attempted = []
            def handle(request):
                attempted.append(request.headers["authorization"])
                if len(attempted) == 1:
                    raise error_type("simulated failure", request=request)
                if path == "/v1/responses":
                    return httpx.Response(200, json={"id": "provider-response-id", "output": [], "usage": {"total_tokens": 1}})
                return httpx.Response(200, json={"id": "provider-response-id", "model": "upstream", "choices": [], "usage": {"total_tokens": 1}})
            relay.transport = httpx.MockTransport(handle)
            with patch.object(relay.dynamic_weights, "snapshot", wraps=relay.dynamic_weights.snapshot) as score:
                response = client.post(path, headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user", **payload})
            operation = "responses" if path.endswith("/responses") else "chat"
            assert len(score.call_args_list) == expected_calls
            assert all(call.args == ("relay_project", "glm-5.2", operation, "sync") for call in score.call_args_list)
            assert response.status_code == expected_status
            assert len(attempted) == expected_calls
            if expected_calls == 2:
                assert attempted[0] != attempted[1]
                with relay.database.connect() as connection:
                    assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 1


def test_nonstream_text_scores_full_response_without_changing_usage_count(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(200, json={
            "id": "provider-response", "choices": [], "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
        }))
        response = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer " + key},
            json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "hello"}]},
        )
        assert response.status_code == 200, response.text
        with relay.database.connect() as connection:
            metric = connection.execute(
                "SELECT status,duration_ms,response_mode,score_duration_ms FROM provider_request_metrics WHERE operation='chat'"
            ).fetchone()
            successful_usage = connection.execute(
                "SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'"
            ).fetchone()[0]
        assert metric["status"] == "succeeded"
        assert metric["response_mode"] == "sync"
        assert metric["score_duration_ms"] == metric["duration_ms"]
        assert successful_usage == 1


def test_stream_connect_failure_switches_before_any_output(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "glm-5.2")
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin", "automatic")
        relay.routing_random = lambda: 0
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, text='data: {"id":"ok","model":"upstream","choices":[]}\n\ndata: [DONE]\n\n')
        relay.transport = httpx.MockTransport(handle)
        with patch.object(relay.dynamic_weights, "snapshot", wraps=relay.dynamic_weights.snapshot) as score:
            response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [], "stream": True})
        assert len(score.call_args_list) == 2
        assert all(call.args == ("relay_project", "glm-5.2", "chat", "stream") for call in score.call_args_list)
        assert response.status_code == 200
        assert '"id":"ok"' not in response.text
        assert '"model":"glm-5.2"' in response.text
        assert "upstream" not in response.text
        assert len(calls) == 2 and calls[0] != calls[1]


def test_stream_interruption_after_output_never_replays(tmp_path):
    class BrokenStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"id":"partial","choices":[]}\n\n'
            raise httpx.ReadError("interrupted")

    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "glm-5.2")
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin")
        calls = []
        def handle(request):
            calls.append(1)
            return httpx.Response(200, stream=BrokenStream())
        relay.transport = httpx.MockTransport(handle)
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [], "stream": True})
        assert '"id":"partial"' not in response.text
        assert '"code": "model_service_unavailable"' in response.text
        assert '"request_id": "req_' in response.text
        assert len(calls) == 1
        with relay.database.connect() as connection:
            metric = connection.execute("SELECT status,response_mode,score_duration_ms FROM provider_request_metrics WHERE operation='chat'").fetchone()
            assert tuple(metric) == ("unknown", "stream", None)


def test_embedding_connect_failure_switches_channel_and_records_usage_once(tmp_path):
    with relay_client(tmp_path) as client:
        key, relay, _, _ = two_channels(client, "volcengine_ark", "doubao-embedding-vision")
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"data": {"embedding": [0.1, 0.2]}, "usage": {"total_tokens": 2}})
        relay.transport = httpx.MockTransport(handle)
        response = client.post("/v1/embeddings", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": "hello"})
        assert response.status_code == 200, response.text
        assert response.json()["model"] == "doubao-embedding-vision"
        assert len(calls) == 2 and calls[0] != calls[1]
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 1
            metrics = connection.execute("SELECT channel_id,status,response_mode,score_duration_ms FROM provider_request_metrics WHERE operation='embeddings' ORDER BY rowid").fetchall()
            assert [row['status'] for row in metrics] == ['failed', 'succeeded']
            assert metrics[0]['channel_id'] != metrics[1]['channel_id']
            assert all(row['response_mode'] == 'sync' and row['score_duration_ms'] is not None for row in metrics)


def test_multimodal_embedding_retry_keeps_score_profile(tmp_path):
    with relay_client(tmp_path) as client:
        key, relay, first, second = two_channels(client, "volcengine_ark", "doubao-embedding-vision")
        relay.set_model_channel_group("relay_project", "doubao-embedding-vision",
            [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, 2, "admin", "automatic")
        calls = []
        def handle(request):
            calls.append(request)
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"data": [{"embedding": [0.1]}]})
        relay.transport = httpx.MockTransport(handle)
        with patch.object(relay.dynamic_weights, "snapshot", wraps=relay.dynamic_weights.snapshot) as score:
            response = client.post("/v1/embeddings/multimodal", headers={"Authorization": "Bearer " + key},
                                   json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": [{"type": "text", "text": "hello"}]})
        assert response.status_code == 200, response.text
        assert len(score.call_args_list) == 2
        assert all(call.args == ("relay_project", "doubao-embedding-vision", "embeddings_multimodal", "sync") for call in score.call_args_list)
        with relay.database.connect() as connection:
            rows = connection.execute("SELECT operation,score_operation,response_mode FROM provider_request_metrics ORDER BY rowid").fetchall()
        assert [tuple(row) for row in rows] == [("embeddings", "embeddings_multimodal", "sync")] * 2


def test_async_image_retry_keeps_submit_profile(tmp_path):
    with _configured_tokenhub_client(tmp_path, "image_profile") as (client, key, relay):
        group = next(model for model in relay.project_models("image_profile") if model["model"] == "vega-image-1.0-lite")
        second = relay.create_channel(project_name="image_profile", name="second", provider="vega", config={},
                                      secret=json.dumps({"apiKey": "second-placeholder-key"}), actor_id="admin")
        members = [{"channelId": group["channels"][0]["channelId"], "weight": 1}, {"channelId": second["id"], "weight": 1}]
        relay.set_model_channel_group("image_profile", "vega-image-1.0-lite", members, True, group["version"], "admin", "automatic")
        calls = []
        def handle(request):
            calls.append(request)
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"task_id": "image-task"})
        relay.transport = httpx.MockTransport(handle)
        with patch.object(relay.dynamic_weights, "snapshot", wraps=relay.dynamic_weights.snapshot) as score:
            response = client.post("/v1/images/tasks", headers={"Authorization": "Bearer " + key, "Idempotency-Key": "img-profile"},
                                   json={"safety_identifier": "test-user", "model": "vega-image-1.0-lite", "prompt": "lake"})
        assert response.status_code == 200, response.text
        assert len(score.call_args_list) == 2
        assert all(call.args == ("image_profile", "vega-image-1.0-lite", "image", "async_submit") for call in score.call_args_list)


def test_speech_connect_failure_switches_and_response_failures_do_not_replay(tmp_path):
    with relay_client(tmp_path) as client:
        key, relay, _, _ = two_channels(client, "volcengine_speech", "doubao-seed-tts-2.0")
        calls = []
        def handle(request):
            calls.append(request.headers["x-api-key"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, text='data: {"code":0,"data":"aGVsbG8="}\n')
        relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key}
        response = client.post("/v1/audio/speech", headers=headers,
                               json={"safety_identifier": "test-user", "model": "doubao-seed-tts-2.0", "input": "hello", "voice": "voice"})
        assert response.status_code == 200, response.text
        assert response.content == b"hello"
        assert len(calls) == 2 and calls[0] != calls[1]
        timeout_calls = []
        def timeout(request):
            timeout_calls.append(request.headers["x-api-key"])
            raise httpx.ReadTimeout("ambiguous", request=request)
        relay.transport = httpx.MockTransport(timeout)
        failed = client.post("/v1/audio/speech", headers=headers,
                             json={"safety_identifier": "test-user", "model": "doubao-seed-tts-2.0", "input": "hello", "voice": "voice"})
        assert failed.status_code == 504
        assert len(timeout_calls) == 1
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 1


def test_audio_generation_connect_failure_switches_channel(tmp_path):
    with relay_client(tmp_path) as client:
        key, relay, _, _ = two_channels(client, "volcengine_speech", "doubao-seed-audio-1.0")
        calls = []
        def handle(request):
            calls.append(request.headers["x-api-key"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, headers={"x-tt-logid": "audio-ok"},
                                  json={"data": {"audio": "YWJj", "original_duration": 2}})
        relay.transport = httpx.MockTransport(handle)
        response = client.post("/v1/audio/generations", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "doubao-seed-audio-1.0", "prompt": "rain"})
        assert response.status_code == 200, response.text
        assert len(calls) == 2 and calls[0] != calls[1]
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 1


def test_asr_connect_failure_retries_same_logical_task_and_pins_selected_channel(tmp_path, monkeypatch):
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *_args, **_kwargs: 2.0)
    with relay_client(tmp_path) as client:
        key, relay, _, _ = two_channels(client, "volcengine_speech", "doubao-seedasr-2.0")
        calls = []
        def handle(request):
            calls.append(request.headers["x-api-key"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, headers={"x-api-status-code": "20000000", "x-tt-logid": "asr-ok"}, json={})
        relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "asr-safe"}
        payload = {"model": "doubao-seedasr-2.0", "url": "https://cdn.example/input.mp3"}
        response = client.post("/v1/audio/transcriptions", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert response.status_code == 202, response.text
        assert client.post("/v1/audio/transcriptions", headers=headers, json={"safety_identifier": "test-user", **payload}).json()["id"] == response.json()["id"]
        assert len(calls) == 2 and calls[0] != calls[1]
        with relay.database.connect() as connection:
            task = connection.execute("SELECT channel_id,credential_id FROM inference_tasks WHERE idempotency_key='asr-safe'").fetchone()
            credentials = {}
            for row in connection.execute("SELECT channel_id,id,secret_ciphertext FROM provider_credentials WHERE status='active'"):
                credentials[relay.vault.decrypt(row["secret_ciphertext"])] = (row["channel_id"], row["id"])
            assert tuple(task) == credentials[calls[1]]
            assert connection.execute("SELECT COUNT(*) FROM inference_tasks WHERE idempotency_key='asr-safe'").fetchone()[0] == 1
            metrics = connection.execute("SELECT response_mode,score_duration_ms FROM provider_request_metrics WHERE operation='asr'").fetchall()
            assert len(metrics) == 2
            assert all(row['response_mode'] == 'async_submit' and row['score_duration_ms'] is not None for row in metrics)


def test_image_connection_failure_retries_one_logical_task(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="modeltop", alias="gpt-image-2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="modeltop", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "gpt-image-2")
        relay.set_model_channel_group("relay_project", "gpt-image-2", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin")
        relay.routing_random = lambda: 0
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"data": [{"b64_json": "aGVsbG8="}]})
        relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "safe-image"}
        payload = {"model": "gpt-image-2", "prompt": "cup"}
        response = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert response.status_code == 200, response.text
        assert len(calls) == 2 and calls[0] != calls[1]
        assert client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 200
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_tasks WHERE idempotency_key='safe-image'").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 1
            metrics = connection.execute("SELECT channel_id,status,response_mode,score_duration_ms FROM provider_request_metrics WHERE operation='image' ORDER BY rowid").fetchall()
            assert [row['status'] for row in metrics] == ['failed', 'succeeded']
            assert metrics[0]['channel_id'] != metrics[1]['channel_id']
            assert all(row['response_mode'] == 'sync' and row['score_duration_ms'] is not None for row in metrics)


def test_video_connection_failure_retries_one_logical_task(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="byteplus_modelark", alias="dreamina-seedance-2.0", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="byteplus_modelark", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "dreamina-seedance-2.0")
        relay.set_model_channel_group("relay_project", "dreamina-seedance-2.0", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin", "automatic")
        relay.routing_random = lambda: 0
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"id": "upstream-task"})
        relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "safe-video"}
        payload = {"model": "dreamina-seedance-2.0", "content": [{"type": "text", "text": "sea"}], "duration": 4}
        with patch.object(relay.dynamic_weights, "snapshot", wraps=relay.dynamic_weights.snapshot) as score:
            response = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert len(score.call_args_list) == 2
        assert all(call.args == ("relay_project", "dreamina-seedance-2.0", "video", "async_submit") for call in score.call_args_list)
        assert response.status_code == 200, response.text
        assert len(calls) == 2 and calls[0] != calls[1]
        assert client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 200
        with relay.database.connect() as connection:
            task = connection.execute("SELECT channel_id,credential_id FROM inference_tasks WHERE idempotency_key='safe-video'").fetchone()
            assert connection.execute("SELECT COUNT(*) FROM inference_tasks WHERE idempotency_key='safe-video'").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE task_id=(SELECT id FROM inference_tasks WHERE idempotency_key='safe-video')").fetchone()[0] == 0
            credentials = {}
            for channel in (first, second):
                credential = connection.execute("SELECT id,secret_ciphertext FROM provider_credentials WHERE channel_id=? AND status='active'", (channel["id"],)).fetchone()
                credentials["Bearer " + relay.vault.decrypt(credential["secret_ciphertext"])] = (channel["id"], credential["id"])
            assert tuple(task) == credentials[calls[1]]
            metrics = connection.execute("SELECT response_mode,duration_ms,score_duration_ms FROM provider_request_metrics WHERE operation='video'").fetchall()
            assert len(metrics) == 2
            assert all(row['response_mode'] == 'async_submit' and row['score_duration_ms'] == row['duration_ms'] for row in metrics)


def test_concurrent_video_key_does_not_duplicate_safe_fallback_submission(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="byteplus_modelark", alias="dreamina-seedance-2.0", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="byteplus_modelark", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "dreamina-seedance-2.0")
        relay.set_model_channel_group("relay_project", "dreamina-seedance-2.0", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin")
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"id": "upstream-task"})
        relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "parallel-safe-video"}
        payload = {"model": "dreamina-seedance-2.0", "content": [{"type": "text", "text": "sea"}], "duration": 4}
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(lambda _: client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload}), range(2)))
        assert all(response.status_code == 200 for response in responses)
        assert len(calls) == 2 and calls[0] != calls[1]
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_tasks WHERE idempotency_key='parallel-safe-video'").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE task_id=(SELECT id FROM inference_tasks WHERE idempotency_key='parallel-safe-video')").fetchone()[0] == 0


def test_video_ambiguous_read_timeout_does_not_switch_channels(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="byteplus_modelark", alias="dreamina-seedance-2.0", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="byteplus_modelark", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "dreamina-seedance-2.0")
        relay.set_model_channel_group("relay_project", "dreamina-seedance-2.0", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin")
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            raise httpx.ReadTimeout("response status unknown", request=request)
        relay.transport = httpx.MockTransport(handle)
        response = client.post("/api/v3/contents/generations/tasks", headers={"Authorization": "Bearer " + key, "Idempotency-Key": "ambiguous-video"}, json={"safety_identifier": "test-user", "model": "dreamina-seedance-2.0", "content": [{"type": "text", "text": "sea"}], "duration": 4})
        assert response.status_code == 504
        assert response.json()["error"]["code"] == "provider_response_timeout"
        assert len(calls) == 1
        with relay.database.connect() as connection:
            task = connection.execute("SELECT channel_id,status FROM inference_tasks WHERE idempotency_key='ambiguous-video'").fetchone()
            assert task["status"] == "failed"
            assert task["channel_id"] in {first["id"], second["id"]}
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE task_id=(SELECT id FROM inference_tasks WHERE idempotency_key='ambiguous-video')").fetchone()[0] == 0


def test_vega_image_connection_failure_uses_another_channel(tmp_path):
    with _configured_tokenhub_client(tmp_path, "vega-retry") as (client, key, relay):
        first = next(item for item in relay.project_models("vega-retry") if item["model"] == "vega-image-1.0-lite")
        second = relay.create_channel(project_name="vega-retry", name="second", provider="vega", config={}, secret=json.dumps({"apiKey": "another-tokenhub-placeholder"}), actor_id="admin")
        relay.set_model_channel_group("vega-retry", "vega-image-1.0-lite", [{"channelId": first["channels"][0]["channelId"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, first["version"], "admin")
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"task_id": "upstream-image"})
        relay.transport = httpx.MockTransport(handle)
        response = client.post("/v1/images/tasks", headers={"Authorization": "Bearer " + key, "Idempotency-Key": "vega-retry"}, json={"safety_identifier": "test-user", "model": "vega-image-1.0-lite", "prompt": "lake", "size": "1K"})
        assert response.status_code == 200, response.text
        assert len(calls) == 2 and calls[0] != calls[1]


@pytest.mark.parametrize("status", [429, 503])
def test_server_errors_open_circuit_without_replaying_accepted_attempt(status, tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "glm-5.2")
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin")
        relay.routing_random = lambda: 0
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            return httpx.Response(status if len(calls) <= 3 else 200, json={"choices": [], "usage": {"total_tokens": 1}})
        relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key}
        payload = {"model": "glm-5.2", "messages": []}
        for _ in range(3):
            assert client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == status
        assert len(calls) == 3 and len(set(calls)) == 1
        assert client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 200
        assert len(calls) == 4 and calls[3] != calls[0]


def test_retry_attempts_at_most_three_distinct_channels(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        channels = [first] + [relay.create_channel(project_name="relay_project", name=f"channel-{i}", provider="volcengine_ark", config={}, secret=f"placeholder-key-{i}", actor_id="admin") for i in range(3)]
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "glm-5.2")
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": c["id"], "weight": 1} for c in channels], True, group["version"], "admin")
        calls = []
        def handle(request):
            calls.append(request.headers["authorization"])
            raise httpx.ConnectError("simulated", request=request)
        relay.transport = httpx.MockTransport(handle)
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []})
        assert response.status_code == 502
        assert len(calls) == len(set(calls)) == 3


def test_retry_connect_timeout_uses_remaining_budget(tmp_path, monkeypatch):
    import time
    from types import SimpleNamespace
    from app import provider_relay
    now = [100.0]
    monkeypatch.setattr(provider_relay, "time", SimpleNamespace(monotonic=lambda: now[0], time=time.time))
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "glm-5.2")
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin")
        budgets = []
        def handle(request):
            budgets.append(request.extensions["timeout"]["connect"])
            if len(budgets) == 1:
                now[0] += 2
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"choices": []})
        relay.transport = httpx.MockTransport(handle)
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []})
        assert response.status_code == 200
        assert budgets == [10, 8]


def test_missing_video_task_id_is_not_treated_as_successful_probe(mock_video_grant, tmp_path):
    with relay_client(tmp_path, model_channel_failure_threshold=1) as client:
        _, key, channel = provision(client, provider="byteplus_modelark", alias="dreamina-seedance-2.0", upstream_model="ignored")
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(200, json={}))
        response = client.post("/api/v3/contents/generations/tasks", headers={"Authorization": "Bearer " + key, "Idempotency-Key": "invalid-video"}, json={"safety_identifier": "test-user", "model": "dreamina-seedance-2.0", "content": [{"type": "text", "text": "sea"}], "duration": 4})
        assert response.status_code == 502
        with relay.database.connect() as connection:
            row = connection.execute("SELECT state,failure_count FROM channel_health WHERE channel_id=?", (channel["id"],)).fetchone()
            assert tuple(row) == ("open", 1)


def test_cancelled_text_probe_releases_lease_without_replaying(tmp_path):
    with relay_client(tmp_path, model_channel_failure_threshold=1) as client:
        key_id, _, channel = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        key = ("relay_project", "glm-5.2", channel["id"])
        relay.channel_health.failure(relay.channel_health.acquire(*key), "connect")
        with relay.database.connect() as connection:
            connection.execute("UPDATE channel_health SET cooldown_until=0 WHERE channel_id=?", (channel["id"],))
        async def run():
            started = asyncio.Event()
            async def handle(_request):
                started.set()
                await asyncio.Event().wait()
            relay.transport = httpx.MockTransport(handle)
            task = asyncio.create_task(relay.text_json(ApiPrincipal(key_id, "relay_project"), "glm-5.2", "chat", {"model": "glm-5.2", "messages": []}))
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        asyncio.run(run())
        with relay.database.connect() as connection:
            row = connection.execute("SELECT state,failure_count,probe_token FROM channel_health WHERE channel_id=?", (channel["id"],)).fetchone()
            assert tuple(row) == ("open", 1, None)


def test_stream_error_event_does_not_clear_channel_failures(tmp_path):
    with relay_client(tmp_path, model_channel_failure_threshold=2) as client:
        _, key, channel = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        ticket = relay.channel_health.acquire("relay_project", "glm-5.2", channel["id"])
        relay.channel_health.failure(ticket, "connect")
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(200, text='data: {"error":{"message":"failed"}}\n\n'))
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [], "stream": True})
        assert '"error"' in response.text
        with relay.database.connect() as connection:
            row = connection.execute("SELECT state,failure_count FROM channel_health WHERE channel_id=?", (channel["id"],)).fetchone()
            assert tuple(row) == ("healthy", 1)


def test_concurrent_image_key_does_not_duplicate_fallback_generation(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="modeltop", alias="gpt-image-2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="modeltop", config={}, secret="second-secret", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "gpt-image-2")
        relay.set_model_channel_group("relay_project", "gpt-image-2", [{"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, group["version"], "admin")
        calls = []
        def handle(request):
            calls.append(1)
            if len(calls) == 1:
                raise httpx.ConnectError("simulated", request=request)
            return httpx.Response(200, json={"data": [{"b64_json": "aGVsbG8="}]})
        relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "parallel-fallback"}
        payload = {"model": "gpt-image-2", "prompt": "cup"}
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(lambda _: client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload}), range(2)))
        assert sorted(response.status_code for response in responses) in ([200, 200], [200, 409])
        assert len(calls) == 2
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_tasks WHERE idempotency_key='parallel-fallback'").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 1
