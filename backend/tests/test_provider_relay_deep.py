import asyncio
import base64
import json
import time
from pathlib import Path

import httpx
import pytest
import pyotp
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.errors import ApiError
from app.provider_relay import (
    CredentialVault,
    ModelRoute,
    ProviderRelay,
    _loaded,
    _provider_request_id,
    _secret_hint,
)
from app.ark_video_safety import source_hash
from app.security import ApiPrincipal
from conftest import ADMIN_HEADERS, build_settings, create_key, create_project
from test_provider_relay import provision, relay_client


def error_code(callable_value) -> str:
    with pytest.raises(ApiError) as captured:
        callable_value()
    return captured.value.code


def image_route(**capability_overrides: object) -> ModelRoute:
    capabilities = {
        "imageInput": True,
        "maxInputImages": 10,
        "maxInputImageBytes": 10 * 1024 * 1024,
        **capability_overrides,
    }
    return ModelRoute(
        alias="seedream-test",
        display_name="Seedream Test",
        provider="volcengine_ark",
        modality="image",
        protocol="openai_image",
        capabilities=capabilities,
        upstream_model="seedream-test-upstream",
        channel_id="channel",
        channel_name="channel",
        channel_config={},
        credential_id="credential",
        secret="secret-value",
    )


def test_seedream_data_urls_use_decoded_model_limit_not_encoded_string_length() -> None:
    # The old two-million-character guard rejected this valid 1.6 MB image.
    content = b"x" * 1_600_000
    source = "data:image/jpeg;base64," + base64.b64encode(content).decode("ascii")
    assert len(source) > 2_000_000
    assert ProviderRelay._validated_image_sources(image_route(), source) == source

    too_large = "data:image/png;base64," + base64.b64encode(b"12345").decode("ascii")
    with pytest.raises(ApiError) as captured:
        ProviderRelay._validated_image_sources(image_route(maxInputImageBytes=4), too_large)
    assert captured.value.code == "image_input_too_large"
    assert captured.value.details == {"maxBytes": 4, "actualBytes": 5}

    with pytest.raises(ApiError) as malformed:
        ProviderRelay._validated_image_sources(image_route(), "data:image/png;base64,%%%")
    assert malformed.value.code == "image_input_invalid"

    url = "https://customer.example.com/reference.png"
    assert ProviderRelay._validated_image_sources(image_route(), url) == url


def test_vault_and_provider_config_validation_branches(tmp_path: Path) -> None:
    assert _loaded(None, {"fallback": True}) == {"fallback": True}
    assert _loaded("not-json", []) == []
    assert _secret_hint("tiny") == "****"
    assert _provider_request_id(httpx.Headers(), {"requestId": "body-request"}) == "body-request"
    assert _provider_request_id(httpx.Headers(), {"id": 3}) is None
    automatic = CredentialVault(build_settings(tmp_path / "automatic.db"))
    invalid = CredentialVault(
        build_settings(
            tmp_path / "invalid.db",
            provider_credential_encryption_key=SecretStr("not-a-fernet-key"),
        )
    )
    valid = CredentialVault(
        build_settings(
            tmp_path / "valid.db",
            provider_credential_encryption_key=SecretStr(Fernet.generate_key().decode()),
        )
    )
    encrypted_automatic = automatic.encrypt("automatic-provider-secret")
    key_path = tmp_path / "provider_credentials.key"
    assert key_path.is_file()
    assert "automatic-provider-secret" not in key_path.read_text(encoding="ascii")
    restarted = CredentialVault(build_settings(tmp_path / "automatic.db"))
    assert restarted.decrypt(encrypted_automatic) == "automatic-provider-secret"
    empty_config = CredentialVault(build_settings(
        tmp_path / "automatic.db", provider_credential_encryption_key=SecretStr("")
    ))
    assert empty_config.decrypt(encrypted_automatic) == "automatic-provider-secret"
    assert error_code(invalid._fernet) == "provider_encryption_key_invalid"
    assert error_code(lambda: valid.encrypt("short")) == "provider_secret_invalid"
    assert error_code(lambda: valid.decrypt(Fernet.generate_key().decode())) == "provider_secret_decrypt_failed"
    encrypted = valid.encrypt("provider-secret-long")
    assert valid.decrypt(encrypted) == "provider-secret-long"

    key_path.write_text("not-a-fernet-key\n", encoding="ascii")
    broken_file = CredentialVault(build_settings(tmp_path / "automatic.db"))
    assert error_code(broken_file._fernet) == "provider_encryption_key_invalid"

    with relay_client(tmp_path) as client:
        validate = client.app.state.provider_relay._validate_provider_config
        assert error_code(lambda: validate("unknown", {})) == "provider_not_supported"
        assert error_code(lambda: validate("openai", [])) == "provider_config_invalid"
        assert error_code(lambda: validate("openai", {"base_url": "http://127.0.0.1"})) == "provider_config_field_forbidden"
        assert error_code(lambda: validate("aliyun_bailian", {})) == "aliyun_workspace_invalid"
        assert error_code(lambda: validate("aliyun_bailian", {"workspaceId": "bad workspace"})) == "aliyun_workspace_invalid"
        assert error_code(lambda: validate("aliyun_bailian", {"workspaceId": "ok", "region": "moon"})) == "aliyun_region_invalid"
        assert error_code(lambda: validate("openai", {"project": "x" * 257})) == "provider_config_invalid"
        assert validate("maxmodel", {}) == {}
        assert error_code(lambda: validate("maxmodel", {"base_url": "https://example.com"})) == "provider_config_field_forbidden"
        assert validate("aliyun_bailian", {"workspaceId": "work_1"}) == {
            "workspaceId": "work_1",
            "region": "cn-beijing",
        }


def test_base_url_and_header_guards(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        relay = client.app.state.provider_relay
        base = dict(
            alias="x", display_name="x", modality="text", protocol="test", capabilities={},
            upstream_model="real", channel_id="channel", channel_name="channel",
            credential_id="credential", secret="secret-value",
        )
        openai = ModelRoute(provider="openai", channel_config={"organization": "org", "project": "proj"}, **base)
        headers = relay._headers(openai)
        assert headers["openai-organization"] == "org" and headers["openai-project"] == "proj"
        maxmodel = ModelRoute(provider="maxmodel", channel_config={}, **base)
        assert relay._base_url(maxmodel) == "https://api.maxmodel.com/v1"
        assert relay._headers(maxmodel)["authorization"] == "Bearer secret-value"
        assert error_code(lambda: relay._base_url(ModelRoute(provider="unknown", channel_config={}, **base))) == "provider_adapter_missing"
        bad_ali = ModelRoute(provider="aliyun_bailian", channel_config={}, **base)
        assert error_code(lambda: relay._base_url(bad_ali)) == "aliyun_channel_invalid"


def test_channel_full_lifecycle_and_not_found_branches(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, "channels")
        relay = client.app.state.provider_relay
        first = relay.create_channel(
            project_name="channels",
            name="openai-main",
            provider="openai",
            config={"organization": "org-a", "project": "proj-a"},
            secret="openai-secret-abcdefgh",
            actor_id="owner",
        )
        assert relay.list_channels("channels")[0]["id"] == first["id"]
        assert error_code(lambda: relay.create_channel(
            project_name="channels", name="openai-main", provider="openai", config={},
            secret="another-secret-abcdefgh", actor_id="owner"
        )) == "provider_channel_exists"
        assert error_code(lambda: relay.create_channel(
            project_name="missing", name="x", provider="openai", config={},
            secret="another-secret-abcdefgh", actor_id="owner"
        )) == "project_not_found"
        assert error_code(lambda: relay.create_channel(
            project_name="channels", name="", provider="openai", config={},
            secret="another-secret-abcdefgh", actor_id="owner"
        )) == "provider_channel_name_invalid"

        renamed = relay.rename_channel(first["id"], "  OpenAI production  ")
        assert renamed["name"] == "OpenAI production"
        assert error_code(lambda: relay.rename_channel(first["id"], "   ")) == "provider_channel_name_invalid"
        assert error_code(lambda: relay.rename_channel("missing", "new-name")) == "provider_channel_not_found"
        duplicate = relay.create_channel(
            project_name="channels", name="openai-main", provider="openai", config={},
            secret="duplicate-secret-abcdefgh", actor_id="owner"
        )
        assert error_code(lambda: relay.rename_channel(first["id"], "openai-main")) == "provider_channel_exists"
        relay.delete_channel(duplicate["id"])

        rotated = relay.rotate_channel_secret(first["id"], "rotated-secret-abcdefgh", "owner")
        assert rotated["secretHint"].endswith("efgh")
        with client.app.state.database.connect() as connection:
            statuses = [row[0] for row in connection.execute(
                "SELECT status FROM provider_credentials WHERE channel_id=? ORDER BY created_at", (first["id"],)
            )]
        assert statuses == ["retired", "active"]
        assert relay.set_channel_status(first["id"], False)["status"] == "disabled"
        assert relay.set_channel_status(first["id"], True)["status"] == "active"
        assert error_code(lambda: relay.rotate_channel_secret("missing", "new-secret-abcdefgh", "owner")) == "provider_channel_not_found"
        assert error_code(lambda: relay.set_channel_status("missing", True)) == "provider_channel_not_found"

        relay.delete_channel(first["id"])
        assert relay.get_channel(first["id"]) is None
        assert relay.list_channels("channels") == []
        with client.app.state.database.connect() as connection:
            row = connection.execute("SELECT status,deleted_at FROM provider_channels WHERE id=?", (first["id"],)).fetchone()
            credentials = connection.execute("SELECT COUNT(*) FROM provider_credentials WHERE channel_id=?", (first["id"],)).fetchone()[0]
        assert row["status"] == "disabled" and row["deleted_at"]
        assert credentials == 2
        assert error_code(lambda: relay.delete_channel(first["id"])) == "provider_channel_not_found"

        reused = relay.create_channel(
            project_name="channels", name="openai-main", provider="openai", config={},
            secret="reuse-secret-abcdefgh", actor_id="owner"
        )
        assert reused["id"] != first["id"]


def test_project_binding_validation_and_access_branches(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, "binding")
        key_id, _ = create_key(client, "binding")
        relay = client.app.state.provider_relay
        ark = relay.create_channel(
            project_name="binding", name="ark", provider="volcengine_ark", config={},
            secret="ark-secret-abcdefgh", actor_id="owner"
        )
        openai = relay.create_channel(
            project_name="binding", name="openai", provider="openai", config={},
            secret="openai-secret-abcdefgh", actor_id="owner"
        )
        assert error_code(lambda: relay.project_models("missing")) == "project_not_found"
        assert error_code(lambda: relay.set_project_models("binding", [], "admin")) == "channel_group_update_required"
        duplicate = [{"channelId": ark["id"], "weight": 1}] * 2
        assert error_code(lambda: relay.set_model_channel_group("binding", "glm-5.2", duplicate, True, 0, "admin")) == "model_binding_invalid"
        assert error_code(lambda: relay.set_model_channel_group("binding", "missing", [{"channelId": ark["id"], "weight": 1}], True, 0, "admin")) == "model_or_channel_not_found"
        assert error_code(lambda: relay.set_model_channel_group("binding", "glm-5.2", [{"channelId": openai["id"], "weight": 1}], True, 0, "admin")) == "model_provider_mismatch"
        relay.set_model_channel_group("binding", "glm-5.2", [{"channelId": ark["id"], "weight": 1}], True, 0, "admin")
        assert relay.resolve(ApiPrincipal(key_id, "binding"), "glm-5.2").upstream_model == "glm-5-2-260617"
        relay.set_model_channel_group("binding", "glm-5.2", [{"channelId": ark["id"], "weight": 1}], False, 1, "admin")
        assert error_code(lambda: relay.resolve(ApiPrincipal(key_id, "binding"), "glm-5.2")) == "model_not_allowed"



@pytest.mark.asyncio
async def test_upstream_error_mapping_invalid_response_and_unreachable(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, _ = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ep-glm"
        )
        relay = client.app.state.provider_relay
        principal = ApiPrincipal(key_id, "relay_project")
        route = relay.resolve(principal, "glm-5.2")

        relay.transport = httpx.MockTransport(lambda _: httpx.Response(
            429, headers={"x-request-id": "up-429"}, json={"error": {"message": "rate limited"}}
        ))
        with pytest.raises(ApiError) as rejected:
            await relay._request(route, "POST", "/chat/completions", {})
        assert rejected.value.status_code == 429
        assert rejected.value.message == "rate limited"
        assert rejected.value.details["upstreamRequestId"] == "up-429"

        relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text="not-json"))
        with pytest.raises(ApiError) as invalid:
            await relay._request(route, "GET", "/models")
        assert invalid.value.code == "provider_response_invalid"

        def unreachable(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("offline", request=request)

        relay.transport = httpx.MockTransport(unreachable)
        with pytest.raises(ApiError) as offline:
            await relay._request(route, "GET", "/models")
        assert offline.value.code == "provider_unreachable"


@pytest.mark.asyncio
async def test_local_channel_qps_rejection_is_distinct_and_does_not_record_metrics_or_usage(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, _ = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ep-glm"
        )
        relay = client.app.state.provider_relay
        principal = ApiPrincipal(key_id, "relay_project")
        with client.app.state.database.connect() as connection:
            connection.execute(
                "UPDATE provider_channels SET max_qps=1 WHERE id=("
                "SELECT channel_id FROM project_model_channels WHERE project_name=? AND model_alias=?)",
                ("relay_project", "glm-5.2"),
            )
        route = relay.resolve(principal, "glm-5.2", operation="chat")
        relay.transport = httpx.MockTransport(
            lambda _: httpx.Response(429, json={"error": {"message": "supplier limit"}})
        )
        with pytest.raises(ApiError) as supplier_limit:
            await relay._track_channel_request(
                principal,
                route,
                "chat",
                lambda: relay._request(route, "POST", "/chat/completions", {}),
            )
        assert supplier_limit.value.code == "provider_request_failed"

        with pytest.raises(ApiError) as local_limit:
            relay.resolve(principal, "glm-5.2", operation="chat")
        assert local_limit.value.code == "provider_channel_capacity_limited"
        assert local_limit.value.status_code == 429
        assert local_limit.value.headers["Retry-After"] == "1"
        with client.app.state.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM provider_request_metrics").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM inference_usage").fetchone()[0] == 0


@pytest.mark.asyncio
async def test_cancelled_upstream_request_releases_channel_concurrency(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, channel = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ep-glm"
        )
        relay = client.app.state.provider_relay
        principal = ApiPrincipal(key_id, "relay_project")
        with client.app.state.database.connect() as connection:
            connection.execute("UPDATE provider_channels SET max_concurrency=1 WHERE id=?", (channel["id"],))

        class BlockingTransport(httpx.AsyncBaseTransport):
            def __init__(self) -> None:
                self.started = asyncio.Event()

            async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
                self.started.set()
                await asyncio.Event().wait()
                return httpx.Response(200, json={}, request=request)

        transport = BlockingTransport()
        relay.transport = transport
        route = relay.resolve(principal, "glm-5.2", operation="chat")
        request = asyncio.create_task(relay._request(route, "POST", "/chat/completions", {}))
        await asyncio.wait_for(transport.started.wait(), timeout=2)
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request

        assert route.capacity_lease is None
        replacement = relay.channel_capacity.reserve_specific(
            channel["id"], max_qps=None, max_concurrency=1
        )
        replacement.release()


@pytest.mark.asyncio
async def test_streaming_request_holds_channel_concurrency_until_stream_closes(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, _, channel = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ep-glm"
        )
        relay = client.app.state.provider_relay
        principal = ApiPrincipal(key_id, "relay_project")
        with client.app.state.database.connect() as connection:
            connection.execute("UPDATE provider_channels SET max_concurrency=1 WHERE id=?", (channel["id"],))

        class BlockingSse(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"id":"upstream","model":"ep-glm","choices":[{"delta":{"content":"hi"}}]}\n\n'
                await asyncio.Event().wait()

            async def aclose(self) -> None:
                return None

        relay.transport = httpx.MockTransport(
            lambda request: httpx.Response(200, stream=BlockingSse(), request=request)
        )
        route = relay.resolve(principal, "glm-5.2", operation="chat", stream=True)
        stream = relay._text_stream_once(
            principal, "glm-5.2", "chat", {"model": "glm-5.2", "messages": []}, route=route
        )
        first_chunk = await anext(stream)
        assert first_chunk.startswith(b"data:")
        with pytest.raises(ApiError) as full:
            relay.channel_capacity.reserve_specific(channel["id"], max_qps=None, max_concurrency=1)
        assert full.value.code == "provider_channel_capacity_limited"

        await stream.aclose()
        replacement = relay.channel_capacity.reserve_specific(
            channel["id"], max_qps=None, max_concurrency=1
        )
        replacement.release()


@pytest.mark.asyncio
async def test_channel_test_success_and_failure_persist_result(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, "test-channel")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="test-channel", name="mini", provider="minimax", config={},
            secret="minimax-secret-abcdefgh", actor_id="owner"
        )
        paths: list[str] = []

        def success(request: httpx.Request) -> httpx.Response:
            paths.append(request.url.path)
            return httpx.Response(200, json={"data": []})

        relay.transport = httpx.MockTransport(success)
        assert (await relay.test_channel(channel["id"]))["status"] == "success"
        assert paths == ["/v1/models"]
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(401, json={"message": "invalid key"}))
        failed = await relay.test_channel(channel["id"])
        assert failed["status"] == "failed" and failed["message"] == "invalid key"
        assert relay.get_channel(channel["id"])["lastTestStatus"] == "failed"

        maxmodel = relay.create_channel(
            project_name="test-channel", name="maxmodel", provider="maxmodel", config={},
            secret="maxmodel-secret-abcdefgh", actor_id="owner"
        )
        paths.clear()
        def maxmodel_success(request: httpx.Request) -> httpx.Response:
            paths.append(request.url.path)
            assert request.headers["authorization"] == "Bearer maxmodel-secret-abcdefgh"
            return httpx.Response(200, json={"data": [{"id": "gpt-4o-mini"}]})

        relay.transport = httpx.MockTransport(maxmodel_success)
        assert (await relay.test_channel(maxmodel["id"]))["status"] == "success"
        assert paths == ["/v1/models"]

        paths.clear()
        def maxmodel_failure(request: httpx.Request) -> httpx.Response:
            paths.append(request.url.path)
            assert request.headers["authorization"] == "Bearer maxmodel-secret-abcdefgh"
            return httpx.Response(401, json={"error": {"message": "invalid maxmodel-secret-abcdefgh"}})

        relay.transport = httpx.MockTransport(maxmodel_failure)
        failed_maxmodel = await relay.test_channel(maxmodel["id"])
        assert failed_maxmodel["status"] == "failed"
        assert failed_maxmodel["message"] == "invalid [REDACTED]"
        assert relay.get_channel(maxmodel["id"])["lastTestError"] == "invalid [REDACTED]"
        assert paths == ["/v1/models"]

        with pytest.raises(ApiError) as missing:
            await relay.test_channel("missing")
        assert missing.value.code == "provider_channel_not_found"


def test_public_parameter_validation_and_openai_error_contract(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ep-glm"
        )
        headers = {"Authorization": f"Bearer {secret}"}
        cases = [
            ("/v1/chat/completions", {"messages": []}, "model_required"),
            ("/v1/chat/completions", {"model": "glm-5.2", "messages": [], "provider": "openai"}, "route_override_forbidden"),
            ("/v1/chat/completions", {"model": "glm-5.2", "messages": [], "unknown": 1}, "text_parameter_unsupported"),
            ("/v1/chat/completions", {"model": "glm-5.2", "messages": [], "stream": "yes"}, "stream_parameter_invalid"),
        ]
        for path, payload, code in cases:
            response = client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == code
            assert response.json()["request_id"] == response.headers["x-request-id"]

        non_object = client.post("/v1/chat/completions", headers=headers, json=[])
        assert non_object.status_code == 422
        assert non_object.json()["error"]["code"] == "invalid_request_parameter"

    with relay_client(tmp_path / "images") as client:
        _, secret, _ = provision(
            client, provider="modeltop", alias="gpt-image-2", upstream_model="gpt-image-real"
        )
        headers = {"Authorization": f"Bearer {secret}"}
        images = [
            ({"model": "gpt-image-2", "prompt": "x", "unknown": 1}, "image_parameter_unsupported"),
            ({"model": "gpt-image-2", "prompt": ""}, "image_prompt_invalid"),
            ({"model": "gpt-image-2", "prompt": "x", "n": 0}, "image_count_invalid"),
            ({"model": "gpt-image-2", "prompt": "x", "n": 16}, "image_count_invalid"),
            ({"model": "gpt-image-2", "prompt": "x", "response_format": "raw"}, "image_response_format_invalid"),
        ]
        for payload, code in images:
            response = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == code
        too_long = client.post(
            "/v1/images/generations",
            headers={**headers, "Idempotency-Key": "x" * 129},
            json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "x"},
        )
        assert too_long.json()["error"]["code"] == "idempotency_key_invalid"


def test_image_failure_in_progress_failed_replay_and_modality(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, secret, _ = provision(
            client, provider="modeltop", alias="gpt-image-2", upstream_model="gpt-image-real"
        )
        relay = client.app.state.provider_relay
        headers = {"Authorization": f"Bearer {secret}", "Idempotency-Key": "failed-image"}
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(500, json={"message": "image failed"}))
        failed = client.post(
            "/v1/images/generations", headers=headers,
            json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "x"},
        )
        replay = client.post(
            "/v1/images/generations", headers=headers,
            json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "x"},
        )
        assert failed.status_code == 500
        assert replay.status_code == 409 and replay.json()["error"]["code"] == "idempotency_request_failed"

        route = relay.resolve(ApiPrincipal(key_id, "relay_project"), "gpt-image-2")
        relay._create_task(
            ApiPrincipal(key_id, "relay_project", model_user_hash=source_hash("test-user")), route, "image",
            {"model": "gpt-image-2", "prompt": "pending"}, "pending-image"
        )
        pending = client.post(
            "/v1/images/generations",
            headers={"Authorization": f"Bearer {secret}", "Idempotency-Key": "pending-image"},
            json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "pending"},
        )
        assert pending.json()["error"]["code"] == "idempotency_request_in_progress"

        mismatch = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "gpt-image-2", "messages": []},
        )
        assert mismatch.json()["error"]["code"] == "model_modality_mismatch"


def test_video_validation_and_task_access_boundaries(mock_video_grant, tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias="doubao-seedance-2.0",
            upstream_model="doubao-seedance-2-0-260128",
        )
        _, second_secret = create_key(client, "relay_project", "other-key")
        headers = {"Authorization": f"Bearer {secret}"}
        invalid_body = client.post(
            "/api/v3/contents/generations/tasks", headers=headers, json=[]
        )
        missing_model = client.post(
            "/api/v3/contents/generations/tasks", headers=headers,
            json={"safety_identifier": "test-user", "content": [{"type": "text", "text": "x"}]},
        )
        invalid_idempotency = client.post(
            "/api/v3/contents/generations/tasks",
            headers={**headers, "Idempotency-Key": "x" * 129},
            json={"model": "doubao-seedance-2.0", "safety_identifier": "artist_17", "content": [{"type": "text", "text": "x"}]},
        )
        assert invalid_body.json()["error"]["code"] == "invalid_request_body"
        assert missing_model.json()["error"]["code"] == "model_required"
        assert invalid_idempotency.json()["error"]["code"] == "idempotency_key_invalid"
        invalid_cases = [
            ({"model": "doubao-seedance-2.0"}, "video_input_required"),
            ({"model": "doubao-seedance-2.0", "prompt": "x"}, "video_parameter_unsupported"),
            ({"model": "doubao-seedance-2.0", "content": []}, "video_input_required"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "audio"}]}, "video_content_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x", "extra": 1}]}, "video_content_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "image_url", "image_url": {"url": "file:///x"}, "role": "first_frame"}]}, "video_content_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "provider": "x"}, "route_override_forbidden"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "duration": 5, "frames": 29}, "video_duration_conflict"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "duration": True}, "video_duration_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "duration": 4.5}, "video_duration_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "ratio": "wide"}, "video_ratio_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "watermark": "yes"}, "video_parameter_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "service_tier": "priority"}, "video_service_tier_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "execution_expires_after": 60}, "video_expiration_invalid"),
            ({"model": "doubao-seedance-2.0", "content": [{"type": "text", "text": "x"}], "task_type": "v2v"}, "video_task_type_invalid"),
        ]
        for payload, code in invalid_cases:
            response = client.post("/api/v3/contents/generations/tasks", headers=headers,
                                   json={**payload, "safety_identifier": "artist_17"})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == code

        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(
            200,
            json={"id": "cgt-ok"} if request.method == "POST" else {
                "id": "cgt-ok", "status": "running", "resolution": "720p", "ratio": "16:9"
            },
        ))
        created = client.post(
            "/api/v3/contents/generations/tasks", headers=headers,
            json={"model": "doubao-seedance-2.0", "safety_identifier": "artist_17", "content": [{"type": "text", "text": "x"}]},
        )
        task_id = created.json()["id"]
        forbidden = client.get(
            f"/api/v3/contents/generations/tasks/{task_id}",
            headers={"Authorization": f"Bearer {second_secret}"},
        )
        running = client.get(f"/api/v3/contents/generations/tasks/{task_id}", headers=headers)
        assert forbidden.status_code == 404
        assert running.json()["status"] == "running"
        assert error_code(lambda: relay.get_local_task(ApiPrincipal(key_id, "relay_project"), "missing")) == "video_task_not_found"


def test_super_admin_provider_management_routes_cover_full_lifecycle(tmp_path: Path) -> None:
    initial_password = "Initial-provider-security!2026"
    password = "Changed-provider-security!2026"
    with relay_client(tmp_path) as client:
        client.app.state.database.create_project("super-project", "Super Project", "")
        client.app.state.admin_auth.create_initial_super_admin(
            "provider-security", "Provider Security", password=initial_password
        )
        login = client.post(
            "/api/internal/auth/login",
            json={"username": "provider-security", "password": initial_password},
        ).json()
        assert client.post(
            "/api/internal/auth/change-password",
            headers={"X-CSRF-Token": login["csrfToken"]},
            json={"currentPassword": initial_password, "newPassword": password},
        ).status_code == 200
        login = client.post(
            "/api/internal/auth/login",
            json={"username": "provider-security", "password": password},
        ).json()
        setup = client.post(
            "/api/internal/auth/totp/setup", headers={"X-CSRF-Token": login["csrfToken"]}
        ).json()
        now = int(time.time())
        auth = client.app.state.admin_auth
        auth.clock = lambda: now
        assert client.post(
            "/api/internal/auth/totp/confirm",
            headers={"X-CSRF-Token": login["csrfToken"]},
            json={"code": pyotp.TOTP(setup["secret"]).at(now)},
        ).status_code == 200
        csrf = {"X-CSRF-Token": login["csrfToken"], "User-Agent": "provider-test-agent"}

        projects = client.get("/api/internal/provider/projects")
        channels = client.get("/api/internal/provider/channels")
        assert projects.json()["projects"] == [{"name": "super-project", "displayName": "Super Project"}]
        assert channels.json()["channels"] == []

        auth.clock = lambda: now + 30
        created = client.post(
            "/api/internal/provider/channels",
            headers=csrf,
            json={
                "projectName": "super-project",
                "name": "temporary-openai",
                "provider": "openai",
                "config": {},
                "secret": "openai-temporary-abcdefgh",
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 30),
            },
        )
        assert created.status_code == 201, created.text
        channel_id = created.json()["channel"]["id"]

        renamed = client.put(
            f"/api/internal/provider/channels/{channel_id}/name",
            headers=csrf,
            json={"name": "renamed-openai"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["channel"]["name"] == "renamed-openai"

        client.app.state.provider_relay.transport = httpx.MockTransport(
            lambda _: httpx.Response(200, json={"data": []})
        )
        tested = client.post(f"/api/internal/provider/channels/{channel_id}/test", headers=csrf)
        assert tested.json()["test"]["status"] == "success"

        auth.clock = lambda: now + 60
        rotated = client.post(
            f"/api/internal/provider/channels/{channel_id}/rotate-key",
            headers=csrf,
            json={
                "secret": "openai-rotated-abcdefgh",
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 60),
            },
        )
        assert rotated.json()["channel"]["secretHint"].endswith("efgh")

        auth.clock = lambda: now + 90
        disabled = client.put(
            f"/api/internal/provider/channels/{channel_id}/status",
            headers=csrf,
            json={
                "enabled": False,
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 90),
            },
        )
        assert disabled.json()["channel"]["status"] == "disabled"

        auth.clock = lambda: now + 120
        deleted = client.request(
            "DELETE",
            f"/api/internal/provider/channels/{channel_id}",
            headers=csrf,
            json={
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 120),
            },
        )
        assert deleted.json() == {"deleted": True, "channelId": channel_id}
        with client.app.state.database.connect() as connection:
            actions = [row[0] for row in connection.execute(
                "SELECT action FROM admin_audit_logs WHERE action LIKE 'provider.channel.%' ORDER BY id"
            )]
        assert actions == [
            "provider.channel.create", "provider.channel.rename", "provider.channel.test", "provider.channel.rotate",
            "provider.channel.status", "provider.channel.delete",
        ]


def test_provider_channel_capacity_create_update_validation_and_audit(tmp_path: Path) -> None:
    initial_password = "Initial-capacity-owner!2026"
    password = "Changed-capacity-owner!2026"
    secret = "capacity-provider-secret-not-audit-value"
    with relay_client(tmp_path) as client:
        client.app.state.database.create_project("capacity-project", "Capacity Project", "")
        unauthenticated = client.put(
            "/api/internal/provider/channels/missing/capacity",
            json={"maxQps": 5, "currentPassword": "not-used", "totpCode": "000000"},
        )
        assert unauthenticated.status_code == 401
        client.app.state.admin_auth.create_initial_super_admin(
            "capacity-owner", "Capacity Owner", password=initial_password
        )
        login = client.post(
            "/api/internal/auth/login",
            json={"username": "capacity-owner", "password": initial_password},
        ).json()
        assert client.post(
            "/api/internal/auth/change-password",
            headers={"X-CSRF-Token": login["csrfToken"]},
            json={"currentPassword": initial_password, "newPassword": password},
        ).status_code == 200
        login = client.post(
            "/api/internal/auth/login",
            json={"username": "capacity-owner", "password": password},
        ).json()
        setup = client.post(
            "/api/internal/auth/totp/setup", headers={"X-CSRF-Token": login["csrfToken"]}
        ).json()
        now = int(time.time())
        auth = client.app.state.admin_auth
        auth.clock = lambda: now
        assert client.post(
            "/api/internal/auth/totp/confirm",
            headers={"X-CSRF-Token": login["csrfToken"]},
            json={"code": pyotp.TOTP(setup["secret"]).at(now)},
        ).status_code == 200
        csrf = {"X-CSRF-Token": login["csrfToken"], "User-Agent": "capacity-test-agent"}

        auth.clock = lambda: now + 30
        created = client.post(
            "/api/internal/provider/channels",
            headers=csrf,
            json={
                "projectName": "capacity-project",
                "name": "capacity-channel",
                "provider": "openai",
                "config": {},
                "secret": secret,
                "maxQps": 20,
                "maxConcurrency": 4,
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 30),
            },
        )
        assert created.status_code == 201, created.text
        channel_id = created.json()["channel"]["id"]
        assert created.json()["channel"]["maxQps"] == 20
        assert created.json()["channel"]["maxConcurrency"] == 4

        bad_reauth = client.put(
            f"/api/internal/provider/channels/{channel_id}/capacity",
            headers=csrf,
            json={
                "maxQps": 1,
                "currentPassword": "incorrect-capacity-password",
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 30),
            },
        )
        assert bad_reauth.status_code == 401

        invalid_values = [0, -1, 1.5, True, 9007199254740992, "3"]
        for invalid in invalid_values:
            response = client.put(
                f"/api/internal/provider/channels/{channel_id}/capacity",
                headers=csrf,
                json={
                    "maxQps": invalid,
                    "currentPassword": password,
                    "totpCode": pyotp.TOTP(setup["secret"]).at(now + 30),
                },
            )
            assert response.status_code == 422, (invalid, response.text)

        missing_csrf = client.put(
            f"/api/internal/provider/channels/{channel_id}/capacity",
            headers={"User-Agent": "capacity-test-agent"},
            json={
                "maxQps": None,
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 30),
            },
        )
        assert missing_csrf.status_code == 403

        auth.clock = lambda: now + 60
        clear_qps = client.put(
            f"/api/internal/provider/channels/{channel_id}/capacity",
            headers=csrf,
            json={
                "maxQps": None,
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 60),
            },
        )
        assert clear_qps.status_code == 200, clear_qps.text
        assert clear_qps.json()["channel"]["maxQps"] is None
        assert clear_qps.json()["channel"]["maxConcurrency"] == 4

        auth.clock = lambda: now + 90
        set_concurrency = client.put(
            f"/api/internal/provider/channels/{channel_id}/capacity",
            headers=csrf,
            json={
                "maxConcurrency": 2,
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 90),
            },
        )
        assert set_concurrency.status_code == 200
        assert set_concurrency.json()["channel"]["maxQps"] is None
        assert set_concurrency.json()["channel"]["maxConcurrency"] == 2

        auth.clock = lambda: now + 120
        clear_concurrency = client.put(
            f"/api/internal/provider/channels/{channel_id}/capacity",
            headers=csrf,
            json={
                "maxConcurrency": None,
                "currentPassword": password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 120),
            },
        )
        assert clear_concurrency.status_code == 200
        assert clear_concurrency.json()["channel"]["maxConcurrency"] is None

        listed = client.get("/api/internal/provider/channels")
        assert listed.json()["channels"][0]["maxQps"] is None
        assert listed.json()["channels"][0]["maxConcurrency"] is None
        with client.app.state.database.connect() as connection:
            audit_rows = connection.execute(
                "SELECT before_json,after_json FROM admin_audit_logs "
                "WHERE action='provider.channel.capacity' AND target_id=? ORDER BY id",
                (channel_id,),
            ).fetchall()
            audit_dump = " ".join(
                row[0] or "" for row in connection.execute(
                    "SELECT before_json FROM admin_audit_logs WHERE target_id=?", (channel_id,)
                ).fetchall()
            ) + " " + " ".join(
                row[0] or "" for row in connection.execute(
                    "SELECT after_json FROM admin_audit_logs WHERE target_id=?", (channel_id,)
                ).fetchall()
            )
        assert len(audit_rows) == 3
        assert secret not in audit_dump


def test_business_admin_cannot_change_provider_channel_capacity(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        response = client.put(
            "/api/internal/provider/channels/missing/capacity",
            headers=ADMIN_HEADERS,
            json={
                "maxQps": 10,
                "currentPassword": "irrelevant-for-business-admin",
                "totpCode": "000000",
            },
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "super_admin_required"
