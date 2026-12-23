from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from conftest import build_settings
from test_provider_relay import provision


@pytest.mark.parametrize("legacy", [None, "true", "false"])
def test_legacy_setting_does_not_change_access_boundaries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, legacy: str | None) -> None:
    monkeypatch.delenv("MULTI_PROVIDER_ENABLED", raising=False)
    if legacy is not None:
        monkeypatch.setenv("MULTI_PROVIDER_ENABLED", legacy)
    base = build_settings(tmp_path / "relay.db", provider_credential_encryption_key=Fernet.generate_key().decode())
    settings = Settings(_env_file=None, **base.model_dump(exclude={"multi_provider_enabled"}))
    with TestClient(create_app(settings)) as client:
        assert ("MULTI_PROVIDER_ENABLED 已废弃" in caplog.text) is (legacy is not None)
        _, key, channel = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        headers = {"Authorization": f"Bearer {key}"}
        assert [model["id"] for model in client.get("/v1/models", headers=headers).json()["data"]] == ["glm-5.2"]
        assert client.get("/v1/models", headers={"Authorization": "Bearer vap_live_invalid"}).status_code == 401
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": channel["id"], "weight": 1}], False, 1, "admin")
        assert client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []}).status_code == 403
        relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": channel["id"], "weight": 1}], True, 2, "admin")
        relay.set_channel_status(channel["id"], False)
        assert client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []}).status_code == 403
        relay.set_channel_status(channel["id"], True)
        with relay.database.connect() as connection:
            connection.execute("UPDATE provider_credentials SET status='retired' WHERE channel_id=?", (channel["id"],))
        assert client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": []}).status_code == 403


def test_missing_or_invalid_encryption_key_keeps_credential_validation(tmp_path: Path) -> None:
    settings = build_settings(tmp_path / "auto" / "relay.db", provider_credential_encryption_key=None)
    with TestClient(create_app(settings)) as client:
        relay = client.app.state.provider_relay
        relay.require_enabled()
        assert relay.vault.key_path.is_file()
    invalid = build_settings(tmp_path / "invalid" / "relay.db", provider_credential_encryption_key="invalid-key")
    with TestClient(create_app(invalid)) as client:
        from app.errors import ApiError
        with pytest.raises(ApiError) as error:
            client.app.state.provider_relay.require_enabled()
        assert error.value.code == "provider_encryption_key_invalid"
