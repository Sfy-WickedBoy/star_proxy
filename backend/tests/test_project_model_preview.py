from pathlib import Path

import pytest

from app.security import ApiPrincipal
from conftest import ADMIN_HEADERS, create_key, create_project
from test_admin_auth import INITIAL_PASSWORD, bootstrap, change_initial_password, login
from test_provider_relay import provision, relay_client


PROJECT = "/api/internal/project/relay_project/models"
PREVIEW = f"{PROJECT}/preview"


def test_preview_is_business_admin_only(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        assert client.get(PREVIEW).status_code == 401
        bootstrap(client.app)
        change_initial_password(client, login(client, "owner", INITIAL_PASSWORD))
        response = client.get(PREVIEW)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "super_admin_security_only"


def test_preview_uses_customer_discovery_without_touching_a_key(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, secret, channel = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored",
        )
        customer = {"Authorization": f"Bearer {secret}"}
        db = client.app.state.database
        assert client.get("/v1/models").status_code == 401
        project = client.get(PREVIEW, headers=ADMIN_HEADERS).json()
        assert project["projectName"] == "relay_project"
        assert [item["id"] for item in project["models"]] == ["glm-5.2"]
        preview = client.get(PREVIEW, params={"keyId": key_id}, headers=ADMIN_HEADERS)
        assert preview.json() == project
        for private in (channel["id"], channel["name"], channel["credentialId"], secret, key_id):
            assert private not in preview.text
        assert db.list_api_keys()[0]["lastUsedAt"] is None
        assert project["models"] == client.get("/v1/models", headers=customer).json()["data"]
        client.app.state.provider_relay.set_channel_status(channel["id"], False)
        assert client.get(PREVIEW, headers=ADMIN_HEADERS).json()["models"] == []
        assert client.get("/api/internal/project/missing/models/preview", headers=ADMIN_HEADERS).status_code == 404


def test_preview_passes_customer_scope_and_rejects_unusable_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    with relay_client(tmp_path) as client:
        key_id, secret, _ = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored",
        )
        other_id, _ = create_key(client, "relay_project", "other")
        relay = client.app.state.provider_relay
        discover = relay.available_models

        # Exercise a key-specific restriction without configuring an upstream account.
        def scoped_catalog(principal: ApiPrincipal) -> list[dict]:
            assert principal.project_name == "relay_project"
            return [] if principal.id == key_id else discover(principal)

        monkeypatch.setattr(relay, "available_models", scoped_catalog)
        assert client.get(PREVIEW, headers=ADMIN_HEADERS).json()["models"]
        scoped = client.get(PREVIEW, headers=ADMIN_HEADERS, params={"keyId": key_id}).json()
        assert scoped["models"] == client.get("/v1/models", headers={"Authorization": f"Bearer {secret}"}).json()["data"] == []
        assert client.get(PREVIEW, headers=ADMIN_HEADERS, params={"keyId": other_id}).json()["models"]
        create_project(client, "elsewhere")
        foreign_id, _ = create_key(client, "elsewhere")
        db = client.app.state.database
        db.disable_api_key(key_id)
        with db.connect() as connection:
            connection.execute("INSERT OR REPLACE INTO api_key_access(key_id,owner_expiry) VALUES (?,1)", (other_id,))
        for invalid in [key_id, other_id, foreign_id, "missing"]:
            response = client.get(PREVIEW, headers=ADMIN_HEADERS, params={"keyId": invalid})
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "preview_key_unavailable"


@pytest.mark.parametrize("unavailable", ["disabled", "credential"])
def test_first_enable_rechecks_the_channel_in_the_write_transaction(tmp_path: Path, unavailable: str) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, "relay_project")
        assert client.get(PREVIEW, headers=ADMIN_HEADERS).json()["models"] == []
        relay = client.app.state.provider_relay
        channel = relay.create_channel(project_name="relay_project", name="test", provider="maxmodel",
                                       config={}, secret="mock-channel-abcdefgh", actor_id="owner")
        alias = "text-embedding-v3"
        models = client.get(PROJECT, headers=ADMIN_HEADERS).json()["models"]
        model = next(item for item in models if item["model"] == alias)
        assert model["channelRegions"]["aliyun_bailian"] == ["cn-beijing", "ap-southeast-1"]
        url = f"{PROJECT}/{alias}/channels"
        payload = {"version": 0, "enabled": True, "channels": [{"channelId": channel["id"], "weight": 1}]}
        assert client.put(url, json=payload).status_code == 403
        if unavailable == "disabled":
            relay.set_channel_status(channel["id"], False)
        else:
            with client.app.state.database.connect() as connection:
                connection.execute("DELETE FROM provider_credentials WHERE channel_id=?", (channel["id"],))
        rejected = client.put(url, headers=ADMIN_HEADERS, json=payload)
        assert rejected.status_code == 409
        assert rejected.json()["error"]["code"] == "model_channel_unavailable"
        assert client.get(PREVIEW, headers=ADMIN_HEADERS).json()["models"] == []
        second = relay.create_channel(project_name="relay_project", name="fallback", provider="maxmodel",
                                      config={}, secret="mock-fallback-abcdefgh", actor_id="owner")
        payload["channels"].append({"channelId": second["id"], "weight": 1})
        saved = client.put(url, headers=ADMIN_HEADERS, json=payload).json()["model"]
        assert saved["version"] == 1 and saved["enabled"]
        assert saved["channelRegions"] == model["channelRegions"]
        assert client.get(PREVIEW, headers=ADMIN_HEADERS).json()["models"][0]["id"] == alias
        relay.set_channel_status(second["id"], False)
        disabled = client.put(url, headers=ADMIN_HEADERS, json={**payload, "enabled": False, "version": 1})
        assert not disabled.json()["model"]["enabled"]
