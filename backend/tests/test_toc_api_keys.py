import hashlib
import secrets
from pathlib import Path

from fastapi.testclient import TestClient

from app.database import Database
from app.main import create_app
from app.security import hash_api_key
from conftest import UNRESTRICTED_KEY


def ready_client(path: Path, client_factory, *, mail_ready: bool = True) -> TestClient:
    database = Database(path)
    database.initialize()
    database.create_project("toc_shared", "ToC Shared", "")
    mail_settings: dict[str, object] = {}
    if mail_ready:
        mail_settings = {
            "toc_email_smtp_host": "smtp.example.test",
            "toc_email_smtp_username": "noreply@example.test",
            "toc_email_smtp_password": "placeholder-secret",
            "toc_email_from": "noreply@example.test",
        }
    return client_factory(
        path,
        toc_shared_project_name="toc_shared",
        toc_public_base_url="https://api.example.test",
        toc_cookie_secure=False,
        **mail_settings,
    )


def seed_customer_session(
    client: TestClient,
    *,
    account_id: str,
    email: str,
    verified: bool = True,
) -> dict[str, str]:
    session = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    now = int(client.app.state.toc_auth.clock())
    status = "active" if verified else "pending_email"
    verified_at = "CURRENT_TIMESTAMP" if verified else "NULL"
    with client.app.state.database.connect() as connection:
        connection.execute(
            "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status,email_verified_at) "
            f"VALUES (?,?,?,?,?,{verified_at})",
            (account_id, email, email.casefold(), "not-used", status),
        )
        connection.execute(
            "INSERT INTO toc_sessions(id,account_id,token_hash,csrf_token_hash,created_at,last_seen_at,"
            "idle_expires_at,absolute_expires_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                f"session-{account_id}",
                account_id,
                hashlib.sha256(session.encode()).hexdigest(),
                hashlib.sha256(csrf.encode()).hexdigest(),
                str(now),
                str(now),
                str(now + client.app.state.settings.toc_session_idle_seconds),
                str(now + client.app.state.settings.toc_session_absolute_seconds),
            ),
        )
    return {"session": session, "csrf": csrf}


def customer_headers(credentials: dict[str, str], *, write: bool = False) -> dict[str, str]:
    headers = {
        "Cookie": f"toc_session={credentials['session']}; toc_csrf={credentials['csrf']}",
    }
    if write:
        headers.update({
            "Origin": "https://api.example.test",
            "X-CSRF-Token": credentials["csrf"],
        })
    return headers


def test_customer_can_create_multiple_keys_list_masked_and_disable_without_losing_history(
    tmp_path: Path,
    client_factory,
) -> None:
    client = ready_client(tmp_path / "toc-api-keys.db", client_factory)
    with client:
        credentials = seed_customer_session(
            client, account_id="account-a", email="customer-a@example.test"
        )
        first = client.post(
            "/api/customer/keys",
            headers=customer_headers(credentials, write=True),
            json={"name": "  Production Key  ", "projectName": "attacker-project"},
        )
        second = client.post(
            "/api/customer/keys",
            headers=customer_headers(credentials, write=True),
            json={"name": "Batch Key"},
        )
        assert first.status_code == 201, first.text
        assert second.status_code == 201, second.text
        first_body = first.json()
        second_body = second.json()
        assert first_body["apiKey"]["name"] == "Production Key"
        assert first_body["secret"].startswith("vap_live_")
        assert second_body["apiKey"]["id"] != first_body["apiKey"]["id"]
        assert "secret" not in first_body["apiKey"]
        assert "projectName" not in first_body["apiKey"]

        listing = client.get("/api/customer/keys", headers=customer_headers(credentials))
        assert listing.status_code == 200, listing.text
        assert len(listing.json()["apiKeys"]) == 2
        assert {item["name"] for item in listing.json()["apiKeys"]} == {"Production Key", "Batch Key"}
        assert first_body["secret"] not in listing.text
        assert second_body["secret"] not in listing.text
        assert all("keyPrefix" in item and "lastUsedAt" in item for item in listing.json()["apiKeys"])

        first_id = first_body["apiKey"]["id"]
        first_hash = hashlib.sha256(first_body["secret"].encode()).hexdigest()
        with client.app.state.database.connect() as connection:
            owned = connection.execute(
                "SELECT project_name,toc_account_id,key_hash FROM api_keys WHERE id=?", (first_id,)
            ).fetchone()
            connection.execute(
                "INSERT INTO request_logs(api_key_id,project_name,action,status_code,duration_ms,success) "
                "VALUES(?,?,?,?,?,?)",
                (first_id, "toc_shared", "chat.completions", 200, 50, 1),
            )
        assert tuple(owned) == ("toc_shared", "account-a", first_hash)

        disabled = client.put(
            f"/api/customer/keys/{first_id}/disable",
            headers=customer_headers(credentials, write=True),
        )
        repeated = client.put(
            f"/api/customer/keys/{first_id}/disable",
            headers=customer_headers(credentials, write=True),
        )
        assert disabled.status_code == 200 and disabled.json() == {"disabled": True}
        assert repeated.status_code == 200 and repeated.json() == {"disabled": True}
        after_disable = client.get("/api/customer/keys", headers=customer_headers(credentials)).json()["apiKeys"]
        assert next(item for item in after_disable if item["id"] == first_id)["status"] == "disabled"
        assert next(item for item in after_disable if item["id"] == second_body["apiKey"]["id"])["status"] == "active"
        with client.app.state.database.connect() as connection:
            assert connection.execute(
                "SELECT key_hash FROM api_keys WHERE id=?", (first_id,)
            ).fetchone()[0] == first_hash
            assert connection.execute(
                "SELECT COUNT(*) FROM request_logs WHERE api_key_id=?", (first_id,)
            ).fetchone()[0] == 1


def test_customer_cannot_list_or_disable_another_accounts_key_and_unverified_account_is_blocked(
    tmp_path: Path,
    client_factory,
) -> None:
    client = ready_client(tmp_path / "toc-api-key-ownership.db", client_factory)
    with client:
        owner = seed_customer_session(client, account_id="account-a", email="a@example.test")
        seed_customer_session(client, account_id="account-b", email="b@example.test")
        pending = seed_customer_session(
            client,
            account_id="account-pending",
            email="pending@example.test",
            verified=False,
        )
        with client.app.state.database.connect() as connection:
            connection.execute(
                "INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id,status) "
                "VALUES(?,?,?,?,?,?,?)",
                ("other-key", "Other account key", "vap_live_other…", "other-hash", "toc_shared", "account-b", "active"),
            )

        owner_list = client.get("/api/customer/keys", headers=customer_headers(owner))
        assert owner_list.status_code == 200, owner_list.text
        assert owner_list.json()["apiKeys"] == []
        cross_account_disable = client.put(
            "/api/customer/keys/other-key/disable",
            headers=customer_headers(owner, write=True),
        )
        assert cross_account_disable.status_code == 404
        assert cross_account_disable.json()["error"]["code"] == "toc_api_key_not_found"
        with client.app.state.database.connect() as connection:
            assert connection.execute(
                "SELECT status FROM api_keys WHERE id='other-key'"
            ).fetchone()[0] == "active"

        rejected = client.post(
            "/api/customer/keys",
            headers=customer_headers(pending, write=True),
            json={"name": "Unverified"},
        )
        assert rejected.status_code == 401
        assert rejected.json()["error"]["code"] == "customer_session_required"
        with client.app.state.database.connect() as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM api_keys WHERE toc_account_id='account-pending'"
            ).fetchone()[0] == 0


def test_key_creation_fails_closed_when_toc_workbench_is_not_ready(tmp_path: Path, client_factory) -> None:
    client = ready_client(tmp_path / "toc-api-key-not-ready.db", client_factory, mail_ready=False)
    with client:
        credentials = seed_customer_session(
            client, account_id="account-a", email="customer-a@example.test"
        )
        response = client.post(
            "/api/customer/keys",
            headers=customer_headers(credentials, write=True),
            json={"name": "No email configuration"},
        )
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "toc_workbench_unavailable"
        with client.app.state.database.connect() as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM api_keys WHERE toc_account_id='account-a'"
            ).fetchone()[0] == 0


def test_admin_cannot_create_a_business_key_for_the_reserved_toc_project(tmp_path: Path, client_factory) -> None:
    client = ready_client(tmp_path / "toc-api-key-reserved-project.db", client_factory)
    with client:
        response = client.post(
            "/api/internal/apikey/create",
            headers={"X-Admin-Token": "test-admin", "Content-Type": "application/json"},
            json={**UNRESTRICTED_KEY, "name": "ToB Key", "projectName": "toc_shared"},
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "toc_shared_project_reserved"
        with client.app.state.database.connect() as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM api_keys WHERE project_name='toc_shared' AND toc_account_id IS NULL"
            ).fetchone()[0] == 0


def test_business_key_auth_rejects_disabled_or_unverified_toc_account_and_preserves_tob_keys(
    tmp_path: Path,
    client_factory,
) -> None:
    client = ready_client(tmp_path / "toc-api-key-auth.db", client_factory)
    with client:
        database = client.app.state.database
        database.create_project("legacy-business", "Legacy Business", "")
        key_secrets = {
            "active": "vap_live_toc-active-test-secret",
            "disabled_account": "vap_live_disabled-account-test-secret",
            "unverified": "vap_live_unverified-test-secret",
            "disabled_key": "vap_live_disabled-key-test-secret",
            "legacy": "vap_live_legacy-tob-test-secret",
        }
        with database.connect() as connection:
            connection.executemany(
                "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status,email_verified_at) "
                "VALUES(?,?,?,?,?,?)",
                [
                    ("account-active", "active@example.test", "active@example.test", "x", "active", "2026-12-01"),
                    ("account-disabled", "disabled@example.test", "disabled@example.test", "x", "disabled", "2026-12-01"),
                    ("account-unverified", "pending@example.test", "pending@example.test", "x", "pending_email", None),
                ],
            )
            connection.executemany(
                "INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id,status) "
                "VALUES(?,?,?,?,?,?,?)",
                [
                    ("key-toc-active", "ToC active", "vap_live_active…", hash_api_key(key_secrets["active"]), "toc_shared", "account-active", "active"),
                    ("key-toc-disabled-account", "Disabled account", "vap_live_disabled…", hash_api_key(key_secrets["disabled_account"]), "toc_shared", "account-disabled", "active"),
                    ("key-toc-unverified", "Unverified account", "vap_live_pending…", hash_api_key(key_secrets["unverified"]), "toc_shared", "account-unverified", "active"),
                    ("key-toc-disabled", "Disabled key", "vap_live_disabledkey…", hash_api_key(key_secrets["disabled_key"]), "toc_shared", "account-active", "disabled"),
                    ("key-tob-legacy", "Legacy ToB", "vap_live_legacy…", hash_api_key(key_secrets["legacy"]), "legacy-business", None, "active"),
                ],
            )

        def authenticate(secret: str):
            return client.get("/api/auth/me", headers={"Authorization": f"Bearer {secret}"})

        active_toc = authenticate(key_secrets["active"])
        disabled_account = authenticate(key_secrets["disabled_account"])
        unverified_account = authenticate(key_secrets["unverified"])
        disabled_key = authenticate(key_secrets["disabled_key"])
        legacy_tob = authenticate(key_secrets["legacy"])
        assert active_toc.status_code == 200
        assert disabled_account.status_code == 401
        assert unverified_account.status_code == 401
        assert disabled_key.status_code == 401
        assert legacy_tob.status_code == 200
