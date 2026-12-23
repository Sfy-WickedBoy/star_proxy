"""Channel-scoped Seedance endpoints, without making any real model calls."""

import json
from contextlib import closing
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from app import ark_endpoints
from app.errors import ApiError
from app.security import ApiPrincipal
from test_onboarding import BASE, ISSUE, PROJECT, _import_txt, _parse_txt, _txt_body, center, txt
from test_provider_relay import provision, relay_client
from test_seedance_draft import MODEL as DRAFT_MODEL, create as submit_draft, final_payload, harness


MINI = "doubao-seedance-2.0-mini"
FAST = "doubao-seedance-2.0-fast"
DEFAULT_MINI = "doubao-seedance-2-0-mini-260615"
DEFAULT_FAST = "doubao-seedance-2-0-fast-260128"
EP1 = "ep-20250101000001-mock1"
EP2 = "ep-20250101000002-mock2"
VIDEO = "/api/v3/contents/generations/tasks"
CHANNELS = "/api/internal/provider/channels"


def _payload(alias=MINI):
    return {"model": alias, "content": [{"type": "text", "text": "A cat walking on grass"}],
            "duration": 4, "resolution": "480p", "generate_audio": False, "safety_identifier": "studio_1"}


def test_txt_to_customer_calls_only_uses_confirmed_endpoints(mock_video_grant, center, txt):
    raw = _txt_body(txt) + f"\nseedance2.0-mini：{EP1}\nseedance2.5: {EP2}".encode()
    owner, worker = center.owner, center.worker
    draft = _parse_txt(owner, raw).json()["spec"]
    assert draft["arkEndpoints"] == {MINI: EP1, "doubao-seedance-2.5": EP2}
    for wrong in ({}, {MINI: EP2}, {MINI: EP1, FAST: EP2}):
        tampered = _import_txt(owner, raw, {**draft, "models": [MINI, FAST], "arkEndpoints": wrong})
        assert tampered.status_code == 422
        assert tampered.json()["error"]["code"] == "onboarding_txt_endpoint_mismatch"
        assert EP1 not in tampered.text and EP2 not in tampered.text
    assert not center.calls
    # The operator deselects 2.5 and adds Fast without a custom endpoint.
    spec = {**draft, "models": [MINI, FAST], "arkEndpoints": {MINI: EP1}}
    result = _import_txt(owner, raw, spec)
    assert result.status_code == 201
    order_url = BASE + "/" + result.json()["order"]["id"]
    project = worker.post(order_url + "/project")
    assert project.is_success and EP1 not in project.text
    approved = owner.post(order_url + "/channel", json=center.auth())
    assert approved.is_success
    channel = approved.json()["order"]["channelId"]
    admin_url = f"{CHANNELS}/{channel}/ark-endpoints"
    assert owner.get(admin_url).json()["endpoints"] == {MINI: EP1}
    issued = worker.post(order_url + "/issue", json=ISSUE)
    assert issued.is_success
    for response in (issued, worker.get(BASE), worker.get(CHANNELS),
                     worker.get(f"/api/internal/project/{PROJECT}/models"), owner.get("/api/internal/admin/audits")):
        assert response.is_success and EP1 not in response.text and EP2 not in response.text
    assert owner.get(BASE).json()["orders"][0]["spec"]["arkEndpoints"] == {MINI: EP1}

    submissions = []

    def upstream(request):
        assert str(request.url) == "https://ark.cn-beijing.volces.com" + VIDEO
        assert request.headers["authorization"] == "Bearer " + txt["apiKey"]
        body = json.loads(request.content)
        assert "arkEndpoints" not in body and body["safety_identifier"] != "studio_1"
        submissions.append(body["model"])
        return httpx.Response(200, json={"id": f"cgt-{len(submissions)}"})

    center.state.provider_relay.transport = httpx.MockTransport(upstream)
    with closing(TestClient(owner.app, client=("10.1.2.3", 8000))) as customer:
        headers = {"Authorization": "Bearer " + issued.json()["secret"], "X-Real-IP": "203.0.113.2"}
        listing = customer.get("/v1/models", headers=headers)
        assert {r["id"] for r in listing.json()["data"]} == {MINI, FAST}
        assert EP1 not in listing.text
        for alias in (MINI, FAST):
            response = customer.post(VIDEO, json=_payload(alias), headers={**headers, "Idempotency-Key": alias})
            assert response.status_code == 200 and set(response.json()) == {"id"}
    assert submissions == [EP1, DEFAULT_FAST]


def test_admin_endpoint_edits_require_reauthentication_and_audit_only_aliases(center):
    url = center.prepare(models=[MINI, FAST], qps=1)
    issued = center.worker.post(url + "/issue", json=ISSUE)
    channel = issued.json()["order"]["channelId"]
    route = f"{CHANNELS}/{channel}/ark-endpoints"
    owner, worker = center.owner, center.worker
    initial = owner.get(route).json()
    assert initial["version"] == 0 and not initial["endpoints"]
    assert {r["model"] for r in initial["models"] if r["bound"]} == {MINI, FAST}
    assert worker.get(route).status_code == 403
    edit = {"projectName": PROJECT, "version": 0, "endpoints": {MINI: EP1}}
    auth = center.auth()
    assert worker.put(route, json={**edit, **auth}).status_code == 403
    assert owner.put(route, json={**edit, **auth}, headers={"X-CSRF-Token": "bad"}).status_code == 403
    wrong = owner.put(route, json={**edit, **auth, "currentPassword": "incorrect"})
    assert wrong.status_code in {401, 403}
    wrong = owner.put(route, json={**edit, **auth, "totpCode": "nototp"})
    assert wrong.status_code in {401, 403, 422}
    assert owner.get(route).json() == initial
    for patch, status in [
        ({"projectName": "Other"}, 403), ({"endpoints": {"glm-5.2": EP1}}, 422),
        ({"endpoints": {MINI: EP1, FAST: EP1}}, 422), ({"endpoints": {MINI: "https://example.invalid"}}, 422),
        ({"version": True}, 422), ({"provider": "openai"}, 422),
    ]:
        denied = owner.put(route, json={**edit, **center.auth(), **patch})
        assert denied.status_code == status
    assert owner.get(route).json() == initial
    saved = owner.put(route, json={**edit, **center.auth()})
    assert saved.status_code == 200
    assert saved.json()["version"] == 1 and saved.json()["endpoints"] == {MINI: EP1}
    stale = owner.put(route, json={**edit, **center.auth(), "endpoints": {FAST: EP2}})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "ark_endpoint_conflict"
    assert owner.get(route).json() == saved.json()
    assert EP1 not in worker.get(CHANNELS).text
    audit = owner.get("/api/internal/admin/audits")
    assert any(event["action"] == "provider.channel.ark_endpoints" and event["targetId"] == channel
               for event in audit.json()["audits"])
    assert EP1 not in audit.text
    with center.db.connect() as db:
        config = json.loads(db.execute("SELECT config_json FROM provider_channels WHERE id=?", (channel,)).fetchone()[0])
        assert config["projectName"] == PROJECT and config["arkEndpoints"] == {MINI: EP1}
    restored = owner.put(route, json={**edit, **center.auth(), "version": 1, "endpoints": {}})
    assert restored.json()["version"] == 2 and restored.json()["endpoints"] == {}


def test_endpoint_failure_is_atomic_and_non_ark_channels_are_ineligible(center, monkeypatch):
    relay = center.state.provider_relay
    center.prepare(models=[MINI], qps=1)
    channel = relay.list_channels(PROJECT)[0]["id"]
    non_ark = relay.create_channel(project_name=PROJECT, name="Overseas", provider="byteplus_modelark",
                                   config={}, secret="mock-other-key", actor_id="owner")
    with pytest.raises(ApiError) as caught:
        relay.create_channel(project_name=PROJECT, name="Other", provider="byteplus_modelark",
                             config={"arkEndpoints": {MINI: EP1}}, secret="mock-other-key", actor_id="owner")
    assert caught.value.code == "provider_config_field_forbidden"
    assert center.owner.get(f"{CHANNELS}/{non_ark['id']}/ark-endpoints").status_code == 422
    assert center.owner.get(f"{CHANNELS}/missing/ark-endpoints").status_code == 404
    original = center.db.write_admin_audit

    def fail(**kwargs):
        if kwargs["action"] == "provider.channel.ark_endpoints" and kwargs.get("connection") is not None:
            raise ApiError("模拟审计失败", 503, "audit_failed")
        original(**kwargs)

    monkeypatch.setattr(center.db, "write_admin_audit", fail)
    url = f"{CHANNELS}/{channel}/ark-endpoints"
    result = center.owner.put(url, json={**center.auth(), "version": 0, "projectName": PROJECT, "endpoints": {MINI: EP1}})
    assert result.status_code == 503 and center.owner.get(url).json()["endpoints"] == {}


def test_channel_scoped_endpoints_pin_tasks_and_dont_change_discovery_or_idempotency(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        relay, db = client.app.state.provider_relay, client.app.state.database
        kid, secret, channel = provision(client, provider="volcengine_ark", alias=MINI, upstream_model="ignored",
                                         config={"arkEndpoints": {MINI: EP1}})
        _, other_secret, _ = provision(client, provider="volcengine_ark", alias=MINI, upstream_model="ignored",
                                       project_name="other_project")
        called = []

        def upstream(request):
            if request.method == "GET":
                assert request.url.path.endswith("/cgt-1")
                assert request.headers["authorization"] == "Bearer secret-volcengine_ark-abcdefgh"
                return httpx.Response(200, json={"id": "cgt-1", "model": EP1, "status": "running"})
            body = json.loads(request.content)
            called.append(body["model"])
            return httpx.Response(200, json={"id": f"cgt-{len(called)}"})

        relay.transport = httpx.MockTransport(upstream)
        headers = {"Authorization": "Bearer " + secret, "Idempotency-Key": "initial"}
        other = client.post(VIDEO, headers=headers, json={**_payload(), "endpoint_id": EP2})
        assert other.status_code == 422
        assert client.post(VIDEO, headers=headers, json=_payload(EP1)).status_code in {403, 404, 422}
        assert not called
        task = client.post(VIDEO, headers=headers, json=_payload()).json()["id"]
        assert client.post(VIDEO, headers={**headers, "Authorization": "Bearer " + other_secret},
                           json=_payload()).is_success
        assert called == [EP1, DEFAULT_MINI]
        principal = ApiPrincipal(kid, "relay_project")
        pinned = relay.get_local_task(principal, task)
        assert pinned["upstream_model"] == EP1
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            assert not ark_endpoints.replace_endpoints(conn, channel["id"], "relay_project", 1, {MINI: EP1})
            assert ark_endpoints.replace_endpoints(conn, channel["id"], "relay_project", 1, {MINI: EP2}) == [MINI]
        relay.rotate_channel_secret(channel["id"], "mock-rotated-key", "owner")
        db.initialize()
        db.initialize()
        assert relay._task_route(pinned).upstream_model == EP1
        assert client.post(VIDEO, headers=headers, json=_payload()).json()["id"] == task
        assert client.post(VIDEO, headers=headers, json={**_payload(), "duration": 5}).status_code == 409
        refreshed = client.get(f"{VIDEO}/{task}", headers=headers)
        assert refreshed.json()["model"] == MINI and EP1 not in refreshed.text
        assert client.post(VIDEO, headers={**headers, "Idempotency-Key": "next"}, json=_payload()).is_success
        assert called == [EP1, DEFAULT_MINI, EP2]


def test_access_denied_does_not_resubmit_or_leak_the_endpoint(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        relay, db = client.app.state.provider_relay, client.app.state.database
        _, secret, _ = provision(client, provider="volcengine_ark", alias=MINI, upstream_model="ignored",
                                 config={"arkEndpoints": {MINI: EP1}})
        calls = []

        def denied(request):
            calls.append(json.loads(request.content)["model"])
            return httpx.Response(403, json={"error": {"code": "AccessDenied", "message": "No access to " + EP1}})

        relay.transport = httpx.MockTransport(denied)
        headers = {"Authorization": "Bearer " + secret, "Idempotency-Key": "unique"}
        response = client.post(VIDEO, headers=headers, json=_payload())
        assert response.status_code == 403 and EP1 not in response.text
        assert calls == [EP1]
        with db.connect() as conn:
            row = conn.execute("SELECT status,error_message FROM inference_tasks WHERE model_alias=?", (MINI,)).fetchone()
            assert row["status"] == "failed" and EP1 not in row["error_message"]
            assert not conn.execute("SELECT 1 FROM inference_usage WHERE model_alias=?", (MINI,)).fetchone()


def test_existing_project_repairs_only_mini_without_replaying_the_failed_submission(mock_video_grant, tmp_path, monkeypatch):
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *args, **kwargs: Decimal("4"))
    with relay_client(tmp_path) as client:
        relay, db = client.app.state.provider_relay, client.app.state.database
        kid, secret, channel = provision(client, provider="volcengine_ark", alias=MINI, upstream_model="ignored")
        relay.set_model_channel_group("relay_project", FAST, [{"channelId": channel["id"], "weight": 1}],
                                      True, 0, "business-admin")
        received = []

        def wire(request):
            if request.method == "GET":
                assert request.url.path.endswith("/cgt-3")
                return httpx.Response(200, json={"id": "cgt-3", "model": DEFAULT_MINI, "status": "succeeded",
                                                 "content": {"video_url": "https://video-result.tos-cn-beijing.volces.com/ok.mp4"},
                                                 "duration": 4, "resolution": "480p", "usage": {"total_tokens": 37}})
            model = json.loads(request.content)["model"]
            received.append(model)
            if model == DEFAULT_MINI:
                return httpx.Response(403, json={"error": {"code": "AccessDenied", "message": "Forbidden"}})
            return httpx.Response(200, json={"id": f"cgt-{len(received)}"})

        relay.transport = httpx.MockTransport(wire)
        headers = {"Authorization": "Bearer " + secret}

        def submit(alias, request_id):
            return client.post(VIDEO, headers={**headers, "Idempotency-Key": request_id}, json=_payload(alias))

        assert submit(MINI, "original").status_code == 403
        assert submit(FAST, "before").is_success
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            assert ark_endpoints.replace_endpoints(conn, channel["id"], "relay_project", 0, {MINI: EP1}) == [MINI]
            assert [r[0] for r in conn.execute("SELECT model_alias FROM channel_health WHERE channel_id=?",
                                              (channel["id"],))] == [FAST]
        prior = submit(MINI, "original").json()["id"]
        assert client.get(f"{VIDEO}/{prior}", headers=headers).json()["status"] == "failed"
        assert received == [DEFAULT_MINI, DEFAULT_FAST]
        task = submit(MINI, "after").json()["id"]
        result = client.get(f"{VIDEO}/{task}", headers=headers).json()
        assert result["model"] == MINI and result["status"] == "succeeded"
        assert submit(FAST, "still-fast").is_success
        assert received == [DEFAULT_MINI, DEFAULT_FAST, EP1, DEFAULT_FAST]
        with db.connect() as conn:
            assert conn.execute("SELECT upstream_model FROM model_catalog WHERE alias=?", (MINI,)).fetchone()[0] == DEFAULT_MINI
            assert conn.execute("SELECT upstream_model FROM inference_tasks WHERE id=?", (prior,)).fetchone()[0] == DEFAULT_MINI
            assert conn.execute("SELECT upstream_model FROM inference_tasks WHERE id=?", (task,)).fetchone()[0] == EP1
            rows = conn.execute("SELECT task_id,model_alias,status FROM inference_usage WHERE api_key_id=?", (kid,)).fetchall()
            assert [tuple(row) for row in rows] == [(task, MINI, "succeeded")]


def test_safe_connection_failover_pins_the_selected_channels_own_endpoint(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        relay = client.app.state.provider_relay
        kid, secret, first = provision(client, provider="volcengine_ark", alias=MINI, upstream_model="ignored",
                                       config={"arkEndpoints": {MINI: EP1}})
        second = relay.create_channel(project_name="relay_project", name="backup", provider="volcengine_ark",
                                      config={"arkEndpoints": {MINI: EP2}}, secret="mock-backup-key", actor_id="owner")
        relay.set_model_channel_group("relay_project", MINI, [
            {"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 3},
        ], True, 1, "business-admin")
        submitted = []

        def wire(request):
            model = json.loads(request.content)["model"]
            assert (model == EP2) == (request.headers["authorization"] == "Bearer mock-backup-key")
            submitted.append(model)
            if len(submitted) == 1:
                raise httpx.ConnectError("not connected", request=request)
            return httpx.Response(200, json={"id": "cgt-backup"})

        relay.transport = httpx.MockTransport(wire)
        headers = {"Authorization": "Bearer " + secret, "Idempotency-Key": "failover"}
        result = client.post(VIDEO, headers=headers, json=_payload())
        assert result.status_code == 200 and sorted(submitted) == [EP1, EP2]
        route = relay.get_local_task(ApiPrincipal(kid, "relay_project"), result.json()["id"])
        assert route["upstream_model"] == submitted[-1]
        assert route["channel_id"] == (first if submitted[-1] == EP1 else second)["id"]
        assert client.post(VIDEO, headers=headers, json=_payload()).json() == result.json()
        assert len(submitted) == 2


def test_poll_failure_keeps_the_endpoint_out_of_error_details_and_usage(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        relay, db = client.app.state.provider_relay, client.app.state.database
        _, secret, _ = provision(client, provider="volcengine_ark", alias=MINI, upstream_model="ignored",
                                 config={"arkEndpoints": {MINI: EP1}})

        def wire(request):
            if request.method == "POST":
                return httpx.Response(200, json={"id": "cgt-poll"})
            return httpx.Response(200, json={"id": "cgt-poll", "model": EP1, "status": "failed",
                                             "error": {"code": "Denied." + EP1, "message": "No access to " + EP1}})

        relay.transport = httpx.MockTransport(wire)
        headers = {"Authorization": "Bearer " + secret, "Idempotency-Key": "poll"}
        task = client.post(VIDEO, headers=headers, json=_payload()).json()["id"]
        response = client.get(f"{VIDEO}/{task}", headers=headers)
        assert response.json()["status"] == "failed" and EP1 not in response.text
        with db.connect() as conn:
            row = conn.execute("SELECT error_code,error_message FROM inference_tasks WHERE id=?", (task,)).fetchone()
            assert tuple(row) == ("provider_task_failed", "视频生成失败")
            assert not conn.execute("SELECT 1 FROM inference_usage WHERE task_id=?", (task,)).fetchone()


def test_draft_cannot_be_finalized_on_a_different_endpoint(mock_video_grant, harness):
    h = harness

    def configure(version, endpoint):
        with h.client.app.state.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            ark_endpoints.replace_endpoints(db, h.channel["id"], "relay_project", version, {DRAFT_MODEL: endpoint})

    configure(0, EP1)
    source = {**_payload(DRAFT_MODEL), "draft": True}
    parent = submit_draft(h, source).json()["id"]
    assert h.client.get(f"{VIDEO}/{parent}", headers=h.headers).json()["status"] == "succeeded"
    final = {**final_payload(parent), "safety_identifier": source["safety_identifier"]}
    configure(1, EP2)
    changed = submit_draft(h, final, "different-endpoint")
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "video_draft_route_changed"
    assert len(h.submitted) == 1
    configure(2, EP1)
    assert submit_draft(h, final, "restored-endpoint").is_success
    assert [call["body"]["model"] for call in h.submitted.values()] == [EP1, EP1]
