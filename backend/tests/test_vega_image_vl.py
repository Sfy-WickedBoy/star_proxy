"""TokenHub image validation and historical Vega usage reconciliation."""
import base64
import httpx
import io
import json
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace

import pytest
from PIL import Image

from app import vega_image, vega_vl
from app.errors import ApiError


@contextmanager
def _configured_tokenhub_client(tmp_path, project_name, *, timeout=1800):
    from conftest import create_key, create_project
    from test_provider_relay import relay_client

    with relay_client(tmp_path, model_generation_timeout_seconds=timeout) as client:
        create_project(client, project_name)
        _, key = create_key(client, project_name, "image-key")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(project_name=project_name, name="TokenHub", provider="vega", config={},
            secret=json.dumps({"apiKey": "tokenhub-image-key-123456"}), actor_id="super")
        relay.set_model_channel_group(project_name, "vega-image-1.0-lite",
            [{"channelId": channel["id"], "weight": 1}], True, 0, "admin")
        yield client, key, relay


def test_tokenhub_image_adapter_rejects_inline_images():
    raw = io.BytesIO()
    Image.new("RGB", (2, 2)).save(raw, format="PNG")
    inline = "data:image/png;base64," + base64.b64encode(raw.getvalue()).decode()
    route = SimpleNamespace(alias="vega-image-1.0-pro", upstream_model="wand-vega-image-pro",
                            capabilities=vega_image.MODELS["vega-image-1.0-pro"][6])
    with pytest.raises(ApiError) as error:
        vega_image.tokenhub_submit_payload(route, {"model": route.alias, "prompt": "lake", "image": [inline]})
    assert error.value.code == "image_input_invalid"


def _image_route(*, alias="vega-image-1.0-lite", max_images=10):
    return SimpleNamespace(alias=alias, upstream_model="wand-vega-image-lite",
                           capabilities={"maxInputImages": max_images})


@pytest.mark.parametrize(("size", "ratio", "expected"), [
    ("1K", None, "1024x1024"), ("2K", "16:9", "2560x1440"),
    ("4K", "9:16", "2160x3840"), ("1080P", "16:9", "1280x720"),
    ("1920x1080", None, "1920x1080"), ("2160x3840", "9:16", "2160x3840"),
])
def test_output_size_maps_supported_resolution_and_pixel_presets(size, ratio, expected):
    assert vega_image.output_size(size, ratio)[0] in {"1K", "2K", "4K", "1080P"}
    body = vega_image.tokenhub_submit_payload(_image_route(), {"prompt": "a lake", "size": size, **({"aspect_ratio": ratio} if ratio else {})})
    assert body["size"] == expected


@pytest.mark.parametrize("size,ratio", [(None, None), ("5K", None), ("1K", "2:1"), ("1920x1080", "1:1")])
def test_output_size_rejects_unknown_or_inconsistent_values(size, ratio):
    with pytest.raises(ApiError):
        vega_image.output_size(size, ratio)


def _png_data_url():
    raw = io.BytesIO()
    Image.new("RGB", (2, 2), color="blue").save(raw, format="PNG")
    return "data:image/png;base64," + base64.b64encode(raw.getvalue()).decode()


def test_input_file_validates_real_media_and_accepts_safe_http_url():
    assert vega_image.input_file("https://media.example/ref.png") == ({"Type": "Url", "Url": "https://media.example/ref.png"}, 0)
    item, size = vega_image.input_file(_png_data_url())
    assert item["Type"] == "Base64" and item["Base64"] and size > 0


@pytest.mark.parametrize("value", [
    "", "file:///tmp/image.png", "https://user:pass@media.example/image.png",
    "data:image/gif;base64,AAAA", "data:image/png;base64", "data:image/png;base64,@@@",
    "data:image/jpeg;base64," + base64.b64encode(b"not an image").decode(),
    "data:image/jpeg;base64," + base64.b64encode(Image.new("RGB", (1, 1)).tobytes()).decode(),
])
def test_input_file_rejects_invalid_urls_and_image_data(value):
    with pytest.raises(ApiError):
        vega_image.input_file(value)


def test_input_file_rejects_oversized_data_url_before_decoding():
    with pytest.raises(ApiError) as error:
        vega_image.input_file("data:image/png;base64," + "A" * 9_786_716)
    assert error.value.code == "image_input_too_large"


def test_tokenhub_image_payload_maps_reference_urls_and_request_options():
    body = vega_image.tokenhub_submit_payload(_image_route(), {
        "model": "vega-image-1.0-lite", "prompt": "  a lake  ", "image": "https://media.example/ref.png",
        "n": 1, "size": "1536x1024", "aspect_ratio": "3:2", "response_format": "url", "stream": False,
    })
    assert body == {
        "model": "wand-vega-image-lite", "prompt": "  a lake  ", "size": "1536x1024",
        "input": [{"content": [{"type": "input_image", "image_url": "https://media.example/ref.png"}]}],
    }


@pytest.mark.parametrize(("payload", "code"), [
    ({"unsupported": 1, "prompt": "x"}, "image_parameter_unsupported"),
    ({"prompt": "x", "stream": True}, "image_stream_unsupported"),
    ({"prompt": "x", "response_format": "b64_json"}, "image_response_format_invalid"),
    ({"prompt": ""}, "image_prompt_invalid"),
    ({"prompt": "x" * 8193}, "image_prompt_invalid"),
    ({"prompt": "x", "n": True}, "image_count_unsupported"),
    ({"prompt": "x", "n": 2}, "image_count_unsupported"),
    ({"prompt": "x", "image": {}}, "image_input_count_invalid"),
    ({"prompt": "x", "image": ["https://media.example/1", "https://media.example/2"]}, "image_input_count_invalid"),
    ({"prompt": "x", "image": "data:image/png;base64,AAAA"}, "image_input_invalid"),
    ({"prompt": "x", "image": "ftp://media.example/image.png"}, "image_input_invalid"),
])
def test_tokenhub_image_payload_rejects_unsupported_fields_and_values(payload, code):
    route = _image_route(max_images=1)
    with pytest.raises(ApiError) as error:
        vega_image.tokenhub_submit_payload(route, payload)
    assert error.value.code == code


@pytest.mark.parametrize("data", [None, {}, {"status": "unknown"}, {"status": "completed", "data": []}])
def test_tokenhub_image_result_rejects_invalid_status_or_empty_success(data):
    with pytest.raises(ApiError) as error:
        vega_image.tokenhub_task_result(data)
    assert error.value.code == "provider_response_invalid"


def test_tokenhub_image_result_maps_intermediate_failure_and_success_states():
    queued = vega_image.tokenhub_task_result({"status": "queued"})
    running = vega_image.tokenhub_task_result({"status": "in_progress"})
    canceled = vega_image.tokenhub_task_result({"status": "cancelled"})
    incomplete = vega_image.tokenhub_task_result({"status": "incomplete", "error": {"code": "incomplete"}})
    assert queued["progress"] == 0 and queued["error_code"] is None
    assert running["status"] == "running" and running["error_code"] is None
    assert canceled["status"] == "canceled" and canceled["progress"] == 100
    assert incomplete["status"] == "failed" and incomplete["error_code"] == "incomplete"
    success = vega_image.tokenhub_task_result({
        "status": "completed", "usage": {"total_tokens": 3},
        "data": [{"url": "https://aigc-image.cos.myqcloud.com/result.png"}],
    })
    assert success["status"] == "succeeded" and success["input_count"] is None
    assert success["data"] == [{"url": "https://aigc-image.cos.myqcloud.com/result.png"}]
    for url in ("file:///tmp/result.png", "https://user:pass@media.example/result.png"):
        with pytest.raises(ApiError):
            vega_image.tokenhub_task_result({"status": "completed", "data": [{"url": url}]})


def test_historical_image_billing_dimensions_remain_available():
    row = {"model_alias": "vega-image-1.0-pro", "generated_images": 2,
           "billing_metadata_json": json.dumps({"vegaSite": "domestic", "inputImageCount": 5}),
           "metadata_json": json.dumps({"vegaInputImageCount": 5})}
    assert vega_image.measurements(row)[0][-1] == ("image", "domestic:input:after_three", Decimal(2))
    assert vega_image.measurements({**row, "metadata_json": "{}"}) == (None, "usage_unknown")


def test_historical_vl_billing_dimensions_remain_available():
    row = {"usage_dimension": "domestic", "input_tokens": 12, "output_tokens": 7, "cached_input_tokens": 3}
    assert vega_vl.measurements(row)[0] == [
        ("input_tokens", "domestic", Decimal(9)),
        ("output_tokens", "domestic", Decimal(7)),
        ("cached_input_tokens", "domestic", Decimal(3)),
    ]
    assert vega_vl.measurements({**row, "cached_input_tokens": 13}) == (None, "usage_invalid")


def test_pending_vod_image_is_retained_but_no_longer_queried(tmp_path):
    from conftest import create_key, create_project
    from test_provider_relay import relay_client

    with relay_client(tmp_path) as client:
        create_project(client, "legacy_image_project")
        _, key = create_key(client, "legacy_image_project", "image-key")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(project_name="legacy_image_project", name="TokenHub", provider="vega",
            config={}, secret=json.dumps({"apiKey": "tokenhub-image-key-123456"}), actor_id="super")
        relay.set_model_channel_group("legacy_image_project", "vega-image-1.0-lite", [{"channelId": channel["id"], "weight": 1}], True, 0, "admin")
        calls = []
        relay.transport = httpx.MockTransport(lambda request: calls.append(request) or httpx.Response(200, json={"task_id": "image-old-task"}))
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "image-history"}
        created = client.post("/v1/images/tasks", headers=headers,
                              json={"safety_identifier": "test-user", "model": "vega-image-1.0-lite", "prompt": "lake"})
        assert created.status_code == 200, created.text
        task_id = created.json()["id"]
        old_secret = json.dumps({"secretId": "legacy-image-id", "secretKey": "legacy-image-secret"})
        with relay.database.connect() as connection:
            connection.execute("UPDATE provider_credentials SET secret_ciphertext=? WHERE id=?",
                               (relay.vault.encrypt(old_secret), channel["credentialId"]))
            connection.execute("UPDATE provider_channels SET config_json=? WHERE id=?",
                               (json.dumps({"site": "domestic", "subAppId": "123456"}), channel["id"]))
            connection.execute("UPDATE inference_tasks SET upstream_model='1.0-lite' WHERE id=?", (task_id,))
        relay.rotate_channel_secret(channel["id"], json.dumps({"apiKey": "rotated-image-key-123456"}), "owner")
        calls.clear()
        relay.transport = httpx.MockTransport(lambda request: calls.append(request) or pytest.fail("retired VOD must not be contacted"))
        result = client.get(f"/v1/images/tasks/{task_id}", headers=headers)
        assert result.status_code == 410, result.text
        assert result.json()["error"]["code"] == "legacy_vod_retired"
        assert calls == []
        with relay.database.connect() as connection:
            saved = connection.execute("SELECT status,upstream_task_id FROM inference_tasks WHERE id=?", (task_id,)).fetchone()
            assert tuple(saved) == ("queued", "image-old-task")


def test_tokenhub_image_task_create_query_success_and_idempotent_replay(tmp_path):
    from conftest import create_key, create_project
    from test_provider_relay import relay_client

    with relay_client(tmp_path) as client:
        create_project(client, "tokenhub_images")
        _, key = create_key(client, "tokenhub_images", "image-key")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(project_name="tokenhub_images", name="TokenHub", provider="vega",
            config={}, secret=json.dumps({"apiKey": "tokenhub-image-key-123456"}), actor_id="super")
        relay.set_model_channel_group("tokenhub_images", "vega-image-1.0-lite",
            [{"channelId": channel["id"], "weight": 1}], True, 0, "admin")
        calls = []

        def respond(request):
            calls.append(request)
            if request.method == "POST":
                return httpx.Response(200, json={"task_id": "image-task-123", "request_id": "create-1"})
            if len([item for item in calls if item.method == "GET"]) == 1:
                return httpx.Response(200, json={"status": "in_progress", "request_id": "query-1"})
            return httpx.Response(200, json={
                "status": "completed", "request_id": "query-2", "usage": {"total_tokens": 8},
                    "data": [{"url": "https://aigc-image.cos.myqcloud.com/result.png"}],
            })

        relay.transport = httpx.MockTransport(respond)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "image-order-1"}
        payload = {"model": "vega-image-1.0-lite", "prompt": "a lake", "size": "2K", "aspect_ratio": "16:9"}
        created = client.post("/v1/images/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert created.status_code == 200, created.text
        task_id = created.json()["id"]
        assert created.json()["status"] == "queued"
        assert len(calls) == 1
        assert calls[0].url.host == "tokenhub.tencentmaas.com"
        assert calls[0].url.path == "/v1/wand/vega-images/generations"
        assert calls[0].headers["Authorization"] == "Bearer tokenhub-image-key-123456"
        assert json.loads(calls[0].content) == {
            "model": "wand-vega-image-lite", "prompt": "a lake", "size": "2560x1440",
        }

        running = client.get(f"/v1/images/tasks/{task_id}", headers=headers)
        assert running.status_code == 200 and running.json()["status"] == "running"
        assert "error" not in running.json()
        succeeded = client.get(f"/v1/images/tasks/{task_id}", headers=headers)
        assert succeeded.status_code == 200 and succeeded.json()["status"] == "succeeded"
        media_url = succeeded.json()["result"]["data"][0]["url"]
        assert media_url == "https://aigc-image.cos.myqcloud.com/result.png"
        assert succeeded.json()["result"]["usage"]["output_images"] == 1
        assert succeeded.json()["result"]["usage"]["total_tokens"] == 8
        assert "input_tokens" not in succeeded.json()["result"]["usage"]
        assert len(calls) == 3
        assert calls[1].url.path == f"/v1/wand/vega-images/tasks/image-task-123"
        assert calls[2].url.path == f"/v1/wand/vega-images/tasks/image-task-123"

        replay = client.post("/v1/images/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert replay.status_code == 200 and replay.json()["status"] == "succeeded"
        assert replay.json()["result"]["data"][0]["url"] == media_url
        assert len(calls) == 3
        conflict = client.post("/v1/images/tasks", headers=headers, json={"safety_identifier": "test-user", **payload, "prompt": "different"})
        assert conflict.status_code == 409
        missing = client.get("/v1/images/tasks/not-a-task", headers=headers)
        assert missing.status_code == 404 and missing.json()["error"]["code"] == "image_task_not_found"
        with relay.database.connect() as connection:
            usage = connection.execute("SELECT status,generated_images,total_tokens FROM inference_usage WHERE task_id=?", (task_id,)).fetchone()
            assert tuple(usage) == ("succeeded", 1, 8)


def test_tokenhub_image_upstream_errors_never_echo_the_api_key(tmp_path):
    from conftest import create_key, create_project
    from test_provider_relay import relay_client

    with relay_client(tmp_path) as client:
        create_project(client, "tokenhub_image_errors")
        _, key = create_key(client, "tokenhub_image_errors", "image-key")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(project_name="tokenhub_image_errors", name="TokenHub", provider="vega", config={},
            secret=json.dumps({"apiKey": "tokenhub-image-secret-key"}), actor_id="super")
        relay.set_model_channel_group("tokenhub_image_errors", "vega-image-1.0-lite",
            [{"channelId": channel["id"], "weight": 1}], True, 0, "admin")
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(429, json={
            "error": {"code": "rate_limited", "message": "bad tokenhub-image-secret-key"},
            "request_id": "upstream-request",
        }))
        response = client.post("/v1/images/tasks", headers={"Authorization": "Bearer " + key,
            "Idempotency-Key": "image-error"}, json={"safety_identifier": "test-user", "model": "vega-image-1.0-lite", "prompt": "lake"})
        assert response.status_code == 429
        assert "tokenhub-image-secret-key" not in response.text
        assert response.json()["error"]["code"] == "model_rate_limited"


@pytest.mark.parametrize(("status", "expected_status", "expected_code"), [
    ("completed", 200, None), ("failed", 502, "image_generation_failed"), ("in_progress", 504, "image_task_pending"),
])
def test_tokenhub_sync_image_generation_maps_success_failure_and_pending(tmp_path, status, expected_status, expected_code):
    with _configured_tokenhub_client(tmp_path, "sync_" + status, timeout=0.001) as (client, key, relay):
        calls = []

        def respond(request):
            calls.append(request)
            if request.method == "POST":
                return httpx.Response(200, json={"task_id": "sync-image-task", "request_id": "create"})
            if status == "completed":
                    return httpx.Response(200, json={"status": status, "data": [{"url": "https://aigc-image.cos.myqcloud.com/generated.png"}]})
            if status == "failed":
                return httpx.Response(200, json={"status": status, "error": {
                    "code": "provider_task_failed", "message": "blocked tokenhub-image-key-123456",
                }})
            return httpx.Response(200, json={"status": status})

        relay.transport = httpx.MockTransport(respond)
        response = client.post("/v1/images/generations", headers={
            "Authorization": "Bearer " + key, "Idempotency-Key": "sync-" + status,
        }, json={"safety_identifier": "test-user", "model": "vega-image-1.0-lite", "prompt": "lake"})
        assert response.status_code == expected_status, response.text
        if expected_status == 200:
            media_url = response.json()["data"][0]["url"]
            assert media_url == "https://aigc-image.cos.myqcloud.com/generated.png"
        else:
            assert response.json()["error"]["code"] == expected_code
            if status == "failed":
                assert "tokenhub-image-key-123456" not in response.text
        assert len(calls) == 2
