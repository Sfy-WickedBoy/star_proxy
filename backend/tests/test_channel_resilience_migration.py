import sqlite3

import pytest
import httpx

from app.database import Database
from test_provider_relay import provision, relay_client


def test_health_table_is_created_on_upgrade_and_initialization_is_repeatable(tmp_path):
    database = Database(tmp_path / "legacy.db")
    database.initialize()
    with database.connect() as connection:
        connection.execute("DROP TABLE channel_health")
        connection.execute("INSERT INTO projects(name,display_name) VALUES ('legacy','Legacy')")
        before_rates = connection.execute("SELECT COUNT(*) FROM billing_model_rates").fetchone()[0]
    database.initialize()
    database.initialize()
    with database.connect() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(channel_health)")}
        assert {"project_name", "model_alias", "channel_id", "failure_count", "state", "generation"} <= columns
        assert connection.execute("SELECT name FROM projects WHERE name='legacy'").fetchone()[0] == "legacy"
        assert connection.execute("SELECT COUNT(*) FROM billing_model_rates").fetchone()[0] == before_rates
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_health_state_insert_rolls_back_with_transaction(tmp_path):
    database = Database(tmp_path / "transaction.db")
    database.initialize()
    with pytest.raises(sqlite3.IntegrityError):
        with database.connect() as connection:
            connection.execute("INSERT INTO channel_health(project_name,model_alias,channel_id,state) VALUES ('missing','missing','missing','invalid')")
    with database.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM channel_health").fetchone()[0] == 0


def test_upgrade_retains_existing_task_usage_and_billing(tmp_path):
    with relay_client(tmp_path) as client:
        key_id, key, _ = provision(client, provider="modeltop", alias="gpt-image-2", upstream_model="ignored")
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"data": [{"b64_json": "aGVsbG8="}]}))
        response = client.post("/v1/images/generations", headers={"Authorization": "Bearer " + key, "Idempotency-Key": "migration"}, json={"safety_identifier": "test-user", "model": "gpt-image-2", "prompt": "cup"})
        assert response.status_code == 200
        with relay.database.connect() as connection:
            connection.execute("INSERT INTO billing_usage_items(id,source_type,source_id,api_key_id,project_name,model_alias,usage_month,billing_month,occurred_at,status) VALUES ('billing-old','relay','old',?,'relay_project','gpt-image-2','2026-01','2026-01','2026-01-01','pending')", (key_id,))
            before = {table: [tuple(row) for row in connection.execute(f"SELECT * FROM {table}")] for table in ("inference_tasks", "inference_usage", "billing_usage_items")}
            connection.execute("DROP TABLE channel_health")
        relay.database.initialize()
        relay.database.initialize()
        with relay.database.connect() as connection:
            for table, rows in before.items():
                assert [tuple(row) for row in connection.execute(f"SELECT * FROM {table}")] == rows
