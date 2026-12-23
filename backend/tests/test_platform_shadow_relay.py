import asyncio
import json
import base64
import io
import uuid
from decimal import Decimal
import wave

import httpx

from app.billing import current_month
from app.provider_relay import _public_media_usage
from app.security import ApiPrincipal
from test_provider_relay import provision, relay_client


def _install_platform_prices(client, alias):
    manager = client.app.state.billing
    month = current_month()
    model = manager._catalog_model(alias)
    rules = manager._platform_rule_templates(model)
    with client.app.state.database.connect() as connection:
        connection.execute("INSERT OR IGNORE INTO billing_sales_card_resets(model_alias,effective_month) VALUES (?,?)", (alias, month))
        for rule in rules:
            metric, dimension = rule["metric"], rule["dimension"]
            connection.execute("UPDATE billing_sales_rates SET active=0 WHERE model_alias=? AND metric=? AND dimension=? AND effective_month=? AND active=1",
                               (alias, metric, dimension, month))
            revision = connection.execute("SELECT COALESCE(MAX(revision),0)+1 FROM billing_sales_rates WHERE model_alias=? AND metric=? AND dimension=? AND effective_month=?",
                                          (alias, metric, dimension, month)).fetchone()[0]
            connection.execute("INSERT INTO billing_sales_rates(id,model_alias,metric,dimension,effective_month,unit_size,unit_price_micros,revision,created_by) VALUES (?,?,?,?,?,?,?,?,?)",
                               (f"test_{uuid.uuid4().hex}", alias, metric, dimension, month, rule["unitSize"], 0, revision, "test"))


def _activate_platform_cutover(client, alias):
    _install_platform_prices(client, alias)
    with client.app.state.database.connect() as connection:
        connection.execute("INSERT INTO platform_meter_cutovers(effective_month) VALUES (?)", (current_month(),))


def test_media_usage_aggregates_dimensioned_durations_without_local_tokens():
    usage = _public_media_usage({
        "input_tokens": 55, "output_tokens": 0, "total_tokens": 55,
        "video_second:output:720p:video": Decimal("4.125"),
        "video_second:output:1080p:no_video": "2.250",
        "audio_second:output:mp3": Decimal("1.500"),
    })

    assert usage == {"output_video_seconds": 6.375, "output_audio_seconds": 1.5}


def test_media_usage_prefers_dimensioned_durations_when_base_metric_exists():
    usage = _public_media_usage({
        "video_second:output": 6.375,
        "video_second:output:720p:video": "4.125",
        "video_second:output:1080p:no_video": 2.25,
    })

    assert usage["output_video_seconds"] == 6.375


def test_audio_generation_uses_local_duration_and_reported_tokens(tmp_path):
    output = io.BytesIO()
    with wave.open(output, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(8000)
        writer.writeframes(bytes(16000))

    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_speech", alias="doubao-seed-audio-1.0", upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(
            200, headers={"x-tt-logid": "private-supplier-id"}, json={"data": {
                "audio": base64.b64encode(output.getvalue()).decode(),
                "url": "https://supplier.example.test/audio.wav",
                "duration": 90, "original_duration": 91,
            }, "usage": {"output_audio_seconds": 999, "supplier_cost": 123, "output_tokens": 417}},
        ))

        response = client.post("/v1/audio/generations", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "doubao-seed-audio-1.0", "prompt": "rain"})

        assert response.status_code == 200
        body = response.json()
        assert body["id"].startswith("req_")
        assert body["data"][0]["url"] == "https://supplier.example.test/audio.wav"
        assert "platform_media_status" not in body
        assert body["data"][0]["audio"]
        assert "supplier.example.test" in response.text
        assert body["data"][0]["duration"] == 1
        assert "original_duration" not in body["data"][0]
        assert body["usage"] == {"output_audio_seconds": 1, "output_tokens": 417}
        assert response.headers["x-request-id"] == body["id"]
        with client.app.state.database.connect() as connection:
            row = connection.execute("SELECT p.metrics_json,p.status,p.measurement_method,u.provider_request_id "
                                     "FROM platform_usage_measurements p JOIN inference_usage u ON u.id=p.usage_id").fetchone()
        assert json.loads(row["metrics_json"])["audio_second:output"] == "1.000"
        assert row["status"] == "complete" and row["measurement_method"] == "shadow_media"
        assert row["provider_request_id"] == "private-supplier-id"


def test_video_task_uses_locally_measured_output_duration_and_reported_tokens(mock_video_grant, tmp_path, monkeypatch):
    from app import provider_relay as provider_relay_module

    def measured(url, kind, **kwargs):
        assert url == "https://video-result.tos-cn-beijing.volces.com/result.mp4"
        assert kind == "video"
        assert kwargs["allowed_hosts"] == frozenset({"*.volces.com"})
        return Decimal("4.375")

    monkeypatch.setattr(provider_relay_module, "measure_remote_duration", measured)
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias="doubao-seedance-2.0-mini",
                              upstream_model="ignored")
        _activate_platform_cutover(client, "doubao-seedance-2.0-mini")
        calls = []

        def handler(request):
            calls.append(request.url.path)
            if request.method == "POST":
                return httpx.Response(200, headers={"x-request-id": "supplier-submit"}, json={"id": "task-1"})
            return httpx.Response(200, headers={"x-request-id": "supplier-query"}, json={
                "status": "succeeded", "content": {"video_url": "https://video-result.tos-cn-beijing.volces.com/result.mp4"},
                "duration": 900, "resolution": "720p", "usage": {"completion_tokens": 8000, "supplier_cost": 123},
            })

        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": "Bearer " + key}
        created = client.post("/api/v3/contents/generations/tasks", headers=headers, json={
            "model": "doubao-seedance-2.0-mini", "content": [{"type": "text", "text": "ocean"}],
            "safety_identifier": "artist_17",
            "duration": 5, "resolution": "720p",
        })
        finished = client.get(f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers)
        replayed = client.get(f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers)

        assert created.status_code == finished.status_code == replayed.status_code == 200
        body = finished.json()
        assert replayed.json()["usage"] == body["usage"]
        assert body["status"] == "succeeded"
        assert body["usage"]["output_video_seconds"] == 4.375
        assert body["usage"]["completion_tokens"] == 8000
        assert not {"input_tokens", "total_tokens", "output_tokens"} & body["usage"].keys()
        assert body["duration"] == 4.375
        assert body["content"]["video_url"] == "https://video-result.tos-cn-beijing.volces.com/result.mp4"
        assert "video-result.tos-cn-beijing.volces.com" in json.dumps(body)
        assert "supplier_cost" not in json.dumps(body)
        with client.app.state.database.connect() as connection:
            row = connection.execute("SELECT p.metrics_json,p.status,u.video_seconds "
                                     "FROM platform_usage_measurements p JOIN inference_usage u ON u.id=p.usage_id").fetchone()
            assert connection.execute("SELECT COUNT(*) FROM platform_usage_measurements").fetchone()[0] == 1
        assert row["status"] == "complete"
        assert json.loads(row["metrics_json"])["video_second:output:720p:no_video"] == "4.375"
        assert row["video_seconds"] == 900
        assert calls == ["/api/v3/contents/generations/tasks", "/api/v3/contents/generations/tasks/task-1"]


def test_multimodal_embedding_measures_video_input_before_supplier_request(tmp_path, monkeypatch):
    from app import provider_relay as provider_relay_module

    def measured(url, kind, **kwargs):
        assert url == "https://media.example/video.mp4"
        assert kind == "video"
        return Decimal("1.750")

    monkeypatch.setattr(provider_relay_module, "measure_remote_duration", measured)
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias="doubao-embedding-vision", upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(
            200, json={"data": [{"embedding": [0.1]}], "usage": {"prompt_tokens": 999, "cost": 20}},
        ))
        response = client.post("/v1/embeddings/multimodal", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user",
            "model": "doubao-embedding-vision",
            "input": [{"type": "video_url", "video_url": {"url": "https://media.example/video.mp4"}}],
        })

        assert response.status_code == 200, response.text
        assert response.json()["usage"]["input_video_seconds"] == 1.75
        assert response.json()["usage"]["prompt_tokens"] == 999
        assert not {"input_tokens", "output_tokens", "total_tokens", "cost"} & response.json()["usage"].keys()
        with client.app.state.database.connect() as connection:
            row = connection.execute("SELECT metrics_json,status FROM platform_usage_measurements").fetchone()
            metric = connection.execute("SELECT operation,score_operation,response_mode,score_duration_ms FROM provider_request_metrics").fetchone()
        assert metric["operation"] == "embeddings" and metric["score_operation"] == "embeddings_multimodal"
        assert metric["response_mode"] == "sync" and metric["score_duration_ms"] is not None
        assert row["status"] == "complete"
        assert json.loads(row["metrics_json"])["video_second:input"] == "1.750"


def test_multimodal_embedding_rejects_unmeasurable_video_before_supplier_request(tmp_path, monkeypatch):
    from app import provider_relay as provider_relay_module
    from app.platform_media_meter import MediaMeasurementError

    def unavailable(*args, **kwargs):
        raise MediaMeasurementError("fixture cannot be measured")

    monkeypatch.setattr(provider_relay_module, "measure_remote_duration", unavailable)
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias="doubao-embedding-vision", upstream_model="ignored")
        calls = []
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda request: calls.append(request) or httpx.Response(
            200, json={"data": [{"embedding": [0.1]}]},
        ))
        response = client.post("/v1/embeddings/multimodal", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user",
            "model": "doubao-embedding-vision",
            "input": [{"type": "video_url", "video_url": {"url": "https://media.example/video.mp4"}}],
        })

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "embedding_video_measurement_failed"
        assert calls == []


def test_undocumented_video_output_host_preserves_success_and_marks_usage_pending(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="vega", alias="vega-1.0-lite", upstream_model="ignored")

        def respond(request):
            if request.method == "POST":
                return httpx.Response(201, json={"id": "tokenhub-video-task", "status": "queued"})
            return httpx.Response(200, json={
                "id": "tokenhub-video-task", "status": "succeeded",
                "content": {"video_url": "https://unconfirmed.example/video.mp4"},
                "usage": {"output_seconds": 77, "supplier_cost": 123},
            })

        client.app.state.provider_relay.transport = httpx.MockTransport(respond)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "pending-video"}
        created = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user",
            "model": "vega-1.0-lite", "content": [{"type": "text", "text": "ocean"}],
        })
        assert created.status_code == 200, created.text
        finished = client.get(f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers)

        assert created.status_code == finished.status_code == 200
        body = finished.json()
        assert body["status"] == "succeeded"
        assert body["platform_usage_status"] == "pending"
        assert "usage" not in body
        assert body["content"]["video_url"] == "https://unconfirmed.example/video.mp4"
        assert "supplier_cost" not in json.dumps(body)
        with client.app.state.database.connect() as connection:
            row = connection.execute("SELECT status,pending_reason FROM platform_usage_measurements").fetchone()
            task = connection.execute("SELECT result_url,metadata_json FROM inference_tasks WHERE id=?",
                                       (created.json()["id"],)).fetchone()
        assert row["status"] == "pending"
        assert row["pending_reason"] == "video_output_measurement_unknown"
        assert task["result_url"] == "https://unconfirmed.example/video.mp4"
        assert "unconfirmed.example" not in task["metadata_json"]


def test_speech_shadow_measures_normalized_text_without_changing_audio_response(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_speech", alias="doubao-seed-tts-2.0", upstream_model="ignored")
        encoded = base64.b64encode(b"mock-mp3").decode()
        client.app.state.provider_relay.transport = httpx.MockTransport(
            lambda _: httpx.Response(200, text=f'data: {{"code":0,"data":"{encoded}"}}\n\n')
        )
        response = client.post("/v1/audio/speech", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "doubao-seed-tts-2.0", "input": " 你好🌟 ", "voice": "voice"})
        assert response.status_code == 200 and response.content == b"mock-mp3"
        with client.app.state.database.connect() as connection:
            row = connection.execute("SELECT p.metrics_json,p.meter_version,p.measurement_method,u.input_characters "
                                     "FROM platform_usage_measurements p JOIN inference_usage u ON u.id=p.usage_id").fetchone()
        assert row is not None
        assert json.loads(row["metrics_json"])["characters"] == 3
        assert row["meter_version"] == "tts-v1" and row["measurement_method"] == "shadow_media"
        assert row["input_characters"] == 3


def test_active_cutover_speech_returns_platform_request_and_usage_headers(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_speech", alias="doubao-seed-tts-2.0", upstream_model="ignored")
        _activate_platform_cutover(client, "doubao-seed-tts-2.0")
        encoded = base64.b64encode(b"mock-mp3").decode()
        client.app.state.provider_relay.transport = httpx.MockTransport(
            lambda _: httpx.Response(200, headers={"x-tt-logid": "private-supplier-request",
                                                     "x-provider-debug": "private-custom-header"},
                                     text=f'data: {{"code":0,"data":"{encoded}"}}\n\n')
        )
        response = client.post("/v1/audio/speech", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "doubao-seed-tts-2.0", "input": " 你好🌟 ", "voice": "voice"})
        assert response.status_code == 200 and response.content == b"mock-mp3"
        assert response.headers["x-request-id"].startswith("req_")
        assert response.headers["x-request-id"] != "private-supplier-request"
        assert response.headers["x-platform-request-id"] == response.headers["x-request-id"]
        assert response.headers["x-platform-usage-status"] == "complete"
        assert response.headers["x-platform-usage-characters"] == "3"
        assert not any(header.endswith("-tokens") for header in response.headers)
        assert "private-supplier-request" not in response.headers.values()
        assert "x-provider-debug" not in response.headers and "private-custom-header" not in response.headers.values()
        with client.app.state.database.connect() as connection:
            row = connection.execute("SELECT request_id FROM inference_usage").fetchone()
        assert row["request_id"] == response.headers["x-request-id"]


def test_active_cutover_embeddings_preserves_reported_usage_and_filters_supplier_fields(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias="doubao-embedding-vision", upstream_model="ignored")
        _activate_platform_cutover(client, "doubao-embedding-vision")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(
            200, headers={"x-request-id": "private-supplier-request"},
            json={"id": "private-id", "object": "provider_embedding", "provider": "private-provider",
                  "model": "private-model", "data": {"object": "embedding", "embedding": [0.1, 0.2],
                  "private_channel": "secret"}, "usage": {"prompt_tokens": 9000, "total_tokens": 9000,
                  "supplier_extra": "secret"}},
        ))
        response = client.post("/v1/embeddings", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": "hello"})
        assert response.status_code == 200
        body = response.json()
        assert body["model"] == "doubao-embedding-vision"
        assert body["object"] == "list"
        assert body["data"] == [{"object": "embedding", "index": 0, "embedding": [0.1, 0.2]}]
        assert "private-id" not in response.text and "private-provider" not in response.text
        assert "private-model" not in response.text and "private_channel" not in response.text
        assert "supplier_extra" not in response.text
        assert body["usage"] == {"prompt_tokens": 9000, "total_tokens": 9000,
                                 "input_images": 0, "input_video_seconds": 0}
        assert response.headers["x-request-id"].startswith("req_")
        assert response.headers["x-request-id"] != "private-supplier-request"


def test_image_shadow_counts_only_successful_outputs_and_replay_does_not_duplicate(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="modeltop", alias="gpt-image-2", upstream_model="ignored")
        _activate_platform_cutover(client, "gpt-image-2")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, json={
            "data": [{"url": "https://example.test/ok.png"},
                     {"url": "https://example.test/failed.png", "error": "failed"}],
            "provider": "private-provider", "request_id": "private-upstream-id",
            "supplier_extra": "must-not-leak", "tokenhub_usage": {"supplier_cost": 12},
            "usage": {"output_tokens": 9999},
        }))
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "image-shadow"}
        payload = {"model": "gpt-image-2", "prompt": "猫"}
        first = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload})
        replay = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert first.status_code == replay.status_code == 200
        assert first.json()["id"] == replay.json()["id"]
        assert first.json()["object"] == "list"
        assert first.json()["model"] == "gpt-image-2"
        assert "supplier_extra" not in first.text and "tokenhub_usage" not in first.text
        assert "private-provider" not in first.text and "private-upstream-id" not in first.text
        assert "platform_media_status" not in first.json()
        assert first.json()["data"] == [{"url": "https://example.test/ok.png"}]
        assert first.json()["usage"] == {"output_tokens": 9999, "input_images": 0, "output_images": 1}
        assert replay.json()["usage"] == first.json()["usage"]
        with client.app.state.database.connect() as connection:
            rows = connection.execute("SELECT metrics_json,meter_version,measurement_method FROM platform_usage_measurements").fetchall()
            metadata = connection.execute("SELECT metadata_json FROM inference_tasks").fetchone()[0]
        assert len(rows) == 1
        assert "https://example.test/ok.png" in metadata
        assert json.loads(rows[0]["metrics_json"])["image:output"] == 1
        assert rows[0]["meter_version"] == "image-v1" and rows[0]["measurement_method"] == "shadow_media"


def test_customer_errors_hide_supplier_text_ids_and_headers(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="private-upstream")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(
            401, headers={"X-Provider-Id": "private-provider-id", "X-Request-Id": "private-request-id"},
            json={"error": {"message": "private channel secret rejected"}},
        ))
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "hi"}]})
        assert response.status_code == 502
        assert response.json()["error"]["code"] == "model_service_unavailable"
        assert response.json()["request_id"] == response.headers["x-request-id"]
        assert "private" not in response.text.lower()
        assert "x-provider-id" not in response.headers
        assert "private-provider-id" not in response.headers.values()


def test_cutover_hides_unready_models_blocks_routing_and_pauses_only_the_selected_operation(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="private-upstream")
        with client.app.state.database.connect() as connection:
            connection.execute("DELETE FROM billing_sales_rates WHERE model_alias='glm-5.2'")
            connection.execute("DELETE FROM billing_sales_card_resets WHERE model_alias='glm-5.2'")
            connection.execute("INSERT INTO platform_meter_cutovers(effective_month) VALUES (?)", (current_month(),))
        headers = {"Authorization": "Bearer " + key}
        hidden = client.get("/v1/models", headers=headers)
        assert hidden.status_code == 200 and hidden.json()["data"] == []
        blocked = client.post("/v1/chat/completions", headers=headers,
                              json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "hi"}]})
        assert blocked.status_code == 503
        assert blocked.json()["error"]["code"] == "model_meter_not_ready"

        _install_platform_prices(client, "glm-5.2")
        visible = client.get("/v1/models", headers=headers)
        assert len(visible.json()["data"]) == 1
        assert "provider" not in visible.json()["data"][0]
        assert "providers" not in visible.json()["data"][0]

        with client.app.state.database.connect() as connection:
            connection.execute("INSERT INTO platform_meter_operation_controls(model_alias,operation,status,reason,updated_by) "
                               "VALUES ('glm-5.2','chat','paused','incident test','test')")
        paused = client.post("/v1/chat/completions", headers=headers,
                             json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "hi"}]})
        assert paused.status_code == 503
        assert paused.json()["error"]["code"] == "model_operation_paused"
        remaining = client.get("/v1/models", headers=headers)
        assert len(remaining.json()["data"]) == 1
        assert remaining.json()["data"][0]["capabilities"]["chat"] is False
        assert remaining.json()["data"][0]["capabilities"]["responses"] is True


def test_active_cutover_returns_reported_tokens_and_platform_response_id(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="private-upstream")
        _activate_platform_cutover(client, "glm-5.2")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, json={
            "id": "private-upstream-response", "model": "private-upstream",
            "choices": [{"message": {"role": "assistant", "content": "ok"}}],
            "usage": {"prompt_tokens": 9000, "completion_tokens": 7000, "total_tokens": 16000},
            "system_fingerprint": "private-fingerprint", "provider_debug": "private-channel-details",
        }))
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "hi"}]})
        assert response.status_code == 200
        body = response.json()
        assert body["id"].startswith("chatcmpl-") and body["id"] != "private-upstream-response"
        assert body["model"] == "glm-5.2"
        assert body["usage"] == {"prompt_tokens": 9000, "completion_tokens": 7000, "total_tokens": 16000}
        assert "private-fingerprint" not in response.text and "private-channel-details" not in response.text
        assert response.headers["x-request-id"].startswith("req_")
        with client.app.state.database.connect() as connection:
            method = connection.execute("SELECT measurement_method FROM platform_usage_measurements").fetchone()[0]
        assert method == "platform_tokenizer"


def test_chat_and_responses_normalize_nested_supplier_fields_and_ids(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="private-upstream-model")
        _activate_platform_cutover(client, "deepseek-v4-pro")

        def handler(request):
            if request.url.path.endswith("/chat/completions"):
                return httpx.Response(200, json={
                    "id": "private-chat-id", "object": "chat.completion", "model": "private-model",
                    "provider_debug": "private-channel", "system_fingerprint": "private-fingerprint",
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": "hello",
                                 "private_channel": "secret"}, "finish_reason": "stop", "vendor_score": 99}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 1000, "total_tokens": 2000,
                              "supplier_detail": "secret"},
                })
            return httpx.Response(200, json={
                "id": "private-response-id", "object": "response", "model": "private-model",
                "provider_debug": "private-channel", "status": "completed", "created_at": 10,
                "output": [{"id": "private-item-id", "type": "message", "role": "assistant",
                            "status": "completed", "private_channel": "secret",
                            "content": [{"type": "output_text", "text": "hello", "private_field": "secret"}]}],
                "usage": {"input_tokens": 1000, "output_tokens": 1000, "total_tokens": 2000,
                          "supplier_detail": "secret"},
            })

        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": "Bearer " + key}
        chat = client.post("/v1/chat/completions", headers=headers,
                           json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "messages": [{"role": "user", "content": "hi"}]})
        responses = client.post("/v1/responses", headers=headers,
                                json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "input": "hi"})
        assert chat.status_code == responses.status_code == 200
        assert chat.json()["model"] == responses.json()["model"] == "deepseek-v4-pro"
        assert chat.json()["choices"] == [{"index": 0, "message": {"role": "assistant", "content": "hello"},
                                            "finish_reason": "stop"}]
        assert responses.json()["output"][0]["content"] == [{"type": "output_text", "text": "hello"}]
        assert responses.json()["output"][0]["id"] != "private-item-id"
        for response in (chat, responses):
            assert "private" not in response.text and "supplier_detail" not in response.text
            assert response.json()["id"] != "private-chat-id" and response.json()["id"] != "private-response-id"


def test_successful_chat_records_shadow_metrics_independent_of_provider_usage(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark",
                                      config={}, secret="second-placeholder", actor_id="admin")
        group = next(item for item in relay.project_models("relay_project") if item["model"] == "glm-5.2")
        relay.set_model_channel_group("relay_project", "glm-5.2", [
            {"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1},
        ], True, group["version"], "admin")
        calls = []

        def handler(request):
            calls.append(request.headers["authorization"])
            return httpx.Response(200, json={"id": f"mock-{len(calls)}", "model": "upstream",
                "choices": [{"message": {"role": "assistant", "content": "你好"}}],
                "usage": {"prompt_tokens": len(calls) * 100, "completion_tokens": 2}})

        relay.transport = httpx.MockTransport(handler)
        payload = {"model": "glm-5.2", "messages": [{"role": "user", "content": "你好"}]}
        headers = {"Authorization": "Bearer " + key}
        for pick in (0.0, 0.999):
            relay.routing_random = lambda: pick
            response = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **payload})
            assert response.status_code == 200
            assert response.json()["usage"] == {"prompt_tokens": len(calls) * 100, "completion_tokens": 2}
        assert len(set(calls)) == 2
        with relay.database.connect() as connection:
            rows = connection.execute(
                "SELECT p.metrics_json,p.measurement_method,p.channel_id,u.input_tokens "
                "FROM platform_usage_measurements p JOIN inference_usage u ON u.id=p.usage_id ORDER BY u.request_id"
            ).fetchall()
        assert len(rows) == 2
        assert json.loads(rows[0]["metrics_json"]) == json.loads(rows[1]["metrics_json"])
        assert {row["input_tokens"] for row in rows} == {100, 200}
        assert all(row["measurement_method"] == "shadow_tokenizer" for row in rows)
        assert rows[0]["channel_id"] != rows[1]["channel_id"]
        admin_usage = relay.usage(project_name="relay_project", key_id=None, model=None, provider=None,
                                  start=None, end=None, limit=10)
        assert len(admin_usage) == 2
        assert all(item["platformMeasurement"]["meterVersion"] == "text-v2" for item in admin_usage)
        assert all(item["platformMeasurement"]["method"] == "shadow_tokenizer" for item in admin_usage)
        assert all(item["channelName"] in {first["name"], second["name"]} for item in admin_usage)
        client.cookies.clear()
        customer = client.get("/api/internal/inference/usage", headers={"Authorization": "Bearer " + key})
        assert customer.status_code in (401, 403)
        assert "platformMeasurement" not in customer.text and "channelName" not in customer.text


def test_shadow_failure_does_not_fail_customer_or_erase_supplier_usage(tmp_path, monkeypatch):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, json={
            "id": "mock", "choices": [{"message": {"role": "assistant", "content": "ok"}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 2},
        }))
        def fail(*args, **kwargs):
            raise RuntimeError("private prompt must not be logged")
        monkeypatch.setattr("app.provider_relay.record_platform_measurement", fail)
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "messages": [{"role": "user", "content": "x"}]})
        assert response.status_code == 200
        with relay.database.connect() as connection:
            assert connection.execute("SELECT input_tokens FROM inference_usage").fetchone()[0] == 7
            assert connection.execute("SELECT COUNT(*) FROM platform_usage_measurements").fetchone()[0] == 0


def test_stream_shadow_matches_sync_even_without_supplier_usage(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        relay = client.app.state.provider_relay

        def handler(request):
            if json.loads(request.content).get("stream"):
                events = [
                    {"id": "stream-id", "choices": [{"index": 0, "delta": {"role": "assistant", "content": "hel"}}]},
                    {"id": "stream-id", "choices": [{"index": 0, "delta": {"content": "lo world"}}]},
                ]
                return httpx.Response(200, text="".join("data: " + json.dumps(event) + "\n\n" for event in events) + "data: [DONE]\n\n")
            return httpx.Response(200, json={"id": "sync-id", "choices": [
                {"message": {"role": "assistant", "content": "hello world"}}], "usage": {"prompt_tokens": 100}})

        relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": "Bearer " + key}
        payload = {"model": "deepseek-v4-pro", "messages": [{"role": "user", "content": "hello"}]}
        assert client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 200
        streamed = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **payload, "stream": True})
        assert streamed.status_code == 200 and "[DONE]" in streamed.text
        assert '"usage"' not in streamed.text
        with relay.database.connect() as connection:
            rows = connection.execute(
                "SELECT u.request_id,u.status,u.input_tokens,p.metrics_json FROM inference_usage u "
                "JOIN platform_usage_measurements p ON p.usage_id=u.id ORDER BY u.request_id"
            ).fetchall()
        assert len(rows) == 2
        assert rows[0]["status"] == rows[1]["status"] == "succeeded"
        assert {row["input_tokens"] for row in rows} == {None, 100}
        assert json.loads(rows[0]["metrics_json"]) == json.loads(rows[1]["metrics_json"])


def test_incomplete_stream_keeps_shadow_unsettled(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        relay = client.app.state.provider_relay
        event = {"id": "unfinished", "choices": [{"index": 0, "delta": {"role": "assistant", "content": "partial"}}],
                 "usage": {"prompt_tokens": 1, "completion_tokens": 2}}
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text="data: " + json.dumps(event) + "\n\n"))
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "messages": [], "stream": True})
        assert response.status_code == 200
        assert '"usage"' not in response.text
        with relay.database.connect() as connection:
            assert connection.execute("SELECT status FROM inference_usage").fetchone()[0] == "unknown"
            assert connection.execute("SELECT COUNT(*) FROM platform_usage_measurements").fetchone()[0] == 0


def test_responses_stream_can_measure_verified_items_when_final_output_missing(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        relay = client.app.state.provider_relay
        item = {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "你好"}]}

        def handler(request):
            if not json.loads(request.content).get("stream"):
                return httpx.Response(200, json={"id": "sync", "output": [item]})
            events = [
                {"type": "response.output_item.added", "output_index": 0,
                 "item": {"type": "message", "role": "assistant", "content": []}},
                {"type": "response.content_part.added", "output_index": 0, "content_index": 0,
                 "part": {"type": "output_text", "text": ""}},
                {"type": "response.output_text.delta", "output_index": 0, "content_index": 0, "delta": "你好"},
                {"type": "response.output_item.done", "output_index": 0, "item": item},
                {"type": "response.completed", "response": {"id": "stream"}},
            ]
            return httpx.Response(200, text="".join("data: " + json.dumps(event) + "\n\n" for event in events))

        relay.transport = httpx.MockTransport(handler)
        payload = {"model": "deepseek-v4-pro", "input": "hello"}
        headers = {"Authorization": "Bearer " + key}
        assert client.post("/v1/responses", headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 200
        assert client.post("/v1/responses", headers=headers, json={"safety_identifier": "test-user", **payload, "stream": True}).status_code == 200
        with relay.database.connect() as connection:
            rows = connection.execute("SELECT p.metrics_json FROM platform_usage_measurements p "
                                      "JOIN inference_usage u ON u.id=p.usage_id ORDER BY u.request_id").fetchall()
        assert len(rows) == 2 and json.loads(rows[0][0]) == json.loads(rows[1][0])


def test_active_chat_stream_uses_platform_ids_fields_and_terminal_usage(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="private-model")
        _activate_platform_cutover(client, "deepseek-v4-pro")
        events = [
            {"id": "private-stream-id", "object": "provider.chunk", "model": "private-model",
             "choices": [{"index": 0, "delta": {"role": "assistant"}}], "provider": "private-channel"},
            {"id": "private-stream-id", "model": "private-model",
             "choices": [{"index": 0, "delta": {"content": "hello"}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 9999, "completion_tokens": 9999, "total_tokens": 19998}},
        ]
        body = "".join("data: " + json.dumps(event) + chr(10) + chr(10) for event in events)
        body += "data: [DONE]" + chr(10) + chr(10)
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(
            200, headers={"x-request-id": "private-upstream-request"}, text=body,
        ))
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "messages": [{"role": "user", "content": "hi"}],
                                     "stream": True})
        assert response.status_code == 200
        assert "private" not in response.text
        chunks = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: {")]
        assert chunks and all(chunk["model"] == "deepseek-v4-pro" for chunk in chunks)
        assert all(chunk["id"] != "private-stream-id" for chunk in chunks)
        terminal = next(chunk for chunk in chunks if chunk["choices"] == [])
        assert [chunk for chunk in chunks if "usage" in chunk] == [terminal]
        assert terminal["usage"] == events[-1]["usage"]


def test_chat_stream_records_success_before_client_closes_on_done(tmp_path):
    with relay_client(tmp_path) as client:
        key_id, _, _ = provision(
            client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="private-model"
        )
        relay = client.app.state.provider_relay
        events = [
            {"id": "stream-id", "model": "private-model",
             "choices": [{"index": 0, "delta": {"content": "OK"}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3}},
        ]
        body = "".join("data: " + json.dumps(event) + "\n\n" for event in events)
        body += "data: [DONE]\n\n"
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
        principal = ApiPrincipal(id=key_id, project_name="relay_project")
        payload = {"model": "deepseek-v4-pro", "messages": [{"role": "user", "content": "hi"}]}
        route = relay.validate_text_operation(principal, "deepseek-v4-pro", "chat", stream=True, payload=payload)

        async def consume_until_done_then_close():
            stream = relay._text_stream_once(principal, "deepseek-v4-pro", "chat", payload, route=route)
            try:
                async for chunk in stream:
                    if b"data: [DONE]" in chunk:
                        return True
                return False
            finally:
                await stream.aclose()

        assert asyncio.run(consume_until_done_then_close())
        with relay.database.connect() as connection:
            metric = connection.execute(
                "SELECT status,response_mode FROM provider_request_metrics WHERE model_alias=? ORDER BY rowid DESC LIMIT 1",
                ("deepseek-v4-pro",),
            ).fetchone()
            usage = connection.execute(
                "SELECT status,input_tokens,output_tokens,total_tokens FROM inference_usage "
                "WHERE model_alias=? ORDER BY rowid DESC LIMIT 1",
                ("deepseek-v4-pro",),
            ).fetchone()
        assert tuple(metric) == ("succeeded", "stream")
        assert tuple(usage) == ("succeeded", 2, 1, 3)


def test_active_responses_stream_normalizes_final_response_and_usage(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="private-model")
        _activate_platform_cutover(client, "deepseek-v4-pro")
        item = {"id": "private-item-id", "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": "hello", "private": "secret"}], "private": "secret"}
        event = {"type": "response.completed", "response": {
            "id": "private-response-id", "object": "response", "model": "private-model", "status": "completed",
            "created_at": 10, "output": [item],
            "usage": {"input_tokens": 9999, "output_tokens": 9999, "total_tokens": 19998, "private": "secret"},
            "private_channel": "secret",
        }, "private": "secret"}
        body = "data: " + json.dumps(event) + chr(10) + chr(10) + "data: [DONE]" + chr(10) + chr(10)
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
        response = client.post("/v1/responses", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "input": "hi", "stream": True})
        assert response.status_code == 200
        assert "private" not in response.text and "secret" not in response.text
        completed = next(json.loads(line[6:]) for line in response.text.splitlines()
                         if line.startswith("data: {") and "response.completed" in line)
        normalized = completed["response"]
        assert normalized["model"] == "deepseek-v4-pro"
        assert normalized["id"] != "private-response-id"
        assert normalized["output"][0]["id"] != "private-item-id"
        assert normalized["usage"] == {"input_tokens": 9999, "output_tokens": 9999, "total_tokens": 19998}
