"""Single-channel upgrades and isolation of legacy asset credentials from model permissions."""

import json

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.database import Database
from app.errors import ApiError
from app.security import ApiPrincipal
from conftest import build_settings, create_key, create_project
from test_provider_relay import provision, relay_client


def test_single_channel_upgrade_before_replacements_and_retirement(tmp_path):
    db = Database(tmp_path / "single.db")
    db.initialize()
    with db.connect() as c:
        c.executescript("""
            DROP TABLE asset_channel_health;
            DROP TABLE channel_health;
            DROP TABLE project_model_channels;
            DROP TABLE project_model_bindings;
            CREATE TABLE project_model_bindings (
                project_name TEXT NOT NULL REFERENCES projects(name) ON DELETE CASCADE,
                model_alias TEXT NOT NULL REFERENCES model_catalog(alias) ON DELETE RESTRICT,
                channel_id TEXT NOT NULL REFERENCES provider_channels(id) ON DELETE RESTRICT,
                upstream_model TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, updated_by TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(project_name,model_alias)
            );
            INSERT INTO projects(name,display_name) VALUES ('old','Old');
            INSERT INTO provider_channels(id,project_name,name,provider) VALUES
                ('ark','old','Ark','volcengine_ark'), ('top','old','Top','modeltop');
            UPDATE model_catalog SET provider='volcengine_ark' WHERE alias='deepseek-v4-flash';
            INSERT INTO project_model_bindings(project_name,model_alias,channel_id,upstream_model) VALUES
                ('old','deepseek-v4-flash','ark','flash'), ('old','dreamina-seedance-2.0','top','video');
            INSERT INTO request_logs(api_key_id,project_name,action,status_code,duration_ms,model_alias)
                VALUES ('historic','old','chat',200,1,'deepseek-v4-flash');
            DELETE FROM app_migrations WHERE id IN ('project-model-channel-groups-v1',
                'weighted-model-routing-remove-primary-v2','deepseek-v4-1-flash-replacement-v1');
        """)
    for _ in range(2):
        db.initialize()
        with db.connect() as c:
            assert c.execute("PRAGMA foreign_key_check").fetchall() == []
            assert [tuple(r) for r in c.execute(
                "SELECT model_alias,channel_id,weight FROM project_model_channels"
            )] == [("deepseek-v4.1-flash", "ark", 1)]
            assert c.execute("SELECT enabled FROM project_model_bindings WHERE model_alias='dreamina-seedance-2.0'").fetchone()[0] == 0
            assert c.execute("SELECT model_alias FROM request_logs").fetchone()[0] == "deepseek-v4-flash"


def account(key_id, channel, project="relay_project"):
    return json.dumps({key_id: {"project_name": project, "access_key_id": "mock-alt-access",
                                "secret_access_key": "mock-alt-secret", "inference_channel_id": channel}})


@pytest.mark.parametrize("value", ["{", "[]", '{"key":{}}', account("x", ""), account(" ", "channel")])
def test_invalid_mapping_rejected_without_disclosing_credentials(tmp_path, value):
    with pytest.raises(ValidationError) as exc:
        build_settings(tmp_path / "validation.db", volcengine_asset_accounts_json=value)
    assert "mock-alt-secret" not in str(exc.value)


def setup_routes(client):
    key_id, key, primary = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
    sibling_id, sibling = create_key(client, "relay_project", "ordinary")
    relay = client.app.state.provider_relay
    dedicated = relay.create_channel(project_name="relay_project", name="dedicated", provider="volcengine_ark",
                                     config={}, secret="mock-dedicated-secret", actor_id="admin")
    relay.settings.volcengine_asset_accounts_json = SecretStr(account(key_id, dedicated["id"]))
    return relay, key_id, key, sibling_id, sibling, primary["id"], dedicated["id"]


def test_separate_asset_signing_and_shared_project_dispatch(tmp_path):
    with relay_client(tmp_path) as client:
        relay, key_id, key, sibling_id, sibling, primary, target = setup_routes(client)
        assert "mock-alt-secret" not in repr(relay.settings)
        assert "volcengine_asset_accounts_json" not in relay.settings.model_dump()
        signed, dispatched = [], []

        def asset(request):
            signed.append("Credential=mock-alt-access/" in request.headers["authorization"])
            assert json.loads(request.content)["ProjectName"] == "relay_project"
            return httpx.Response(200, json={"ok": True})

        def chat(request):
            dispatched.append(request.headers["authorization"] == "Bearer mock-dedicated-secret")
            return httpx.Response(200, json={"id": "mock", "choices": [], "usage": {"total_tokens": 1}})

        client.app.state.volcengine.transport = httpx.MockTransport(asset)
        relay.transport = httpx.MockTransport(chat)
        for token in (key, sibling):
            headers = {"Authorization": "Bearer " + token}
            assert client.get("/api/asset-group/list", headers=headers).status_code == 200
            assert [m["id"] for m in client.get("/v1/models", headers=headers).json()["data"]] == ["glm-5.2"]
            assert client.post("/v1/chat/completions", headers=headers,
                               json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []}).status_code == 200
        assert signed == [True, False]
        assert dispatched == [False, False]
        with relay.database.connect() as c:
            assert dict(c.execute("SELECT api_key_id,channel_id FROM inference_usage")) == {key_id: primary, sibling_id: primary}
            assert c.execute("SELECT channel_id FROM channel_health").fetchone()[0] == primary
            assert c.execute("SELECT COUNT(*) FROM asset_channel_health").fetchone()[0] == 0
            assert c.execute("SELECT COUNT(*) FROM project_model_channels").fetchone()[0] == 1
            assert not any("mock-alt-secret" in line for line in c.iterdump())
        principal = ApiPrincipal(key_id, "relay_project")
        # Only editing the project's group can move new calls. Earlier tasks retain
        # the credential and channel recorded when the supplier accepted them.
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": target, "weight": 1}], True, 1, "admin")
        previous = relay.resolve(principal, "glm-5.2")
        assert previous.channel_id == target
        relay.rotate_channel_secret(target, "mock-rotated-secret", "admin")
        assert relay.resolve(principal, "glm-5.2").credential_id != previous.credential_id
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": primary, "weight": 1}], True, 2, "admin")
        assert relay.resolve(principal, "glm-5.2").channel_id == primary
        pinned = relay._task_route({"model_alias": previous.alias, "credential_id": previous.credential_id,
                                    "channel_id": previous.channel_id, "upstream_model": previous.upstream_model})
        assert pinned.channel_id == target and pinned.secret == previous.secret


def test_unavailable_legacy_mapping_does_not_filter_catalog_pricing_or_calls(tmp_path):
    with relay_client(tmp_path) as client:
        relay, key_id, key, sibling_id, sibling, primary, target = setup_routes(client)
        relay.set_channel_status(target, False)
        create_project(client, "different")
        foreign = relay.create_channel(project_name="different", name="other", provider="volcengine_ark",
                                       config={}, secret="mock-other-secret", actor_id="admin")
        first = {"Authorization": "Bearer " + key}
        second = {"Authorization": "Bearer " + sibling}
        for unavailable in (target, foreign["id"], "absent"):
            relay.settings.volcengine_asset_accounts_json = SecretStr(account(key_id, unavailable))
            for endpoint in ("/v1/models", "/v1/pricing"):
                listed = client.get(endpoint, headers=first)
                assert listed.status_code == 200 and "glm-5.2" in listed.text
                assert listed.json() == client.get(endpoint, headers=second).json()
            for kid in (key_id, sibling_id):
                assert relay.resolve(ApiPrincipal(kid, "relay_project"), "glm-5.2").channel_id == primary
            assert relay.channel_health.acquire("relay_project", "glm-5.2", unavailable) is None
        relay.settings.volcengine_asset_accounts_json = SecretStr(account(key_id, foreign["id"], "different"))
        principal = ApiPrincipal(key_id, "relay_project")
        assert relay.resolve(principal, "glm-5.2").channel_id == primary
        with pytest.raises(ApiError) as exc:
            relay.resolve(principal, "glm-5.2", resource_bound=True)
        assert exc.value.code == "asset_account_scope_mismatch"
        client.app.state.volcengine.transport = httpx.MockTransport(lambda request: pytest.fail("unexpected asset request"))
        assert client.get("/api/asset-group/list", headers=first).status_code == 503


def test_legacy_asset_owner_never_overrides_project_channel(mock_video_grant, tmp_path):
    with relay_client(tmp_path) as client:
        relay, key_id, key, sibling_id, sibling, primary, target = setup_routes(client)
        relay.transport = httpx.MockTransport(lambda request: pytest.fail("mismatched private asset was submitted"))
        mapped = ApiPrincipal(key_id, "relay_project")
        regular = ApiPrincipal(sibling_id, "relay_project")
        model = "doubao-seedance-2.0"
        for version, (channel, owner, other) in enumerate(((target, mapped, regular), (primary, regular, mapped))):
            relay.set_model_channel_group("relay_project", model, [{"channelId": channel, "weight": 1}],
                                          True, version, "admin")
            for principal in (mapped, regular):
                assert relay.resolve(principal, model, operation="video").channel_id == channel
            assert relay.resolve(owner, model, operation="video", resource_bound=True).channel_id == channel
            with pytest.raises(ApiError) as exc:
                relay.resolve(other, model, operation="video", resource_bound=True)
            assert exc.value.code == "provider_resource_route_ambiguous"
            token = key if other == mapped else sibling
            rejected = client.post("/api/v3/contents/generations/tasks", headers={"Authorization": "Bearer " + token}, json={
                "model": model, "duration": 4, "safety_identifier": "artist_17",
                "content": [{"type": "image_url", "image_url": {"url": "asset://private-image"}, "role": "first_frame"}],
            })
            assert rejected.status_code == 422
            assert rejected.json()["error"]["code"] == "provider_resource_route_ambiguous"
        with relay.database.connect() as db:
            assert not db.execute("SELECT 1 FROM inference_tasks").fetchone()
            assert not db.execute("SELECT 1 FROM inference_usage").fetchone()
        relay.set_channel_status(primary, False)
        # An unrelated active legacy channel grants no permission if the actual group is offline.
        assert not relay.available_models("relay_project")
        for principal in (mapped, regular):
            with pytest.raises(ApiError) as exc:
                relay.resolve(principal, model, operation="video")
            assert exc.value.code == "model_not_allowed"


def test_project_circuit_breaker_and_revocation_apply_to_mapped_and_ordinary_keys(tmp_path):
    with relay_client(tmp_path, model_channel_failure_threshold=1) as client:
        relay, key_id, key, sibling_id, _, primary, target = setup_routes(client)
        calls = []

        def fail(request):
            calls.append(request.headers["authorization"] == "Bearer mock-dedicated-secret")
            raise httpx.ConnectError("offline", request=request)

        relay.transport = httpx.MockTransport(fail)
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []})
        assert response.status_code >= 500 and calls == [False]
        principals = [ApiPrincipal(kid, "relay_project") for kid in (key_id, sibling_id)]
        for principal in principals:
            with pytest.raises(ApiError) as exc:
                relay.resolve(principal, "glm-5.2", resilient=True)
            assert exc.value.code == "model_channels_unavailable"
        with relay.database.connect() as c:
            c.execute("UPDATE channel_health SET cooldown_until=0")
        health = relay.channel_health
        assert health.acquire("relay_project", "glm-5.2", target) is None
        probe = health.acquire("relay_project", "glm-5.2", primary)
        assert probe.probe_token and health.renew(probe)
        health.success(probe)
        for principal in principals:
            assert relay.resolve(principal, "glm-5.2", resilient=True).channel_id == primary
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": primary, "weight": 1}],
                                      False, 1, "admin")
        assert not relay.available_models("relay_project")
        assert health.acquire("relay_project", "glm-5.2", primary) is None
        for principal in principals:
            with pytest.raises(ApiError) as exc:
                relay.resolve(principal, "glm-5.2")
            assert exc.value.code == "model_not_allowed"


def test_recovered_coze_mapping_and_input_boundary(tmp_path):
    with relay_client(tmp_path) as client:
        alias = "coze-2.2-turbo"
        upstream = "coze-2-2-turbo-261215"
        _, key, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model=upstream)
        calls = []

        def reply(request):
            calls.append(json.loads(request.content)["model"])
            return httpx.Response(200, json={"id": "mock", "choices": [], "usage": {"total_tokens": 3}})

        client.app.state.provider_relay.transport = httpx.MockTransport(reply)
        headers = {"Authorization": "Bearer " + key}
        for endpoint, field, media in [
            ("chat/completions", "messages", "input_audio"),
            ("responses", "input", "input_video"),
        ]:
            response = client.post("/v1/" + endpoint, headers=headers, json={
                "model": alias, field: [{"role": "user", "content": [{"type": media}]}],
            })
            assert response.status_code == 422
        assert not calls
        response = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user",
            "model": alias, "messages": [{"role": "user", "content": "hello"}],
        })
        assert response.status_code == 200
        assert calls == [upstream]
