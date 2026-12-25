import json
from decimal import Decimal

import httpx
import pytest

from app import ark_audio
from app.ark_bills import _reference
from app.errors import ApiError
from test_provider_relay import provision, relay_client

URL = "/v1/audio/generations"
AUDIO = "https://media.example.test/a.wav"
VIDEO = "https://media.example.test/a.mp4"
BASE = {"model": ark_audio.ALIAS, "safety_identifier": "sound-test"}


@pytest.mark.parametrize("params,dim,roles", [
    ({"prompt": "rain"}, "standard", [None]),
    ({"prompt": "rain", "image_url": AUDIO}, "standard", ["reference_image", None]),
    ({"prompt": "rain", "video_url": VIDEO, "speaker": "demo_1"}, "video", ["reference_audio", "reference_video", None]),
    ({"prompt": "split", "audio_url": AUDIO, "mode": "separate"}, "separation", ["separate_audio", None]),
    ({"mode": "dub", "video_url": VIDEO, "target_language": "fr", "include": ["video_url", "subtitles.srt"]},
     "dubbing", ["dubbing_video"]),
])
def test_ark_audio_generation(tmp_path, params, dim, roles, monkeypatch):
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *a, **kw: Decimal("4.125"))
    calls = []
    def handle(request):
        assert str(request.url) == "https://ark.cn-beijing.volces.com/api/v3/contents/generations"
        assert request.headers["authorization"].startswith("Bearer ")
        data = json.loads(request.content)
        assert data["model"] == ark_audio.MODEL and "safety_identifier" not in data
        assert [part.get("role") for part in data["content"]] == roles
        calls.append(data)
        return httpx.Response(200, json={"id": "private", "model": ark_audio.MODEL,
            "content": {"audios": [{"url": AUDIO, "secret": "private"}] * (2 if dim == "separation" else 1),
                        "video_url": VIDEO, "subtitles": [{"url": AUDIO, "format": "srt"}]},
            "usage": {"duration_ms": 10001, "final_duration_ms": 5000}})
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=ark_audio.ALIAS, upstream_model="ignored")
        state = client.app.state
        state.provider_relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key}
        assert ark_audio.ALIAS in client.get("/v1/models", headers=headers).text
        res = client.post(URL, headers=headers, json={**BASE, **params})
        assert res.status_code == 200, res.text
        assert len(calls) == 1 and "private" not in res.text
        result = res.json()
        assert result["usage"]["output_audio_seconds"] == (8.25 if dim == "separation" else 4.125)
        assert ("video_url" in result) == ("subtitles" in result) == (dim == "dubbing")
        if dim == "separation":
            assert len(result["data"]) == 2 and result["data"][0]["duration"] == 4.125
        with state.database.connect() as db:
            row = dict(db.execute("SELECT * FROM inference_usage").fetchone())
            rates = [dict(r) for r in db.execute("SELECT * FROM billing_reference_rates WHERE model_alias=?", (ark_audio.ALIAS,))]
            measure = db.execute("SELECT * FROM platform_usage_measurements").fetchone()
        assert len(rates) == 4 and row["audio_seconds"] == 10.001
        assert row["usage_dimension"] == "output:" + dim
        assert Decimal(json.loads(measure["metrics_json"])["audio_second:output:" + dim]) == Decimal(str(result["usage"]["output_audio_seconds"]))
        row.update(modality="audio", provider="volcengine_ark")
        expected = Decimal("10.001") * ark_audio.PRICES["output:" + dim] / 60
        assert round(_reference(row, rates), 8) == round(expected, 8)


@pytest.mark.parametrize("params", [
    {}, {"duration": 9}, {"provider": "other"}, {"prompt": "a", "image_url": AUDIO, "video_url": VIDEO},
    {"mode": "separate", "prompt": "a", "speaker": "id"}, {"mode": "dub", "video_url": VIDEO},
    {"mode": "dub", "prompt": "a", "video_url": VIDEO, "target_language": "en"},
    {"prompt": "a", "audio_url": [AUDIO] * 7}, {"prompt": "a", "speaker": "file://abc"},
    {"prompt": "a", "audio_url": "file://abc"}, {"prompt": "a", "include": ["video_url"]},
    {"prompt": "a", "include": [{}]}, {"prompt": "a", "audio_url": []}, {"prompt": "a", "format": "bad"},
])
def test_invalid_audio(params):
    with pytest.raises(ApiError):
        ark_audio.request_body(params)


def test_unknown_and_failure(tmp_path, monkeypatch):
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *a, **kw: (_ for _ in ()).throw(ValueError()))
    answers = [httpx.Response(200, json={"content": {"audios": [{"url": AUDIO}]}}),
               httpx.Response(200, json={"content": {"audios": [{"url": "file://bad"}]}}),
               httpx.Response(403, json={"error": {"message": "private"}})]
    with relay_client(tmp_path) as c:
        _, key, _ = provision(c, provider="volcengine_ark", alias=ark_audio.ALIAS, upstream_model="ignored")
        c.app.state.provider_relay.transport = httpx.MockTransport(lambda req: answers.pop(0))
        for code in (200, 502, 502):
            res = c.post(URL, headers={"Authorization": "Bearer " + key}, json={**BASE, "prompt": "rain"})
            assert res.status_code == code and "private" not in res.text and "duration" not in res.text
        with c.app.state.database.connect() as db:
            assert [r[0] for r in db.execute("SELECT audio_seconds FROM inference_usage WHERE status='succeeded'")] == [None]
            assert db.execute("SELECT status FROM platform_usage_measurements").fetchone()[0] == "pending"
