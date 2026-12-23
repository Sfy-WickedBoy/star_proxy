from __future__ import annotations

import csv
import io
import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

import httpx
import pytest

from app.routers.internal import _csv_safe
from test_provider_relay import provision, relay_client
from app.main import create_app

from conftest import ADMIN_HEADERS, create_key, create_project


def _authorization(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}", "User-Agent": "relay-log-test/1.0"}


def test_known_key_requests_are_logged_with_redacted_details(
    tmp_path: Path, settings_factory
) -> None:
    app = create_app(settings_factory(tmp_path / "call-logs.db"))
    with TestClient(app) as client:
        create_project(client)
        key_id, secret = create_key(client)

        successful = client.get(
            "/api/auth/me?api_key=query-secret&signature=query-signature",
            headers=_authorization(secret),
        )
        rejected = client.post(
            "/v1/images/generations",
            headers={**_authorization(secret), "Idempotency-Key": "private-idempotency-value"},
            json={"safety_identifier": "test-user",
                "model": "gpt-image-2",
                "prompt": "完整长提示词" * 1500,
                "api_key": "nested-secret",
                "image_data": "base64-media-secret",
                "url": "https://cdn.example.com/input.png?token=signed-secret",
                "blob": "A" * 256,
                "note": f"Bearer {secret}",
            },
        )
        listed = client.get(
            "/api/internal/call-logs",
            headers=ADMIN_HEADERS,
            params={"apiKeyId": key_id, "limit": 20},
        )
        filtered = client.get(
            "/api/internal/call-logs",
            headers=ADMIN_HEADERS,
            params={
                "projectName": "drama_prod",
                "apiKeyId": key_id,
                "search": "images/generations",
                "model": "gpt-image",
                "success": "false",
                "from": "2000-01-01T00:00:00Z",
                "to": "2100-01-01T00:00:00Z",
            },
        )

    assert successful.status_code == 200
    assert rejected.status_code == 422
    assert listed.status_code == 200
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    items = listed.json()["items"]
    assert len(items) == 2

    image_log = next(item for item in items if item["path"] == "/v1/images/generations")
    assert image_log["apiKeyId"] == key_id
    assert image_log["projectName"] == "drama_prod"
    assert image_log["method"] == "POST"
    assert image_log["routeTemplate"] == "/v1/images/generations"
    assert image_log["modelAlias"] == "gpt-image-2"
    assert image_log["isModelCall"] is True
    assert image_log["success"] is False
    assert image_log["statusCode"] == 422
    assert image_log["errorCode"] == "route_override_forbidden"
    assert image_log["requestParams"]["idempotencyKey"] == "[PRESENT]"
    request_body = image_log["requestParams"]["body"]
    assert request_body == {"model": "gpt-image-2"}

    auth_log = next(item for item in items if item["path"] == "/api/auth/me")
    assert auth_log["success"] is True
    assert auth_log["requestParams"]["hasQuery"] is True
    assert "query" not in auth_log["requestParams"]
    assert auth_log["userAgent"] == "other"
    assert auth_log["requestId"]
    assert auth_log["subject"] == "key:" + key_id and auth_log["keyGeneration"] == 1

    serialized = json.dumps(items, ensure_ascii=False)
    for private_value in (
        secret,
        "完整长提示词",
        "input.png",
        "A" * 256,
        "query-secret",
        "query-signature",
        "nested-secret",
        "base64-media-secret",
        "signed-secret",
        "private-idempotency-value",
    ):
        assert private_value not in serialized


@pytest.mark.parametrize("stream", [True, False])
def test_json_and_stream_logs_never_capture_body(tmp_path, stream) -> None:
    output = "private-output" * 20000

    def handler(request):
        if stream:
            body = 'data: ' + json.dumps({"choices": [{"delta": {"content": output}}]}) + '\n\ndata: [DONE]\n\n'
            return httpx.Response(200, content=body.encode())
        return httpx.Response(200, json={
            "id": "upstream", "model": "ep-private", "choices": [{"message": {"content": output}}],
        })

    with relay_client(tmp_path) as client:
        key, credential, _ = provision(client, provider="volcengine_ark",
                                       alias="deepseek-v4.1-flash", upstream_model="ep-private")
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        result = client.post("/v1/chat/completions", headers=_authorization(credential), json={"safety_identifier": "test-user",
            "model": "deepseek-v4.1-flash", "stream": stream,
            "messages": [{"role": "user", "content": "private-prompt" * 5000}],
        })
        assert result.status_code == 200 and output in result.text
        with client.app.state.database.connect() as db:
            log = dict(db.execute("SELECT * FROM request_logs WHERE api_key_id=? AND log_type='http'", (key,)).fetchone())
        assert log["success"] == 1 and log["single_turn"] == 1
        assert log["response_bytes"] == len(result.content)
        assert log["request_id"] == result.headers["x-request-id"]
        if stream:
            summary = json.loads(log["response_summary_json"])
            assert summary["stream"] and summary["streamCompleted"]
        stored = json.dumps(log)
        assert len(stored) < 2000
        assert all(value not in stored for value in ("private-output", "private-prompt", credential, "ep-private"))


def test_admin_can_export_selected_key_recent_logs_as_safe_csv(
    tmp_path: Path, settings_factory
) -> None:
    app = create_app(settings_factory(tmp_path / "export.db"))
    with TestClient(app) as client:
        create_project(client)
        key_id, secret = create_key(client)
        assert client.get(
            "/api/auth/me",
            headers={**_authorization(secret), "User-Agent": "=2+2"},
        ).status_code == 200
        exported = client.get(
            "/api/internal/call-logs/export.csv",
            headers=ADMIN_HEADERS,
            params={"apiKeyId": key_id},
        )
        missing = client.get(
            "/api/internal/call-logs/export.csv",
            headers=ADMIN_HEADERS,
            params={"apiKeyId": "missing-key"},
        )

    assert exported.status_code == 200
    assert "api-call-logs-" in exported.headers["content-disposition"]
    assert exported.headers["cache-control"] == "no-store"
    assert exported.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
    assert len(rows) == 1
    assert rows[0]["项目"] == "drama_prod"
    assert rows[0]["接口"] == "/api/auth/me"
    assert rows[0]["成功"] == "1"
    assert rows[0]["客户端类型"] == "other"
    assert rows[0]["Key ID"] == key_id
    for dangerous in ("=2+2", "+1", "-4", "@formula", " \t=cmd", "\r=1", "\n=2"):
        assert _csv_safe(dangerous).startswith("'")
    assert secret not in exported.text

    assert missing.status_code == 404


def test_disabled_known_key_failure_is_logged_but_unknown_key_is_not(
    tmp_path: Path, settings_factory
) -> None:
    app = create_app(settings_factory(tmp_path / "disabled-key.db"))
    with TestClient(app) as client:
        create_project(client)
        key_id, secret = create_key(client)
        missing_route = client.get("/api/not-a-real-route", headers=_authorization(secret))
        client.put(
            "/api/internal/apikey/disable",
            headers=ADMIN_HEADERS,
            json={"keyId": key_id},
        )

        disabled = client.get("/api/auth/me", headers=_authorization(secret))
        unknown = client.get("/api/auth/me", headers=_authorization("vap_live_unknown"))
        listed = client.get("/api/internal/call-logs", headers=ADMIN_HEADERS)

    assert missing_route.status_code == 404
    assert disabled.status_code == 401
    assert unknown.status_code == 401
    assert listed.status_code == 200
    assert listed.json()["total"] == 2
    item = next(entry for entry in listed.json()["items"] if entry["statusCode"] == 401)
    assert item["apiKeyId"] == key_id
    assert item["success"] is False
    assert item["errorCode"] == "invalid_api_key"
    route_item = next(entry for entry in listed.json()["items"] if entry["statusCode"] == 404)
    assert route_item["path"] == "[unmatched]"
    assert route_item["errorMessage"] == "Not Found"


def test_key_and_project_deletion_preserve_call_log_identity(
    tmp_path: Path, settings_factory
) -> None:
    app = create_app(settings_factory(tmp_path / "delete-history.db"))
    with TestClient(app) as client:
        create_project(client)
        key_id, secret = create_key(client)
        assert client.get("/api/auth/me", headers=_authorization(secret)).status_code == 200
        client.put(
            "/api/internal/apikey/disable",
            headers=ADMIN_HEADERS,
            json={"keyId": key_id},
        )
        deleted_key = client.request(
            "DELETE",
            "/api/internal/apikey/delete",
            headers=ADMIN_HEADERS,
            json={"keyId": key_id},
        )
        deleted_project = client.request(
            "DELETE",
            "/api/internal/project/delete",
            headers=ADMIN_HEADERS,
            json={"name": "drama_prod"},
        )
        logs = client.get("/api/internal/call-logs", headers=ADMIN_HEADERS).json()

    assert deleted_key.status_code == 200
    assert deleted_project.status_code == 409
    assert deleted_project.json()["error"]["code"] == "project_has_call_history"
    assert logs["total"] == 1
    assert logs["items"][0]["apiKeyName"] == "production"


def test_overview_uses_all_time_totals_and_real_usage(
    tmp_path: Path, settings_factory
) -> None:
    app = create_app(settings_factory(tmp_path / "overview.db"))
    with TestClient(app) as client:
        create_project(client)
        key_id, secret = create_key(client)
        assert client.get("/api/auth/me", headers=_authorization(secret)).status_code == 200
        assert client.get("/api/auth/me", headers=_authorization(secret)).status_code == 200
        with app.state.database.connect() as connection:
            connection.execute(
                "INSERT INTO provider_channels(id,project_name,name,provider) VALUES (?,?,?,?)",
                ("channel-test", "drama_prod", "测试渠道", "volcengine_ark"),
            )
            connection.execute(
                "INSERT INTO inference_usage(id,request_id,api_key_id,project_name,model_alias,"
                "channel_id,status,input_tokens,output_tokens,total_tokens) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    "usage-http-log-test",
                    "usage-request",
                    key_id,
                    "drama_prod",
                    "glm-5.2",
                    "channel-test",
                    "succeeded",
                    120,
                    30,
                    150,
                ),
            )
            connection.execute(
                "INSERT INTO video_usage(api_key_id,project_name,task_id,model,total_tokens) "
                "VALUES (?,?,?,?,?)",
                (key_id, "drama_prod", "video-task", "seedance", 9),
            )

        overview = client.get("/api/internal/overview", headers=ADMIN_HEADERS)

    assert overview.status_code == 200
    stats = overview.json()["stats"]
    assert stats["requestsTotal"] == 2
    assert stats["errorsTotal"] == 0
    assert stats["modelCalls"] == 2
    assert stats["tokenUsage"] == 159
    assert "requests24h" not in stats
    assert len(overview.json()["recent"]) == 2
    assert overview.json()["recent"][0]["apiKeyName"] == "production"


def test_legacy_request_log_schema_is_upgraded_idempotently(tmp_path: Path) -> None:
    database_path = tmp_path / "legacy.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            PRAGMA foreign_keys=OFF;
            CREATE TABLE request_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                api_key_id TEXT NOT NULL,
                project_name TEXT NOT NULL,
                action TEXT NOT NULL,
                status_code INTEGER NOT NULL,
                duration_ms INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO request_logs(api_key_id,project_name,action,status_code,duration_ms)
            VALUES ('legacy-key','legacy-project','ListAssets',503,15);
            """
        )

    from app.database import Database

    database = Database(database_path)
    database.initialize()
    database.initialize()
    with database.connect() as connection:
        row = connection.execute(
            "SELECT log_type,success,request_params_json,response_summary_json "
            "FROM request_logs WHERE id=1"
        ).fetchone()

    assert dict(row) == {
        "log_type": "http_legacy",
        "success": 0,
        "request_params_json": "{}",
        "response_summary_json": "{}",
    }


def test_retention_prunes_details_but_keeps_all_time_counters(tmp_path: Path) -> None:
    from app.database import Database

    database = Database(tmp_path / "retention.db")
    database.initialize()
    database.log_api_call(
        request_id="old-request",
        api_key_id="old-key",
        project_name="old-project",
        method="GET",
        path="/api/auth/me",
        route_template="/api/auth/me",
        action="current_session",
        model_alias=None,
        request_params_json="{}",
        status_code=500,
        success=False,
        response_summary_json="{}",
        error_code="old_error",
        error_message="old error",
        duration_ms=1,
        response_bytes=0,
        source_ip=None,
        user_agent=None,
        is_model_call=False,
    )
    database.log_api_call(
        request_id="old-request",
        api_key_id="old-key",
        project_name="old-project",
        method="GET",
        path="/api/auth/me",
        route_template="/api/auth/me",
        action="current_session",
        model_alias=None,
        request_params_json="{}",
        status_code=500,
        success=False,
        response_summary_json="{}",
        error_code="old_error",
        error_message="old error",
        duration_ms=1,
        response_bytes=0,
        source_ip=None,
        user_agent=None,
        is_model_call=False,
    )
    with database.connect() as connection:
        connection.execute(
            "UPDATE request_logs SET created_at='2000-01-01 00:00:00' WHERE request_id='old-request'"
        )

    database.initialize()
    with database.connect() as connection:
        detail_count = connection.execute("SELECT COUNT(*) FROM request_logs").fetchone()[0]

    stats = database.overview()["stats"]
    assert detail_count == 0
    assert stats["requestsTotal"] == 1
    assert stats["errorsTotal"] == 1
