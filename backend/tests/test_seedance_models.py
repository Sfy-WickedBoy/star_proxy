import json
from decimal import Decimal

import httpx
import pytest

from app.billing import current_month
from app.credit_pricing import measured_cost, quote
from app.errors import ApiError
from conftest import ADMIN_HEADERS, create_key
from test_billing import SUPER_ACTOR
from test_platform_shadow_relay import _activate_platform_cutover
from test_provider_relay import provision, relay_client


SEEDANCE_26 = "doubao-seedance-2.6"
FLASH_26 = "doubao-seedance-2.6-flash"
FLASH = "doubao-seedance-2.5-flash"
TASKS = "/api/v3/contents/generations/tasks"
TEXT = {"type": "text", "text": "A paper boat floats down a stream."}


def media(kind, role):
    field = f"{kind}_url"
    return {"type": field, "role": role, field: {"url": f"https://media.example.com/{kind}"}}


def test_flash_requires_enterprise_video_grant_even_when_bound(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=FLASH_26, upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: pytest.fail("unexpected submit"))
        headers = {"Authorization": "Bearer " + key}
        assert client.get("/v1/models", headers=headers).json()["data"] == []
        response = client.post(TASKS, headers=headers, json={
            "model": FLASH_26, "safety_identifier": "test-user", "content": [TEXT],
        })
        assert response.status_code == 403 and response.json()["error"]["code"] == "model_not_allowed"


@pytest.mark.usefixtures("mock_video_grant")
def test_flash_accepts_twenty_references_with_prompt(tmp_path, monkeypatch):
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *a, **kw: Decimal("4"))
    content = [TEXT] + [media(kind, f"reference_{kind}") for kind, count in (
        ("image", 10), ("video", 5), ("audio", 5),
    ) for _ in range(count)]
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "cgt-flash"})

    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=FLASH_26, upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        response = client.post(TASKS, headers={"Authorization": "Bearer " + key}, json={
            "model": FLASH_26, "safety_identifier": "test-user", "content": content,
            "resolution": "480p", "duration": 4, "omni_reference_task_type": "reference",
        })
        assert response.status_code == 200
        body, = calls
        assert body["content"] == content and body["resolution"] == "480p"


@pytest.mark.parametrize("alias,resolution,upstream", [
    (SEEDANCE_26, "4k", "doubao-seedance-2-6-261215"),
    (FLASH_26, "1080p", "doubao-seedance-2-6-flash-261215"),
    (FLASH, "480p", "doubao-seedance-2-5-flash-261115"),
])
def test_video_replay_and_measurement(mock_video_grant, tmp_path, monkeypatch, alias, resolution, upstream):
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *a, **kw: Decimal("29.875"))
    calls = []

    def handler(request):
        calls.append(request.method)
        assert request.url.host == "ark.cn-beijing.volces.com"
        if request.method == "POST":
            assert request.url.path == TASKS
            body = json.loads(request.content)
            assert body.pop("model") == upstream
            assert len(body.pop("safety_identifier")) == 64
            assert body == parameters
            return httpx.Response(200, json={"id": "cgt-1"})
        assert request.url.path == f"{TASKS}/cgt-1"
        return httpx.Response(200, json={
            "id": "cgt-1", "model": upstream, "status": "succeeded",
            "content": {"video_url": "https://video-result.tos-cn-beijing.volces.com/example.mov"},
            "duration": 30, "resolution": resolution, "output_format": "mov",
            "usage": {"completion_tokens": 12345, "total_tokens": 12345},
        })

    parameters = {"content": [TEXT], "resolution": resolution, "duration": 30, "ratio": "16:9",
                  "return_last_frame": True, "generate_audio": False, "output_format": "mov"}
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored")
        _activate_platform_cutover(client, alias)
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "video-once"}
        models = client.get("/v1/models", headers=headers).json()["data"]
        assert [m["id"] for m in models] == [alias]
        assert upstream not in json.dumps(models)
        caps = models[0]["capabilities"]
        assert caps["durationMax"] == 30 and resolution in caps["resolutions"]
        assert not caps.get("draft")
        payload = {"model": alias, "safety_identifier": "mock-artist", **parameters}
        created = client.post(TASKS, headers=headers, json={"safety_identifier": "test-user", **payload})
        assert created.status_code == 200
        assert client.post(TASKS, headers=headers, json={"safety_identifier": "test-user", **payload}).json() == created.json()
        assert client.post(TASKS, headers=headers, json={"safety_identifier": "test-user", **payload, "duration": 4}).status_code == 409
        path = f"{TASKS}/{created.json()['id']}"
        for _ in range(2):
            result = client.get(path, headers=headers).json()
            assert result["model"] == alias and result["status"] == "succeeded"
            assert result["resolution"] == resolution
            assert result["usage"]["output_video_seconds"] == 29.875
            assert upstream not in json.dumps(result)
        assert calls == ["POST", "GET"]
        with client.app.state.database.connect() as connection:
            row, = connection.execute(
                "SELECT u.output_tokens,u.video_seconds,p.metrics_json FROM inference_usage u "
                "JOIN platform_usage_measurements p ON p.usage_id=u.id WHERE u.model_alias=?", (alias,),
            ).fetchall()
        assert (row["output_tokens"], row["video_seconds"]) == (12345, 30)
        assert json.loads(row["metrics_json"])[f"video_second:output:{resolution}:no_video"] == "29.875"


@pytest.mark.parametrize("alias", [SEEDANCE_26, FLASH_26, FLASH])
def test_identifier_and_task_ownership_on_failure_and_cancellation(mock_video_grant, tmp_path, alias):
    calls = []
    identifiers = []

    def handler(request):
        calls.append(request.method)
        if request.method == "POST":
            identifiers.append(json.loads(request.content)["safety_identifier"])
            return httpx.Response(200, json={"id": f"cgt-{len(identifiers)}"})
        if request.method == "DELETE":
            assert request.url.path.endswith("/cgt-2")
            return httpx.Response(204)
        assert request.url.path.endswith("/cgt-1")
        return httpx.Response(200, json={"status": "failed", "error": {
            "code": "InvalidParameter.TaskTypeMismatch", "message": "safety_identifier " + identifiers[0],
        }})

    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored")
        _, sibling = create_key(client, "relay_project", "sibling")
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        assert client.put("/api/internal/project/ark-video-safety", headers=ADMIN_HEADERS,
                          json={"projectName": "relay_project", "required": True}).is_success
        headers = {"Authorization": "Bearer " + key}
        other = {"Authorization": "Bearer " + sibling}
        payload = {"model": alias, "content": [TEXT]}
        assert client.post(TASKS, json=payload).status_code == 401
        missing = client.post(TASKS, headers=headers, json=payload)
        assert missing.status_code == 422 and missing.json()["error"]["code"] == "safety_identifier_required"
        assert calls == []
        payload["safety_identifier"] = "mock-artist"
        for action in ("query", "cancel"):
            created = client.post(TASKS, headers={**headers, "Idempotency-Key": action}, json=payload)
            assert created.status_code == 200
            path = f"{TASKS}/{created.json()['id']}"
            assert client.get(path, headers=other).status_code == 404
            assert client.delete(path, headers=other).status_code == 404
            if action == "query":
                failed = client.get(path, headers=headers)
                assert failed.json()["status"] == "failed"
                assert identifiers[0] not in failed.text and "mock-artist" not in failed.text
            else:
                assert client.delete(path, headers=headers).status_code == 204
        assert calls == ["POST", "GET", "POST", "DELETE"]
        assert len(identifiers[0]) == 64 and identifiers[0] == identifiers[1]
        with client.app.state.database.connect() as conn:
            assert not conn.execute("SELECT 1 FROM inference_usage WHERE status='succeeded'").fetchall()


@pytest.mark.parametrize("alias,unsupported,limits", [
    (SEEDANCE_26, "480p", (30, 10, 10)), (FLASH_26, "4k", (10, 5, 5)), (FLASH, "1080p", (10, 5, 5)),
])
def test_reject_incompatible_options_before_submission(mock_video_grant, tmp_path, alias, unsupported, limits):
    first = media("image", "first_frame")
    last = media("image", "last_frame")
    video = media("video", "reference_video")
    cases = [
        ({"resolution": unsupported}, "video_resolution_invalid"),
        ({"duration": 3}, "video_duration_invalid"),
        ({"duration": 31}, "video_duration_invalid"),
        ({"duration": {}}, "video_duration_invalid"),
        ({"seed": 1}, "video_seed_unsupported"),
        ({"camera_fixed": True}, "video_camera_unsupported"),
        ({"service_tier": "flex"}, "video_service_tier_invalid"),
        ({"frames": 45}, "video_frames_invalid"),
        ({"draft": True}, "video_draft_unsupported"),
        ({"task_type": "i2v"}, "video_metadata_forbidden"),
        ({"omni_reference_task_type": "unknown"}, "video_task_type_invalid"),
        ({"omni_reference_task_type": "reference"}, "video_content_invalid"),
        ({"omni_reference_task_type": "edit"}, "video_content_invalid"),
        ({"omni_reference_task_type": "extend", "content": [video], "ratio": "9:16"}, "video_ratio_invalid"),
        ({"omni_reference_task_type": "edit", "content": [video], "duration": 5}, "video_duration_invalid"),
        ({"content": [first, last], "ratio": "1:1"}, "video_ratio_invalid"),
        ({"content": [first, video]}, "video_content_invalid"),
        ({"content": [last]}, "video_content_invalid"),
        ({"content": [first, first]}, "video_content_invalid"),
        ({"content": [{**video, "role": []}]}, "video_content_invalid"),
    ]
    for kind, limit in zip(("image", "video", "audio"), limits, strict=True):
        cases.append(({"content": [media(kind, f"reference_{kind}")] * (limit + 1)}, "video_content_limit"))

    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(lambda _: pytest.fail("unexpected submit"))
        for options, code in cases:
            response = client.post(TASKS, headers={"Authorization": "Bearer " + key},
                                   json={"model": alias, "safety_identifier": "mock-artist", "content": [TEXT], **options})
            assert response.status_code == 422, options
            assert response.json()["error"]["code"] == code, options


@pytest.mark.parametrize("alias,task,kind", [
    (FLASH_26, "reference", "audio"), (FLASH_26, "edit", "video"), (FLASH_26, "extend", "video"),
    (SEEDANCE_26, "edit", "video"), (FLASH, "extend", "video"), (FLASH, "reference", "audio"),
])
def test_omni_reference_submission(mock_video_grant, tmp_path, monkeypatch, alias, task, kind):
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *a, **kw: Decimal("4"))
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "cgt-ref"})

    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        payload = {"content": [TEXT, media(kind, f"reference_{kind}")],
                   "omni_reference_task_type": task, "ratio": "adaptive", "duration": -1}
        result = client.post(TASKS, headers={"Authorization": "Bearer " + key}, json={"model": alias, "safety_identifier": "mock-artist", **payload})
        assert result.status_code == 200
        body, = calls
        assert {k: body[k] for k in payload} == payload


def test_media_duration_limits_before_upstream_and_separate_audio_video_totals(mock_video_grant, tmp_path, monkeypatch):
    def measure(url, kind, **kwargs):
        return Decimal(url.rsplit("/", 1)[1])

    def clip(kind, seconds):
        value = media(kind, f"reference_{kind}")
        value[f"{kind}_url"]["url"] += f"/{seconds}"
        return value

    monkeypatch.setattr("app.provider_relay.measure_remote_duration", measure)
    calls = []

    def handler(request):
        calls.append(request.method)
        return httpx.Response(200, json={"id": "cgt-boundary"})

    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="volcengine_ark", alias=SEEDANCE_26, upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": "Bearer " + key}
        for mode, content in [
            ("reference", [clip("audio", "1.999")]),
            ("reference", [clip("video", "30.001")]),
            ("reference", [clip("audio", 16), clip("audio", 15)]),
            ("extend", [clip("video", 29), clip("video", 2)]),
            ("edit", [clip("video", 2), clip("video", 3)]),
        ]:
            result = client.post(TASKS, headers=headers, json={
                "model": SEEDANCE_26, "safety_identifier": "mock-artist", "content": content, "omni_reference_task_type": mode,
            })
            assert result.status_code == 422
            assert result.json()["error"]["code"] == "video_duration_invalid"
        assert calls == []
        valid = {"model": SEEDANCE_26, "safety_identifier": "mock-artist", "omni_reference_task_type": "edit",
                 "content": [TEXT, clip("video", 2), clip("video", 28), clip("audio", 30)]}
        assert client.post(TASKS, headers=headers, json={"safety_identifier": "test-user", **valid}).status_code == 200
        assert calls == ["POST"]


@pytest.mark.parametrize("alias,kind,source_type", [
    (SEEDANCE_26, "video", "tos"), (FLASH, "audio", "external_url"),
])
def test_local_measurement_uses_only_active_assets_in_the_routed_project(mock_video_grant,
    tmp_path, monkeypatch, alias, kind, source_type,
):
    measured, submitted = [], []

    def measure(url, media_type, **kwargs):
        measured.append((url, media_type))
        return Decimal("4")

    def handler(request):
        submitted.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "cgt-media"})

    monkeypatch.setattr("app.provider_relay.measure_remote_duration", measure)
    with relay_client(tmp_path) as client:
        owner, key, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored")
        db = client.app.state.database
        db.create_project("other", "Other", "")
        other, _ = create_key(client, "other", "unrelated")
        dedicated, _ = create_key(client, "relay_project", "dedicated")
        monkeypatch.setattr(type(client.app.state.provider_relay.settings), "_asset_accounts", lambda _: {
            dedicated: {"project_name": "relay_project", "inference_channel_id": "different-channel"},
        })
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        for name, project, key_id, status, asset_type, scheme in [
            ("foreign", "other", other, "active", kind, "https"),
            ("unavailable", "relay_project", owner, "registration_failed", kind, "https"),
            ("mismatch", "relay_project", owner, "active", "image", "https"),
            ("insecure", "relay_project", owner, "active", kind, "http"),
            ("different", "relay_project", dedicated, "active", kind, "https"),
            ("valid", "relay_project", owner, "active", kind, "https"),
        ]:
            db.create_asset_record(name, project, key_id, source_type, f"{scheme}://media.example.com/{name}",
                                   asset_type=asset_type.title())
            db.update_asset_record(name, status, asset_id=name)
            clip = media(kind, f"reference_{kind}")
            clip[f"{kind}_url"]["url"] = f"asset://{name}"
            result = client.post(TASKS, headers={"Authorization": "Bearer " + key},
                                 json={"model": alias, "safety_identifier": "mock-artist", "content": [TEXT, clip]})
            if name != "valid":
                assert result.status_code == 422 and result.json()["error"]["code"] == "video_input_measurement_failed"
                assert not measured and not submitted
        assert result.status_code == 200
        assert measured == [("https://media.example.com/valid", kind)]
        body, = submitted
        assert body["content"] == [TEXT, clip]
        assert "media.example.com" not in json.dumps(body)


def test_simple_price_api_uses_model_resolutions(tmp_path):
    with relay_client(tmp_path) as client:
        billing = client.app.state.billing
        month = current_month()
        for alias, options, unsupported in [(SEEDANCE_26, ["720p", "1080p", "4k"], "480p"),
                                             (FLASH_26, ["480p", "720p", "1080p"], "4k"),
                                             (FLASH, ["480p", "720p"], "1080p")]:
            with pytest.raises(ApiError) as failure:
                billing.set_rate(alias, month, {"perSecondByResolution": {unsupported: "1"}}, SUPER_ACTOR)
            assert failure.value.code == "billing_resolution_invalid"
            rate = billing.set_rate(alias, month, {"perSecondByResolution": {options[-1]: "1"}}, SUPER_ACTOR)
            values = rate["prices"]["perSecondByResolution"]
            assert list(values) == options
            assert values[options[-1]] == "1.000000"
            assert values[options[0]] is None


def test_catalog_upgrade_preserves_existing_access_and_price_history(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        old_alias = "doubao-seedance-2.5"
        _, key, _ = provision(client, provider="volcengine_ark", alias=old_alias, upstream_model="ignored")
        billing = client.app.state.billing
        database = client.app.state.database
        previous = billing.get_rate(old_alias, "2026-11")
        # Simulate the catalog before the new models existed, retaining the migration history.
        with database.connect() as conn:
            for alias in (SEEDANCE_26, FLASH_26, FLASH):
                conn.execute("DELETE FROM billing_reference_rates WHERE model_alias=?", (alias,))
                conn.execute("DELETE FROM model_catalog WHERE alias=?", (alias,))
        database.initialize()
        database.initialize()
        assert billing.get_rate(old_alias, "2026-11") == previous
        headers = {"Authorization": "Bearer " + key}
        assert [m["id"] for m in client.get("/v1/models", headers=headers).json()["data"]] == [old_alias]
        for alias, expected in (
            (SEEDANCE_26, {"720p": (70, 42), "1080p": (77, 46), "4k": (31, 19)}),
            (FLASH_26, {"480p": (31, 19), "720p": (28, 17), "1080p": (25, 15)}),
            (FLASH, {"480p": (46, 28), "720p": (46, 28)}),
        ):
            earlier = billing.get_rate(alias, "2026-11")
            assert not earlier["referenceRates"] and earlier["officialSource"] is None
            current = billing.get_rate(alias, "2026-12")
            assert not current["configured"] and not current["rules"]
            assert current["officialSource"]["version"] == ("2026-12-24" if alias == FLASH_26 else "2026-12-21")
            prices = {f"{res}:{variant}": price for res, pair in expected.items()
                      for variant, price in zip(("no_video", "video"), pair, strict=True)}
            rows = current["referenceRates"]
            assert len(rows) == len(prices)
            assert {r["dimension"]: Decimal(r["unitPriceYuan"]) for r in rows} == prices
            assert all(r["sourceMonth"] == "2026-12" and r["metric"] == "output_tokens"
                       and r["unitSize"] == 1_000_000 for r in rows)
            assert {r["dimension"] for r in current["editableRules"]} == set(prices)
            draft = billing.platform_rate_draft(alias, "2026-12")
            assert not draft["complete"]
            assert {r["dimension"] for r in draft["rules"] if r["dimension"].startswith("output:")} == {
                f"output:{dimension}" for dimension in prices
            }
        with database.connect() as conn:
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()


@pytest.mark.parametrize("alias,resolution,has_video,tokens,micros", [
    (SEEDANCE_26, "720p", False, 87300, 6111000),
    (SEEDANCE_26, "4k", False, 1000000, 31000000),
    (SEEDANCE_26, "4k", True, 1000000, 19000000),
    (FLASH_26, "720p", False, 87300, 2444400),
    (FLASH_26, "1080p", True, 1000000, 15000000),
    (FLASH, "480p", False, 38830, 1786180),
    (FLASH, "720p", True, 1000000, 28000000),
])
def test_video_reservation_and_actual_supplier_tokens(alias, resolution, has_video, tokens, micros):
    account = {"rules_json": "{}", "cost_bps": 10000}
    metadata = {"resolution": resolution, "containsVideoInput": has_video, "durationMax": 30}
    reserve, snapshot = quote(account, alias, "video", {}, metadata, "volcengine_ark")
    short, _ = quote(account, alias, "video", {}, {**metadata, "requestedDuration": 4}, "volcengine_ark")
    assert reserve > short > 0
    if alias == FLASH_26:
        assert snapshot["version"] == "2026-12-24"
    assert measured_cost(snapshot, {"output_tokens": tokens}, {}) == micros
    assert measured_cost(snapshot, {"output_tokens": None}, {}) is None
