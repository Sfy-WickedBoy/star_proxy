"""Customer Token fields must match the provider even when media metering differs."""

import base64
import json
from decimal import Decimal

import httpx
import pytest

from app.token_usage import reported_tokens, token_counts
from test_provider_relay import provision, relay_client


def test_usage_accepts_only_reported_counts_and_safe_details():
    values = {
        "prompt_tokens": None, "input_tokens": 0, "completion_tokens": -1,
        "output_tokens": 9.0, "total_tokens": 37, "cost": 88, "private_field": "secret",
        "input_tokens_details": {"cached_tokens": 0, "text_tokens": 3, "channel": "hidden",
                                 "cached_tokens_details": {"image_tokens": 0, "cost": 11}},
        "output_tokens_details": {"reasoning_tokens": 2, "image_tokens": False, "cost": 77},
    }
    assert reported_tokens(values) == {
        "input_tokens": 0, "output_tokens": 9, "total_tokens": 37,
        "input_tokens_details": {"cached_tokens": 0, "text_tokens": 3,
                                 "cached_tokens_details": {"image_tokens": 0}},
        "output_tokens_details": {"reasoning_tokens": 2},
    }
    assert token_counts(values) == (0, 9, 37)
    assert reported_tokens({"input_tokens": 3, "output_tokens": 5}) == {"input_tokens": 3, "output_tokens": 5}
    assert reported_tokens({"total_tokens": 0}) == {"total_tokens": 0}
    for invalid in (True, "9", -1, 0.3, float("nan"), float("inf"), 2**63):
        assert reported_tokens({"total_tokens": invalid, "output_tokens_details": {"audio_tokens": invalid}}) == {}


@pytest.mark.parametrize("seconds", [Decimal("4.042"), None])
def test_seedance_fast_replay_uses_saved_provider_counts_even_if_local_meter_is_pending(mock_video_grant, tmp_path, monkeypatch, seconds):
    alias = "doubao-seedance-2.0-fast"
    path = "/api/v3/contents/generations/tasks"
    tokens = {"completion_tokens": 40594, "total_tokens": 40594}
    calls = []

    def measure(*args, **kwargs):
        if seconds is None:
            raise ValueError("unreadable")
        return seconds

    def upstream(request):
        calls.append(request.method)
        if request.method == "POST":
            return httpx.Response(200, json={"id": "task-1"})
        return httpx.Response(200, json={
            "status": "succeeded", "duration": 4, "resolution": "480p", "ratio": "16:9",
            "content": {"video_url": "https://video-result.tos-cn-beijing.volces.com/result.mp4"},
            "usage": {**tokens, "provider_cost": 30, "safety_identifier": "private"},
        })

    monkeypatch.setattr("app.provider_relay.measure_remote_duration", measure)
    monkeypatch.setattr("app.provider_relay.count_segmented_tokens", lambda _: 55)
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        headers = {"Authorization": "Bearer " + key}
        created = client.post(path, headers=headers, json={
            "model": alias, "content": [{"type": "text", "text": "waves"}],
            "duration": 4, "ratio": "16:9", "resolution": "480p", "safety_identifier": "artist_17",
        })
        assert created.status_code == 200
        task = created.json()["id"]
        body = client.get(f"{path}/{task}", headers=headers).json()
        assert body["status"] == "succeeded"
        if seconds is None:
            assert body["platform_usage_status"] == "pending"
            assert body["usage"] == tokens
        else:
            assert body["usage"] == {**tokens, "input_video_seconds": 0, "input_audio_seconds": 0,
                                     "input_images": 0, "output_video_seconds": 4.042}
        with client.app.state.database.connect() as db:
            # Simulate a pre-upgrade task whose public cache contained prompt estimates.
            db.execute("""UPDATE inference_tasks SET metadata_json=json_set(metadata_json,
                       '$.platformUsage.input_tokens',55,'$.platformUsage.total_tokens',55,
                       '$.platformUsage.output_tokens',0) WHERE id=?""", (task,))
        assert client.get(f"{path}/{task}", headers=headers).json()["usage"] == body["usage"]
        assert calls == ["POST", "GET"]
        with client.app.state.database.connect() as db:
            rows = db.execute("SELECT input_tokens,output_tokens,total_tokens FROM inference_usage").fetchall()
            assert [tuple(row) for row in rows] == [(None, 40594, 40594)]
            assert db.execute("SELECT COUNT(*) FROM billing_usage_items").fetchone()[0] == 0


@pytest.mark.parametrize("meter_available", [True, False])
def test_seedream_real_output_only_survives_replay(tmp_path, monkeypatch, meter_available):
    alias = "doubao-seedream-4.0"
    calls = []

    def upstream(request):
        calls.append(request.method)
        return httpx.Response(200, json={
            "data": [{"url": "https://example.test/result.jpg"}],
            "usage": {"completion_tokens": 4096, "debug": "hidden", "cost": 18},
        })

    def fail(*args):
        raise ValueError("offline")

    if not meter_available:
        monkeypatch.setattr("app.provider_relay.count_segmented_tokens", fail)
    expected = {"completion_tokens": 4096}
    if meter_available:
        expected.update(input_images=0, output_images=1)
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        for _ in range(2):
            response = client.post("/v1/images/generations", json={"safety_identifier": "test-user", "model": alias, "prompt": "lake"},
                                   headers={"Authorization": "Bearer " + key, "Idempotency-Key": "lake"})
            assert response.status_code == 200
            assert response.json()["usage"] == expected
            assert response.json().get("platform_usage_status") == (None if meter_available else "pending")
        assert calls == ["POST"]
        with client.app.state.database.connect() as db:
            log = db.execute("SELECT response_summary_json FROM request_logs WHERE path='/v1/images/generations'").fetchone()
            assert json.loads(log[0])["body"]["usage"] == expected


def test_old_video_without_provider_counts_never_uses_cached_estimates(tmp_path):
    with relay_client(tmp_path) as client:
        task = {
            "id": "vid_example", "model_alias": "doubao-seedance-2.0-fast", "status": "succeeded", "created_at": 1,
            "metadata_json": json.dumps({"platformUsage": {
                "input_tokens": 55, "total_tokens": 55, "output_tokens": 0, "output_video_seconds": 4.042,
            }}),
        }
        result = client.app.state.provider_relay._video_public(task)
        assert result["usage"] == {"output_video_seconds": 4.042}


def test_chat_stream_reports_usage_once_without_filling_missing_total(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        events = [
            {"choices": [{"delta": {"content": "ok"}}], "usage": {
                "prompt_tokens": 42, "prompt_tokens_details": {"cached_tokens": 12},
            }},
            {"choices": [], "usage": {"completion_tokens": 1, "prompt_tokens": 42}},
            {"choices": [], "usage": {
                "completion_tokens": 0, "cost": 10, "trace": "private",
                "prompt_tokens_details": {"text_tokens": 42, "private": 12},
            }},
        ]
        body = "".join("data: " + json.dumps(e) + "\n\n" for e in events) + "data: [DONE]\n\n"
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
        res = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user",
            "model": "deepseek-v4-pro", "messages": [{"role": "user", "content": "hello"}], "stream": True,
        })
        assert res.status_code == 200
        chunks = [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: {")]
        assert len(chunks) == 2 and "usage" not in chunks[0]
        assert chunks[-1]["usage"] == {
            "prompt_tokens": 42, "completion_tokens": 0,
            "prompt_tokens_details": {"cached_tokens": 12, "text_tokens": 42},
        }
        with client.app.state.database.connect() as db:
            row = db.execute("SELECT input_tokens,output_tokens,total_tokens,cached_input_tokens FROM inference_usage").fetchone()
            assert tuple(row) == (42, 0, None, 12)


def test_malformed_stream_event_cannot_bypass_usage_filter(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        body = 'data: [{"usage":{"private":"hidden","prompt_tokens":55}}]\n\ndata: [DONE]\n\n'
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
        res = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user",
            "model": "deepseek-v4-pro", "messages": [{"role": "user", "content": "hello"}], "stream": True,
        })
        assert "model_service_unavailable" in res.text
        assert "hidden" not in res.text and "prompt_tokens" not in res.text


def test_speech_headers_only_contain_reported_tokens(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_speech", alias="doubao-seed-tts-2.0", upstream_model="ignored")
        audio = base64.b64encode(b"mock-mp3").decode()
        events = [{"code": 0, "data": audio}, {"code": 20000000, "usage": {
            "text_words": 100, "input_tokens": 0, "output_tokens": 27, "cost": 77,
        }}]
        body = "".join("data: " + json.dumps(e) + "\n\n" for e in events)
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
        res = client.post("/v1/audio/speech", headers={"Authorization": "Bearer " + key},
                          json={"safety_identifier": "test-user", "model": "doubao-seed-tts-2.0", "input": "hello", "voice": "voice"})
        assert res.content == b"mock-mp3"
        assert res.headers["x-platform-usage-input-tokens"] == "0"
        assert res.headers["x-platform-usage-output-tokens"] == "27"
        assert "x-platform-usage-total-tokens" not in res.headers
        with client.app.state.database.connect() as db:
            row = db.execute("SELECT input_tokens,output_tokens,total_tokens FROM inference_usage").fetchone()
            assert tuple(row) == (0, 27, None)
