"""Single-channel upgrades and deployment-only Ark credential selection."""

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


def test_separate_asset_signing_and_channel_dispatch(tmp_path):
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
                               json={"model": "glm-5.2", "messages": []}).status_code == 200
        assert signed == dispatched == [True, False]
        with relay.database.connect() as c:
            assert dict(c.execute("SELECT api_key_id,channel_id FROM inference_usage")) == {key_id: target, sibling_id: primary}
            assert c.execute("SELECT channel_id FROM channel_health").fetchone()[0] == primary
            assert c.execute("SELECT channel_id FROM asset_channel_health").fetchone()[0] == target
            assert c.execute("SELECT COUNT(*) FROM project_model_channels").fetchone()[0] == 1
            assert not any("mock-alt-secret" in line for line in c.iterdump())
        principal = ApiPrincipal(key_id, "relay_project")
        previous = relay.resolve(principal, "glm-5.2")
        relay.rotate_channel_secret(target, "mock-rotated-secret", "admin")
        assert relay.resolve(principal, "glm-5.2").credential_id != previous.credential_id
        relay.settings.volcengine_asset_accounts_json = None
        pinned = relay._task_route({"model_alias": previous.alias, "credential_id": previous.credential_id,
                                    "channel_id": previous.channel_id, "upstream_model": previous.upstream_model})
        assert pinned.channel_id == target and pinned.secret == previous.secret


def test_unavailable_or_foreign_dedicated_account_never_falls_back(tmp_path):
    with relay_client(tmp_path) as client:
        relay, key_id, key, sibling_id, _, primary, target = setup_routes(client)
        principal = ApiPrincipal(key_id, "relay_project")
        relay.set_channel_status(target, False)
        assert not relay.available_models(principal)
        assert relay.resolve(ApiPrincipal(sibling_id, "relay_project"), "glm-5.2").channel_id == primary
        create_project(client, "different")
        foreign = relay.create_channel(project_name="different", name="other", provider="volcengine_ark",
                                       config={}, secret="mock-other-secret", actor_id="admin")
        for unavailable in (target, foreign["id"], "absent"):
            relay.settings.volcengine_asset_accounts_json = SecretStr(account(key_id, unavailable))
            with pytest.raises(ApiError) as exc:
                relay.resolve(principal, "glm-5.2")
            assert exc.value.code == "account_channel_unavailable"
            assert relay.channel_health.acquire("relay_project", "glm-5.2", unavailable, account_channel=True) is None
        relay.settings.volcengine_asset_accounts_json = SecretStr(account(key_id, foreign["id"], "different"))
        with pytest.raises(ApiError) as exc:
            relay.resolve(principal, "glm-5.2")
        assert exc.value.code == "asset_account_scope_mismatch"
        client.app.state.volcengine.transport = httpx.MockTransport(lambda request: pytest.fail("unexpected asset request"))
        assert client.get("/api/asset-group/list", headers={"Authorization": "Bearer " + key}).status_code == 503


def test_dedicated_circuit_breaker_retries_and_permissions(tmp_path):
    with relay_client(tmp_path, model_channel_failure_threshold=1) as client:
        relay, key_id, key, sibling_id, _, primary, target = setup_routes(client)
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark",
                                      config={}, secret="mock-second-secret", actor_id="admin")
        members = [{"channelId": x, "weight": 1} for x in (primary, second["id"])]
        group = relay.set_model_channel_group("relay_project", "glm-5.2", members, True, 1, "admin")
        calls = []

        def fail(request):
            calls.append(request.headers["authorization"] == "Bearer mock-dedicated-secret")
            raise httpx.ConnectError("offline", request=request)

        relay.transport = httpx.MockTransport(fail)
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"model": "glm-5.2", "messages": []})
        assert response.status_code >= 500 and calls == [True]
        principal = ApiPrincipal(key_id, "relay_project")
        with pytest.raises(ApiError) as exc:
            relay.resolve(principal, "glm-5.2", resilient=True)
        assert exc.value.code == "model_channels_unavailable"
        assert relay.resolve(ApiPrincipal(sibling_id, "relay_project"), "glm-5.2", resilient=True).channel_id != target
        with relay.database.connect() as c:
            c.execute("UPDATE asset_channel_health SET cooldown_until=0")
        health = relay.channel_health
        probe = health.acquire("relay_project", "glm-5.2", target, account_channel=True)
        assert probe.probe_token and health.renew(probe)
        health.success(probe)
        assert relay.resolve(principal, "glm-5.2", resilient=True).channel_id == target
        relay.set_model_channel_group("relay_project", "glm-5.2", members, False, group["version"], "admin")
        assert not relay.available_models(principal)
        assert health.acquire("relay_project", "glm-5.2", target, account_channel=True) is None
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
        response = client.post("/v1/chat/completions", headers=headers, json={
            "model": alias, "messages": [{"role": "user", "content": "hello"}],
        })
        assert response.status_code == 200
        assert calls == [upstream]
