import base64
import asyncio
import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import pyotp
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.errors import ApiError
from app.billing import current_month
from app.database import Database
from app.main import create_app
from app.maxmodel_catalog import MAXMODEL_MANUFACTURERS
from app.platform_media_fetch import MediaFetchError
from app.provider_relay import ProviderRelay
from app.security import ApiPrincipal
from conftest import ADMIN_HEADERS, build_settings, create_key, create_project
from test_billing import SUPER_ACTOR


@contextmanager
def relay_client(
    tmp_path: Path, *, model_rate_enabled: bool = False, **overrides: object
) -> Iterator[TestClient]:
    settings = build_settings(
        tmp_path / "relay.db",
        multi_provider_enabled=True,
        provider_credential_encryption_key=Fernet.generate_key().decode("ascii"),
        **overrides,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        if not model_rate_enabled:
            with app.state.database.connect() as connection:
                connection.execute("UPDATE model_rate_settings SET enabled=0 WHERE id=1")
        yield client


def test_legacy_relay_constraints_upgrade_preserves_rows(tmp_path: Path) -> None:
    path = tmp_path / "legacy-relay.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE projects(name TEXT PRIMARY KEY,display_name TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO projects(name,display_name) VALUES ('legacy','Legacy');
            CREATE TABLE provider_channels(
              id TEXT PRIMARY KEY,project_name TEXT NOT NULL,name TEXT NOT NULL,
              provider TEXT NOT NULL CHECK(provider IN ('openai','volcengine_ark','aliyun_bailian','minimax')),
              config_json TEXT NOT NULL DEFAULT '{}',status TEXT NOT NULL DEFAULT 'active',
              last_test_status TEXT CHECK(last_test_status IN ('success','failed')),last_test_at TEXT,
              last_test_latency_ms INTEGER,last_test_error TEXT,created_by TEXT,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              deleted_at TEXT,UNIQUE(project_name,name));
            INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('old-channel','legacy','Old','volcengine_ark');
            CREATE TABLE model_catalog(
              alias TEXT PRIMARY KEY,display_name TEXT NOT NULL,provider TEXT NOT NULL,
              modality TEXT NOT NULL CHECK(modality IN ('text','image','video')),protocol TEXT NOT NULL,
              upstream_model TEXT NOT NULL,capabilities_json TEXT NOT NULL DEFAULT '{}',enabled INTEGER NOT NULL DEFAULT 1,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO model_catalog(alias,display_name,provider,modality,protocol,upstream_model) VALUES ('legacy-model','Legacy','volcengine_ark','text','openai_text','legacy-upstream');
            CREATE TABLE billing_model_rates(
              id TEXT PRIMARY KEY,model_alias TEXT NOT NULL,
              metric TEXT NOT NULL CHECK(metric IN ('input_tokens','output_tokens','image','video_second')),
              resolution TEXT NOT NULL DEFAULT '',effective_month TEXT NOT NULL,unit_size INTEGER NOT NULL,
              unit_price_micros INTEGER NOT NULL,created_by TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              UNIQUE(model_alias,metric,resolution,effective_month));
            INSERT INTO billing_model_rates(id,model_alias,metric,effective_month,unit_size,unit_price_micros,created_by)
              VALUES ('old-rate','legacy-model','input_tokens','2026-09',1000000,1,'admin');
            CREATE TABLE inference_tasks(
              id TEXT PRIMARY KEY,api_key_id TEXT,project_name TEXT,model_alias TEXT,channel_id TEXT,
              credential_id TEXT,operation TEXT,status TEXT,progress INTEGER,request_hash TEXT,idempotency_key TEXT,
              result_url TEXT,result_format TEXT,error_code TEXT,error_message TEXT,provider_request_id TEXT,
              metadata_json TEXT,created_at INTEGER,updated_at TEXT,completed_at TEXT);
            CREATE TABLE inference_usage(
              id TEXT PRIMARY KEY,request_id TEXT,task_id TEXT,api_key_id TEXT,project_name TEXT,model_alias TEXT,
              channel_id TEXT,provider_request_id TEXT,status TEXT,input_tokens INTEGER,output_tokens INTEGER,
              total_tokens INTEGER,generated_images INTEGER,video_seconds REAL,video_width INTEGER,video_height INTEGER,
              created_at TEXT,settled_at TEXT);
            """
        )
    Database(path).initialize()
    with sqlite3.connect(path) as connection:
        # Additional built-in catalogs may be introduced by independent changes;
        # this legacy migration only requires the existing catalog upgrade rows.
        assert connection.execute("SELECT COUNT(*) FROM model_catalog WHERE modality IN ('embedding','audio')").fetchone()[0] >= 4
        connection.execute(
            "INSERT INTO provider_channels(id,project_name,name,provider) "
            "VALUES ('new-channel','legacy','New','volcengine_ark')"
        )
    Database(path).initialize()
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT provider FROM provider_channels WHERE id='old-channel'").fetchone()[0] == "volcengine_ark"
        assert connection.execute(
            "SELECT max_qps,max_concurrency FROM provider_channels WHERE id='old-channel'"
        ).fetchone() == (None, None)
        assert connection.execute(
            "SELECT max_qps,max_concurrency FROM provider_channels WHERE id='new-channel'"
        ).fetchone() == (None, None)
        assert connection.execute("SELECT metric FROM billing_model_rates WHERE id='old-rate'").fetchone()[0] == "input_tokens"
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        provider_sql = connection.execute("SELECT sql FROM sqlite_master WHERE name='provider_channels'").fetchone()[0]
        assert "volcengine_speech" in provider_sql and "maxmodel" in provider_sql and "manual" in provider_sql


@pytest.mark.parametrize(("provider", "expected_bindings"), [("openai", 0), ("maxmodel", 1)])
def test_gpt_image_alias_migration_handles_legacy_bindings(
    tmp_path: Path, provider: str, expected_bindings: int
) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, "legacy-image")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="legacy-image",
            name=f"legacy-{provider}",
            provider="openai" if provider == "maxmodel" else provider,
            config={},
            secret=f"legacy-{provider}-secret",
            actor_id="super-admin",
        )
        with client.app.state.database.connect() as connection:
            if provider == "maxmodel":
                connection.execute("UPDATE provider_channels SET provider='maxmodel' WHERE id=?", (channel["id"],))
            connection.execute(
                "INSERT INTO model_catalog"
                "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json) "
                "VALUES ('image2.0','Image 2.0',?,'image','openai_image','gpt-image-2','{}')",
                (provider,),
            )
            connection.execute(
                "INSERT INTO project_model_bindings"
                "(project_name,model_alias,enabled,updated_by) "
                "VALUES (?,?,1,?)",
                ("legacy-image", "image2.0", "admin"),
            )
            connection.execute("INSERT INTO project_model_channels(project_name,model_alias,channel_id,weight) VALUES (?,?,?,1)", ("legacy-image", "image2.0", channel["id"]))

        Database(client.app.state.database.path).initialize()

        with client.app.state.database.connect() as connection:
            provider = connection.execute(
                "SELECT provider FROM model_catalog WHERE alias='gpt-image-2'"
            ).fetchone()[0]
            legacy_count = connection.execute(
                "SELECT COUNT(*) FROM model_catalog WHERE alias='image2.0'"
            ).fetchone()[0]
            binding_count = connection.execute(
                "SELECT COUNT(*) FROM project_model_bindings WHERE model_alias='gpt-image-2'"
            ).fetchone()[0]
        assert provider == "modeltop"
        assert legacy_count == 0
        assert binding_count == expected_bindings


def provision(
    client: TestClient,
    *,
    provider: str,
    alias: str,
    upstream_model: str,
    config: dict | None = None,
    project_name: str = "relay_project",
    key_name: str = "relay-key",
) -> tuple[str, str, dict]:
    create_project(client, project_name)
    key_id, secret = create_key(client, project_name, key_name)
    relay = client.app.state.provider_relay
    channel = relay.create_channel(
        project_name=project_name,
        name=f"{provider}-production",
        provider=provider,
        config=config or {},
        secret=json.dumps({"apiKey": "mock-tokenhub-key-12345678"}) if provider == "vega" else f"secret-{provider}-abcdefgh",
        actor_id="super-admin",
    )
    relay.set_model_channel_group(project_name, alias, [{"channelId": channel["id"], "weight": 1}], True, 0, "business-admin")
    return key_id, secret, channel



def configure_test_bindings(relay, project_name, bindings, actor_id):
    """Prepare groups through the current management API used by these tests."""
    for item in bindings:
        current = next(m for m in relay.project_models(project_name) if m["model"] == item["model"])
        relay.set_model_channel_group(project_name, item["model"],
            [{"channelId": item["channelId"], "weight": 1}], item.get("enabled", True), current["version"], actor_id)

def test_default_relay_keeps_existing_api_and_project_model_isolation(tmp_path: Path) -> None:
    app = create_app(build_settings(tmp_path / "disabled.db"))
    with TestClient(app) as client:
        create_project(client)
        _, secret = create_key(client)

        existing = client.get("/api/auth/me", headers={"Authorization": f"Bearer {secret}"})
        models = client.get("/v1/models", headers={"Authorization": f"Bearer {secret}"})

    assert existing.status_code == 200
    assert models.status_code == 200
    assert models.json()["data"] == []


def test_credentials_are_encrypted_masked_and_cross_project_binding_is_rejected(tmp_path: Path) -> None:
    raw_secret = "ark-production-secret-123456"
    with relay_client(tmp_path) as client:
        create_project(client, "project_a")
        create_project(client, "project_b")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="project_a",
            name="ark-a",
            provider="volcengine_ark",
            config={"projectName": "wrong-project-must-be-ignored"},
            secret=raw_secret,
            actor_id="owner",
        )
        with client.app.state.database.connect() as connection:
            stored = connection.execute(
                "SELECT secret_ciphertext,secret_hint FROM provider_credentials"
            ).fetchone()
            dump = " ".join(connection.iterdump())

        assert raw_secret not in stored["secret_ciphertext"]
        assert raw_secret not in dump
        assert channel["secretHint"] == "ark****3456"
        assert channel["config"] == {"projectName": "project_a"}
        assert "secret" not in channel

        with pytest.raises(ApiError) as error:
            relay.set_model_channel_group("project_b", "glm-5.2", [{"channelId": channel["id"], "weight": 1}], True, 0, "admin")
        assert error.value.code == "cross_project_channel_forbidden"


def test_project_model_access_and_channel_status_are_immediate_for_all_keys(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, secret, channel = provision(
            client,
            provider="volcengine_ark",
            alias="glm-5.2",
            upstream_model="must-be-ignored",
        )
        _, second_secret = create_key(client, "relay_project", "second-key")
        headers = {"Authorization": f"Bearer {secret}"}
        second_headers = {"Authorization": f"Bearer {second_secret}"}

        listed = client.get("/v1/models", headers=headers)
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["data"]] == ["glm-5.2"]
        assert client.get("/v1/models", headers=second_headers).json()["data"] == listed.json()["data"]
        with client.app.state.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM api_key_model_permissions").fetchone()[0] == 0

        client.app.state.provider_relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": channel["id"], "weight": 1}], False, 1, "admin")
        assert client.get("/v1/models", headers=headers).json()["data"] == []
        assert client.get("/v1/models", headers=second_headers).json()["data"] == []
        denied = client.post(
            "/v1/chat/completions",
            headers=headers,
            json={"safety_identifier": "test-user", "model": "glm-5.2", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "model_not_allowed"

        client.app.state.provider_relay.set_model_channel_group("relay_project", "glm-5.2", [{"channelId": channel["id"], "weight": 1}], True, 2, "admin")
        assert [item["id"] for item in client.get("/v1/models", headers=second_headers).json()["data"]] == ["glm-5.2"]
        client.app.state.provider_relay.set_channel_status(channel["id"], False)
        assert client.get("/v1/models", headers=headers).json()["data"] == []


def test_public_pricing_is_project_scoped_discounted_and_filterable(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, secret, channel = provision(
            client,
            provider="volcengine_ark",
            alias="glm-5.2",
            upstream_model="must-be-ignored",
        )
        headers = {"Authorization": f"Bearer {secret}"}
        month = current_month()
        client.app.state.billing.set_rate("glm-5.2", month, {"rules": [
            {"metric": "cached_input_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "2"},
            {"metric": "input_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "8"},
            {"metric": "output_tokens", "dimension": "", "unitSize": 1000000, "unitPriceYuan": "28"},
        ]}, SUPER_ACTOR)
        with client.app.state.database.connect() as connection:
            connection.execute(
                "INSERT INTO project_billing_terms"
                "(id,project_name,effective_month,enabled,discount_bps,updated_by) VALUES (?,?,?,?,?,?)",
                ("terms-public-pricing", "relay_project", month, 1, 8000, "admin"),
            )

        response = client.get("/v1/pricing", headers=headers)
        assert response.status_code == 200
        body = response.json()
        assert body["month"] == month
        assert body["currency"] == "CNY"
        assert body["tax_inclusive"] is False
        assert body["billing_enabled"] is True
        assert body["discount_bps"] == 8000
        assert [item["id"] for item in body["data"]] == ["glm-5.2"]
        assert body["data"][0]["display_name"] == "GLM 5.2"
        assert "provider" not in body["data"][0]
        assert body["data"][0]["configured"] is True
        prices = {
            row["metric"]: (row["list_price_yuan"], row["effective_price_yuan"])
            for row in body["data"][0]["prices"]
        }
        assert prices == {
            "cached_input_tokens": ("2.000000", "1.600000"),
            "input_tokens": ("8.000000", "6.400000"),
            "output_tokens": ("28.000000", "22.400000"),
        }

        assert client.get("/v1/pricing?model=GLM", headers=headers).json()["data"][0]["id"] == "glm-5.2"
        assert client.get("/v1/pricing?model=seedream", headers=headers).json()["data"] == []
        assert client.get("/v1/pricing").status_code == 401

        client.app.state.provider_relay.set_channel_status(channel["id"], False)
        assert client.get("/v1/pricing", headers=headers).json()["data"] == []


@pytest.mark.parametrize(("alias", "upstream"), [
    ("deepseek-v4.1-flash", "deepseek-v4-1-flash-261017"),
    ("deepseek-v4.1-flash-1017", "deepseek-v4-1-flash-261017"),
    ("deepseek-v4.1-flash-1214", "deepseek-v4-1-flash-261214"),
])
def test_chat_and_responses_rewrite_model_and_record_only_real_usage(tmp_path: Path, alias: str, upstream: str) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        payload = json.loads(request.content)
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(
                200,
                headers={"x-request-id": "ark-chat-request"},
                json={
                    "id": "chatcmpl-upstream",
                    "model": payload["model"],
                    "choices": [],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 7, "total_tokens": 19},
                },
            )
        return httpx.Response(
            200,
            headers={"x-request-id": "ark-response-request"},
            json={"id": "resp-upstream", "model": payload["model"], "output": []},
        )

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias=alias,
            upstream_model="ep-deepseek-v4.1-flash",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}

        chat = client.post(
            "/v1/chat/completions",
            headers=headers,
            json={"safety_identifier": "test-user", "model": alias, "messages": [{"role": "user", "content": "hi"}]},
        )
        response = client.post(
            "/v1/responses",
            headers=headers,
            json={"safety_identifier": "test-user", "model": alias, "input": "hello"},
        )

        assert chat.status_code == response.status_code == 200
        assert chat.json()["model"] == response.json()["model"] == alias
        assert chat.json()["id"] != "chatcmpl-upstream" and response.json()["id"] != "resp-upstream"
        assert chat.headers["x-request-id"].startswith("req_")
        assert response.headers["x-request-id"].startswith("req_")
        assert [json.loads(item.content)["model"] for item in requests] == [upstream, upstream]
        with client.app.state.database.connect() as connection:
            usage = connection.execute(
                "SELECT request_id,input_tokens,output_tokens,total_tokens FROM inference_usage ORDER BY created_at"
            ).fetchall()
        assert [dict(item) for item in usage] == [
            {"request_id": chat.headers["x-request-id"], "input_tokens": 12, "output_tokens": 7, "total_tokens": 19},
            {"request_id": response.headers["x-request-id"], "input_tokens": None, "output_tokens": None, "total_tokens": None},
        ]


@pytest.mark.parametrize("alias", ["glm-5.2", "deepseek-v4.1-flash-1017", "deepseek-v4.1-flash-1214"])
def test_sse_rewrites_alias_and_does_not_invent_usage(tmp_path: Path, alias: str) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        body = (
            'data: {"id":"stream-1","model":"ep-real","choices":[{"delta":{"content":"hi"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, headers={"x-request-id": "upstream-stream"}, content=body)

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias=alias,
            upstream_model="ignored-model",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        result = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": alias, "messages": [], "stream": True},
        )
        with client.app.state.database.connect() as connection:
            usage = dict(connection.execute("SELECT * FROM inference_usage").fetchone())

    assert result.status_code == 200
    assert f'"model":"{alias}"' in result.text
    assert usage["status"] == "succeeded"
    assert usage["input_tokens"] is usage["output_tokens"] is usage["total_tokens"] is None


def test_embedding_vision_rewrites_model_and_records_real_tokens(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v3/embeddings/multimodal"
        assert request.headers["authorization"] == "Bearer secret-volcengine_ark-abcdefgh"
        payload = json.loads(request.content)
        assert payload["model"] == "doubao-embedding-vision-251215"
        assert payload["input"] == [{"type": "text", "text": "测试向量"}]
        return httpx.Response(
            200,
            headers={"x-request-id": "embedding-upstream"},
            json={"object": "multimodal_embedding", "data": {"object": "embedding", "embedding": [0.1, 0.2]}, "usage": {"prompt_tokens": 9, "total_tokens": 9}},
        )

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client, provider="volcengine_ark", alias="doubao-embedding-vision", upstream_model="ignored"
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        response = client.post(
            "/v1/embeddings",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": "测试向量"},
        )
        assert response.status_code == 200
        assert response.json()["model"] == "doubao-embedding-vision"
        assert response.json()["data"] == [
            {"object": "embedding", "index": 0, "embedding": [0.1, 0.2]}
        ]
        batch = client.post(
            "/v1/embeddings",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": ["one", "two"]},
        )
        assert batch.status_code == 422
        assert batch.json()["error"]["code"] == "embedding_batch_unsupported"
        invalid_type = client.post(
            "/v1/embeddings",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": {"text": "one"}},
        )
        assert invalid_type.status_code == 422
        assert invalid_type.json()["error"]["code"] == "embedding_input_invalid"
        client.app.state.provider_relay.transport = httpx.MockTransport(
            lambda request: httpx.Response(200, json={"data": {}, "usage": {}})
        )
        invalid_response = client.post(
            "/v1/embeddings",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": ["one"]},
        )
        assert invalid_response.status_code == 502
        assert invalid_response.json()["error"]["code"] == "model_service_unavailable"
        with client.app.state.database.connect() as connection:
            usage = connection.execute("SELECT input_tokens,total_tokens FROM inference_usage").fetchone()
        assert tuple(usage) == (9, 9)


def test_speech_tts_uses_separate_key_and_returns_audio(tmp_path: Path) -> None:
    audio = base64.b64encode(b"mock-mp3").decode()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v3/tts/unidirectional/sse"
        assert request.headers["x-api-key"] == "secret-volcengine_speech-abcdefgh"
        assert request.headers["x-api-resource-id"] == "seed-tts-2.0"
        assert "authorization" not in request.headers
        return httpx.Response(200, headers={"x-tt-logid": "tts-log"}, text=f'data: {{"code":0,"data":"{audio}"}}\n\n')

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client, provider="volcengine_speech", alias="doubao-seed-tts-2.0", upstream_model="ignored"
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        response = client.post(
            "/v1/audio/speech",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-seed-tts-2.0", "input": "你好", "voice": "zh_female_vv_uranus_bigtts"},
        )
        assert response.status_code == 200
        assert response.content == b"mock-mp3"
        assert response.headers["content-type"].startswith("audio/mpeg")
        with client.app.state.database.connect() as connection:
            usage = connection.execute("SELECT input_characters FROM inference_usage").fetchone()[0]
        assert usage == 2


def test_maxmodel_chat_responses_and_embedding_use_official_paths_and_real_usage(tmp_path: Path) -> None:
    calls: list[tuple[str, str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.headers["authorization"].startswith("Bearer secret-maxmodel-")
        calls.append((request.url.path, body["model"], body))
        if request.url.path == "/v1/chat/completions":
            return httpx.Response(200, headers={"x-request-id": "max-chat"}, json={
                "id": "upstream-chat", "object": "chat.completion", "created": 1,
                "model": body["model"],
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "hello"},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4},
            })
        if request.url.path == "/v1/responses":
            return httpx.Response(200, headers={"x-request-id": "max-response"}, json={
                "id": "upstream-response", "object": "response", "created_at": 1,
                "status": "completed", "model": body["model"],
                "output": [{"id": "msg_1", "type": "message", "role": "assistant",
                            "content": [{"type": "output_text", "text": "hello", "annotations": []}]}],
                "usage": {"input_tokens": 5, "output_tokens": 2, "total_tokens": 7},
            })
        assert request.url.path == "/v1/embeddings"
        return httpx.Response(200, headers={"x-request-id": "max-embedding"}, json={
            "object": "list", "data": [{"object": "embedding", "index": 0, "embedding": [0.1, 0.2]}],
            "model": body["model"],
        })

    with relay_client(tmp_path) as client:
        chat_key, chat_secret, _ = provision(
            client, provider="maxmodel", alias="gpt-4o-mini", upstream_model="upstream-chat-model",
            project_name="maxmodel-chat",
        )
        responses_key, responses_secret, _ = provision(
            client, provider="maxmodel", alias="gpt-5.5-pro", upstream_model="upstream-responses-model",
            project_name="maxmodel-responses",
        )
        embedding_key, embedding_secret, _ = provision(
            client, provider="maxmodel", alias="text-embedding-3-small", upstream_model="upstream-embedding-model",
            project_name="maxmodel-embedding",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)

        chat = client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {chat_secret}"},
                           json={"safety_identifier": "test-user", "model": "gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}]})
        responses = client.post("/v1/responses", headers={"Authorization": f"Bearer {responses_secret}"},
                                json={"safety_identifier": "test-user", "model": "gpt-5.5-pro", "input": "hi"})
        embedding = client.post("/v1/embeddings", headers={"Authorization": f"Bearer {embedding_secret}"},
                                json={"safety_identifier": "test-user", "model": "text-embedding-3-small", "input": "hi"})

        assert chat.status_code == responses.status_code == embedding.status_code == 200
        assert chat.json()["model"] == "gpt-4o-mini"
        assert responses.json()["model"] == "gpt-5.5-pro"
        assert responses.json()["object"] == "response"
        assert embedding.json()["model"] == "text-embedding-3-small"
        assert [path for path, _, _ in calls] == [
            "/v1/chat/completions", "/v1/responses", "/v1/embeddings",
        ]
        assert [model for _, model, _ in calls] == [
            "gpt-4o-mini", "gpt-5.5-pro", "text-embedding-3-small",
        ]
        with client.app.state.database.connect() as connection:
            usage = {
                row["model_alias"]: (row["input_tokens"], row["output_tokens"], row["total_tokens"])
                for row in connection.execute(
                    "SELECT model_alias,input_tokens,output_tokens,total_tokens FROM inference_usage"
                )
            }
        assert usage["gpt-4o-mini"] == (3, 1, 4)
        assert usage["gpt-5.5-pro"] == (5, 2, 7)
        assert usage["text-embedding-3-small"] == (None, None, None)


def test_maxmodel_tts_uses_openai_audio_path_and_redacts_provider_errors(tmp_path: Path) -> None:
    success = True

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal success
        assert request.url.path == "/v1/audio/speech"
        assert request.headers["authorization"] == "Bearer secret-maxmodel-abcdefgh"
        body = json.loads(request.content)
        assert body == {
            "model": "gpt-4o-mini-tts", "input": "你好", "voice": "alloy",
            "response_format": "mp3", "speed": 1.0,
        }
        if not success:
            return httpx.Response(401, json={"error": {"message": "invalid secret-maxmodel-abcdefgh"}})
        return httpx.Response(200, headers={"content-type": "audio/mpeg", "x-request-id": "tts-up"},
                              content=b"mock-mp3")

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client, provider="maxmodel", alias="gpt-4o-mini-tts", upstream_model="upstream-tts",
            project_name="maxmodel-tts",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        payload = {"model": "gpt-4o-mini-tts", "input": "你好", "voice": "alloy"}
        response = client.post("/v1/audio/speech", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert response.status_code == 200
        assert response.content == b"mock-mp3"
        assert response.headers["content-type"].startswith("audio/mpeg")

        success = False
        failed = client.post("/v1/audio/speech", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert failed.status_code == 502
        assert "secret-maxmodel-abcdefgh" not in failed.text
        assert failed.json()["error"]["message"] == "模型服务暂时不可用"
        with client.app.state.database.connect() as connection:
            usage = connection.execute(
                "SELECT input_tokens,output_tokens,total_tokens,audio_seconds FROM inference_usage"
            ).fetchone()
        assert tuple(usage) == (None, None, None, None)


def test_maxmodel_transcription_uploads_safe_multipart_and_keeps_unknown_usage_null(
    tmp_path: Path, monkeypatch,
) -> None:
    from decimal import Decimal
    from app import provider_relay as provider_relay_module

    fetches: list[str] = []
    def fake_fetch(url, destination, *, response_metadata=None, **_kwargs):
        fetches.append(url)
        destination.write(b"ID3mock-audio")
        if response_metadata is not None:
            response_metadata["content_type"] = "audio/mpeg"
        return 13

    monkeypatch.setattr(provider_relay_module, "fetch_media", fake_fetch)
    monkeypatch.setattr(provider_relay_module, "measure_local_duration", lambda *_args, **_kwargs: Decimal("1.25"))
    calls: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/audio/transcriptions"
        assert request.headers["authorization"] == "Bearer secret-maxmodel-abcdefgh"
        assert request.headers["content-type"].startswith("multipart/form-data; boundary=")
        body = request.content
        assert b'name="model"' in body and b"whisper-1" in body
        assert b'name="language"' in body and b"en" in body
        assert b'filename="audio.mp3"' in body and b"Content-Type: audio/mpeg" in body
        assert b"ID3mock-audio" in body
        calls.append(body)
        return httpx.Response(200, headers={"x-request-id": "asr-up"}, json={"text": "recognized"})

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client, provider="maxmodel", alias="whisper-1", upstream_model="upstream-whisper",
            project_name="maxmodel-asr",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}", "Idempotency-Key": "asr-once"}
        payload = {"model": "whisper-1", "url": "https://cdn.example.test/audio", "language": "en"}
        submitted = client.post("/v1/audio/transcriptions", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert submitted.status_code == 202
        assert submitted.json()["status"] == "succeeded"
        assert submitted.json()["text"] == "recognized"
        assert submitted.json()["duration"] == 1.25
        assert submitted.json()["usage"] == {"input_audio_seconds": 1.25}
        duplicate = client.post("/v1/audio/transcriptions", headers=headers, json={"safety_identifier": "test-user", **payload})
        assert duplicate.json()["id"] == submitted.json()["id"]
        conflict = client.post("/v1/audio/transcriptions", headers=headers,
                               json={"safety_identifier": "test-user", **payload, "language": "fr"})
        assert conflict.status_code == 409
        refreshed = client.get(f"/v1/audio/transcriptions/{submitted.json()['id']}",
                               headers={"Authorization": f"Bearer {secret}"})
        assert refreshed.json()["text"] == "recognized"
        assert calls and len(calls) == 1
        assert fetches == ["https://cdn.example.test/audio"]
        with client.app.state.database.connect() as connection:
            usage = connection.execute(
                "SELECT input_tokens,output_tokens,total_tokens,audio_seconds FROM inference_usage"
            ).fetchone()
        assert tuple(usage) == (None, None, None, None)


@pytest.mark.parametrize(("url", "content_type", "content", "extension"), [
    ("https://cdn.example/audio.mp3", "application/octet-stream", b"ID3audio", ".mp3"),
    ("https://cdn.example/audio.unknown", "application/octet-stream", b"RIFF1234WAVEdata", ".wav"),
    ("https://cdn.example/audio.unknown", "application/octet-stream", b"ID3audio", ".mp3"),
    ("https://cdn.example/audio.unknown", "application/octet-stream", b"OggSaudio", ".ogg"),
    ("https://cdn.example/audio.unknown", "application/octet-stream", b"fLaCaudio", ".flac"),
    ("https://cdn.example/audio.unknown", "application/octet-stream", b"0000ftypaudio", ".m4a"),
    ("https://cdn.example/audio.unknown", "application/octet-stream", b"\x1aE\xdf\xa3audio", ".webm"),
    ("https://cdn.example/audio.unknown", "audio/mpeg", b"mock-audio", ".mp3"),
    ("https://cdn.example/audio.unknown", "application/octet-stream", b"unknown", None),
])
def test_maxmodel_transcription_download_detects_audio_formats(
    monkeypatch, url, content_type, content, extension,
):
    from decimal import Decimal
    from app import provider_relay as provider_relay_module

    def fake_fetch(_url, destination, *, response_metadata):
        destination.write(content)
        response_metadata["content_type"] = content_type

    monkeypatch.setattr(provider_relay_module, "fetch_media", fake_fetch)
    monkeypatch.setattr(provider_relay_module, "measure_local_duration", lambda *_args, **_kwargs: Decimal("1.5"))
    relay = SimpleNamespace(settings=SimpleNamespace(ffprobe_path=None))
    if extension is None:
        with pytest.raises(MediaFetchError):
            ProviderRelay._fetch_transcription_audio(relay, url)
        return

    result, duration, filename, mime_type = ProviderRelay._fetch_transcription_audio(relay, url)
    assert result == content
    assert duration == Decimal("1.5")
    assert filename == "audio" + extension
    assert mime_type != "application/octet-stream"


@pytest.mark.parametrize(("payload", "expected_code"), [
    ({"model": "whisper-1", "duration": 6}, "video_parameter_unsupported"),
    ({"model": "whisper-1", "metadata": {"ratio": "16:9"}}, "video_parameter_unsupported"),
    ({"model": "whisper-1", "metadata": {"content": [
        {"type": "image_url", "image_url": {"url": "https://cdn.example/image.png"}},
    ]}}, "video_content_unsupported"),
    ({"model": "whisper-1", "prompt": "A", "metadata": {"content": [
        {"type": "text", "text": "B"},
    ]}}, "video_content_invalid"),
    ({"model": "whisper-1"}, "video_input_required"),
])
def test_maxmodel_video_payload_rejects_undocumented_fields_and_content(payload, expected_code):
    route = SimpleNamespace(upstream_model="upstream-video")
    with pytest.raises(ApiError) as error:
        ProviderRelay._maxmodel_video_submit_payload(ProviderRelay, route, payload)
    assert error.value.code == expected_code


def test_seed_audio_and_async_asr_protocols(tmp_path: Path, monkeypatch) -> None:
    from decimal import Decimal
    from app import provider_relay as provider_relay_module

    monkeypatch.setattr(provider_relay_module, "measure_remote_duration", lambda *args, **kwargs: Decimal("1.250"))
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        assert request.headers["x-api-key"] == "secret-volcengine_speech-abcdefgh"
        if request.url.path.endswith("/tts/create"):
            payload = json.loads(request.content)
            assert payload["text_prompt"] == "轻柔雨声"
            assert "prompt" not in payload
            return httpx.Response(200, headers={"x-tt-logid": "audio-log"}, json={"data": {"url": "https://cdn.example/audio.mp3", "original_duration": 12}})
        if request.url.path.endswith("/submit"):
            return httpx.Response(200, headers={"x-api-status-code": "20000000", "x-tt-logid": "asr-submit"}, json={})
        return httpx.Response(200, headers={"x-api-status-code": "20000000", "x-tt-logid": "asr-query"},
                              json={"audio_info": {"duration": 2500}, "result": {"text": "识别完成"},
                                    "usage": {"input_tokens": 8, "output_tokens": 0, "private": "hidden"}})

    with relay_client(tmp_path) as client:
        create_project(client, "speech-project")
        _, secret = create_key(client, "speech-project", "speech-key")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="speech-project", name="speech", provider="volcengine_speech", config={},
            secret="secret-volcengine_speech-abcdefgh", actor_id="super-admin",
        )
        configure_test_bindings(relay, "speech-project", [
            {"model": "doubao-seed-audio-1.0", "channelId": channel["id"], "enabled": True},
            {"model": "doubao-seedasr-2.0", "channelId": channel["id"], "enabled": True},
        ], "admin")
        relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        generated = client.post("/v1/audio/generations", headers=headers, json={"safety_identifier": "test-user", "model": "doubao-seed-audio-1.0", "prompt": "轻柔雨声"})
        assert generated.status_code == 200
        assert generated.json()["data"][0]["url"] == "https://cdn.example/audio.mp3"
        assert "platform_media_status" not in generated.json()
        submitted = client.post(
            "/v1/audio/transcriptions", headers={**headers, "Idempotency-Key": "asr-one"},
            json={"safety_identifier": "test-user", "model": "doubao-seedasr-2.0", "url": "https://cdn.example/input.mp3"},
        )
        assert submitted.status_code == 202
        task_id = submitted.json()["id"]
        assert task_id.startswith("asr_")
        completed = client.get(f"/v1/audio/transcriptions/{task_id}", headers=headers)
        assert completed.status_code == 200
        assert completed.json()["text"] == "识别完成"
        assert completed.json()["duration"] == 1.25
        assert completed.json()["usage"] == {"input_audio_seconds": 1.25, "input_tokens": 8, "output_tokens": 0}
        assert client.get(f"/v1/audio/transcriptions/{task_id}", headers=headers).json() == completed.json()
        with client.app.state.database.connect() as connection:
            seconds = [row[0] for row in connection.execute("SELECT audio_seconds FROM inference_usage ORDER BY created_at")]
            assert tuple(connection.execute("SELECT input_tokens,output_tokens,total_tokens FROM inference_usage "
                                            "WHERE task_id=?", (task_id,)).fetchone()) == (8, 0, None)
        assert seconds == [12.0, 2.5]
    assert calls == ["/api/v3/tts/create", "/api/v3/auc/bigmodel/submit", "/api/v3/auc/bigmodel/query"]


def test_asr_rejects_unmeasurable_input_before_supplier_submission(tmp_path: Path, monkeypatch) -> None:
    from app import provider_relay as provider_relay_module
    from app.platform_media_meter import MediaMeasurementError

    calls: list[str] = []
    monkeypatch.setattr(provider_relay_module, "measure_remote_duration",
                        lambda *args, **kwargs: (_ for _ in ()).throw(MediaMeasurementError("bad media")))
    with relay_client(tmp_path) as client:
        create_project(client, "speech-measurement")
        _, secret = create_key(client, "speech-measurement", "key")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="speech-measurement", name="speech", provider="volcengine_speech", config={},
            secret="secret-volcengine_speech-abcdefgh", actor_id="super-admin",
        )
        configure_test_bindings(relay, "speech-measurement", [
            {"model": "doubao-seedasr-2.0", "channelId": channel["id"], "enabled": True},
        ], "admin")
        relay.transport = httpx.MockTransport(lambda request: calls.append(request.url.path) or httpx.Response(200, json={}))
        response = client.post("/v1/audio/transcriptions",
                               headers={"Authorization": f"Bearer {secret}", "Idempotency-Key": "asr-unmeasurable"},
                               json={"safety_identifier": "test-user", "model": "doubao-seedasr-2.0", "url": "https://cdn.example.test/input.wav"})

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "audio_measurement_failed"
        assert calls == []
        with client.app.state.database.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM inference_tasks WHERE operation='transcription'").fetchone()[0] == 0


def test_speech_validation_guards_and_manual_channel_test(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, "speech-guards")
        key_id, secret = create_key(client, "speech-guards", "key")
        client.app.state.model_rate.set_override(
            key_id, "doubao-seed-tts-2.0", "audio", "inference", 20, actor="test-admin"
        )
        client.app.state.model_rate.set_override(
            key_id, "doubao-seed-audio-1.0", "audio", "inference", 20, actor="test-admin"
        )
        client.app.state.model_rate.set_override(
            key_id, "doubao-seedasr-2.0", "audio", "inference", 20, actor="test-admin"
        )
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="speech-guards", name="speech", provider="volcengine_speech", config={},
            secret="speech-secret-abcdefgh", actor_id="owner",
        )
        configure_test_bindings(relay, "speech-guards", [
            {"model": "doubao-seed-tts-2.0", "channelId": channel["id"], "enabled": True},
            {"model": "doubao-seedasr-2.0", "channelId": channel["id"], "enabled": True},
            {"model": "doubao-seed-audio-1.0", "channelId": channel["id"], "enabled": True},
        ], "admin")
        headers = {"Authorization": f"Bearer {secret}"}
        cases = [
            ("/v1/audio/speech", {"model": "doubao-seed-tts-2.0", "input": "", "voice": "voice"}, "audio_input_invalid"),
            ("/v1/audio/speech", {"model": "doubao-seed-tts-2.0", "input": "hi", "voice": ""}, "audio_voice_invalid"),
            ("/v1/audio/speech", {"model": "doubao-seed-tts-2.0", "input": "hi", "voice": "voice", "response_format": "wav"}, "audio_format_invalid"),
            ("/v1/audio/speech", {"model": "doubao-seed-tts-2.0", "input": "hi", "voice": "voice", "sample_rate": 123}, "audio_sample_rate_invalid"),
            ("/v1/audio/speech", {"model": "doubao-seed-tts-2.0", "input": "hi", "voice": "voice", "speed": 101}, "audio_speed_invalid"),
            ("/v1/audio/generations", {"model": "doubao-seed-audio-1.0", "prompt": ""}, "audio_prompt_invalid"),
            ("/v1/audio/transcriptions", {"model": "doubao-seedasr-2.0", "url": "http://private/audio.mp3"}, "audio_url_invalid"),
            ("/v1/audio/speech", {"model": "doubao-seed-tts-2.0", "input": "hi", "voice": "voice", "unknown": 1}, "audio_parameter_unsupported"),
            ("/v1/audio/generations", {"model": "doubao-seed-audio-1.0", "prompt": "rain", "unknown": 1}, "audio_parameter_unsupported"),
            ("/v1/audio/transcriptions", {"model": "doubao-seedasr-2.0", "url": "https://cdn.example/a.mp3", "unknown": 1}, "audio_parameter_unsupported"),
        ]
        for path, body, code in cases:
            response = client.post(path, headers=headers, json={"safety_identifier": "test-user", **body})
            assert response.status_code == 422
            assert response.json()["error"]["code"] == code
        manual = asyncio.run(relay.test_channel(channel["id"]))
        assert manual["status"] == "manual"
        assert relay.get_channel(channel["id"])["lastTestStatus"] == "manual"
        assert client.post(
            "/v1/audio/transcriptions", headers={**headers, "Idempotency-Key": ""},
            json={"safety_identifier": "test-user", "model": "doubao-seedasr-2.0", "url": "https://cdn.example/a.mp3"},
        ).json()["error"]["code"] == "idempotency_key_invalid"
        assert client.post(
            "/v1/audio/speech", headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seed-audio-1.0", "input": "hi", "voice": "voice"},
        ).json()["error"]["code"] == "model_modality_mismatch"
        assert client.post(
            "/v1/audio/generations", headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seed-tts-2.0", "prompt": "rain"},
        ).json()["error"]["code"] == "model_modality_mismatch"
        assert client.post(
            "/v1/audio/transcriptions", headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seed-tts-2.0", "url": "https://cdn.example/a.mp3"},
        ).json()["error"]["code"] == "model_modality_mismatch"


def test_multimodal_embedding_and_speech_error_mapping(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, secret, channel = provision(
            client, provider="volcengine_ark", alias="doubao-embedding-vision", upstream_model="ignored"
        )
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(
            200, headers={"x-request-id": "multi-id"},
            json={"data": [{"embedding": [0.3]}], "usage": {"prompt_tokens": 3}},
        ))
        good = client.post(
            "/v1/embeddings/multimodal",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": [{"type": "text", "text": "hello"}]},
        )
        assert good.status_code == 200
        configure_test_bindings(relay, "relay_project", [
            {"model": "doubao-embedding-vision", "channelId": channel["id"], "enabled": True},
            {"model": "glm-5.2", "channelId": channel["id"], "enabled": True},
        ], "admin")
        assert client.post(
            "/v1/embeddings", headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "glm-5.2", "input": "x"},
        ).json()["error"]["code"] == "model_modality_mismatch"
        assert client.post(
            "/v1/embeddings", headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": "", "dimensions": 2048},
        ).json()["error"]["code"] == "embedding_input_invalid"
        assert client.post(
            "/v1/embeddings", headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": "x", "dimensions": 3},
        ).json()["error"]["code"] == "embedding_dimensions_invalid"
        assert client.post(
            "/v1/embeddings", headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": "x", "unknown": 1},
        ).json()["error"]["code"] == "embedding_parameter_unsupported"
        with relay.database.connect() as connection:
            connection.execute(
                "UPDATE model_catalog SET capabilities_json=? WHERE alias='doubao-embedding-vision'",
                ('{"embeddings":true,"multimodal":false}',),
            )
        assert client.post(
            "/v1/embeddings/multimodal", headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "doubao-embedding-vision", "input": [{"type": "text", "text": "x"}]},
        ).json()["error"]["code"] == "model_operation_unsupported"

        route = relay.resolve(ApiPrincipal(key_id, "relay_project"), "doubao-embedding-vision")
        speech_route = route.__class__(**{
            **route.__dict__, "provider": "volcengine_speech", "modality": "audio",
            "protocol": "speech_tts", "upstream_model": "seed-tts-2.0",
        })

        async def exercise_errors() -> None:
            relay.transport = httpx.MockTransport(lambda request: (_ for _ in ()).throw(httpx.ConnectError("offline", request=request)))
            with pytest.raises(ApiError) as unreachable:
                await relay._speech_request(speech_route, "/x", {}, request_id="r", resource_id=None)
            assert unreachable.value.code == "provider_unreachable"
            relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, headers={"x-api-status-code": "45000030", "x-api-message": "not granted"}, json={}))
            with pytest.raises(ApiError) as denied:
                await relay._speech_request(speech_route, "/x", {}, request_id="r", resource_id=None)
            assert denied.value.code == "provider_request_failed"
            relay.transport = httpx.MockTransport(
                lambda _: httpx.Response(
                    400, json={"code": 45001116, "message": "text_prompt is required"}
                )
            )
            with pytest.raises(ApiError) as body_denied:
                await relay._speech_request(speech_route, "/x", {}, request_id="r", resource_id=None)
            assert body_denied.value.message == "text_prompt is required"
            relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text="not-json"))
            with pytest.raises(ApiError) as invalid:
                await relay._speech_request(speech_route, "/x", {}, request_id="r", resource_id=None)
            assert invalid.value.code == "provider_response_invalid"

        asyncio.run(exercise_errors())


def test_speech_tts_failure_responses_are_safely_mapped(tmp_path: Path) -> None:
    with relay_client(tmp_path, model_channel_failure_threshold=10) as client:
        key_id, secret, _ = provision(
            client, provider="volcengine_speech", alias="doubao-seed-tts-2.0", upstream_model="ignored"
        )
        client.app.state.model_rate.set_override(
            key_id, "doubao-seed-tts-2.0", "audio", "inference", 20, actor="test-admin"
        )
        relay = client.app.state.provider_relay
        headers = {"Authorization": f"Bearer {secret}"}
        body = {"model": "doubao-seed-tts-2.0", "input": "hello", "voice": "voice"}
        responses = [
            httpx.Response(503, headers={"x-api-message": "busy"}, json={}),
            httpx.Response(200, text="event: audio\ndata: not-json\ndata: []\n"),
            httpx.Response(200, text='data: {"code":45000030,"message":"not granted"}\n'),
            httpx.Response(200, text='data: {"code":0,"data":"%%%"}\n'),
        ]
        expected = [503, 502, 502, 502]
        for upstream, status in zip(responses, expected, strict=True):
            relay.transport = httpx.MockTransport(lambda _, value=upstream: value)
            result = client.post("/v1/audio/speech", headers=headers, json={"safety_identifier": "test-user", **body})
            assert result.status_code == status
        relay.transport = httpx.MockTransport(
            lambda request: (_ for _ in ()).throw(httpx.ConnectError("offline", request=request))
        )
        assert client.post("/v1/audio/speech", headers=headers, json={"safety_identifier": "test-user", **body}).status_code == 502


def test_audio_generation_unknown_duration_and_asr_submit_failure(tmp_path: Path, monkeypatch) -> None:
    from decimal import Decimal
    from app import provider_relay as provider_relay_module

    monkeypatch.setattr(provider_relay_module, "measure_remote_duration", lambda *args, **kwargs: Decimal("1.000"))
    with relay_client(tmp_path) as client:
        create_project(client, "speech-errors")
        key_id, secret = create_key(client, "speech-errors", "key")
        relay = client.app.state.provider_relay
        channel = relay.create_channel(
            project_name="speech-errors", name="speech", provider="volcengine_speech", config={},
            secret="speech-secret-abcdefgh", actor_id="owner",
        )
        configure_test_bindings(relay, "speech-errors", [
            {"model": "doubao-seed-audio-1.0", "channelId": channel["id"], "enabled": True},
            {"model": "doubao-seedasr-2.0", "channelId": channel["id"], "enabled": True},
        ], "admin")
        headers = {"Authorization": f"Bearer {secret}"}
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(
            200, json={"data": {"audio": "YWJj", "original_duration": "unknown"}}
        ))
        generated = client.post(
            "/v1/audio/generations", headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seed-audio-1.0", "prompt": "rain"},
        )
        assert generated.status_code == 200
        assert generated.json()["platform_usage_status"] == "pending"
        assert "usage" not in generated.json()
        with client.app.state.database.connect() as connection:
            assert connection.execute("SELECT audio_seconds FROM inference_usage").fetchone()[0] is None

        relay.transport = httpx.MockTransport(lambda _: httpx.Response(
            500, headers={"x-api-message": "submit failed"}, json={}
        ))
        failed = client.post(
            "/v1/audio/transcriptions", headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seedasr-2.0", "url": "https://cdn.example/fail.mp3", "language": "zh"},
        )
        assert failed.status_code == 500
        with client.app.state.database.connect() as connection:
            task = dict(connection.execute("SELECT * FROM inference_tasks WHERE operation='transcription'").fetchone())
        assert task["status"] == "failed"
        principal = ApiPrincipal(key_id, "speech-errors")
        assert asyncio.run(relay.refresh_transcription(principal, task["id"]))["status"] == "failed"
        route = relay.resolve(principal, "doubao-seed-audio-1.0")
        other, _ = relay._create_task(principal, route, "image", {"model": route.alias}, None)
        with pytest.raises(ApiError) as wrong:
            asyncio.run(relay.refresh_transcription(principal, other["id"]))
        assert wrong.value.code == "transcription_task_not_found"


def test_image_idempotency_prevents_duplicates_and_conflicts(tmp_path: Path) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.url == httpx.URL("https://modeltop.ai/v1/images/generations")
        assert request.headers["authorization"] == "Bearer secret-modeltop-abcdefgh"
        payload = json.loads(request.content)
        assert payload["model"] == "gpt-image-2"
        return httpx.Response(
            200,
            json={
                "created": 1,
                "data": [{"url": "https://cdn.example.com/image.png"}],
                "usage": {"input_tokens": 3, "output_tokens": 7, "total_tokens": 10},
            },
        )

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="modeltop",
            alias="gpt-image-2",
            upstream_model="ignored-model",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}", "Idempotency-Key": "same-image"}
        first = client.post(
            "/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "cat"}
        )
        second = client.post(
            "/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "cat"}
        )
        assert client.post(
            "/v1/images/generations", headers=headers,
            json={"safety_identifier": "other-user", "model": "gpt-image-2", "prompt": "cat"},
        ).status_code == 409
        conflict = client.post(
            "/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "dog"}
        )
        with client.app.state.database.connect() as connection:
            task_count = connection.execute("SELECT COUNT(*) FROM inference_tasks").fetchone()[0]
            usage = connection.execute("SELECT generated_images FROM inference_usage").fetchone()[0]

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_key_conflict"
    assert calls == task_count == usage == 1


def test_maxmodel_images_normalize_openai_response_pass_urls_and_idempotency(tmp_path: Path) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.url == httpx.URL("https://api.maxmodel.com/v1/images/generations")
        assert request.headers["authorization"] == "Bearer secret-maxmodel-abcdefgh"
        payload = json.loads(request.content)
        assert payload == {"model": "gpt-image-2", "prompt": "cat"}
        return httpx.Response(200, json={
            "created": 1,
            "data": [{"url": "https://cdn.example.com/image.png", "revised_prompt": "cat"}],
        })

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client, provider="maxmodel", alias="gpt-image-2", upstream_model="ignored-image-model",
            project_name="maxmodel-image",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}", "Idempotency-Key": "same-maxmodel-image"}
        payload = {"model": "gpt-image-2", "prompt": "cat"}
        first = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload})
        duplicate = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **payload})
        conflict = client.post("/v1/images/generations", headers=headers,
                               json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "dog"})
        with client.app.state.database.connect() as connection:
            task_count = connection.execute("SELECT COUNT(*) FROM inference_tasks").fetchone()[0]
            usage = connection.execute("SELECT generated_images FROM inference_usage").fetchone()[0]

    assert first.status_code == duplicate.status_code == 200
    assert first.json() == duplicate.json()
    assert first.json()["data"][0]["url"] == "https://cdn.example.com/image.png"
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_key_conflict"
    assert calls == task_count == usage == 1


@pytest.mark.parametrize(
    ("body", "expected_code"),
    [
        ({"code": 401, "msg": "invalid MaxModel key", "request_id": "mm-denied"}, "provider_request_failed"),
        ({"code": 200, "msg": "", "data": {"created": 1}}, "provider_response_invalid"),
    ],
)
def test_maxmodel_envelope_errors_are_not_reported_as_success(
    tmp_path: Path, body: dict, expected_code: str
) -> None:
    from app.errors import ApiError
    from app.provider_relay import ProviderRelay

    with pytest.raises(ApiError) as caught:
        ProviderRelay._maxmodel_image_response(httpx.Response(200), body)
    assert caught.value.code == expected_code


def test_maxmodel_image_envelope_error_redacts_credential() -> None:
    from app.errors import ApiError
    from app.provider_relay import ProviderRelay

    with pytest.raises(ApiError) as caught:
        ProviderRelay._maxmodel_image_response(
            httpx.Response(200),
            {"code": 401, "msg": "invalid secret-maxmodel-abcdefgh"},
            secret="secret-maxmodel-abcdefgh",
        )
    assert caught.value.message == "invalid [REDACTED]"


def test_maxmodel_video_submit_poll_passes_url_idempotently_and_keeps_unknown_usage_null(mock_video_grant, tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.host == "api.maxmodel.com"
        assert request.headers["authorization"] == "Bearer secret-maxmodel-abcdefgh"
        if request.method == "POST":
            assert request.url.path == "/v1/video/generations"
            assert json.loads(request.content) == {
                "model": "doubao-seedance-2-0",
                "prompt": "ocean sunrise",
            }
            return httpx.Response(200, json={"task_id": "mm-video-1", "status": "queued"})
        assert request.url.path == "/v1/video/generations/mm-video-1"
        return httpx.Response(200, json={
            "status": "completed",
            "content": {"video_url": "https://result.example.invalid/video.mp4"},
        })

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client, provider="maxmodel", alias="doubao-seedance-2-0", upstream_model="ignored-model"
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {
            "Authorization": f"Bearer {secret}",
            "Idempotency-Key": "maxmodel-video-success-1",
        }
        payload = {"model": "doubao-seedance-2-0", "content": [{"type": "text", "text": "ocean sunrise"}]}
        created = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        replayed = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        finished = client.get(
            f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers
        )
        cancel = client.delete(
            f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers
        )
        with client.app.state.database.connect() as connection:
            row = connection.execute(
                "SELECT status,video_seconds FROM inference_usage WHERE model_alias='doubao-seedance-2-0'"
            ).fetchone()

    assert created.status_code == replayed.status_code == 200
    assert created.json() == replayed.json()
    assert finished.status_code == 200
    assert finished.json()["status"] == "succeeded"
    assert finished.json()["content"]["video_url"] == "https://result.example.invalid/video.mp4"
    assert "result.example.invalid" in finished.text
    assert cancel.status_code == 422
    assert cancel.json()["error"]["code"] == "video_cancel_unsupported"
    assert row["status"] == "succeeded" and row["video_seconds"] is None
    assert [(request.method, request.url.path) for request in requests] == [
        ("POST", "/v1/video/generations"),
        ("GET", "/v1/video/generations/mm-video-1"),
    ]


def test_maxmodel_video_failure_redacts_task_error_and_unknown_submit_is_not_replayed(mock_video_grant, tmp_path: Path) -> None:
    requests: list[httpx.Request] = []
    all_channel_secrets = {"secret-maxmodel-abcdefgh", "second-maxmodel-abcdefgh"}

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "POST":
            if json.loads(request.content)["prompt"] == "failure":
                return httpx.Response(200, json={"task_id": "mm-failed-1", "status": "queued"})
            return httpx.Response(200, json={"status": "queued"})
        request_secret = request.headers["authorization"].removeprefix("Bearer ")
        return httpx.Response(200, json={
            "status": "failed",
            "error": {"code": "provider_failed", "message": f"failed with {request_secret}"},
        })

    with relay_client(tmp_path) as client:
        _, secret, primary = provision(
            client, provider="maxmodel", alias="doubao-seedance-2-0", upstream_model="ignored-model"
        )
        relay = client.app.state.provider_relay
        second = relay.create_channel(
            project_name="relay_project", name="maxmodel-video-secondary", provider="maxmodel",
            config={}, secret="second-maxmodel-abcdefgh", actor_id="owner",
        )
        binding = next(item for item in relay.project_models("relay_project") if item["model"] == "doubao-seedance-2-0")
        relay.set_model_channel_group(
            "relay_project", "doubao-seedance-2-0",
            [{"channelId": primary["id"], "weight": 1}, {"channelId": second["id"], "weight": 1}],
            True, binding["version"], "admin",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}", "Idempotency-Key": "maxmodel-video-failure-1"}
        failed = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user",
            "model": "doubao-seedance-2-0", "content": [{"type": "text", "text": "failure"}],
        })
        failed_task = client.get(
            f"/api/v3/contents/generations/tasks/{failed.json()['id']}", headers=headers
        )
        unknown_headers = {**headers, "Idempotency-Key": "maxmodel-video-unknown-1"}
        unknown_payload = {"model": "doubao-seedance-2-0", "content": [{"type": "text", "text": "unknown"}]}
        unknown_first = client.post("/api/v3/contents/generations/tasks", headers=unknown_headers, json={"safety_identifier": "test-user", **unknown_payload})
        unknown_replay = client.post("/api/v3/contents/generations/tasks", headers=unknown_headers, json={"safety_identifier": "test-user", **unknown_payload})
        with client.app.state.database.connect() as connection:
            error_message = connection.execute(
                "SELECT error_message FROM inference_tasks WHERE upstream_task_id='mm-failed-1'"
            ).fetchone()[0]

    assert failed.status_code == failed_task.status_code == 200
    assert failed_task.json()["status"] == "failed"
    assert all(secret not in failed_task.text for secret in all_channel_secrets)
    assert all(secret not in error_message for secret in all_channel_secrets)
    assert "[REDACTED]" in error_message
    assert unknown_first.status_code == 502
    assert unknown_first.json()["error"]["code"] == "provider_task_id_missing"
    assert unknown_replay.status_code == 200
    assert unknown_replay.json()["id"]
    assert [request.method for request in requests].count("POST") == 2
    assert [request.method for request in requests].count("GET") == 1


def test_maxmodel_requires_project_binding_and_filters_incompatible_operations_before_upstream(tmp_path: Path) -> None:
    upstream_calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        upstream_calls.append(request)
        return httpx.Response(200, json={})

    with relay_client(tmp_path) as client:
        create_project(client, "maxmodel-permission")
        _, secret = create_key(client, "maxmodel-permission", "key")
        relay = client.app.state.provider_relay
        relay.create_channel(
            project_name="maxmodel-permission", name="unbound", provider="maxmodel",
            config={}, secret="unbound-maxmodel-abcdefgh", actor_id="owner",
        )
        video = relay.create_channel(
            project_name="maxmodel-permission", name="video", provider="maxmodel",
            config={}, secret="video-maxmodel-abcdefgh", actor_id="owner",
        )
        relay.set_model_channel_group(
            "maxmodel-permission", "doubao-seedance-2-0",
            [{"channelId": video["id"], "weight": 1}], True, 0, "admin",
        )
        relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        unbound = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user",
            "model": "gpt-4o-mini", "messages": [{"role": "user", "content": "hi"}],
        })
        incompatible = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user",
            "model": "doubao-seedance-2-0", "messages": [{"role": "user", "content": "hi"}],
        })

    assert unbound.status_code == 403
    assert unbound.json()["error"]["code"] == "model_not_allowed"
    assert unbound.json()["error"]["message"] == "当前项目未启用该模型或没有可用渠道"
    assert unbound.json()["error"]["message"] == "当前项目未启用该模型或没有可用渠道"
    assert incompatible.status_code == 422
    assert incompatible.json()["error"]["code"] == "model_modality_mismatch"
    assert upstream_calls == []


@pytest.mark.parametrize(
    ("alias", "upstream_model"),
    [
        ("doubao-seed-2.1-pro", "doubao-seed-2-1-pro-260628"),
        ("doubao-seed-2.1-turbo", "doubao-seed-2-1-turbo-260628"),
        ("doubao-seed-2.0-pro", "doubao-seed-2-0-pro-260215"),
        ("doubao-seed-2.0-lite", "doubao-seed-2-0-lite-260428"),
        ("doubao-seed-2.0-mini", "doubao-seed-2-0-mini-260428"),
    ],
)
def test_all_volcengine_vision_models_forward_multimodal_chat(
    tmp_path: Path, alias: str, upstream_model: str
) -> None:
    forwarded: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        forwarded.append(payload)
        return httpx.Response(
            200,
            headers={"x-request-id": "ark-vision-request"},
            json={
                "id": "chatcmpl-vision",
                "model": payload["model"],
                "choices": [{"message": {"role": "assistant", "content": "一只猫"}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 4, "total_tokens": 24},
            },
        )

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias=alias,
            upstream_model="ignored-model",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        response = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user",
                "model": alias,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": "https://example.com/cat.png"}},
                        {"type": "text", "text": "图片里有什么？"},
                    ],
                }],
            },
        )

    assert response.status_code == 200
    assert response.json()["model"] == alias
    assert forwarded[0]["model"] == upstream_model
    assert forwarded[0]["messages"][0]["content"][0]["type"] == "image_url"


def test_non_vision_text_model_rejects_image_input(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias="deepseek-v4-pro",
            upstream_model="ignored-model",
        )
        response = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user",
                "model": "deepseek-v4-pro",
                "messages": [{
                    "role": "user",
                    "content": [{"type": "image_url", "image_url": {"url": "https://example.com/a.png"}}],
                }],
            },
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "model_image_input_unsupported"


@pytest.mark.parametrize(
    ("alias", "upstream_model", "count", "sequential", "reference_image", "legacy_controls"),
    [
        ("doubao-seedream-5.0-pro", "doubao-seedream-5-0-pro-260628", 1, False, True, False),
        ("doubao-seedream-4.0", "doubao-seedream-4-0-260415", 2, True, True, False),
    ],
)
def test_all_volcengine_image_models_translate_openai_image_requests(
    tmp_path: Path,
    alias: str,
    upstream_model: str,
    count: int,
    sequential: bool,
    reference_image: bool,
    legacy_controls: bool,
) -> None:
    forwarded: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        forwarded.append(payload)
        return httpx.Response(
            200,
            headers={"x-request-id": "ark-image-request"},
            json={
                "model": payload["model"],
                "data": [{"url": f"https://example.com/{index}.png"} for index in range(count)],
                "usage": {"generated_images": count, "output_tokens": 100, "total_tokens": 100},
            },
        )

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias=alias,
            upstream_model="ignored-model",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        request_body = {
            "model": alias,
            "prompt": "将参考图改为水彩风格" if reference_image else "生成水彩风景",
            "n": count,
            "quality": "high",
            "response_format": "url",
        }
        if reference_image:
            request_body["image"] = "https://example.com/reference.png"
        if legacy_controls:
            request_body.update({"seed": 21, "guidance_scale": 5.5})
        response = client.post(
            "/v1/images/generations",
            headers={
                "Authorization": f"Bearer {secret}",
                "Idempotency-Key": f"image-{alias}",
            },
            json={"safety_identifier": "test-user", **request_body},
        )

    assert response.status_code == 200
    assert response.json()["model"] == alias
    assert forwarded[0]["model"] == upstream_model
    if reference_image:
        assert forwarded[0]["image"] == "https://example.com/reference.png"
    else:
        assert "image" not in forwarded[0]
    assert "n" not in forwarded[0]
    assert "quality" not in forwarded[0]
    assert forwarded[0]["stream"] is False
    if sequential:
        assert forwarded[0]["sequential_image_generation"] == "auto"
        assert forwarded[0]["sequential_image_generation_options"] == {"max_images": count}
    else:
        assert "sequential_image_generation" not in forwarded[0]
    if legacy_controls:
        assert forwarded[0]["seed"] == 21
        assert forwarded[0]["guidance_scale"] == 5.5

@pytest.mark.parametrize(
    ("alias", "upstream_model", "image"),
    [
        ("doubao-seedance-2.6", "doubao-seedance-2-6-261215", None),
        ("doubao-seedance-2.6-flash", "doubao-seedance-2-6-flash-261215", None),
        ("doubao-seedance-2.5-flash", "doubao-seedance-2-5-flash-261115", None),
        ("doubao-seedance-2.5", "doubao-seedance-2-5-260628", None),
        ("doubao-seedance-2.0", "doubao-seedance-2-0-260128", None),
        ("doubao-seedance-2.0-fast", "doubao-seedance-2-0-fast-260128", None),
        ("doubao-seedance-2.0-mini", "doubao-seedance-2-0-mini-260615", None),
    ],
)
def test_all_volcengine_video_models_submit_and_refresh(mock_video_grant,
    tmp_path: Path, alias: str, upstream_model: str, image: str | None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from decimal import Decimal

    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *_args, **_kwargs: Decimal("5"))
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.host == "ark.cn-beijing.volces.com"
        assert request.headers["authorization"] == "Bearer secret-volcengine_ark-abcdefgh"
        if request.method == "POST":
            payload = json.loads(request.content)
            assert payload["model"] == upstream_model
            assert len(payload["safety_identifier"]) == 64
            assert payload["content"][0] == {"type": "text", "text": "sunrise over the sea"}
            if image:
                assert payload["content"][1] == {
                    "type": "image_url",
                    "image_url": {"url": image},
                    "role": "first_frame",
                }
            assert payload["duration"] == 5
            return httpx.Response(200, headers={"x-request-id": "ark-submit"}, json={"id": "cgt-test"})
        return httpx.Response(
            200,
            headers={"x-request-id": "ark-query"},
            json={
                "id": "cgt-test",
                "model": upstream_model,
                "status": "succeeded",
                "content": {"video_url": "https://video-result.tos-cn-beijing.volces.com/seedance.mp4"},
                "duration": "5",
                "resolution": "720p",
                "ratio": "16:9",
                "usage": {"completion_tokens": 1200, "total_tokens": 1200},
            },
        )

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias=alias,
            upstream_model="ignored-model",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        payload: dict[str, object] = {
            "model": alias,
            "safety_identifier": "artist_17",
            "content": [{"type": "text", "text": "sunrise over the sea"}],
            "duration": 5,
        }
        if image:
            payload["content"].append({
                "type": "image_url",
                "image_url": {"url": image},
                "role": "first_frame",
            })
        created = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        finished = client.get(
            f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers
        )

    assert created.status_code == 200
    assert set(created.json()) == {"id"}
    assert finished.status_code == 200
    assert finished.json()["status"] == "succeeded"
    assert finished.json()["model"] == alias
    assert finished.json()["content"]["video_url"] == "https://video-result.tos-cn-beijing.volces.com/seedance.mp4"
    assert "video-result.tos-cn-beijing.volces.com" in finished.text
    assert [request.url.path for request in requests] == [
        "/api/v3/contents/generations/tasks",
        "/api/v3/contents/generations/tasks/cgt-test",
    ]


@pytest.mark.parametrize("audio", [False, True, None])
def test_seedance_mini_audio_switch_is_forwarded_without_changing_the_default(mock_video_grant,
    tmp_path: Path, audio: bool | None,
) -> None:
    submitted = []

    def upstream(request: httpx.Request) -> httpx.Response:
        submitted.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "cgt-mini-test"})

    with relay_client(tmp_path) as client:
        alias = "doubao-seedance-2.0-mini"
        _, secret, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored-model")
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        headers = {"Authorization": f"Bearer {secret}", "Idempotency-Key": "mini-audio"}
        path = "/api/v3/contents/generations/tasks"
        payload = {
            "model": alias,
            "safety_identifier": "artist_17",
            "content": [{"type": "text", "text": "sunrise over the sea"}],
            "duration": 4, "resolution": "480p", "ratio": "16:9",
        }
        if audio is not None:
            payload["generate_audio"] = audio
        result = client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload})
        assert result.status_code == 200
        assert client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload}).json() == result.json()
        assert len(submitted) == 1
        assert submitted[0]["model"] == "doubao-seedance-2-0-mini-260615"
        assert len(submitted[0]["safety_identifier"]) == 64
        if audio is None:
            assert "generate_audio" not in submitted[0]
        else:
            assert submitted[0]["generate_audio"] is audio
            changed = client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload, "generate_audio": not audio})
            assert changed.status_code == 409
            assert len(submitted) == 1


def test_seedance_mini_audio_capability_refreshes_for_existing_projects(mock_video_grant, tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        alias = "doubao-seedance-2.0-mini"
        _, secret, _ = provision(client, provider="volcengine_ark", alias=alias, upstream_model="ignored-model")
        db = client.app.state.database
        with db.connect() as connection:
            connection.execute(
                "UPDATE model_catalog SET capabilities_json=json_remove(capabilities_json, '$.generateAudio') WHERE alias=?",
                (alias,),
            )
        db.initialize()
        db.initialize()
        models = client.get("/v1/models", headers={"Authorization": f"Bearer {secret}"}).json()["data"]
        mini = next(model for model in models if model["id"] == alias)
        assert mini["capabilities"]["generateAudio"] is True
        assert mini["capabilities"]["audio"] is True


def test_volcengine_video_advanced_payloads_are_filtered_and_forwarded(mock_video_grant, tmp_path: Path) -> None:
    submitted: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        submitted.append(payload)
        return httpx.Response(200, json={"id": f"cgt-{len(submitted)}"})

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias="doubao-seedance-2.5",
            upstream_model="ignored-model",
        )
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        pro_25 = client.post(
            "/api/v3/contents/generations/tasks",
            headers=headers,
            json={
                "model": "doubao-seedance-2.5",
                "duration": 6,
                "safety_identifier": "userid-7f2a94bc51e8",
                "seed": 42,
                "content": [
                    {"type": "text", "text": "cinematic sunrise"},
                    {
                        "type": "image_url",
                        "image_url": {"url": "asset://asset-example"},
                        "role": "first_frame",
                    },
                ],
                "resolution": "1080p",
                "ratio": "16:9",
                "generate_audio": True,
                "watermark": False,
                "return_last_frame": True,
                "service_tier": "flex",
                "execution_expires_after": 3600,
            },
        )

    assert pro_25.status_code == 200
    mapped_user = submitted[0]["safety_identifier"]
    assert len(mapped_user) == 64
    assert submitted == [
        {
            "model": "doubao-seedance-2-5-260628",
            "safety_identifier": mapped_user,
            "content": [
                {"type": "text", "text": "cinematic sunrise"},
                {
                    "type": "image_url",
                    "image_url": {"url": "asset://asset-example"},
                    "role": "first_frame",
                },
            ],
            "duration": 6,
            "resolution": "1080p",
            "ratio": "16:9",
            "generate_audio": True,
            "watermark": False,
            "return_last_frame": True,
            "service_tier": "flex",
            "execution_expires_after": 3600,
            "seed": 42,
        },
    ]


def test_ark_native_video_contract_is_owned_idempotent_and_cancellable(mock_video_grant, tmp_path: Path, monkeypatch) -> None:
    from decimal import Decimal
    from app import provider_relay as provider_relay_module

    monkeypatch.setattr(provider_relay_module, "measure_remote_duration", lambda *args, **kwargs: Decimal("2.000"))
    monkeypatch.setattr(provider_relay_module, "measure_base64_duration", lambda *args, **kwargs: Decimal("1.000"))
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "POST":
            payload = json.loads(request.content)
            assert payload["model"] == "doubao-seedance-2-5-260628"
            assert payload["task_type"] == "i2v"
            assert payload["content"] == [
                {"type": "text", "text": "RichiDrama native request"},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,AA=="},
                    "role": "reference_image",
                },
                {
                    "type": "video_url",
                    "video_url": {"url": "https://input.example.test/video.mp4"},
                    "role": "reference_video",
                },
                {
                    "type": "audio_url",
                    "audio_url": {"url": "data:audio/wav;base64,AA=="},
                    "role": "reference_audio",
                },
            ]
            return httpx.Response(200, json={"id": "cgt-native"})
        return httpx.Response(204)

    with relay_client(tmp_path) as client:
        key_id, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias="doubao-seedance-2.5",
            upstream_model="ignored-model",
        )
        client.app.state.model_rate.set_override(
            key_id, "doubao-seedance-2.5", "video", "inference", 10, actor="test-admin"
        )
        _, other_secret = create_key(client, "relay_project", "other-key")
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {
            "Authorization": f"Bearer {secret}",
            "Idempotency-Key": "richidrama-video-1",
        }
        payload = {
            "model": "doubao-seedance-2.5",
            "safety_identifier": "artist_17",
            "content": [
                {"type": "text", "text": "RichiDrama native request"},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/png;base64,AA=="},
                    "role": "reference_image",
                },
                {
                    "type": "video_url",
                    "video_url": {"url": "https://input.example.test/video.mp4"},
                    "role": "reference_video",
                },
                {
                    "type": "audio_url",
                    "audio_url": {"url": "data:audio/wav;base64,AA=="},
                    "role": "reference_audio",
                },
            ],
            "task_type": "i2v",
            "duration": 5,
        }
        created = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        replayed = client.post("/api/v3/contents/generations/tasks", headers=headers, json={"safety_identifier": "test-user", **payload})
        forbidden = client.get(
            f"/api/v3/contents/generations/tasks/{created.json()['id']}",
            headers={"Authorization": f"Bearer {other_secret}"},
        )
        cancelled = client.delete(
            f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers
        )
        legacy_fixed = client.post("/api/video/generate", headers=headers, json=payload)
        legacy_openai = client.post("/v1/videos", headers=headers, json=payload)

    assert created.status_code == replayed.status_code == 200
    assert created.json() == replayed.json()
    assert forbidden.status_code == 404
    assert cancelled.status_code == 204
    assert legacy_fixed.status_code == legacy_openai.status_code == 404
    assert [request.method for request in requests] == ["POST", "DELETE"]
    assert [request.url.path for request in requests] == [
        "/api/v3/contents/generations/tasks",
        "/api/v3/contents/generations/tasks/cgt-native",
    ]


def test_volcengine_video_model_capability_validation(mock_video_grant, tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias="doubao-seedance-2.0-fast",
            upstream_model="ignored-model",
        )
        headers = {"Authorization": f"Bearer {secret}"}
        unsupported_resolution = client.post(
            "/api/v3/contents/generations/tasks",
            headers=headers,
            json={
                "model": "doubao-seedance-2.0-fast",
                "safety_identifier": "artist_17",
                "content": [{"type": "text", "text": "x"}],
                "duration": 5,
                "resolution": "1080p",
            },
        )
        assert unsupported_resolution.json()["error"]["code"] == "video_resolution_invalid"
        fixed_camera_20 = client.post(
            "/api/v3/contents/generations/tasks",
            headers=headers,
            json={
                "model": "doubao-seedance-2.0-fast",
                "safety_identifier": "artist_17",
                "content": [{"type": "text", "text": "x"}],
                "duration": 5,
                "camera_fixed": True,
            },
        )
        assert fixed_camera_20.json()["error"]["code"] == "video_camera_unsupported"

        retired = client.post(
            "/api/v3/contents/generations/tasks",
            headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seedance-1.0-pro", "content": [{"type": "text", "text": "x"}]},
        )
        assert retired.status_code == 403
        assert retired.json()["error"]["code"] == "model_not_allowed"


def test_aliyun_video_is_restored_on_ark_compatible_contract(mock_video_grant, tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.host == "workspace-a.cn-beijing.maas.aliyuncs.com"
        assert request.headers["authorization"] == "Bearer secret-aliyun_bailian-abcdefgh"
        if request.method == "POST":
            assert request.headers["x-dashscope-async"] == "enable"
            payload = json.loads(request.content)
            assert payload == {
                "model": "wan3.0-video",
                "input": {
                    "prompt": "ocean sunrise",
                    "media": [{"type": "first_frame", "url": "https://example.com/frame.jpg"}],
                },
                "parameters": {
                    "resolution": "1080P",
                    "ratio": "16:9",
                    "prompt_extend": True,
                    "audio": False,
                    "aigc_watermark": False,
                    "duration": 8,
                },
            }
            return httpx.Response(200, json={"output": {"task_id": "ali-task-1"}})
        assert "x-dashscope-async" not in request.headers
        return httpx.Response(
            200,
            json={
                "output": {
                    "task_status": "SUCCEEDED",
                    "video_url": "https://video-result.aliyuncs.com/ali.mp4",
                    "video_duration": 8,
                },
                "usage": {"duration": 8},
            },
        )

    with relay_client(tmp_path) as client:
        catalog = client.app.state.provider_relay.catalog()
        assert {item["id"] for item in catalog} >= {"wan3.0-video", "minimax-h3"}
        _, secret, _ = provision(
            client,
            provider="aliyun_bailian",
            alias="wan3.0-video",
            upstream_model="ignored-model",
            config={"workspaceId": "workspace-a", "region": "cn-beijing"},
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        assert [model["id"] for model in client.get("/v1/models", headers=headers).json()["data"]] == [
            "wan3.0-video"
        ]
        created = client.post(
            "/api/v3/contents/generations/tasks",
            headers=headers,
            json={"safety_identifier": "test-user",
                "model": "wan3.0-video",
                "content": [
                    {"type": "text", "text": "ocean sunrise"},
                    {
                        "type": "image_url",
                        "image_url": {"url": "https://example.com/frame.jpg"},
                        "role": "first_frame",
                    },
                ],
                "duration": 8,
                "resolution": "1080P",
                "ratio": "16:9",
                "generate_audio": False,
                "watermark": False,
            },
        )
        finished = client.get(
            f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers
        )
        unsupported_cancel = client.delete(
            f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers
        )
        with client.app.state.database.connect() as connection:
            usage_seconds = connection.execute(
                "SELECT video_seconds FROM inference_usage WHERE model_alias='wan3.0-video'"
            ).fetchone()[0]

    assert created.status_code == 200
    assert finished.status_code == 200
    assert finished.json()["status"] == "succeeded"
    assert finished.json()["content"]["video_url"] == "https://video-result.aliyuncs.com/ali.mp4"
    assert "video-result.aliyuncs.com" in finished.text
    assert unsupported_cancel.status_code == 422
    assert unsupported_cancel.json()["error"]["code"] == "video_cancel_unsupported"
    assert usage_seconds == 8
    assert [request.url.path for request in requests] == [
        "/api/v1/services/aigc/video-generation/video-synthesis",
        "/api/v1/tasks/ali-task-1",
    ]


def test_aliyun_qwen_chat_uses_workspace_openai_compatible_path_and_model_id(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = json.loads(request.content)
        assert request.url.host == "workspace-a.cn-beijing.maas.aliyuncs.com"
        assert request.url.path == "/compatible-mode/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer secret-aliyun_bailian-abcdefgh"
        assert "x-dashscope-async" not in request.headers
        assert body["model"] == "qwen3.8-max"
        return httpx.Response(200, json={
            "id": "chatcmpl-ali-qwen",
            "object": "chat.completion",
            "model": body["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "你好"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
        })

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="aliyun_bailian",
            alias="qwen3.8-max",
            upstream_model="must-not-be-used",
            config={"workspaceId": "workspace-a", "region": "cn-beijing"},
        )
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(handler)
        response = client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {secret}"}, json={"safety_identifier": "test-user",
            "model": "qwen3.8-max", "messages": [{"role": "user", "content": "你好"}],
        })

    assert response.status_code == 200
    assert response.json()["model"] == "qwen3.8-max"
    assert response.json()["choices"][0]["message"]["content"] == "你好"
    assert len(requests) == 1


def test_aliyun_responses_and_embedding_use_their_official_compatible_endpoints(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = json.loads(request.content)
        assert request.url.host == "workspace-a.cn-beijing.maas.aliyuncs.com"
        assert request.headers["authorization"] == "Bearer secret-aliyun_bailian-abcdefgh"
        assert "x-dashscope-async" not in request.headers
        if request.url.path.endswith("/responses"):
            assert request.url.path == "/compatible-mode/v1/responses"
            assert body["model"] == "qwen3.7-max"
            return httpx.Response(200, json={
                "id": "resp-ali-qwen", "object": "response", "status": "completed",
                "output": [{"id": "msg-ali", "type": "message", "role": "assistant",
                            "content": [{"type": "output_text", "text": "ok"}]}],
                "usage": {"input_tokens": 2, "output_tokens": 1, "total_tokens": 3},
            })
        assert request.url.path == "/compatible-mode/v1/embeddings"
        assert body["model"] == "text-embedding-v4"
        return httpx.Response(200, json={
            "object": "list", "model": body["model"],
            "data": [{"object": "embedding", "index": 0, "embedding": [0.1, 0.2]}],
            "usage": {"prompt_tokens": 2, "total_tokens": 2},
        })

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="aliyun_bailian",
            alias="qwen3.7-max",
            upstream_model="must-not-be-used",
            config={"workspaceId": "workspace-a", "region": "cn-beijing"},
        )
        relay = client.app.state.provider_relay
        second = relay.create_channel(
            project_name="relay_project", name="aliyun-embedding", provider="aliyun_bailian",
            config={"workspaceId": "workspace-a", "region": "cn-beijing"},
            secret="secret-aliyun_bailian-abcdefgh", actor_id="owner",
        )
        embedding_model = next(item for item in relay.project_models("relay_project") if item["model"] == "text-embedding-v4")
        relay.set_model_channel_group(
            "relay_project", "text-embedding-v4", [{"channelId": second["id"], "weight": 1}],
            True, embedding_model["version"], "admin",
        )
        relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        response = client.post("/v1/responses", headers=headers, json={"safety_identifier": "test-user", "model": "qwen3.7-max", "input": "你好"})
        embedding = client.post("/v1/embeddings", headers=headers, json={"safety_identifier": "test-user", "model": "text-embedding-v4", "input": "你好"})

    assert response.status_code == embedding.status_code == 200
    assert response.json()["model"] == "qwen3.7-max"
    assert embedding.json()["model"] == "text-embedding-v4"
    assert embedding.json()["data"][0]["embedding"] == [0.1, 0.2]
    assert [request.url.path for request in requests] == [
        "/compatible-mode/v1/responses", "/compatible-mode/v1/embeddings",
    ]


def test_aliyun_visual_capability_is_limited_to_verified_models_and_chat(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        payload = json.loads(request.content)
        assert request.url.path == "/compatible-mode/v1/chat/completions"
        assert payload["model"] == "qwen3-vl-plus"
        assert payload["messages"][0]["content"][1] == {
            "type": "image_url", "image_url": {"url": "https://images.example.invalid/cat.jpg"},
        }
        return httpx.Response(200, json={
            "id": "chatcmpl-ali-vision", "object": "chat.completion", "model": payload["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "猫"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
        })

    with relay_client(tmp_path) as client:
        _, secret, channel = provision(
            client, provider="aliyun_bailian", alias="qwen3-vl-plus", upstream_model="ignored",
            config={"workspaceId": "workspace-a", "region": "cn-beijing"},
        )
        relay = client.app.state.provider_relay
        max_model = next(item for item in relay.project_models("relay_project") if item["model"] == "qwen3.7-max")
        relay.set_model_channel_group(
            "relay_project", "qwen3.7-max", [{"channelId": channel["id"], "weight": 1}],
            True, max_model["version"], "admin",
        )
        relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        vision = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user",
            "model": "qwen3-vl-plus",
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": "这是什么"},
                {"type": "image_url", "image_url": {"url": "https://images.example.invalid/cat.jpg"}},
            ]}],
        })
        unsupported_responses = client.post("/v1/responses", headers=headers, json={"safety_identifier": "test-user",
            "model": "qwen3-vl-plus", "input": "hello",
        })
        unsupported_image = client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user",
            "model": "qwen3.7-max",
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": "这是什么"},
                {"type": "image_url", "image_url": {"url": "https://images.example.invalid/cat.jpg"}},
            ]}],
        })

    assert vision.status_code == 200
    assert unsupported_responses.status_code == 422
    assert unsupported_responses.json()["error"]["code"] == "model_operation_unsupported"
    assert unsupported_image.status_code == 422
    assert unsupported_image.json()["error"]["code"] == "model_image_input_unsupported"
    assert len(requests) == 1


def test_aliyun_model_group_rejects_retired_aliases_and_unavailable_region(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, "aliyun-region")
        relay = client.app.state.provider_relay
        aliyun = relay.create_channel(
            project_name="aliyun-region", name="qwen-max-sg", provider="aliyun_bailian",
            config={"workspaceId": "workspace-a", "region": "ap-southeast-1"},
            secret="secret-aliyun_bailian-abcdefgh", actor_id="owner",
        )
        with pytest.raises(ApiError) as region_error:
            relay.set_model_channel_group(
                "aliyun-region", "qwen-max", [{"channelId": aliyun["id"], "weight": 1}], True, 0, "admin",
            )
        assert region_error.value.code == "provider_model_region_unavailable"

        retired = relay.create_channel(
            project_name="aliyun-region", name="ali-retired", provider="aliyun_bailian",
            config={"workspaceId": "workspace-a", "region": "cn-beijing"},
            secret="secret-aliyun_bailian-retired", actor_id="owner",
        )
        with pytest.raises(ApiError) as retired_error:
            relay.set_model_channel_group(
                "aliyun-region", "qwen-turbo", [{"channelId": retired["id"], "weight": 1}], True, 0, "admin",
            )
        assert retired_error.value.code == "model_provider_mismatch"
        with pytest.raises(ApiError) as endpoint_error:
            relay._validate_provider_config(
                "aliyun_bailian", {"workspaceId": "workspace-a", "region": "cn-beijing", "baseUrl": "https://example.com"},
            )
        assert endpoint_error.value.code == "provider_config_field_forbidden"


def test_response_only_model_rejects_chat_and_stream_before_upstream(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        payload = json.loads(request.content)
        return httpx.Response(
            200,
            headers={"x-request-id": "translation-request"},
            json={"id": "resp-translation", "model": payload["model"], "output": []},
        )

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="volcengine_ark",
            alias="doubao-seed-translation",
            upstream_model="ignored-model",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        chat = client.post(
            "/v1/chat/completions",
            headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seed-translation", "messages": []},
        )
        streamed = client.post(
            "/v1/responses",
            headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seed-translation", "input": [], "stream": True},
        )
        response = client.post(
            "/v1/responses",
            headers=headers,
            json={"safety_identifier": "test-user", "model": "doubao-seed-translation", "input": [], "stream": False},
        )

    assert chat.status_code == 422
    assert chat.json()["error"]["code"] == "model_operation_unsupported"
    assert streamed.status_code == 422
    assert streamed.json()["error"]["code"] == "model_stream_unsupported"
    assert response.status_code == 200
    assert response.json()["model"] == "doubao-seed-translation"
    assert len(requests) == 1


def test_minimax_video_is_restored_on_ark_compatible_contract(mock_video_grant, tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.host == "api.minimax.cn"
        if request.method == "POST":
            payload = json.loads(request.content)
            assert payload == {
                "model": "MiniMax-H3",
                "content": [{"type": "text", "text": "camera move"}],
                "resolution": "768P",
                "ratio": "adaptive",
                "duration": 6,
                "seed": 12,
            }
            return httpx.Response(200, json={"task_id": "mini-task-1"})
        return httpx.Response(
            200,
            json={
                "task": {
                    "status": "succeeded",
                    "content": {"url": "https://video.example.com/minimax.mp4"},
                    "usage": {"output_seconds": 6},
                    "duration": 6,
                    "resolution": "768P",
                    "ratio": "adaptive",
                }
            },
        )

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(
            client,
            provider="minimax",
            alias="minimax-h3",
            upstream_model="ignored-model",
        )
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {"Authorization": f"Bearer {secret}"}
        created = client.post(
            "/api/v3/contents/generations/tasks",
            headers=headers,
            json={"safety_identifier": "test-user",
                "model": "minimax-h3",
                "content": [{"type": "text", "text": "camera move"}],
                "duration": 6,
                "seed": 12,
            },
        )
        finished = client.get(
            f"/api/v3/contents/generations/tasks/{created.json()['id']}", headers=headers
        )

    assert created.status_code == 200
    assert finished.status_code == 200
    assert finished.json()["model"] == "minimax-h3"
    assert finished.json()["status"] == "succeeded"
    assert finished.json()["content"]["video_url"] == "https://video.example.com/minimax.mp4"
    assert "platform_media_status" not in finished.json()
    assert finished.json()["platform_usage_status"] == "pending"
    assert "video.example.com" in finished.text
    assert [request.url.path for request in requests] == [
        "/v2/video_generation",
        "/v2/query/video_generation/mini-task-1",
    ]


def test_channel_delete_protection_and_business_admin_cannot_manage_secrets(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, _, channel = provision(
            client,
            provider="volcengine_ark",
            alias="glm-5.2",
            upstream_model="ignored-model",
        )
        with pytest.raises(ApiError) as in_use:
            client.app.state.provider_relay.delete_channel(channel["id"])
        assert in_use.value.code == "provider_channel_in_use"

        forbidden = client.post(
            "/api/internal/provider/channels",
            headers=ADMIN_HEADERS,
            json={
                "projectName": "relay_project",
                "name": "forbidden",
                "provider": "volcengine_ark",
                "config": {},
                "secret": "must-not-be-stored",
                "currentPassword": "Test-admin-password!2026",
                "totpCode": "123456",
            },
        )
        rename_forbidden = client.put(
            f"/api/internal/provider/channels/{channel['id']}/name",
            headers=ADMIN_HEADERS,
            json={"name": "forbidden-rename"},
        )
        with client.app.state.database.connect() as connection:
            dump = " ".join(connection.iterdump())

    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "super_admin_required"
    assert rename_forbidden.status_code == 403
    assert rename_forbidden.json()["error"]["code"] == "super_admin_required"
    assert "must-not-be-stored" not in dump


def test_schema_migration_is_idempotent_and_catalog_has_no_default_bindings(tmp_path: Path) -> None:
    path = tmp_path / "migration.db"
    app = create_app(build_settings(path))
    with TestClient(app):
        pass
    with app.state.database.connect() as connection:
        connection.execute(
            "INSERT INTO model_catalog "
            "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json) "
            "VALUES ('glm-5.3','GLM 5.3','volcengine_ark','text','openai_text','legacy-glm','{}')"
        )
        connection.execute(
            "INSERT INTO model_catalog "
            "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json) "
            "VALUES ('wan3.0','Wan 3.0','aliyun_bailian','video','async_video','legacy-wan','{}')"
        )
        connection.execute(
            "INSERT INTO model_catalog "
            "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json) "
            "VALUES ('seedance-1.0-lite-t2v','Retired Lite','volcengine_ark','video',"
            "'async_video','retired-lite','{}')"
        )
        connection.execute(
            "INSERT INTO model_catalog "
            "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json) "
            "VALUES ('seedance-1.5-pro','Unavailable 1.5 Pro','volcengine_ark','video',"
            "'async_video','doubao-seedance-1-5-pro-251215','{}')"
        )
        connection.executemany(
            "INSERT INTO model_catalog "
            "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json) "
            "VALUES (?,?,?,?,?,?,?)",
            [
                ("seedream-3.0-t2i", "Seedream 3.0 T2I", "volcengine_ark", "image", "openai_image", "retired", "{}"),
                ("seededit-3.0-i2i", "SeedEdit 3.0 I2I", "volcengine_ark", "image", "openai_image", "retired", "{}"),
                ("doubao-seed-1.8", "Doubao Seed 1.8", "volcengine_ark", "text", "openai_text", "retired", "{}"),
                ("doubao-seed-1.6-vision", "Doubao Seed 1.6 Vision", "volcengine_ark", "text", "openai_text", "retired", "{}"),
                ("doubao-seed-code", "Doubao Seed Code", "volcengine_ark", "text", "openai_text", "retired", "{}"),
                ("qwen3-32b", "Qwen3 32B", "volcengine_ark", "text", "openai_text", "unavailable", "{}"),
                ("qwen3-14b", "Qwen3 14B", "volcengine_ark", "text", "openai_text", "unavailable", "{}"),
                ("qwen3-8b", "Qwen3 8B", "volcengine_ark", "text", "openai_text", "unavailable", "{}"),
                ("qwen3-0.6b", "Qwen3 0.6B", "volcengine_ark", "text", "openai_text", "unavailable", "{}"),
            ],
        )
    app.state.database.initialize()
    with app.state.database.connect() as connection:
        aliases = [
            row[0]
            for row in connection.execute(
                "SELECT alias FROM model_catalog WHERE enabled=1 ORDER BY alias"
            )
        ]
        retired_status = dict(connection.execute(
            "SELECT alias,enabled FROM model_catalog WHERE alias IN ("
            "'seedance-1.0-lite-t2v','seedance-1.5-pro','seedream-3.0-t2i','seededit-3.0-i2i',"
            "'doubao-seed-1.8','doubao-seed-1.6-vision')"
        ))
        removed_count = connection.execute(
            "SELECT COUNT(*) FROM model_catalog WHERE alias IN ("
            "'doubao-seed-code','qwen3-32b','qwen3-14b','qwen3-8b','qwen3-0.6b')"
        ).fetchone()[0]
        bindings = connection.execute("SELECT COUNT(*) FROM project_model_bindings").fetchone()[0]
        permissions = connection.execute("SELECT COUNT(*) FROM api_key_model_permissions").fetchone()[0]

    linkcredit_only = {
        "gemini-3.1-pro": "Engine-1-2", "gemini-4-hydrogen": "Engine-1-10",
        "gpt-6-sol": "Engine-2-1", "gpt-6-luna": "Engine-2-2",
        "gpt-6.1-terra": "Engine-2-8", "gpt-6.2-astra": "Engine-2-9",
        "gpt-6.2-sol": "Engine-2-10", "gpt-6.3-astra": "Engine-9-1",
    }
    expected_existing_aliases = [
        *linkcredit_only,
        "coze-2.2-turbo",
        "deepseek-v4.1-flash", "deepseek-v4.1-flash-1017", "deepseek-v4.1-flash-1214",
        "deepseek-v4-pro", "glm-5.2",
        "gpt-image-2", "minimax-h3", "doubao-seedream-5.0-pro",
        "doubao-seedream-4.0", "doubao-seedream-5.5", "doubao-seedream-5.0-flash",
        "doubao-seed-2.1-pro", "doubao-seed-2.1-turbo", "doubao-seed-2.0-pro", "doubao-seed-2.0-lite",
        "doubao-seed-2.0-mini", "doubao-seed-evolving", "doubao-seed-character",
        "doubao-seed-translation",
        "doubao-seedance-2.6", "doubao-seedance-2.6-flash", "doubao-seedance-2.5-flash",
        "doubao-seedance-2.5", "doubao-seedance-2.0", "doubao-seedance-2.0-fast", "doubao-seedance-2.0-mini",
        "dreamina-seedance-2.5", "dreamina-seedance-2.0", "dreamina-seedance-2.0-fast", "dreamina-seedance-2.0-mini",
        "gpt-image-2.5-flare", "gpt-image-2.5-sunburst",
        "dola-seedream-5.0-pro", "dola-seedream-5.0-lite", "dola-seedream-5.0-flash",
        "wan3.0-video", "doubao-embedding-vision", "doubao-seed-tts-2.0",
        "doubao-seedasr-2.0", "doubao-seed-audio-1.0", "doubao-seed-audio-1.5",
        "vega-1.0-lite",
        "vega-image-1.0-lite", "vega-image-1.0-flash", "vega-image-1.0-pro",
    ]
    assert aliases == sorted(set(expected_existing_aliases) | set(MAXMODEL_MANUFACTURERS))
    assert len(set(aliases) & set(MAXMODEL_MANUFACTURERS)) == 113
    with app.state.database.connect() as connection:
        upstream_models = dict(
            connection.execute(
                "SELECT alias,upstream_model FROM model_catalog WHERE enabled=1"
            )
        )
        seedream_capabilities = {
            row["alias"]: json.loads(row["capabilities_json"])
            for row in connection.execute(
                "SELECT alias,capabilities_json FROM model_catalog "
                "WHERE alias LIKE 'doubao-seedream-%' AND enabled=1"
            )
        }
    expected_upstream_models = {
        "coze-2.2-turbo": "coze-2-2-turbo-261215",
        "deepseek-v4.1-flash": "deepseek-v4-1-flash-261017",
        "deepseek-v4.1-flash-1017": "deepseek-v4-1-flash-261017",
        "deepseek-v4.1-flash-1214": "deepseek-v4-1-flash-261214",
        "deepseek-v4-pro": "deepseek-v4-pro-ga-260813",
        "glm-5.2": "glm-5-2-260617",
        "gpt-image-2": "gpt-image-2",
        "minimax-h3": "MiniMax-H3",
        "doubao-seedream-5.0-pro": "doubao-seedream-5-0-pro-260628",
        "doubao-seedream-4.0": "doubao-seedream-4-0-260415",
        "doubao-seedream-5.5": "doubao-seedream-5-5-261028",
        "doubao-seedream-5.0-flash": "doubao-seedream-5-0-flash-260915",
        "doubao-seed-2.1-pro": "doubao-seed-2-1-pro-260628",
        "doubao-seed-2.1-turbo": "doubao-seed-2-1-turbo-260628",
        "doubao-seed-2.0-pro": "doubao-seed-2-0-pro-260215",
        "doubao-seed-2.0-lite": "doubao-seed-2-0-lite-260428",
        "doubao-seed-2.0-mini": "doubao-seed-2-0-mini-260428",
        "doubao-seed-evolving": "doubao-seed-evolving",
        "doubao-seed-character": "doubao-seed-character-260628",
        "doubao-seed-translation": "doubao-seed-translation-250915",
        "doubao-seedance-2.6": "doubao-seedance-2-6-261215",
        "doubao-seedance-2.6-flash": "doubao-seedance-2-6-flash-261215",
        "doubao-seedance-2.5-flash": "doubao-seedance-2-5-flash-261115",
        "doubao-seedance-2.5": "doubao-seedance-2-5-260628",
        "doubao-seedance-2.0": "doubao-seedance-2-0-260128",
        "doubao-seedance-2.0-fast": "doubao-seedance-2-0-fast-260128",
        "doubao-seedance-2.0-mini": "doubao-seedance-2-0-mini-260615",
        "dreamina-seedance-2.5": "dreamina-seedance-2-5-260628",
        "dreamina-seedance-2.0": "dreamina-seedance-2-0-260128",
        "dreamina-seedance-2.0-fast": "dreamina-seedance-2-0-fast-260128",
        "dreamina-seedance-2.0-mini": "dreamina-seedance-2-0-mini-260615",
        "gpt-image-2.5-flare": "gpt-image-2.5-flare",
        "gpt-image-2.5-sunburst": "gpt-image-2.5-sunburst",
        "dola-seedream-5.0-pro": "dola-seedream-5-0-pro-260628",
        "dola-seedream-5.0-flash": "dola-seedream-5-0-flash-260915",
        "dola-seedream-5.0-lite": "seedream-5-0-lite-260128",
        "wan3.0-video": "wan3.0-video",
        "doubao-embedding-vision": "doubao-embedding-vision-251215",
        "doubao-seed-tts-2.0": "seed-tts-2.0",
        "doubao-seedasr-2.0": "volc.seedasr.auc",
        "doubao-seed-audio-1.0": "seed-audio-1.0",
        "doubao-seed-audio-1.5": "doubao-seed-audio-1-5-261128",
        "vega-1.0-lite": "wand-vega-video-1.0-lite",
        "vega-image-1.0-lite": "wand-vega-image-lite",
        "vega-image-1.0-flash": "wand-vega-image-flash",
        "vega-image-1.0-pro": "wand-vega-image-pro",
    }
    expected_upstream_models.update({
        alias: alias for alias in MAXMODEL_MANUFACTURERS if alias not in expected_upstream_models
    })
    expected_upstream_models.update(linkcredit_only)
    assert upstream_models == expected_upstream_models
    assert seedream_capabilities
    assert all(
        capabilities.get("maxInputImageBytes") == 10 * 1024 * 1024
        for alias, capabilities in seedream_capabilities.items()
        if alias not in MAXMODEL_MANUFACTURERS
    )
    assert bindings == permissions == 0
    assert removed_count == 0
    assert retired_status == {
        "seedance-1.0-lite-t2v": 0,
        "seedance-1.5-pro": 0,
        "seedream-3.0-t2i": 0,
        "seededit-3.0-i2i": 0,
        "doubao-seed-1.8": 0,
        "doubao-seed-1.6-vision": 0,
    }


def test_doubao_alias_migration_rewrites_configuration_and_rejects_old_alias(mock_video_grant, tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        key_id, secret, channel = provision(
            client,
            provider="volcengine_ark",
            alias="doubao-seedance-2.0",
            upstream_model="doubao-seedance-2-0-260128",
        )
        database = client.app.state.database
        with database.connect() as connection:
            connection.execute(
                "INSERT INTO model_catalog "
                "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json) "
                "SELECT 'seedance-2.0',display_name,provider,modality,protocol,upstream_model,capabilities_json "
                "FROM model_catalog WHERE alias='doubao-seedance-2.0'"
            )
            connection.execute(
                "UPDATE project_model_bindings SET model_alias='seedance-2.0' "
                "WHERE project_name='relay_project' AND model_alias='doubao-seedance-2.0'"
            )
            connection.execute(
                "INSERT INTO api_key_model_permissions(api_key_id,model_alias,enabled) VALUES (?,?,1)",
                (key_id, "seedance-2.0"),
            )
            connection.execute(
                "INSERT INTO billing_model_rates"
                "(id,model_alias,metric,resolution,effective_month,unit_size,unit_price_micros,created_by) "
                "VALUES ('legacy-rate','seedance-2.0','video_second','720p','2026-09',1,1000,'test')"
            )

        database.initialize()
        database.initialize()

        with database.connect() as connection:
            assert connection.execute(
                "SELECT 1 FROM model_catalog WHERE alias='seedance-2.0'"
            ).fetchone() is None
            assert connection.execute(
                "SELECT model_alias FROM project_model_bindings WHERE project_name='relay_project'"
            ).fetchone()[0] == "doubao-seedance-2.0"
            assert connection.execute(
                "SELECT model_alias FROM api_key_model_permissions WHERE api_key_id=?", (key_id,)
            ).fetchone()[0] == "doubao-seedance-2.0"
            assert connection.execute(
                "SELECT model_alias FROM billing_model_rates WHERE id='legacy-rate'"
            ).fetchone()[0] == "doubao-seedance-2.0"

        rejected = client.post(
            "/api/v3/contents/generations/tasks",
            headers={"Authorization": f"Bearer {secret}"},
            json={"safety_identifier": "test-user", "model": "seedance-2.0", "content": [{"type": "text", "text": "x"}]},
        )
        assert rejected.status_code == 403, rejected.text
        assert rejected.json()["error"]["code"] == "model_not_allowed"
        assert channel["provider"] == "volcengine_ark"


def test_super_admin_channel_creation_requires_reauth_totp_and_audit_redacts_secret(tmp_path: Path) -> None:
    password = "Initial-provider-owner!2026"
    changed_password = "Changed-provider-owner!2026"
    with relay_client(tmp_path) as client:
        client.app.state.database.create_project("secure_project", "Secure Project", "")
        _, initial = client.app.state.admin_auth.create_initial_super_admin(
            "provider-owner", "Provider Owner", password=password
        )
        assert initial == password
        login = client.post(
            "/api/internal/auth/login",
            json={"username": "provider-owner", "password": password},
        ).json()
        changed = client.post(
            "/api/internal/auth/change-password",
            headers={"X-CSRF-Token": login["csrfToken"]},
            json={"currentPassword": password, "newPassword": changed_password},
        )
        assert changed.status_code == 200
        login = client.post(
            "/api/internal/auth/login",
            json={"username": "provider-owner", "password": changed_password},
        ).json()
        setup = client.post(
            "/api/internal/auth/totp/setup",
            headers={"X-CSRF-Token": login["csrfToken"]},
        ).json()
        now = int(time.time())
        client.app.state.admin_auth.clock = lambda: now
        confirmed = client.post(
            "/api/internal/auth/totp/confirm",
            headers={"X-CSRF-Token": login["csrfToken"]},
            json={"code": pyotp.TOTP(setup["secret"]).at(now)},
        )
        assert confirmed.status_code == 200
        client.app.state.admin_auth.clock = lambda: now + 30
        secret = "super-sensitive-provider-secret"
        created = client.post(
            "/api/internal/provider/channels",
            headers={"X-CSRF-Token": login["csrfToken"]},
            json={
                "projectName": "secure_project",
                "name": "secure-ark",
                "provider": "volcengine_ark",
                "config": {},
                "secret": secret,
                "currentPassword": changed_password,
                "totpCode": pyotp.TOTP(setup["secret"]).at(now + 30),
            },
        )
        with client.app.state.database.connect() as connection:
            audit = dict(
                connection.execute(
                    "SELECT actor,action,after_json FROM admin_audit_logs "
                    "WHERE action='provider.channel.create' ORDER BY id DESC LIMIT 1"
                ).fetchone()
            )
            dump = " ".join(connection.iterdump())

    assert created.status_code == 201, created.text
    assert created.json()["channel"]["secretHint"] == "sup****cret"
    assert created.json()["channel"]["config"] == {"projectName": "secure_project"}
    assert audit["actor"] == "provider-owner"
    assert secret not in audit["after_json"]
    assert secret not in dump


def test_catalog_separates_model_manufacturer_from_channel_adapter(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        catalog = {model["id"]: model for model in client.app.state.provider_relay.catalog()}
        assert catalog["deepseek-v4.1-flash"]["manufacturer"] == "deepseek"
        assert catalog["deepseek-v4.1-flash"]["provider"] == "volcengine_ark"
        assert catalog["glm-5.2"]["manufacturer"] == "zhipu"
        assert catalog["dreamina-seedance-2.5"]["manufacturer"] == "bytedance"
        assert catalog["dreamina-seedance-2.5"]["providers"] == ["byteplus_modelark"]
        assert catalog["gpt-image-2"]["manufacturer"] == "openai"
        assert catalog["vega-1.0-lite"]["manufacturer"] == "tencent"
        assert catalog["glm-5.2"]["upstreamModel"] == "glm-5-2-260617"
        assert catalog["glm-5.2"]["capabilities"]["chat"] is True


def test_legacy_binding_migrates_to_channel_group_once(tmp_path: Path) -> None:
    path = tmp_path / "channel-group-migration.db"
    db = Database(path)
    db.initialize()
    with db.connect() as connection:
        connection.execute("DROP TABLE project_model_channels")
        connection.execute("DROP TABLE project_model_bindings")
        connection.execute("CREATE TABLE project_model_bindings (project_name TEXT NOT NULL, model_alias TEXT NOT NULL, channel_id TEXT NOT NULL, upstream_model TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, updated_by TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(project_name,model_alias), FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE CASCADE, FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT, FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT)")
        connection.execute("INSERT INTO projects(name,display_name) VALUES ('p','Project')")
        connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('c','p','Channel','volcengine_ark')")
        connection.execute("INSERT INTO project_model_bindings(project_name,model_alias,channel_id,upstream_model,enabled) VALUES ('p','glm-5.2','c','glm-5-2-260617',1)")
        connection.execute("INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name) VALUES ('k','Key','prefix','hash','p')")
        connection.execute("INSERT INTO provider_credentials(id,channel_id,secret_ciphertext,secret_hint) VALUES ('cred','c','encrypted','****')")
        connection.execute("INSERT INTO inference_tasks(id,api_key_id,project_name,model_alias,channel_id,credential_id,upstream_model,operation,status,request_hash,created_at) VALUES ('t','k','p','glm-5.2','c','cred','glm-5-2-260617','video','succeeded','hash',1)")
        connection.execute("INSERT INTO inference_usage(id,request_id,task_id,api_key_id,project_name,model_alias,channel_id,status) VALUES ('u','r','t','k','p','glm-5.2','c','succeeded')")
        connection.execute("INSERT INTO billing_statements(id,statement_number,project_name,billing_month,status,total_micros) VALUES ('b','statement','p','2026-01','confirmed',42)")
        connection.execute("DELETE FROM app_migrations WHERE id='project-model-channel-groups-v1'")
    db.initialize()
    with db.connect() as connection:
        assert tuple(connection.execute("SELECT channel_id,credential_id,upstream_model FROM inference_tasks WHERE id='t'").fetchone()) == ('c','cred','glm-5-2-260617')
        assert connection.execute("SELECT channel_id FROM inference_usage WHERE id='u'").fetchone()[0] == 'c'
        assert connection.execute("SELECT total_micros FROM billing_statements WHERE id='b'").fetchone()[0] == 42
        row = connection.execute("SELECT channel_id,weight FROM project_model_channels WHERE project_name='p' AND model_alias='glm-5.2'").fetchone()
        assert tuple(row) == ('c', 1)
        connection.execute("UPDATE project_model_channels SET weight=37 WHERE project_name='p' AND model_alias='glm-5.2'")
    db.initialize()
    with db.connect() as connection:
        assert connection.execute("SELECT weight FROM project_model_channels WHERE project_name='p' AND model_alias='glm-5.2'").fetchone()[0] == 37
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_channel_group_migration_failure_rolls_back_marker_and_rows(tmp_path: Path) -> None:
    db = Database(tmp_path / 'migration-rollback.db')
    db.initialize()
    with db.connect() as connection:
        connection.execute("DROP TABLE project_model_channels")
        connection.execute("DROP TABLE project_model_bindings")
        connection.execute("CREATE TABLE project_model_bindings (project_name TEXT NOT NULL, model_alias TEXT NOT NULL, channel_id TEXT NOT NULL, upstream_model TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, updated_by TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(project_name,model_alias), FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE CASCADE, FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT, FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT)")
        connection.execute("CREATE TABLE project_model_channels (project_name TEXT NOT NULL,model_alias TEXT NOT NULL,channel_id TEXT NOT NULL,weight INTEGER NOT NULL DEFAULT 1,PRIMARY KEY(project_name,model_alias,channel_id),FOREIGN KEY(project_name,model_alias) REFERENCES project_model_bindings(project_name,model_alias))")
        connection.execute("INSERT INTO projects(name,display_name) VALUES ('p','Project')")
        connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('c','p','Channel','volcengine_ark')")
        connection.execute("INSERT INTO project_model_bindings(project_name,model_alias,channel_id,upstream_model) VALUES ('p','glm-5.2','c','glm-5-2-260617')")
        connection.execute("CREATE TRIGGER fail_group_migration BEFORE INSERT ON project_model_channels BEGIN SELECT RAISE(ABORT, 'forced migration failure'); END")
        connection.execute("DELETE FROM app_migrations WHERE id='project-model-channel-groups-v1'")
    with pytest.raises(sqlite3.IntegrityError):
        db.initialize()
    with db.connect() as connection:
        assert connection.execute("SELECT 1 FROM app_migrations WHERE id='project-model-channel-groups-v1'").fetchone() is None
        assert connection.execute("SELECT COUNT(*) FROM project_model_channels").fetchone()[0] == 0
        assert connection.execute("SELECT channel_id FROM project_model_bindings WHERE project_name='p'").fetchone()[0] == 'c'
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_channel_group_update_is_atomic_project_scoped_and_versioned(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, 'group-a')
        create_project(client, 'group-b')
        relay = client.app.state.provider_relay
        def channel(project, name):
            return relay.create_channel(project_name=project, name=name, provider='volcengine_ark', config={}, secret='secret-abcdefgh', actor_id='owner')['id']
        first, second, foreign = channel('group-a', 'first'), channel('group-a', 'second'), channel('group-b', 'foreign')
        members = [{'channelId': first, 'weight': 70, 'primary': True}, {'channelId': second, 'weight': 30, 'primary': False}]
        result = relay.set_model_channel_group('group-a', 'glm-5.2', members, True, 0, 'admin')
        assert result['version'] == 1
        assert [(m['channelId'], m['weight']) for m in result['channels']] == [(first, 70), (second, 30)]
        with pytest.raises(ApiError) as stale:
            relay.set_model_channel_group('group-a', 'glm-5.2', members, True, 0, 'admin')
        assert stale.value.status_code == 409
        with pytest.raises(ApiError):
            relay.set_model_channel_group('group-a', 'glm-5.2', [{'channelId': foreign, 'weight': 1, 'primary': True}], True, 1, 'admin')
        with pytest.raises(ApiError):
            relay.set_project_models('group-a', [], 'admin')
        with pytest.raises(ApiError):
            relay.delete_channel(second)
        for invalid in (
            [members[0], members[0]],
            [{'channelId': first, 'weight': 0, 'primary': True}],
        ):
            with pytest.raises(ApiError):
                relay.set_model_channel_group('group-a', 'glm-5.2', invalid, True, 1, 'admin')
        current = next(m for m in relay.project_models('group-a') if m['model'] == 'glm-5.2')
        assert current['version'] == 1
        assert len(current['channels']) == 2


def test_deepseek_v41_group_accepts_two_official_channel_instances_and_ark(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, 'deepseek-group')
        relay = client.app.state.provider_relay
        first = relay.create_channel(project_name='deepseek-group', name='DeepSeek official A', provider='deepseek', config={}, secret='deepseek-key-one-abcdefgh', actor_id='owner')
        second = relay.create_channel(project_name='deepseek-group', name='DeepSeek official B', provider='deepseek', config={}, secret='deepseek-key-two-abcdefgh', actor_id='owner')
        ark = relay.create_channel(project_name='deepseek-group', name='Volcengine Ark', provider='volcengine_ark', config={}, secret='ark-key-three-abcdefgh', actor_id='owner')
        members = [
            {'channelId': first['id'], 'weight': 40, 'primary': True},
            {'channelId': second['id'], 'weight': 30, 'primary': False},
            {'channelId': ark['id'], 'weight': 30, 'primary': False},
        ]
        result = relay.set_model_channel_group('deepseek-group', 'deepseek-v4.1-flash', members, True, 0, 'admin')
        assert [(entry['provider'], entry['channelId']) for entry in result['channels']] == [
            ('deepseek', first['id']), ('deepseek', second['id']), ('volcengine_ark', ark['id']),
        ]
        with pytest.raises(ApiError) as duplicate:
            relay.set_model_channel_group('deepseek-group', 'deepseek-v4.1-flash', [members[0], members[0]], True, 1, 'admin')
        assert duplicate.value.code == 'model_binding_invalid'


def test_channel_group_api_rejects_stale_and_invalid_updates(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        create_project(client, 'api-group')
        relay = client.app.state.provider_relay
        channel = relay.create_channel(project_name='api-group', name='ark', provider='volcengine_ark', config={}, secret='secret-abcdefgh', actor_id='owner')
        url = '/api/internal/project/api-group/models/glm-5.2/channels'
        payload = {'version': 0, 'enabled': True, 'channels': [{'channelId': channel['id'], 'weight': 5}]}
        response = client.put(url, headers=ADMIN_HEADERS, json=payload)
        assert response.status_code == 200
        assert response.json()['model']['channels'][0]['weight'] == 5
        assert client.put(url, headers=ADMIN_HEADERS, json=payload).status_code == 409
        payload['version'] = 1
        for legacy in ({'primary': True}, {'isPrimary': True}, {'is_primary': True}):
            obsolete = {**payload, 'channels': [{**payload['channels'][0], **legacy}]}
            rejected = client.put(url, headers=ADMIN_HEADERS, json=obsolete)
            assert rejected.status_code == 409
            assert rejected.json()['error']['code'] == 'channel_group_update_required'
        old_write = client.put('/api/internal/project/api-group/models', headers=ADMIN_HEADERS,
                               json={'bindings': [{'model': 'glm-5.2', 'channelId': channel['id'], 'enabled': True}]})
        assert old_write.status_code == 409
        current = next(item for item in relay.project_models('api-group') if item['model'] == 'glm-5.2')
        assert current['version'] == 1 and current['channels'][0]['weight'] == 5
        payload['channels'][0]['weight'] = 0
        assert client.put(url, headers=ADMIN_HEADERS, json=payload).status_code == 422


def test_available_group_member_controls_discovery_and_routing(mock_video_grant, tmp_path: Path) -> None:
    from app.security import ApiPrincipal
    with relay_client(tmp_path) as client:
        key_id, key, first = provision(client, provider='byteplus_modelark', alias='dreamina-seedance-2.5', upstream_model='ignored')
        relay = client.app.state.provider_relay
        second = relay.create_channel(project_name='relay_project', name='second-byteplus', provider='byteplus_modelark', config={}, secret='secret-byteplus_modelark-abcdefgh', actor_id='owner')
        relay.set_model_channel_group('relay_project', 'dreamina-seedance-2.5', [{'channelId': first['id'], 'weight': 3}, {'channelId': second['id'], 'weight': 1}], True, 1, 'admin')
        principal = ApiPrincipal(key_id, 'relay_project')
        relay.routing_random = lambda: 0.0
        assert relay.resolve(principal, 'dreamina-seedance-2.5').channel_id == min(first['id'], second['id'])
        relay.set_channel_status(second['id'], False)
        assert any(m['id'] == 'dreamina-seedance-2.5' for m in client.get('/v1/models', headers={'Authorization': f'Bearer {key}'}).json()['data'])
        assert relay.resolve(principal, 'dreamina-seedance-2.5').channel_id == first['id']
        relay.set_channel_status(first['id'], False)
        with pytest.raises(ApiError) as error:
            relay.resolve(principal, 'dreamina-seedance-2.5')
        assert error.value.code == 'model_not_allowed'
