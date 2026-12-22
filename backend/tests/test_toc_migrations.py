import sqlite3
from pathlib import Path

import pytest

from app.database import Database


def create_legacy_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            """
            CREATE TABLE projects (
                name TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE api_keys (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                key_prefix TEXT NOT NULL,
                key_hash TEXT NOT NULL UNIQUE,
                project_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_used_at TEXT
            );
            INSERT INTO projects(name, display_name) VALUES ('legacy-project', 'Legacy');
            INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,status)
            VALUES ('legacy-key','Legacy key','vap_live_old','legacy-hash','legacy-project','active');
            """
        )
        connection.commit()
    finally:
        connection.close()


def test_fresh_database_creates_toc_tables_constraints_and_immutable_ledger(tmp_path: Path) -> None:
    database = Database(tmp_path / "fresh.db")
    database.initialize()
    database.initialize()

    with database.connect() as connection:
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        key_columns = {row["name"] for row in connection.execute("PRAGMA table_info(api_keys)")}
        reservation_columns = {row["name"] for row in connection.execute("PRAGMA table_info(toc_usage_reservations)")}
        assert {
            "toc_accounts",
            "toc_sessions",
            "toc_email_tokens",
            "toc_auth_login_limits",
            "toc_wallet_accounts",
            "toc_wallet_ledger",
            "toc_usage_reservations",
            "toc_wallet_freezes",
        } <= tables
        assert "toc_account_id" in key_columns
        assert "review_reason" in reservation_columns

        connection.execute(
            "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status) "
            "VALUES ('acct-1','one@example.com','one@example.com','hash','active')"
        )
        connection.execute(
            "INSERT INTO toc_wallet_accounts(account_id,available_micro) VALUES ('acct-1',1000000)"
        )
        connection.execute(
            "INSERT INTO toc_wallet_ledger("
            "id,account_id,entry_type,amount_micro,available_delta_micro,reserved_delta_micro,"
            "source_type,source_id,reason) "
            "VALUES ('ledger-1','acct-1','grant',1000000,1000000,0,'admin_grant','grant-1','test')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO toc_wallet_ledger("
                "id,account_id,entry_type,amount_micro,available_delta_micro,reserved_delta_micro,"
                "source_type,source_id) "
                "VALUES ('ledger-2','acct-1','grant',1000000,1000000,0,'admin_grant','grant-1')"
            )
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute("UPDATE toc_wallet_ledger SET reason='changed' WHERE id='ledger-1'")
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute("DELETE FROM toc_wallet_ledger WHERE id='ledger-1'")


def test_legacy_database_upgrade_is_idempotent_and_preserves_unowned_keys(tmp_path: Path) -> None:
    path = tmp_path / "legacy.db"
    create_legacy_database(path)
    database = Database(path)

    database.initialize()
    database.initialize()

    with database.connect() as connection:
        account_id = connection.execute(
            "SELECT toc_account_id FROM api_keys WHERE id='legacy-key'"
        ).fetchone()["toc_account_id"]
        key = connection.execute(
            "SELECT project_name,key_hash,status FROM api_keys WHERE id='legacy-key'"
        ).fetchone()
        project = connection.execute(
            "SELECT display_name FROM projects WHERE name='legacy-project'"
        ).fetchone()
        migration_tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert [row["name"] for row in connection.execute("PRAGMA index_info(idx_inference_usage_key_created)")] == [
            "api_key_id", "created_at",
        ]

    assert account_id is None
    assert dict(key) == {
        "project_name": "legacy-project",
        "key_hash": "legacy-hash",
        "status": "active",
    }
    assert project["display_name"] == "Legacy"
    assert "toc_wallet_ledger" in migration_tables


def test_legacy_email_tokens_gain_issue_time_and_attempt_count_without_data_loss(tmp_path: Path) -> None:
    path = tmp_path / "legacy-email-tokens.db"
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            """
            CREATE TABLE toc_accounts (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                email_normalized TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending_email',
                email_verified_at TEXT,
                disabled_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE toc_email_tokens (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                purpose TEXT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                consumed_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(account_id) REFERENCES toc_accounts(id) ON DELETE CASCADE
            );
            INSERT INTO toc_accounts(id,email,email_normalized,password_hash)
            VALUES ('legacy-account','legacy@example.com','legacy@example.com','hash');
            INSERT INTO toc_email_tokens(id,account_id,purpose,token_hash,expires_at)
            VALUES ('legacy-token','legacy-account','verify_email','legacy-digest','9999999999');
            """
        )
        connection.commit()
    finally:
        connection.close()

    database = Database(path)
    database.initialize()
    database.initialize()

    with database.connect() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(toc_email_tokens)")}
        token = connection.execute(
            "SELECT id,token_hash,attempt_count,issued_at FROM toc_email_tokens WHERE id='legacy-token'"
        ).fetchone()

    assert {"issued_at", "attempt_count"} <= columns
    assert token["id"] == "legacy-token"
    assert token["token_hash"] == "legacy-digest"
    assert token["attempt_count"] == 0
    assert token["issued_at"] > 0


def test_wallet_and_reservation_constraints_prevent_invalid_references(tmp_path: Path) -> None:
    database = Database(tmp_path / "constraints.db")
    database.initialize()
    database.create_project("toc", "ToC", "")
    database.create_api_key("key-1", "Key", "vap_live_test", "hash-1", "toc")

    with database.connect() as connection:
        connection.execute(
            "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status) "
            "VALUES ('acct-1','one@example.com','one@example.com','hash','active')"
        )
        connection.execute("UPDATE api_keys SET toc_account_id='acct-1' WHERE id='key-1'")
        connection.execute(
            "INSERT INTO toc_wallet_accounts(account_id,available_micro,reserved_micro) "
            "VALUES ('acct-1',100,0)"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO toc_wallet_accounts(account_id,available_micro) VALUES ('missing',10)"
            )
        connection.execute(
            "INSERT INTO toc_usage_reservations("
            "id,account_id,api_key_id,source_request_id,model_alias,operation,pricing_snapshot_json,"
            "reserved_micro,status) VALUES ('reserve-1','acct-1','key-1','request-1','model-a',"
            "'chat','{}',50,'reserved')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO toc_usage_reservations("
                "id,account_id,api_key_id,source_request_id,idempotency_key,model_alias,operation,"
                "pricing_snapshot_json,reserved_micro,status) VALUES ('reserve-2','acct-1','key-1',"
                "'request-2','same-key','model-a','chat','{}',50,'reserved')"
            )
            connection.execute(
                "INSERT INTO toc_usage_reservations("
                "id,account_id,api_key_id,source_request_id,idempotency_key,model_alias,operation,"
                "pricing_snapshot_json,reserved_micro,status) VALUES ('reserve-3','acct-1','key-1',"
                "'request-3','same-key','model-a','chat','{}',50,'reserved')"
            )
        connection.execute(
            "INSERT INTO toc_usage_reservations("
            "id,account_id,api_key_id,source_request_id,idempotency_key,model_alias,operation,"
            "pricing_snapshot_json,reserved_micro,status) VALUES ('reserve-video','acct-1','key-1',"
            "'request-video','same-key','model-a','video','{}',50,'reserved')"
        )
