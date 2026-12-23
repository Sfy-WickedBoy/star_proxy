import sqlite3
import json
from pathlib import Path

import httpx
import pytest
from app.database import Database
from app.provider_relay import ProviderRelay
from test_provider_relay import provision, relay_client


def test_legacy_metrics_upgrade_preserves_rows_and_is_repeatable(tmp_path: Path) -> None:
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE provider_request_metrics (
                id TEXT PRIMARY KEY, api_key_id TEXT NOT NULL, project_name TEXT NOT NULL,
                model_alias TEXT NOT NULL, channel_id TEXT NOT NULL, channel_name TEXT NOT NULL,
                provider TEXT NOT NULL, operation TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('succeeded','failed','unknown')),
                duration_ms INTEGER NOT NULL CHECK(duration_ms >= 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO provider_request_metrics
                (id,api_key_id,project_name,model_alias,channel_id,channel_name,provider,operation,status,duration_ms)
            VALUES ('old','key','project','model','channel','name','provider','chat','succeeded',123);
        """)
    database = Database(path)
    database.initialize()
    database.initialize()
    with database.connect() as connection:
        row = connection.execute("SELECT duration_ms,response_mode,score_duration_ms FROM provider_request_metrics WHERE id='old'").fetchone()
        assert tuple(row) == (123, None, None)
        indexes = {item["name"] for item in connection.execute("PRAGMA index_list(provider_request_metrics)")}
        assert "idx_provider_metrics_score_profile" in indexes


def test_stream_first_text_excludes_metadata_and_tools() -> None:
    has_text = ProviderRelay._stream_event_has_text
    assert not has_text("chat", {"choices": [{"delta": {"role": "assistant", "content": ""}}]})
    assert not has_text("chat", {"choices": [{"delta": {"tool_calls": [{"function": {"arguments": "x"}}]}}]})
    assert has_text("chat", {"choices": [{"delta": {"reasoning_content": "思考"}}]})
    assert has_text("chat", {"choices": [{"delta": {"content": "你好"}}]})
    assert not has_text("responses", {"type": "response.function_call_arguments.delta", "delta": "text"})
    assert has_text("responses", {"type": "response.output_text.delta", "delta": "text"})
    assert has_text("responses", {"type": "response.reasoning_summary_text.delta", "delta": "text"})


def test_incomplete_metric_migration_can_resume(tmp_path: Path) -> None:
    path = tmp_path / "interrupted.db"
    database = Database(path)
    database.initialize()
    with database.connect() as connection:
        connection.execute("INSERT INTO projects(name,display_name) VALUES ('project','示例项目')")
        connection.execute("INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name) VALUES ('key','示例密钥','prefix','hash','project')")
        connection.execute("DROP INDEX idx_provider_metrics_score_profile")
        connection.execute("ALTER TABLE provider_request_metrics DROP COLUMN score_duration_ms")
        connection.execute(
            "INSERT INTO provider_request_metrics "
            "(id,api_key_id,project_name,model_alias,channel_id,channel_name,provider,operation,status,duration_ms,response_mode) "
            "VALUES ('partial','key','project','model','channel','name','provider','chat','succeeded',42,'sync')"
        )
    database.initialize()
    with database.connect() as connection:
        row = connection.execute("SELECT duration_ms,response_mode,score_duration_ms FROM provider_request_metrics WHERE id='partial'").fetchone()
        assert tuple(row) == (42, "sync", None)
        assert "idx_provider_metrics_score_profile" in {
            item["name"] for item in connection.execute("PRAGMA index_list(provider_request_metrics)")
        }


def test_failed_metric_migration_can_be_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "failed.db"
    database = Database(path)
    database.initialize()
    with database.connect() as connection:
        connection.execute("INSERT INTO projects(name,display_name) VALUES ('project','示例项目')")
        connection.execute("INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name) VALUES ('key','示例密钥','prefix','hash','project')")
        connection.execute("DROP INDEX idx_provider_metrics_score_profile")
        connection.execute("DROP INDEX idx_provider_metrics_score_profile_v2")
        connection.execute("ALTER TABLE provider_request_metrics DROP COLUMN response_mode")
        connection.execute("ALTER TABLE provider_request_metrics DROP COLUMN score_duration_ms")
        connection.execute("INSERT INTO provider_request_metrics "
                           "(id,api_key_id,project_name,model_alias,channel_id,channel_name,provider,operation,status,duration_ms) "
                           "VALUES ('old','key','project','model','channel','name','provider','chat','succeeded',42)")
    connect = sqlite3.connect

    class FailedConnection(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql.startswith("ALTER TABLE provider_request_metrics ADD COLUMN score_duration_ms"):
                raise sqlite3.OperationalError("simulated migration interruption")
            return super().execute(sql, *args)

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", lambda *args, **kwargs: connect(*args, **kwargs, factory=FailedConnection))
        with pytest.raises(sqlite3.OperationalError, match="simulated migration interruption"):
            database.initialize()
    database.initialize()
    with database.connect() as connection:
        assert tuple(connection.execute("SELECT duration_ms,response_mode,score_duration_ms FROM provider_request_metrics WHERE id='old'").fetchone()) == (42, None, None)
        assert connection.execute("SELECT display_name FROM projects WHERE name='project'").fetchone()[0] == "示例项目"
        assert connection.execute("SELECT project_name FROM api_keys WHERE id='key'").fetchone()[0] == "project"


def test_stream_metric_tracks_first_text_and_preserves_full_duration(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        relay = client.app.state.provider_relay
        events = [
            {"choices": [{"index": 0, "delta": {"role": "assistant"}}]},
            {"choices": [{"index": 0, "delta": {"content": "hello"}}]},
        ]
        body = "".join("data: " + json.dumps(event) + "\n\n" for event in events) + "data: [DONE]\n\n"
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "messages": [], "stream": True})
        assert response.status_code == 200 and "[DONE]" in response.text and "hello" in response.text
        with relay.database.connect() as connection:
            metric = connection.execute("SELECT status,duration_ms,response_mode,score_duration_ms FROM provider_request_metrics").fetchone()
        assert metric["status"] == "succeeded"
        assert metric["response_mode"] == "stream"
        assert 0 <= metric["score_duration_ms"] <= metric["duration_ms"]


def test_responses_stream_and_empty_chat_keep_separate_latency(tmp_path: Path) -> None:
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        relay = client.app.state.provider_relay
        events = [
            {"type": "response.output_item.added", "output_index": 0, "item": {"type": "message", "role": "assistant", "content": []}},
            {"type": "response.content_part.added", "output_index": 0, "content_index": 0, "part": {"type": "output_text", "text": ""}},
            {"type": "response.output_text.delta", "output_index": 0, "content_index": 0, "delta": "你好"},
            {"type": "response.completed", "response": {"id": "response"}},
        ]
        def respond(request):
            if request.url.path.endswith("/responses"):
                return httpx.Response(200, text="".join("data: " + json.dumps(event) + "\n\n" for event in events))
            return httpx.Response(200, text=': heartbeat\n\ndata: {"choices":[{"index":0,"delta":{"role":"assistant"}}]}\n\ndata: [DONE]\n\n')
        relay.transport = httpx.MockTransport(respond)
        headers = {"Authorization": "Bearer " + key}
        response = client.post("/v1/responses", headers=headers, json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "input": "hello", "stream": True})
        assert response.status_code == 200 and "response.output_text.delta" in response.text and "你好" in response.text
        assert client.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "messages": [], "stream": True}).status_code == 200
        with relay.database.connect() as connection:
            rows = {row["operation"]: row for row in connection.execute("SELECT operation,response_mode,duration_ms,score_duration_ms FROM provider_request_metrics")}
        assert rows["responses"]["response_mode"] == "stream"
        assert 0 <= rows["responses"]["score_duration_ms"] <= rows["responses"]["duration_ms"]
        assert rows["chat"]["score_duration_ms"] is None


@pytest.mark.parametrize("event", [
    {"choices": [{"index": 0, "delta": {"content": ""}}]},
    {"choices": [{"index": 0, "delta": {"tool_calls": [{"index": 0, "type": "function", "function": {"name": "lookup", "arguments": "{}"}}]}}]},
])
def test_empty_and_tool_only_streams_have_unknown_first_text(tmp_path: Path, event: dict) -> None:
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider="deepseek", alias="deepseek-v4-pro", upstream_model="ignored")
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda _: httpx.Response(200, text="data: " + json.dumps(event) + "\n\ndata: [DONE]\n\n"))
        response = client.post("/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                               json={"safety_identifier": "test-user", "model": "deepseek-v4-pro", "messages": [], "stream": True})
        assert response.status_code == 200 and "[DONE]" in response.text
        with relay.database.connect() as connection:
            metric = connection.execute("SELECT status,response_mode,score_duration_ms FROM provider_request_metrics").fetchone()
        assert tuple(metric) == ("succeeded", "stream", None)


@pytest.mark.parametrize("sync", [False, True])
def test_vega_image_records_client_response_profile(tmp_path: Path, sync: bool) -> None:
    from test_vega_image_vl import _configured_tokenhub_client

    with _configured_tokenhub_client(tmp_path, "profile_image", timeout=1) as (client, key, relay):
        def respond(request):
            if request.method == "POST":
                return httpx.Response(200, json={"task_id": "profile-task"})
            return httpx.Response(200, json={"status": "completed", "data": [{"url": "https://aigc-image.cos.myqcloud.com/generated.png"}]})

        relay.transport = httpx.MockTransport(respond)
        endpoint = "/v1/images/generations" if sync else "/v1/images/tasks"
        response = client.post(endpoint, headers={"Authorization": "Bearer " + key, "Idempotency-Key": "image-profile"},
                               json={"safety_identifier": "test-user", "model": "vega-image-1.0-lite", "prompt": "lake"})
        assert response.status_code == 200, response.text
        with relay.database.connect() as connection:
            row = connection.execute("SELECT status,response_mode,score_status,score_duration_ms FROM provider_request_metrics WHERE operation='image'").fetchone()
        assert row["status"] == "succeeded"
        assert row["response_mode"] == ("sync" if sync else "async_submit")
        assert row["score_status"] == ("succeeded" if sync else None)
        assert row["score_duration_ms"] is not None


@pytest.mark.parametrize(("result", "expected_score"), [("failed", "failed"), ("in_progress", "unknown")])
def test_sync_image_submit_success_is_not_final_success(tmp_path: Path, result: str, expected_score: str) -> None:
    from test_vega_image_vl import _configured_tokenhub_client

    with _configured_tokenhub_client(tmp_path, "profile_pending", timeout=0.001) as (client, key, relay):
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(
            200, json={"task_id": "image-task"} if request.method == "POST" else {"status": result},
        ))
        response = client.post("/v1/images/generations", headers={"Authorization": "Bearer " + key, "Idempotency-Key": "image-profile"},
                               json={"safety_identifier": "test-user", "model": "vega-image-1.0-lite", "prompt": "lake"})
        assert response.status_code == (502 if result == "failed" else 504)
        with relay.database.connect() as connection:
            row = connection.execute("SELECT status,response_mode,score_status,score_duration_ms FROM provider_request_metrics WHERE operation='image'").fetchone()
        assert row["status"] == "succeeded" and row["response_mode"] == "sync"
        assert row["score_status"] == expected_score
        assert (row["score_duration_ms"] is None) is (expected_score == "unknown")
