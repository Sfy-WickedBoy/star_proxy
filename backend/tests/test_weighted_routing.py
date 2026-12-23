from pathlib import Path

import httpx
import pytest

from app.security import ApiPrincipal
from test_provider_relay import provision, relay_client


def test_legacy_global_disable_does_not_block_configured_model(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, channel = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        relay.settings.multi_provider_enabled = False
        assert relay.resolve(ApiPrincipal(key_id, "relay_project"), "glm-5.2").channel_id == channel["id"]


def test_group_mode_update_preserves_legacy_clients_and_rejects_stale_version(tmp_path: Path) -> None:
    from conftest import ADMIN_HEADERS

    with relay_client(tmp_path) as client:
        _, _, channel = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        url = "/api/internal/project/relay_project/models/glm-5.2/channels"
        payload = {"version": 1, "enabled": True, "channels": [{"channelId": channel["id"], "weight": 3}], "routingMode": "automatic"}
        response = client.put(url, headers=ADMIN_HEADERS, json=payload)
        assert response.status_code == 200
        assert response.json()["model"]["routingMode"] == "automatic"
        model = response.json()["model"]
        assert model["defaultScoreProfile"] == "chat:sync"
        profiles = {profile["id"]: profile for profile in model["scoreProfiles"]}
        assert {"chat:sync", "chat:stream", "responses:sync", "responses:stream"} <= profiles.keys()
        assert model["channels"][0]["dynamicWeight"] == profiles["chat:sync"]["channels"][channel["id"]]
        assert profiles["chat:stream"]["latencyKind"] == "first_text"
        listed = client.get("/api/internal/project/relay_project/models", headers=ADMIN_HEADERS)
        listed_model = next(item for item in listed.json()["models"] if item["model"] == "glm-5.2")
        assert listed_model["defaultScoreProfile"] == "chat:sync"
        assert {profile["id"] for profile in listed_model["scoreProfiles"]} == profiles.keys()
        with client.app.state.database.connect() as connection:
            import json
            audit = connection.execute("SELECT after_json FROM admin_audit_logs WHERE action='project.model.channels.update' ORDER BY id DESC LIMIT 1").fetchone()
            assert json.loads(audit[0])["routingMode"] == "automatic"
        assert client.put(url, headers=ADMIN_HEADERS, json=payload).status_code == 409
        payload.pop("routingMode")
        payload["version"] = 2
        payload["channels"][0]["weight"] = 5
        response = client.put(url, headers=ADMIN_HEADERS, json=payload)
        assert response.status_code == 200
        assert response.json()["model"]["routingMode"] == "automatic"
        assert response.json()["model"]["channels"][0]["weight"] == 5
        payload["version"] = 3
        assert client.put(url, json=payload).status_code == 403
        payload["routingMode"] = "invalid"
        assert client.put(url, headers=ADMIN_HEADERS, json=payload).status_code == 422
        payload["routingMode"] = "manual"
        with client.app.state.database.connect() as connection:
            connection.execute("UPDATE admin_users SET role='super_admin' WHERE username_normalized='test-admin'")
        assert client.put(url, headers=ADMIN_HEADERS, json=payload).status_code == 403
        assert client.get("/api/internal/project/relay_project/models", headers=ADMIN_HEADERS).status_code == 403


def test_dynamic_weights_use_group_metrics_and_fall_back(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark",
                                      config={}, secret="second-secret-abcdefgh", actor_id="owner")
        ids = [first["id"], second["id"]]
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": cid, "weight": 1} for cid in ids], True, 1, "admin", "automatic")
        relay.dynamic_weights.clear_group("relay_project", "glm-5.2")
        with relay.database.connect() as connection:
            for index, cid in enumerate(ids):
                for i in range(20):
                    connection.execute("INSERT INTO provider_request_metrics(id,api_key_id,project_name,model_alias,channel_id,channel_name,provider,operation,status,duration_ms,response_mode,score_duration_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (f"metric-{index}-{i}", key_id, "relay_project", "glm-5.2", cid, cid, "volcengine_ark", "chat", "succeeded", 100, "sync", 100 if index == 0 else None))
        snapshot = relay._dynamic_weights("relay_project", "glm-5.2")
        assert snapshot["channels"][ids[0]]["status"] == "comparison_insufficient"
        assert snapshot["channels"][ids[1]]["status"] == "insufficient"
        assert all(item["factor"] == 1 for item in snapshot["channels"].values())
        with relay.database.connect() as connection:
            connection.execute("DROP TABLE provider_request_metrics")
        relay.dynamic_weights.clear_group("relay_project", "glm-5.2")
        assert relay._dynamic_weights("relay_project", "glm-5.2")["error"] is True
        relay.routing_random = lambda: 0
        assert relay.resolve(ApiPrincipal(key_id, "relay_project"), "glm-5.2", operation="chat").channel_id in ids


def test_weighted_choice_boundaries_and_candidate_filtering(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark",
                                      config={}, secret="second-secret-abcdefgh", actor_id="owner")
        low, high = sorted([first["id"], second["id"]])
        relay.set_model_channel_group("relay_project", "glm-5.2",
                                      [{"channelId": low, "weight": 3}, {"channelId": high, "weight": 1}],
                                      True, 1, "admin")
        principal = ApiPrincipal(key_id, "relay_project")
        for value, expected in ((0.0, low), (0.749999, low), (0.75, high), (0.999999, high)):
            relay.routing_random = lambda: value
            assert relay.resolve(principal, "glm-5.2").channel_id == expected
        relay.set_model_channel_group("relay_project", "glm-5.2",
                                      [{"channelId": low, "weight": 30}, {"channelId": high, "weight": 10}],
                                      True, 2, "admin")
        for value, expected in ((0.749999, low), (0.75, high)):
            relay.routing_random = lambda: value
            assert relay.resolve(principal, "glm-5.2").channel_id == expected
        relay.set_model_channel_group("relay_project", "glm-5.2",
                                      [{"channelId": low, "weight": 1}, {"channelId": high, "weight": 3}],
                                      True, 3, "admin")
        for value, expected in ((0.249999, low), (0.25, high)):
            relay.routing_random = lambda: value
            assert relay.resolve(principal, "glm-5.2").channel_id == expected
        relay.routing_random = lambda: 0.0
        assert all(relay.resolve(principal, "glm-5.2").channel_id == low for _ in range(12))
        relay.routing_random = lambda: 0.0
        assert relay.resolve(principal, "glm-5.2", compatible=lambda route: route.channel_id == high).channel_id == high
        relay.set_channel_status(low, False)
        assert relay.resolve(principal, "glm-5.2").channel_id == high


def test_saturated_channel_is_excluded_before_existing_weighted_selection(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, first = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored"
        )
        relay = client.app.state.provider_relay
        second = relay.create_channel(
            project_name="relay_project", name="second", provider="volcengine_ark",
            config={}, secret="second-secret-abcdefgh", actor_id="owner",
        )
        relay.set_model_channel_group(
            "relay_project", "glm-5.2",
            [{"channelId": first["id"], "weight": 100}, {"channelId": second["id"], "weight": 1}],
            True, 1, "admin",
        )
        with client.app.state.database.connect() as connection:
            connection.execute("UPDATE provider_channels SET max_concurrency=1 WHERE id=?", (first["id"],))
        occupied = relay.channel_capacity.reserve_specific(
            first["id"], max_qps=None, max_concurrency=1
        )
        relay.routing_random = lambda: 0.0

        selected = relay.resolve(ApiPrincipal(key_id, "relay_project"), "glm-5.2", operation="chat")
        assert selected.channel_id == second["id"]
        selected.capacity_lease.release()
        occupied.release()


def test_active_group_member_remains_usable_when_former_primary_is_disabled(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, first = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="glm-5-2-260617",
        )
        relay = client.app.state.provider_relay
        second = relay.create_channel(
            project_name="relay_project", name="second", provider="volcengine_ark",
            config={}, secret="second-secret-abcdefgh", actor_id="owner",
        )
        relay.set_model_channel_group(
            "relay_project", "glm-5.2",
            [{"channelId": first["id"], "weight": 3, "primary": True},
             {"channelId": second["id"], "weight": 1, "primary": False}],
            True, 1, "admin",
        )
        relay.set_channel_status(first["id"], False)
        selected = relay.resolve(ApiPrincipal(key_id, "relay_project"), "glm-5.2")
        assert selected.channel_id == second["id"]


def test_new_maxmodel_channel_can_be_created_and_listed(tmp_path: Path) -> None:
    from conftest import create_project

    with relay_client(tmp_path) as client:
        create_project(client, "maxmodel-provider")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="maxmodel-provider", name="new", provider="maxmodel",
            config={}, secret="provider-secret-abcdefgh", actor_id="owner",
        )
        assert channel["provider"] == "maxmodel"
        assert channel["status"] == "active"
        assert channel["legacyRetired"] is False
        assert relay.list_channels("maxmodel-provider")[0]["id"] == channel["id"]


def test_retired_maxmodel_channel_cannot_be_reenabled(tmp_path: Path) -> None:
    from app.errors import ApiError
    import pytest
    from conftest import create_project

    with relay_client(tmp_path) as client:
        create_project(client, "retired-provider")
        relay = client.app.state.provider_relay
        with client.app.state.database.connect() as connection:
            connection.execute(
                "INSERT INTO provider_channels(id,project_name,name,provider,status,legacy_retired_at) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
                ("legacy-max", "retired-provider", "old", "maxmodel", "disabled"),
            )
        with pytest.raises(ApiError) as exc:
            relay.set_channel_status("legacy-max", True)
        assert exc.value.status_code == 409
        with client.app.state.database.connect() as connection:
            assert connection.execute("SELECT status FROM provider_channels WHERE id='legacy-max'").fetchone()[0] == "disabled"


@pytest.mark.asyncio
async def test_new_maxmodel_channel_is_a_route_candidate_with_mock_transport(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, _ = provision(
            client, provider="modeltop", alias="gpt-image-2", upstream_model="gpt-image-2",
        )
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="relay_project", name="MaxModel", provider="maxmodel",
            config={}, secret="maxmodel-provider-secret", actor_id="owner",
        )
        relay.set_model_channel_group(
            "relay_project", "gpt-image-2", [{"channelId": channel["id"], "weight": 1}],
            True, 1, "admin",
        )
        relay.set_channel_status(channel["id"], False)
        relay.set_channel_status(channel["id"], True)
        relay.rotate_channel_secret(channel["id"], "rotated-maxmodel-secret", "owner")
        route = relay.resolve(ApiPrincipal(key_id, "relay_project"), "gpt-image-2")
        assert route.provider == "maxmodel"
        assert relay._base_url(route) == "https://api.maxmodel.com/v1"

        calls = []

        def respond(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(200, json={"data": []})

        relay.transport = httpx.MockTransport(respond)
        response, _ = await relay._request(route, "GET", "/models")
        assert response.status_code == 200
        assert [(request.url.host, request.url.path) for request in calls] == [
            ("api.maxmodel.com", "/v1/models")
        ]
        assert calls[0].headers["authorization"] == f"Bearer {route.secret}"

        legacy = relay.create_channel(
            project_name="relay_project", name="legacy", provider="maxmodel",
            config={}, secret="legacy-provider-secret", actor_id="owner",
        )
        with client.app.state.database.connect() as connection:
            connection.execute(
                "UPDATE provider_channels SET status='disabled',legacy_retired_at=CURRENT_TIMESTAMP WHERE id=?",
                (legacy["id"],),
            )
        from app.errors import ApiError
        with pytest.raises(ApiError) as error:
            await relay.test_channel(legacy["id"])
        assert getattr(error.value, "code", None) == "provider_channel_legacy"
        assert len(calls) == 1


def test_retired_maxmodel_cannot_be_bound(tmp_path: Path) -> None:
    from app.errors import ApiError
    import pytest

    with relay_client(tmp_path) as client:
        _, _, channel = provision(client, provider="modeltop", alias="gpt-image-2", upstream_model="gpt-image-2")
        relay = client.app.state.provider_relay
        with client.app.state.database.connect() as connection:
            connection.execute("UPDATE provider_channels SET provider='maxmodel',legacy_retired_at=CURRENT_TIMESTAMP WHERE id=?", (channel["id"],))
        with pytest.raises(ApiError):
            relay.set_model_channel_group(
                "relay_project", "gpt-image-2", [{"channelId": channel["id"], "weight": 1, "primary": True}],
                True, 1, "admin",
            )


def test_retired_maxmodel_migration_preserves_task_and_disables_channel(tmp_path: Path) -> None:
    from app.database import Database

    with relay_client(tmp_path) as client:
        key_id, _, channel = provision(client, provider="modeltop", alias="gpt-image-2", upstream_model="gpt-image-2")
        database = client.app.state.database
        with database.connect() as connection:
            connection.execute("DELETE FROM app_migrations WHERE id='maxmodel-existing-channels-history-v1'")
            connection.execute("UPDATE provider_channels SET provider='maxmodel' WHERE id=?", (channel["id"],))
            credential_id = connection.execute("SELECT id FROM provider_credentials WHERE channel_id=?", (channel["id"],)).fetchone()[0]
            connection.execute(
                "INSERT INTO inference_tasks(id,api_key_id,project_name,model_alias,channel_id,credential_id,upstream_model,operation,status,request_hash,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                ("old-task", key_id, "relay_project", "gpt-image-2", channel["id"], credential_id, "gpt-image-2", "image", "succeeded", "abc", 1),
            )
            connection.execute(
                "INSERT INTO inference_usage(id,request_id,task_id,api_key_id,project_name,model_alias,channel_id,status,generated_images) VALUES (?,?,?,?,?,?,?,?,?)",
                ("old-usage", "old-request", "old-task", key_id, "relay_project", "gpt-image-2", channel["id"], "succeeded", 1),
            )
            connection.execute(
                "INSERT INTO billing_statements(id,statement_number,project_name,billing_month,status,total_micros) VALUES (?,?,?,?,?,?)",
                ("old-bill", "OLD-1", "relay_project", "2025-01", "confirmed", 300000),
            )
            connection.execute(
                "INSERT INTO billing_usage_items(id,source_type,source_id,api_key_id,project_name,model_alias,usage_month,billing_month,occurred_at,status,net_amount_micros,statement_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                ("old-item", "relay", "old-usage", key_id, "relay_project", "gpt-image-2", "2025-01", "2025-01", "2025-01-01", "rated", 300000, "old-bill"),
            )
        Database(database.path).initialize()
        Database(database.path).initialize()
        with database.connect() as connection:
            assert tuple(connection.execute("SELECT status,legacy_retired_at FROM provider_channels WHERE id=?", (channel["id"],)).fetchone())[0] == "disabled"
            assert connection.execute("SELECT legacy_retired_at FROM provider_channels WHERE id=?", (channel["id"],)).fetchone()[0]
            assert tuple(connection.execute("SELECT channel_id,credential_id FROM inference_tasks WHERE id='old-task'").fetchone()) == (channel["id"], credential_id)
            assert connection.execute("SELECT channel_id FROM inference_usage WHERE id='old-usage'").fetchone()[0] == channel["id"]
            assert tuple(connection.execute("SELECT status,total_micros FROM billing_statements WHERE id='old-bill'").fetchone()) == ("confirmed", 300000)
            assert tuple(connection.execute("SELECT source_id,net_amount_micros FROM billing_usage_items WHERE id='old-item'").fetchone()) == ("old-usage", 300000)
            assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
            task = dict(connection.execute("SELECT * FROM inference_tasks WHERE id='old-task'").fetchone())
        assert client.app.state.provider_relay._task_route(task).provider == "maxmodel"


def test_catalog_keeps_image_model_with_supported_maxmodel_provider(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        relay = client.app.state.provider_relay
        model = next(item for item in relay.catalog() if item["id"] == "gpt-image-2")
        assert model["provider"] == "modeltop"
        assert model["providers"] == ["modeltop", "maxmodel"]


def test_retired_maxmodel_hidden_from_current_channel_list(tmp_path: Path) -> None:
    from conftest import create_project

    with relay_client(tmp_path) as client:
        create_project(client, "retired-provider")
        with client.app.state.database.connect() as connection:
            connection.execute(
                "INSERT INTO provider_channels(id,project_name,name,provider,status,legacy_retired_at) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
                ("legacy-max", "retired-provider", "old", "maxmodel", "disabled"),
            )
        channels = client.app.state.provider_relay.list_channels("retired-provider")
        assert len(channels) == 1 and channels[0]["legacyRetired"] is True


def test_retired_maxmodel_cached_image_remains_accessible_without_new_request(tmp_path: Path) -> None:
    import httpx
    from app.database import Database

    calls = []
    with relay_client(tmp_path) as client:
        _, key, channel = provision(client, provider="modeltop", alias="gpt-image-2", upstream_model="gpt-image-2")
        relay = client.app.state.provider_relay
        def respond(request):
            calls.append(request)
            return httpx.Response(200, json={"data": [{"url": "https://example.com/old.png"}]})
        relay.transport = httpx.MockTransport(respond)
        headers = {"Authorization": f"Bearer {key}", "Idempotency-Key": "old-image"}
        payload = {"model": "gpt-image-2", "prompt": "old"}
        first = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert first.status_code == 200
        with client.app.state.database.connect() as connection:
            connection.execute("UPDATE provider_channels SET provider='maxmodel',legacy_retired_at=CURRENT_TIMESTAMP WHERE id=?", (channel["id"],))
        Database(client.app.state.database.path).initialize()
        repeated = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert repeated.status_code == 200
        assert repeated.json() == first.json()
        conflict = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload, "prompt": "changed"})
        assert conflict.status_code == 409
        with client.app.state.database.connect() as connection:
            connection.execute("UPDATE project_model_bindings SET enabled=0 WHERE project_name='relay_project' AND model_alias='gpt-image-2'")
        assert client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 403
        assert len(calls) == 1


def test_retired_maxmodel_cannot_rotate_credentials_or_appear_in_model_groups(tmp_path: Path) -> None:
    import pytest
    from app.errors import ApiError

    with relay_client(tmp_path) as client:
        _, _, channel = provision(client, provider="modeltop", alias="gpt-image-2", upstream_model="gpt-image-2")
        relay = client.app.state.provider_relay
        with client.app.state.database.connect() as connection:
            connection.execute("UPDATE provider_channels SET provider='maxmodel',legacy_retired_at=CURRENT_TIMESTAMP WHERE id=?", (channel["id"],))
        with pytest.raises(ApiError):
            relay.rotate_channel_secret(channel["id"], "replacement-secret-abcdefgh", "owner")
        model = next(item for item in relay.project_models("relay_project") if item["model"] == "gpt-image-2")
        assert model["channels"] == []
        assert "channelId" not in model
        assert "channelName" not in model
        assert model["provider"] == "modeltop"


def test_tokenhub_video_uses_fixed_route_and_preserves_unknown_seconds(mock_video_grant, tmp_path: Path) -> None:
    import json
    import httpx

    calls = []
    with relay_client(tmp_path) as client:
        _, key, channel = provision(client, provider="vega", alias="vega-1.0-lite", upstream_model="ignored")
        relay = client.app.state.provider_relay
        def respond(request):
            calls.append(request)
            assert request.url.host == "tokenhub.tencentmaas.com"
            if request.method == "POST":
                body = json.loads(request.content)
                assert body["model"] == "wand-vega-video-1.0-lite"
                assert body["options"]["return_last_frame"] is True
                return httpx.Response(200, json={"id": "tokenhub-video"})
            return httpx.Response(200, json={"status": "succeeded", "content": {"video_url": "https://bucket.cos.ap-guangzhou.myqcloud.com/video.mp4", "last_frame_url": "https://bucket.cos.ap-guangzhou.myqcloud.com/frame.png"}})
        relay.transport = httpx.MockTransport(respond)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "tokenhub-video"}
        body = {"model": "vega-1.0-lite", "content": [{"type": "text", "text": "ocean"}], "return_last_frame": True}
        first = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **body})
        assert first.status_code == 200, first.text
        relay.rotate_channel_secret(channel["id"], json.dumps({"apiKey": "new-tokenhub-key-123456"}), "owner")
        result = client.get("/api/v3/contents/generations/tasks/" + first.json()["id"], headers=headers)
        assert result.status_code == 200, result.text
        assert result.json()["content"]["last_frame_url"] == "https://bucket.cos.ap-guangzhou.myqcloud.com/frame.png"
        assert result.json()["content"]["video_url"] == "https://bucket.cos.ap-guangzhou.myqcloud.com/video.mp4"
        assert calls[0].headers["authorization"] == calls[1].headers["authorization"]
        with relay.database.connect() as connection:
            usage = connection.execute("SELECT video_seconds FROM inference_usage WHERE task_id=?", (first.json()["id"],)).fetchone()
            assert usage is not None and usage[0] is None


def test_pending_vod_video_is_retained_but_no_longer_queried(mock_video_grant, tmp_path: Path) -> None:
    import json
    import httpx

    with relay_client(tmp_path) as client:
        _, key, channel = provision(client, provider="vega", alias="vega-1.0-lite", upstream_model="ignored")
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"id": "task-old"}))
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "old-vod-video"}
        created = client.post("/api/v3/contents/generations/tasks", headers=headers,
                              json={"safety_identifier": "test-user", "model": "vega-1.0-lite", "content": [{"type": "text", "text": "ocean"}]})
        assert created.status_code == 200
        task_id = created.json()["id"]
        old_secret = json.dumps({"secretId": "legacy-secret-id", "secretKey": "legacy-secret-key"})
        with relay.database.connect() as connection:
            connection.execute("UPDATE provider_credentials SET secret_ciphertext=? WHERE id=?",
                               (relay.vault.encrypt(old_secret), channel["credentialId"]))
            connection.execute("UPDATE provider_channels SET config_json=? WHERE id=?",
                               (json.dumps({"site": "domestic", "subAppId": "123456"}), channel["id"]))
            connection.execute("UPDATE inference_tasks SET upstream_model='1.0-lite' WHERE id=?", (task_id,))
        relay.rotate_channel_secret(channel["id"], json.dumps({"apiKey": "new-tokenhub-key-123456"}), "owner")
        calls = []
        relay.transport = httpx.MockTransport(lambda request: calls.append(request) or pytest.fail("retired VOD must not be contacted"))
        result = client.get("/api/v3/contents/generations/tasks/" + task_id, headers=headers)
        assert result.status_code == 410, result.text
        assert result.json()["error"]["code"] == "legacy_vod_retired"
        assert calls == []
        with relay.database.connect() as connection:
            saved = connection.execute("SELECT status,upstream_task_id,credential_id FROM inference_tasks WHERE id=?", (task_id,)).fetchone()
            assert tuple(saved) == ("queued", "task-old", channel["credentialId"])



def test_deepseek_specific_tool_only_uses_compatible_active_channel(tmp_path: Path) -> None:
    import httpx
    from conftest import create_key, create_project

    with relay_client(tmp_path) as client:
        _, key, ark = provision(client, provider="volcengine_ark", alias="deepseek-v4.1-flash", upstream_model="ignored")
        relay = client.app.state.provider_relay
        official = relay.create_channel(project_name="relay_project", name="official", provider="deepseek",
                                        config={}, secret="deepseek-secret-abcdefgh", actor_id="owner")
        relay.set_model_channel_group("relay_project", "deepseek-v4.1-flash",
            [{"channelId": ark["id"], "weight": 9999}, {"channelId": official["id"], "weight": 1}], True, 1, "admin")
        calls = []
        def respond(request):
            calls.append(request)
            return httpx.Response(200, json={"id": "mock", "model": "deepseek-flash", "choices": [],
                                              "usage": {"prompt_tokens": 1, "completion_tokens": 1}})
        relay.transport = httpx.MockTransport(respond)
        headers = {"Authorization": "Bearer " + key}
        body = {"model": "deepseek-v4.1-flash", "messages": [{"role": "user", "content": "hello"}],
                "tools": [{"type": "deepseek_web_search"}]}
        response = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **body})
        assert response.status_code == 200, response.text
        assert len(calls) == 1 and calls[0].url.host == "api.deepseek.com"
        unknown = client.post("/v1/chat/completions", headers=headers,
                              json={"safety_identifier": "test-user", **body, "tools": [{"type": "unverified_tool"}]})
        assert unknown.status_code == 422
        assert len(calls) == 1
        relay.set_channel_status(official["id"], False)
        rejected = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **body})
        assert rejected.status_code == 422
        assert len(calls) == 1
        relay.set_channel_status(official["id"], True)
        with relay.database.connect() as connection:
            connection.execute("UPDATE provider_credentials SET status='retired' WHERE channel_id=?", (official["id"],))
        assert client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", **body}).status_code == 422
        assert len(calls) == 1
        create_project(client, "other-project")
        _, other_key = create_key(client, "other-project", "other-key")
        assert client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + other_key}, json={"safety_identifier": "test-user", **body}).status_code == 403
        assert len(calls) == 1


def test_text_and_stream_pick_one_channel_and_record_that_channel(tmp_path: Path) -> None:
    import httpx

    with relay_client(tmp_path) as client:
        key_id, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark",
                                      config={}, secret="second-secret-abcdefgh", actor_id="owner")
        relay.set_model_channel_group("relay_project", "glm-5.2", [
            {"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, 1, "admin")
        calls, draws = [], []
        def choose():
            draws.append(0.0)
            return 0.0 if len(draws) % 2 else 0.99
        relay.routing_random = choose
        def respond(request):
            calls.append(request)
            if len(calls) == 1:
                return httpx.Response(200, headers={"x-request-id": "text-once"}, json={
                    "id": "text-once", "model": "upstream", "choices": [],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1}})
            return httpx.Response(200, headers={"x-request-id": "stream-once"}, text=(
                'data: {"id":"stream-once","model":"upstream","choices":[]}\n\n'
                'data: {"usage":{"prompt_tokens":1,"completion_tokens":1}}\n\n'
                'data: [DONE]\n\n'))
        relay.transport = httpx.MockTransport(respond)
        for stream in (False, True):
            result = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                                 json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [], "stream": stream})
            assert result.status_code == 200, result.text
        assert len(draws) == len(calls) == 2
        expected = sorted([first["id"], second["id"]])
        with relay.database.connect() as connection:
            rows = connection.execute("SELECT channel_id FROM inference_usage ORDER BY rowid").fetchall()
        assert [row[0] for row in rows] == expected
        assert calls[0].headers["authorization"] != calls[1].headers["authorization"]
        stats = relay.channel_request_stats(
            project_name="relay_project", key_id=key_id, model="glm-5.2", provider="volcengine_ark",
            start=None, end=None,
        )
        assert {item["channelId"] for item in stats} == set(expected)
        assert all(item["requestCount"] == 1 and item["successRate"] == 100 for item in stats)
        assert all(item["averageResponseMs"] is not None for item in stats)


def test_unknown_channel_outcome_counts_as_request_but_not_success_denominator(tmp_path: Path) -> None:
    import asyncio
    import pytest
    from app.errors import ApiError

    with relay_client(tmp_path) as client:
        key_id, _, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        route = relay.resolve(ApiPrincipal(key_id, "relay_project"), "glm-5.2")
        async def unknown_call():
            raise ApiError("result not confirmed", 503, "provider_outcome_unknown",
                           details={"outcomeUnknown": True})
        with pytest.raises(ApiError):
            asyncio.run(relay._track_channel_request(
                ApiPrincipal(key_id, "relay_project"), route, "chat", unknown_call,
            ))
        stats = relay.channel_request_stats(
            project_name="relay_project", key_id=key_id, model="glm-5.2", provider="volcengine_ark",
            start=None, end=None,
        )
        assert stats[0]["channelId"] == route.channel_id
        assert stats[0]["requestCount"] == 1
        assert stats[0]["unknownCount"] == 1
        assert stats[0]["successRate"] is None
        assert stats[0]["averageResponseMs"] >= 0


def test_channel_request_stats_endpoint_requires_business_admin(tmp_path: Path) -> None:
    from conftest import ADMIN_HEADERS

    with relay_client(tmp_path) as client:
        key_id, _, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        route = relay.resolve(ApiPrincipal(key_id, "relay_project"), "glm-5.2")
        relay._record_channel_request(
            principal=ApiPrincipal(key_id, "relay_project"), route=route, operation="chat",
            status="succeeded", duration_ms=12,
        )
        path = "/api/internal/inference/channel-stats?projectName=relay_project&model=glm-5.2"
        session_cookie = client.cookies.get("avatar_admin_session")
        csrf_cookie = client.cookies.get("avatar_admin_csrf")
        client.cookies.clear()
        assert client.get(path).status_code == 401
        client.cookies.set("avatar_admin_session", session_cookie, path="/api/internal")
        client.cookies.set("avatar_admin_csrf", csrf_cookie, path="/")
        response = client.get(
            path,
            headers=ADMIN_HEADERS,
        )
        assert response.status_code == 200, response.text
        assert response.json()["stats"][0]["requestCount"] == 1


def test_selected_channel_failure_never_retries_another_channel(tmp_path: Path) -> None:
    import httpx

    with relay_client(tmp_path) as client:
        key_id, key, first = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="volcengine_ark",
                                      config={}, secret="second-secret-abcdefgh", actor_id="owner")
        relay.set_model_channel_group("relay_project", "glm-5.2", [
            {"channelId": first["id"], "weight": 3}, {"channelId": second["id"], "weight": 1}], True, 1, "admin")
        calls = []
        def respond(request):
            calls.append(request)
            return httpx.Response(503, json={"error": {"message": "unavailable"}})
        relay.transport = httpx.MockTransport(respond)
        result = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                             json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []})
        assert result.status_code >= 500
        assert len(calls) == 1
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 0
        stats = relay.channel_request_stats(
            project_name="relay_project", key_id=None, model="glm-5.2", provider="volcengine_ark",
            start=None, end=None,
        )
        assert sum(item["requestCount"] for item in stats) == 1
        assert sum(item["failureCount"] for item in stats) == 1


def test_image_and_video_use_one_selected_channel(mock_video_grant, tmp_path: Path) -> None:
    import httpx

    cases = (
        ("gpt-image-2", "/v1/images/generations", {"model": "gpt-image-2", "prompt": "cup"}),
        ("dreamina-seedance-2.0", "/api/v3/contents/generations/tasks", {
            "model": "dreamina-seedance-2.0", "content": [{"type": "text", "text": "sea"}], "duration": 4}),
    )
    for alias, path, payload in cases:
        with relay_client(tmp_path / alias) as client:
            provider = "modeltop" if alias == "gpt-image-2" else "byteplus_modelark"
            _, key, first = provision(client, provider=provider, alias=alias, upstream_model="ignored")
            relay = client.app.state.provider_relay
            second = relay.create_channel(project_name="relay_project", name="second", provider=provider, config={},
                                          secret="second-channel-secret", actor_id="owner")
            relay.set_model_channel_group("relay_project", alias, [
                {"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, 1, "admin")
            draws, calls = [], []
            def choose():
                draws.append(0)
                return 0.0 if len(draws) % 2 else 0.99
            def respond(request):
                calls.append(request)
                if alias == "gpt-image-2":
                    return httpx.Response(200, json={"data": [{"b64_json": "aGVsbG8="}]})
                return httpx.Response(200, json={"id": "mock-video-task"})
            relay.routing_random = choose
            relay.transport = httpx.MockTransport(respond)
            result = client.post(path, headers={"Authorization": "Bearer " + key, "Idempotency-Key": "once"}, json={"safety_identifier": "test-user", **payload})
            assert result.status_code == 200, result.text
            assert len(draws) == len(calls) == 1
            with relay.database.connect() as connection:
                task = connection.execute("SELECT channel_id,credential_id FROM inference_tasks").fetchone()
            assert task["channel_id"] == min(first["id"], second["id"])
            selected = first if first["id"] == task["channel_id"] else second
            assert task["credential_id"] == selected["credentialId"]
            stats = relay.channel_request_stats(
                project_name="relay_project", key_id=None, model=alias, provider=provider,
                start=None, end=None,
            )
            assert sum(item["requestCount"] for item in stats) == 1
            if alias != "gpt-image-2":
                task_id = result.json()["id"]
                polled = client.get(
                    f"/api/v3/contents/generations/tasks/{task_id}",
                    headers={"Authorization": "Bearer " + key},
                )
                assert polled.status_code == 200, polled.text
                stats_after_poll = relay.channel_request_stats(
                    project_name="relay_project", key_id=None, model=alias, provider=provider,
                    start=None, end=None,
                )
                assert sum(item["requestCount"] for item in stats_after_poll) == 1
            assert client.post(path, headers={"Authorization": "Bearer " + key, "Idempotency-Key": "once"}, json={"safety_identifier": "test-user", **payload}).status_code == 200
            assert len(draws) == 1
            assert len(calls) == (2 if alias != "gpt-image-2" else 1)


def test_local_rejection_and_channel_probe_do_not_count_as_model_calls(tmp_path: Path) -> None:
    import asyncio
    import httpx

    with relay_client(tmp_path) as client:
        key_id, key, channel = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored",
        )
        relay = client.app.state.provider_relay
        calls = []
        def respond(request):
            calls.append(request)
            return httpx.Response(200, json={"data": []})
        relay.transport = httpx.MockTransport(respond)
        probe = asyncio.run(relay.test_channel(channel["id"]))
        assert probe["status"] == "success"
        rejected = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer " + key},
            json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [], "thinking_enabled": True},
        )
        assert rejected.status_code == 422
        assert len(calls) == 1
        stats = relay.channel_request_stats(
            project_name="relay_project", key_id=key_id, model="glm-5.2", provider="volcengine_ark",
            start=None, end=None,
        )
        assert stats == []


def test_weighted_migration_preserves_legacy_group_and_rolls_back_invalid_rows(tmp_path: Path) -> None:
    import sqlite3
    import pytest
    from app.database import Database

    for invalid in (False, True):
        db = Database(tmp_path / ("bad.db" if invalid else "good.db"))
        db.initialize()
        with db.connect() as connection:
            connection.execute("INSERT INTO projects(name,display_name) VALUES ('p','Project')")
            connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('a','p','A','volcengine_ark'),('b','p','B','volcengine_ark')")
            connection.execute("DROP TABLE project_model_channels")
            connection.execute("DROP TABLE project_model_bindings")
            connection.execute("CREATE TABLE project_model_bindings (project_name TEXT NOT NULL, model_alias TEXT NOT NULL, channel_id TEXT NOT NULL, upstream_model TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, updated_by TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, version INTEGER NOT NULL DEFAULT 1, group_managed INTEGER NOT NULL DEFAULT 0 CHECK(group_managed IN (0,1)), PRIMARY KEY(project_name,model_alias), FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE CASCADE, FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT, FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT)")
            connection.execute("CREATE TABLE project_model_channels (project_name TEXT NOT NULL,model_alias TEXT NOT NULL,channel_id TEXT NOT NULL,weight INTEGER NOT NULL DEFAULT 1 CHECK(weight BETWEEN 1 AND 10000),is_primary INTEGER NOT NULL DEFAULT 0 CHECK(is_primary IN (0,1)),PRIMARY KEY(project_name,model_alias,channel_id),FOREIGN KEY(project_name,model_alias) REFERENCES project_model_bindings(project_name,model_alias) ON UPDATE CASCADE ON DELETE CASCADE,FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT)")
            connection.execute("CREATE UNIQUE INDEX idx_project_model_channels_primary ON project_model_channels(project_name,model_alias) WHERE is_primary=1")
            connection.execute("INSERT INTO project_model_bindings(project_name,model_alias,channel_id,upstream_model,enabled,version,group_managed) VALUES ('p','glm-5.2','a','old-id',1,4,1)")
            if invalid:
                connection.execute("PRAGMA ignore_check_constraints=ON")
            connection.execute("INSERT INTO project_model_channels VALUES ('p','glm-5.2','a',3,1),('p','glm-5.2','b',?,0)", (0 if invalid else 1,))
            connection.execute("PRAGMA ignore_check_constraints=OFF")
            connection.execute("DELETE FROM app_migrations WHERE id='weighted-model-routing-remove-primary-v2'")
        if invalid:
            with pytest.raises(sqlite3.IntegrityError):
                db.initialize()
            with db.connect() as connection:
                assert "is_primary" in {row["name"] for row in connection.execute("PRAGMA table_info(project_model_channels)")}
                assert connection.execute("SELECT COUNT(*) FROM project_model_channels").fetchone()[0] == 2
                assert connection.execute("SELECT 1 FROM app_migrations WHERE id='weighted-model-routing-remove-primary-v2'").fetchone() is None
                assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        else:
            db.initialize()
            db.initialize()
            with db.connect() as connection:
                assert [(row[0], row[1]) for row in connection.execute("SELECT channel_id,weight FROM project_model_channels ORDER BY channel_id")] == [("a", 3), ("b", 1)]
                assert connection.execute("SELECT enabled,version FROM project_model_bindings WHERE project_name='p'").fetchone()[:] == (1, 4)
                assert connection.execute("SELECT routing_mode FROM project_model_bindings WHERE project_name='p'").fetchone()[0] == "manual"
                assert "is_primary" not in {row["name"] for row in connection.execute("PRAGMA table_info(project_model_channels)")}
                assert "channel_id" not in {row["name"] for row in connection.execute("PRAGMA table_info(project_model_bindings)")}
                assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_model_discovery_is_stable_and_uses_available_common_capabilities(mock_video_grant, tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, key, byteplus = provision(client, provider="byteplus_modelark", alias="dreamina-seedance-2.5", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="byteplus-secondary", provider="byteplus_modelark", config={},
                                      secret="second-byteplus-secret", actor_id="owner")
        relay.set_model_channel_group("relay_project", "dreamina-seedance-2.5", [
            {"channelId": byteplus["id"], "weight": 3}, {"channelId": second["id"], "weight": 1}], True, 1, "admin")
        headers = {"Authorization": "Bearer " + key}
        relay.routing_random = lambda: 0.0
        first = client.get("/v1/models", headers=headers).json()["data"]
        relay.routing_random = lambda: 0.99
        assert client.get("/v1/models", headers=headers).json()["data"] == first
        model = next(item for item in first if item["id"] == "dreamina-seedance-2.5")
        assert "providers" not in model
        assert "4k" in model["capabilities"]["resolutions"]
        relay.set_channel_status(second["id"], False)
        model = next(item for item in client.get("/v1/models", headers=headers).json()["data"] if item["id"] == "dreamina-seedance-2.5")
        assert "providers" not in model
        assert "4k" in model["capabilities"]["resolutions"]


def test_concurrent_video_idempotency_creates_one_upstream_task(mock_video_grant, tmp_path: Path) -> None:
    import asyncio
    import threading
    from concurrent.futures import ThreadPoolExecutor
    import httpx

    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="byteplus_modelark", alias="dreamina-seedance-2.0", upstream_model="ignored")
        relay = client.app.state.provider_relay
        calls = []
        async def respond(request):
            calls.append(request)
            await asyncio.sleep(0.05)
            return httpx.Response(200, json={"id": "only-upstream-task"})
        relay.transport = httpx.MockTransport(respond)
        barrier = threading.Barrier(2)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "parallel-video"}
        payload = {"model": "dreamina-seedance-2.0", "content": [{"type": "text", "text": "sea"}], "duration": 4}
        def submit():
            barrier.wait(timeout=5)
            return client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: submit(), range(2)))
        assert [response.status_code for response in responses] == [200, 200]
        assert responses[0].json()["id"] == responses[1].json()["id"]
        assert len(calls) == 1
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_tasks WHERE idempotency_key='parallel-video'").fetchone()[0] == 1
        conflict = client.post("/api/v3/contents/generations/tasks", headers=headers,
                               json={"safety_identifier": "test-user", **payload, "duration": 5})
        assert conflict.status_code == 409 and len(calls) == 1
        barrier = threading.Barrier(2)
        headers = {**headers, "Idempotency-Key": "parallel-conflict"}
        def submit_different(duration):
            barrier.wait(timeout=5)
            return client.post("/api/v3/contents/generations/tasks", headers=headers,
                               json={"safety_identifier": "test-user", **payload, "duration": duration})
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(submit_different, (4, 5)))
        assert sorted(response.status_code for response in responses) == [200, 409]
        assert len(calls) == 2


def test_channel_bound_asset_in_multi_channel_group_is_rejected_before_upstream(mock_video_grant, tmp_path: Path) -> None:
    import httpx

    with relay_client(tmp_path) as client:
        _, key, first = provision(client, provider="byteplus_modelark", alias="dreamina-seedance-2.0", upstream_model="ignored")
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name="relay_project", name="second", provider="byteplus_modelark", config={},
                                      secret="second-byteplus-secret", actor_id="owner")
        relay.set_model_channel_group("relay_project", "dreamina-seedance-2.0", [
            {"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, 1, "admin")
        calls = []
        relay.transport = httpx.MockTransport(lambda request: calls.append(request) or httpx.Response(200, json={"id": "unexpected"}))
        result = client.post("/api/v3/contents/generations/tasks", headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user",
            "model": "dreamina-seedance-2.0", "duration": 4,
            "content": [{"type": "image_url", "image_url": {"url": "asset://owned-image"}, "role": "first_frame"}],
        })
        assert result.status_code == 422
        assert result.json()["error"]["code"] == "provider_resource_route_ambiguous"
        assert not calls


def test_embedding_and_audio_pick_once_and_record_selected_channel(tmp_path: Path) -> None:
    import httpx

    cases = (
        ("volcengine_ark", "doubao-embedding-vision", "/v1/embeddings/multimodal",
         {"model": "doubao-embedding-vision", "input": [{"type": "text", "text": "hello"}]},
         {"data": {"embedding": [0.1, 0.2]}, "usage": {"prompt_tokens": 2}}),
        ("volcengine_speech", "doubao-seed-audio-1.0", "/v1/audio/generations",
         {"model": "doubao-seed-audio-1.0", "prompt": "rain"},
         {"data": {"url": "https://example.com/audio.mp3", "original_duration": 2}}),
    )
    for provider, alias, path, payload, upstream in cases:
        with relay_client(tmp_path / alias) as client:
            _, key, first = provision(client, provider=provider, alias=alias, upstream_model="ignored")
            relay = client.app.state.provider_relay
            second = relay.create_channel(project_name="relay_project", name="second", provider=provider,
                                          config={}, secret="second-provider-secret", actor_id="owner")
            relay.set_model_channel_group("relay_project", alias, [
                {"channelId": first["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}], True, 1, "admin")
            calls, draws = [], []
            def choose():
                draws.append(0)
                return 0.0 if len(draws) % 2 else 0.99
            def respond(request):
                calls.append(request)
                return httpx.Response(200, json=upstream)
            relay.routing_random = choose
            relay.transport = httpx.MockTransport(respond)
            result = client.post(path, headers={"Authorization": "Bearer " + key}, json={"safety_identifier": "test-user", **payload})
            assert result.status_code == 200, result.text
            assert len(calls) == len(draws) == 1
            with relay.database.connect() as connection:
                usage = connection.execute("SELECT channel_id FROM inference_usage").fetchone()
            assert usage[0] == min(first["id"], second["id"])


def test_retired_vega_models_and_vod_writes_never_call_provider(mock_video_grant, tmp_path: Path) -> None:
    import httpx
    from app.database import BUILTIN_DISABLED_MODEL_ALIASES

    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="vega", alias="vega-1.0-lite", upstream_model="ignored")
        relay = client.app.state.provider_relay
        calls = []
        relay.transport = httpx.MockTransport(lambda request: calls.append(request) or httpx.Response(200, json={}))
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "retired-test"}
        for alias in sorted(name for name in BUILTIN_DISABLED_MODEL_ALIASES if name.startswith("vega-1.") and name != "vega-1.0-lite"):
            result = client.post("/api/v3/contents/generations/tasks", headers=headers,
                                 json={"safety_identifier": "test-user", "model": alias, "content": [{"type": "text", "text": "sea"}]})
            assert result.status_code in (403, 404, 422), (alias, result.text)
        for alias in ("wand-vega-vl-1.0-lite", "wand-vega-vl-1.0-flash", "wand-vega-vl-1.0-pro"):
            result = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", "model": alias, "messages": []})
            assert result.status_code in (403, 404, 422), (alias, result.text)
        for action in ("CreateAigcMaterial", "ModifyAigcMaterialGroup", "CreateAigcLivenessValidate"):
            result = client.post("/v1/vega/" + action, headers=headers, json={"model": "vega-1.0-lite"})
            assert result.status_code == 410, (action, result.text)
            assert result.json()["error"]["code"] == "legacy_vod_retired"
        assert not calls
        with relay.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_tasks").fetchone()[0] == 0
            assert connection.execute("SELECT COUNT(*) FROM inference_usage").fetchone()[0] == 0


def test_tokenhub_seedream_idempotency_and_real_usage(tmp_path: Path) -> None:
    import json
    import httpx

    calls = []
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert str(request.url) == 'https://tokenhub.tencentmaas.com/v1/wand/si-image/generation'
        assert request.headers['authorization'] == 'Bearer mock-tokenhub-key-12345678'
        assert json.loads(request.content) == {'model': 'seedream-image-v5.0-pro', 'prompt': 'cat', 'size': '2K'}
        return httpx.Response(200, json={'request_id':'img-provider-id', 'data':[{'url':'https://example.com/image.png'}], 'tokenhub_usage':{'total_tokens':60000}})

    with relay_client(tmp_path) as client:
        _, key, channel = provision(client, provider='vega', alias='doubao-seedream-5.0-pro', upstream_model='ignored')
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {'Authorization':'Bearer '+key, 'Idempotency-Key':'tokenhub-image'}
        payload = {'model':'doubao-seedream-5.0-pro', 'prompt':'cat', 'size':'2K'}
        first = client.post('/v1/images/generations', headers=headers, json={"safety_identifier": "test-user", **payload})
        second = client.post('/v1/images/generations', headers=headers, json={"safety_identifier": "test-user", **payload})
        conflict = client.post('/v1/images/generations', headers=headers, json={"safety_identifier": "test-user", **payload, 'prompt':'dog'})
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        assert first.json()["usage"] == {"total_tokens": 60000, "input_images": 0, "output_images": 1}
        assert conflict.status_code == 409
        assert len(calls) == 1
        with client.app.state.database.connect() as connection:
            usage = connection.execute('SELECT channel_id,input_tokens,output_tokens,total_tokens,generated_images FROM inference_usage').fetchone()
            assert tuple(usage) == (channel['id'], None, None, 60000, 1)
