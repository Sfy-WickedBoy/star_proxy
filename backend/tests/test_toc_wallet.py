from __future__ import annotations

import hashlib
import secrets
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import Database
from app.errors import ApiError
from app.security import hash_api_key
from app.toc_wallet import TocWalletService, prepare_toc_request
from conftest import ADMIN_HEADERS


ADMIN_PASSWORD = "Test-admin-password!2026"


def wallet_service(path: Path) -> TocWalletService:
    database = Database(path)
    database.initialize()
    with database.connect() as connection:
        connection.execute(
            "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status,email_verified_at) "
            "VALUES ('wallet-account','wallet@example.test','wallet@example.test','hash','active',CURRENT_TIMESTAMP)"
        )
        connection.execute("INSERT INTO toc_wallet_accounts(account_id) VALUES ('wallet-account')")
    return TocWalletService(database)


def ready_customer_client(path: Path, client_factory) -> TestClient:
    database = Database(path)
    database.initialize()
    database.create_project("toc_shared", "ToC Shared", "")
    return client_factory(
        path,
        toc_shared_project_name="toc_shared",
        toc_public_base_url="https://api.example.test",
        toc_cookie_secure=False,
        toc_email_smtp_host="smtp.example.test",
        toc_email_smtp_username="noreply@example.test",
        toc_email_smtp_password="placeholder-secret",
        toc_email_from="noreply@example.test",
    )


def seed_customer_session(client: TestClient, account_id: str, email: str) -> str:
    session_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    now = int(client.app.state.toc_auth.clock())
    with client.app.state.database.connect() as connection:
        connection.execute(
            "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status,email_verified_at) "
            "VALUES (?,?,?,?,'active',CURRENT_TIMESTAMP)",
            (account_id, email, email.casefold(), "test-password-hash"),
        )
        connection.execute("INSERT INTO toc_wallet_accounts(account_id) VALUES (?)", (account_id,))
        connection.execute(
            "INSERT INTO toc_sessions(id,account_id,token_hash,csrf_token_hash,created_at,last_seen_at,"
            "idle_expires_at,absolute_expires_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                f"session-{account_id}",
                account_id,
                hashlib.sha256(session_token.encode()).hexdigest(),
                hashlib.sha256(csrf_token.encode()).hexdigest(),
                str(now),
                str(now),
                str(now + client.app.state.settings.toc_session_idle_seconds),
                str(now + client.app.state.settings.toc_session_absolute_seconds),
            ),
        )
    return f"toc_session={session_token}; toc_csrf={csrf_token}"


def grant(service: TocWalletService, *, source_id: str, amount: str = "1.00") -> dict:
    return service.grant(
        "wallet-account",
        amount,
        source_id=source_id,
        reason="活动免费额度",
        actor_admin_id="admin-1",
    )


def seed_wallet_key(service: TocWalletService, key_id: str = "wallet-key") -> None:
    with service.database.connect() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO projects(name,display_name,description) VALUES ('toc_shared','ToC Shared','')"
        )
        connection.execute(
            "INSERT OR IGNORE INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id) "
            "VALUES (?, 'test key','vap_live_test','hash-' || ?, 'toc_shared','wallet-account')",
            (key_id, key_id),
        )


def test_wallet_reads_and_grants_reject_missing_or_inactive_accounts(tmp_path: Path) -> None:
    service = wallet_service(tmp_path / "wallet-account-boundaries.db")

    missing_account_reads = [
        lambda: service.get_wallet("missing-account"),
        lambda: service.list_entries("missing-account"),
        lambda: service.customer_snapshot("missing-account"),
        lambda: service.customer_usage("missing-account"),
    ]
    for read in missing_account_reads:
        with pytest.raises(ApiError) as missing:
            read()
        assert missing.value.status_code == 404

    assert service.customer_usage("wallet-account", model="deepseek-v4-pro") == {
        "usage": [], "limit": 100, "statistics": None,
    }
    with service.database.connect() as connection:
        connection.execute(
            "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status) "
            "VALUES('inactive-wallet','inactive@example.test','inactive@example.test','hash','disabled')"
        )
    with pytest.raises(ApiError) as inactive:
        service.grant(
            "inactive-wallet", "1.00", source_id="inactive-grant",
            reason="不应发放到停用账户", actor_admin_id="admin-1",
        )
    assert inactive.value.code == "toc_account_not_found"


def test_wallet_balance_ceiling_and_missing_reversal_are_rejected(tmp_path: Path) -> None:
    service = wallet_service(tmp_path / "wallet-max-balance.db")
    with service.database.connect() as connection:
        connection.execute(
            "UPDATE toc_wallet_accounts SET available_micro=? WHERE account_id='wallet-account'",
            (2**63 - 1,),
        )

    with pytest.raises(ApiError) as over_limit:
        grant(service, source_id="grant-over-wallet-limit", amount="0.000001")
    assert over_limit.value.code == "toc_wallet_balance_limit"
    with pytest.raises(ApiError) as missing_entry:
        service.reverse_entry(
            "wallet-account", "missing-ledger-entry",
            reason="检查不存在的账本记录", actor_admin_id="admin-1",
        )
    assert missing_entry.value.code == "toc_wallet_entry_not_found"
    assert service.get_wallet("wallet-account")["availableMicros"] == str(2**63 - 1)


def test_wallet_reversals_preserve_balance_and_ledger_invariants(tmp_path: Path) -> None:
    service = wallet_service(tmp_path / "wallet-reversal-invariants.db")
    grant_entry = grant(service, source_id="reversal-opening", amount="1.00")["entry"]
    with service.database.connect() as connection:
        connection.execute(
            "UPDATE toc_wallet_accounts SET available_micro=0 WHERE account_id='wallet-account'"
        )
    with pytest.raises(ApiError) as overdraw:
        service.reverse_entry(
            "wallet-account", grant_entry["id"], reason="防止冲销导致负余额",
            actor_admin_id="admin-1",
        )
    assert overdraw.value.code == "toc_wallet_balance_insufficient"

    with service.database.connect() as connection:
        connection.execute(
            "UPDATE toc_wallet_accounts SET available_micro=2 WHERE account_id='wallet-account'"
        )
    debit = service.adjust(
        "wallet-account", "-0.000001", source_id="reversal-debit",
        reason="制造一笔可冲销扣减", actor_admin_id="admin-1",
    )
    with service.database.connect() as connection:
        connection.execute(
            "UPDATE toc_wallet_accounts SET available_micro=? WHERE account_id='wallet-account'",
            (2**63 - 1,),
        )
    with pytest.raises(ApiError) as overflow:
        service.reverse_entry(
            "wallet-account", debit["entry"]["id"], reason="防止冲销超过余额上限",
            actor_admin_id="admin-1",
        )
    assert overflow.value.code == "toc_wallet_balance_limit"

    with service.database.connect() as connection:
        connection.execute(
            "INSERT INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
            "reserved_delta_micro,source_type,source_id,reason,actor_admin_id) "
            "VALUES('reserved-ledger-entry','wallet-account','adjustment',1,-1,1,'test','reserved-ledger',"
            "'reserved test entry','admin-1')"
        )
    with pytest.raises(ApiError) as reserved_entry:
        service.reverse_entry(
            "wallet-account", "reserved-ledger-entry", reason="拒绝更正预占账本",
            actor_admin_id="admin-1",
        )
    assert reserved_entry.value.code == "toc_wallet_entry_not_reversible"


def public_price(metric: str, price: str, *, dimension: str | None = None, unit_size: int = 1_000_000) -> dict:
    return {
        "metric": metric,
        "dimension": dimension,
        "unitSize": unit_size,
        "effectivePriceYuan": price,
    }


def text_profile(**overrides: object) -> dict:
    model = {
        "id": "deepseek-v4-pro",
        "modality": "text",
        "requestLimits": {"maxOutputTokens": 8_192, "maxMessages": 32},
        "prices": [public_price("input_tokens", "2.000000"), public_price("output_tokens", "8.000000")],
    }
    model.update(overrides)
    return model


def test_wallet_grants_are_idempotent_and_conflicting_replays_fail(tmp_path: Path) -> None:
    service = wallet_service(tmp_path / "wallet-idempotency.db")

    first = grant(service, source_id="grant-request-1", amount="12.345678")
    replay = grant(service, source_id="grant-request-1", amount="12.345678")

    assert first["entry"]["id"] == replay["entry"]["id"]
    assert first["wallet"]["availableMicros"] == "12345678"
    assert replay["wallet"]["availableMicros"] == "12345678"
    with pytest.raises(ApiError, match="同一额度来源已用于不同操作"):
        grant(service, source_id="grant-request-1", amount="12.345679")
    with service.database.connect() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM toc_wallet_ledger WHERE account_id='wallet-account'"
        ).fetchone()[0] == 1


def test_wallet_rejects_zero_or_overdraw_and_corrections_append_reverse_entries(tmp_path: Path) -> None:
    service = wallet_service(tmp_path / "wallet-boundary.db")
    original = grant(service, source_id="grant-original", amount="5.00")
    adjustment = service.adjust(
        "wallet-account",
        "-2.00",
        source_id="adjust-negative-1",
        reason="额度更正",
        actor_admin_id="admin-1",
    )

    assert adjustment["wallet"]["availableMicros"] == "3000000"
    with pytest.raises(ApiError) as insufficient:
        service.adjust(
            "wallet-account",
            "-3.000001",
            source_id="adjust-overdraw",
            reason="超出可用额",
            actor_admin_id="admin-1",
        )
    assert insufficient.value.code == "toc_wallet_balance_insufficient"
    with pytest.raises(ApiError) as zero:
        grant(service, source_id="grant-zero", amount="0")
    assert zero.value.code == "toc_wallet_amount_invalid"

    reversed_adjustment = service.reverse_entry(
        "wallet-account",
        adjustment["entry"]["id"],
        reason="撤销错误扣减",
        actor_admin_id="admin-1",
    )
    reversed_replay = service.reverse_entry(
        "wallet-account",
        adjustment["entry"]["id"],
        reason="撤销错误扣减",
        actor_admin_id="admin-1",
    )

    assert reversed_adjustment["wallet"]["availableMicros"] == "5000000"
    assert reversed_adjustment["entry"]["availableDeltaMicros"] == "2000000"
    assert reversed_replay["entry"]["id"] == reversed_adjustment["entry"]["id"]
    with service.database.connect() as connection:
        rows = connection.execute(
            "SELECT id,entry_type,available_delta_micro,source_type,source_id "
            "FROM toc_wallet_ledger WHERE account_id='wallet-account'"
        ).fetchall()
    assert len(rows) == 3
    entries = {row["id"]: row for row in rows}
    assert original["entry"]["id"] in entries
    assert entries[adjustment["entry"]["id"]]["available_delta_micro"] == -2_000_000
    reversal = next(row for row in rows if row["source_type"] == "ledger_reversal")
    assert reversal["available_delta_micro"] == 2_000_000
    assert reversal["source_id"] == adjustment["entry"]["id"]


def test_concurrent_grants_with_same_source_only_apply_once(tmp_path: Path) -> None:
    service = wallet_service(tmp_path / "wallet-concurrent-idempotency.db")

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: grant(service, source_id="single-source"), range(8)))

    assert len({result["entry"]["id"] for result in results}) == 1
    assert service.get_wallet("wallet-account")["availableMicros"] == "1000000"
    with service.database.connect() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM toc_wallet_ledger WHERE account_id='wallet-account'"
        ).fetchone()[0] == 1


def test_concurrent_adjustments_never_overdraw_the_shared_account(tmp_path: Path) -> None:
    service = wallet_service(tmp_path / "wallet-concurrent-balance.db")
    grant(service, source_id="concurrent-opening-balance", amount="1.00")

    def debit(index: int) -> bool:
        try:
            service.adjust(
                "wallet-account",
                "-0.30",
                source_id=f"concurrent-debit-{index}",
                reason="并发额度扣减测试",
                actor_admin_id="admin-1",
            )
            return True
        except ApiError as error:
            if error.code == "toc_wallet_balance_insufficient":
                return False
            raise

    with ThreadPoolExecutor(max_workers=8) as executor:
        outcomes = list(executor.map(debit, range(8)))

    assert sum(outcomes) == 3
    assert service.get_wallet("wallet-account")["availableMicros"] == "100000"
    with service.database.connect() as connection:
        assert connection.execute(
            "SELECT SUM(available_delta_micro) FROM toc_wallet_ledger WHERE account_id='wallet-account'"
        ).fetchone()[0] == 100_000


def test_business_admin_grants_adjusts_and_reverses_with_reauthentication_and_audit(
    tmp_path: Path,
    client_factory,
) -> None:
    client = client_factory(tmp_path / "wallet-admin-api.db")
    with client:
        with client.app.state.database.connect() as connection:
            connection.execute(
                "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status,email_verified_at) "
                "VALUES ('managed-account','managed@example.test','managed@example.test','hash','active',CURRENT_TIMESTAMP)"
            )
            connection.execute(
                "INSERT INTO toc_wallet_accounts(account_id) VALUES ('managed-account')"
            )

        unauthorized = client.get("/api/internal/billing/toc/accounts")
        listed = client.get("/api/internal/billing/toc/accounts", headers=ADMIN_HEADERS)
        account = listed.json()["accounts"][0]
        assert unauthorized.status_code == 401
        assert account["accountId"] == "managed-account"
        assert account["availableMicros"] == "0"

        grant_path = "/api/internal/billing/toc/accounts/managed-account/wallet/grants"
        payload = {
            "amountYuan": "12.345678",
            "sourceId": "grant-operation-1",
            "reason": "新用户体验额度",
            "currentPassword": ADMIN_PASSWORD,
        }
        wrong_password = client.post(
            grant_path,
            headers=ADMIN_HEADERS,
            json={**payload, "currentPassword": "wrong-password"},
        )
        invalid_body = client.post(
            grant_path,
            headers=ADMIN_HEADERS,
            json={"currentPassword": ADMIN_PASSWORD},
        )
        assert wrong_password.status_code == 401
        assert wrong_password.json()["error"]["code"] == "admin_reauthentication_failed"
        assert invalid_body.status_code == 422
        assert ADMIN_PASSWORD not in invalid_body.text

        granted = client.post(grant_path, headers=ADMIN_HEADERS, json=payload)
        replay = client.post(grant_path, headers=ADMIN_HEADERS, json=payload)
        assert granted.status_code == replay.status_code == 200
        assert granted.json()["entry"]["id"] == replay.json()["entry"]["id"]
        assert granted.json()["wallet"]["availableMicros"] == "12345678"

        adjustment = client.post(
            "/api/internal/billing/toc/accounts/managed-account/wallet/adjustments",
            headers=ADMIN_HEADERS,
            json={
                "deltaYuan": "-2.345678",
                "sourceId": "adjust-operation-1",
                "reason": "修正发放金额",
                "currentPassword": ADMIN_PASSWORD,
            },
        )
        reversed_entry = client.post(
            f"/api/internal/billing/toc/accounts/managed-account/wallet/ledger/{adjustment.json()['entry']['id']}/reverse",
            headers=ADMIN_HEADERS,
            json={"reason": "撤销错误调整", "currentPassword": ADMIN_PASSWORD},
        )
        ledger = client.get(
            "/api/internal/billing/toc/accounts/managed-account/ledger",
            headers=ADMIN_HEADERS,
        )
        assert adjustment.status_code == reversed_entry.status_code == ledger.status_code == 200
        assert reversed_entry.json()["wallet"]["availableMicros"] == "12345678"
        assert len(ledger.json()["entries"]) == 3

        with client.app.state.database.connect() as connection:
            audit_rows = connection.execute(
                "SELECT action,before_json,after_json FROM admin_audit_logs "
                "WHERE target_type='toc_wallet' AND target_id='managed-account' ORDER BY id"
            ).fetchall()
        assert [row["action"] for row in audit_rows] == [
            "toc.wallet.grant",
            "toc.wallet.adjust",
            "toc.wallet.reverse",
        ]
        assert all(ADMIN_PASSWORD not in row["after_json"] for row in audit_rows)


def test_super_admin_cannot_manage_toc_wallet_and_audit_failure_rolls_back(
    tmp_path: Path,
    client_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = client_factory(tmp_path / "wallet-admin-boundary.db")
    with client:
        with client.app.state.database.connect() as connection:
            connection.execute(
                "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status) "
                "VALUES ('managed-account','managed@example.test','managed@example.test','hash','active')"
            )
            connection.execute(
                "INSERT INTO toc_wallet_accounts(account_id) VALUES ('managed-account')"
            )

        client.get("/api/internal/billing/toc/accounts", headers=ADMIN_HEADERS)
        with client.app.state.database.connect() as connection:
            connection.execute(
                "UPDATE admin_users SET role='super_admin' WHERE username_normalized='test-admin'"
            )
        forbidden = client.get("/api/internal/billing/toc/accounts", headers=ADMIN_HEADERS)
        assert forbidden.status_code == 403

        with client.app.state.database.connect() as connection:
            connection.execute(
                "UPDATE admin_users SET role='admin' WHERE username_normalized='test-admin'"
            )
        original_audit = client.app.state.database.write_admin_audit

        def fail_wallet_audit(**kwargs: Any) -> None:
            if kwargs.get("action") == "toc.wallet.grant":
                raise RuntimeError("audit write failed")
            original_audit(**kwargs)

        monkeypatch.setattr(client.app.state.database, "write_admin_audit", fail_wallet_audit)
        payload = {
            "amountYuan": "3.00",
            "sourceId": "rollback-grant",
            "reason": "审计失败回滚",
            "currentPassword": ADMIN_PASSWORD,
        }
        with pytest.raises(RuntimeError, match="audit write failed"):
            client.post(
                "/api/internal/billing/toc/accounts/managed-account/wallet/grants",
                headers=ADMIN_HEADERS,
                json=payload,
            )
        with client.app.state.database.connect() as connection:
            wallet = connection.execute(
                "SELECT available_micro FROM toc_wallet_accounts WHERE account_id='managed-account'"
            ).fetchone()
            ledger_count = connection.execute(
                "SELECT COUNT(*) FROM toc_wallet_ledger WHERE account_id='managed-account'"
            ).fetchone()[0]
        assert wallet["available_micro"] == 0
        assert ledger_count == 0


def test_customer_wallet_and_usage_are_account_scoped_filtered_and_keep_unknown_usage_null(
    tmp_path: Path,
    client_factory,
) -> None:
    client = ready_customer_client(tmp_path / "customer-wallet-usage.db", client_factory)
    with client:
        owner_cookie = seed_customer_session(client, "account-a", "a@example.test")
        other_cookie = seed_customer_session(client, "account-b", "b@example.test")
        with client.app.state.database.connect() as connection:
            connection.execute(
                "INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id,status) "
                "VALUES ('key-a-disabled','历史 Key','vap_live_a…','hash-a','toc_shared','account-a','disabled'),"
                "('key-a-active','当前 Key','vap_live_b…','hash-b','toc_shared','account-a','active'),"
                "('key-b','其他账户 Key','vap_live_c…','hash-c','toc_shared','account-b','active')"
            )
            connection.execute(
                "INSERT INTO provider_channels(id,project_name,name,provider) "
                "VALUES ('usage-channel','toc_shared','测试渠道','volcengine_ark')"
            )
            connection.execute(
                "INSERT INTO inference_usage(id,request_id,api_key_id,project_name,model_alias,channel_id,status,"
                "input_tokens,output_tokens,total_tokens,created_at) VALUES "
                "('usage-known','request-known','key-a-disabled','toc_shared','glm-5.2','usage-channel','succeeded',"
                "12,8,20,'2026-12-01 10:00:00'),"
                "('usage-unknown','request-unknown','key-a-disabled','toc_shared','glm-5.2','usage-channel','succeeded',"
                "NULL,NULL,NULL,'2026-12-05 23:59:00'),"
                "('usage-other','request-other','key-b','toc_shared','glm-5.2','usage-channel','succeeded',"
                "100,100,200,'2026-12-05 12:00:00')"
            )
            connection.execute(
                "INSERT INTO toc_usage_reservations(id,account_id,api_key_id,source_request_id,model_alias,operation,"
                "pricing_snapshot_json,reserved_micro,actual_micro,status,usage_id,settled_at) VALUES "
                "('reserve-known','account-a','key-a-disabled','request-known','glm-5.2','chat','{}',30000,20000,"
                "'settled','usage-known','2026-12-01 10:00:01'),"
                "('reserve-unknown','account-a','key-a-disabled','request-unknown','glm-5.2','chat','{}',50000,NULL,"
                "'pending_review','usage-unknown',NULL)"
            )
            connection.execute(
                "UPDATE toc_wallet_accounts SET available_micro=1000000,reserved_micro=50000 "
                "WHERE account_id='account-a'"
            )
            connection.execute(
                "INSERT INTO toc_wallet_ledger(id,account_id,entry_type,amount_micro,available_delta_micro,"
                "reserved_delta_micro,source_type,source_id,reason) "
                "VALUES ('grant-a','account-a','grant',1000000,1000000,0,'admin_grant','grant-a','体验额度')"
            )

        assert client.get("/api/customer/wallet").status_code == 401
        wallet = client.get("/api/customer/wallet", headers={"Cookie": owner_cookie})
        assert wallet.status_code == 200, wallet.text
        assert wallet.headers["cache-control"] == "no-store"
        assert wallet.json()["wallet"] == {
            "availableMicros": "1000000",
            "availableYuan": "1.000000",
            "reservedMicros": "50000",
            "reservedYuan": "0.050000",
            "reviewRequired": False,
            "reviewReason": None,
        }
        assert wallet.json()["ledger"][0]["reason"] == "体验额度"
        assert wallet.json()["reservations"][0]["status"] == "pending_review"
        assert wallet.json()["reservations"][0]["actualYuan"] is None

        filtered = client.get(
            "/api/customer/usage?startDate=2026-12-01&endDate=2026-12-05&keyId=key-a-disabled&model=glm-5.2",
            headers={"Cookie": owner_cookie},
        )
        assert filtered.status_code == 200, filtered.text
        assert filtered.headers["cache-control"] == "no-store"
        records = filtered.json()["usage"]
        assert [item["id"] for item in records] == ["usage-unknown", "usage-known"]
        assert all(item["apiKeyId"] == "key-a-disabled" for item in records)
        assert records[0]["usageStatus"] == "unknown"
        assert records[0]["usage"]["inputTokens"] is None
        assert records[0]["billedYuan"] is None
        assert records[0]["reservedYuan"] == "0.050000"
        assert records[0]["reservationStatus"] == "pending_review"
        assert records[1]["usageStatus"] == "known"
        assert records[1]["billedYuan"] == "0.020000"
        stats = filtered.json()["statistics"]
        assert stats["intervalHours"] == 24
        assert [row["requests"] for row in stats["series"]] == [1, 0, 0, 0, 1]
        assert [row["tokens"] for row in stats["series"]] == [20, None, None, None, None]
        assert stats["models"][0]["tokens"] == 20 and stats["models"][0]["calls"] == 2
        path = "/api/customer/bill-details?month=2026-12"
        headers = {"Cookie": owner_cookie}
        bill = client.get(path, headers=headers).json()
        assert bill["count"] == 2 and bill["totalYuan"] == "0.020000" and bill["pending"] == 1
        assert bill["items"][0]["amountYuan"] is None
        assert client.get(path + "&keyId=key-b", headers=headers).json()["count"] == 0
        assert client.get(path + "&startDate=2026-12-06&endDate=2026-12-01", headers=headers).status_code == 422
        csv = client.get(path + "&format=csv&status=rated&model=glm-5.2&reference=request-known"
                         "&startDate=2026-12-01&endDate=2026-12-01", headers=headers)
        assert csv.content.startswith(b"\xef\xbb\xbf") and "0.020000" in csv.text
        assert "request-unknown" not in csv.text and "request-other" not in csv.text
        unfiltered = client.get("/api/customer/usage?limit=1", headers={"Cookie": owner_cookie}).json()
        assert len(unfiltered["usage"]) == 1 and unfiltered["statistics"] == stats

        wrong_owner_key = client.get(
            "/api/customer/usage?keyId=key-b",
            headers={"Cookie": owner_cookie},
        )
        other_wallet = client.get("/api/customer/wallet", headers={"Cookie": other_cookie})
        assert wrong_owner_key.status_code == 200 and wrong_owner_key.json()["usage"] == []
        assert wrong_owner_key.json()["statistics"] is None
        assert other_wallet.status_code == 200
        assert other_wallet.json()["wallet"]["availableMicros"] == "0"
        assert "account-a" not in other_wallet.text

        invalid_range = client.get(
            "/api/customer/usage?startDate=2026-12-06&endDate=2026-12-05",
            headers={"Cookie": owner_cookie},
        )
        assert invalid_range.status_code == 422
        assert invalid_range.json()["error"]["code"] == "toc_usage_date_range_invalid"


def test_toc_text_limits_and_maximum_reservation_are_enforced_before_dispatch() -> None:
    model = text_profile()
    payload = {"model": model["id"], "messages": [{"role": "user", "content": "hello"}] * 32,
               "max_tokens": 8_192}
    normalized, rules, reserve_micro, _ = prepare_toc_request(
        model, "chat", payload, request_bytes=65_536,
    )

    assert normalized["max_tokens"] == 8_192
    assert {rule["metric"] for rule in rules} == {"input_tokens", "output_tokens"}
    assert reserve_micro == 197_632

    with pytest.raises(ApiError) as too_many_messages:
        prepare_toc_request(model, "chat", {**payload, "messages": payload["messages"] + [{"role": "user", "content": "x"}]}, request_bytes=1)
    assert too_many_messages.value.code == "toc_message_count_invalid"
    with pytest.raises(ApiError) as too_many_tokens:
        prepare_toc_request(model, "chat", {**payload, "max_tokens": 8_193}, request_bytes=1)
    assert too_many_tokens.value.code == "toc_output_limit_invalid"
    with pytest.raises(ApiError) as oversized:
        prepare_toc_request(model, "chat", payload, request_bytes=65_537)
    assert oversized.value.code == "toc_request_body_too_large"
    with pytest.raises(ApiError) as multiple_choices:
        prepare_toc_request(model, "chat", {**payload, "n": 2}, request_bytes=1)
    assert multiple_choices.value.code == "toc_text_choice_count_invalid"


def test_toc_image_and_video_limits_reject_unpriced_or_unbounded_inputs() -> None:
    image_model = {
        "id": "seedream-image",
        "modality": "image",
        "requestLimits": {
            "defaultImageSize": "2K", "maxImagesPerRequest": 4, "maxReferenceImages": 4,
            "maxOutputPixels": 2_610_000,
        },
        "prices": [public_price("image", "0.200000", unit_size=1)],
    }
    normalized_image, _, image_reserve, _ = prepare_toc_request(
        image_model,
        "image",
        {"model": "seedream-image", "prompt": "a cat", "n": 3, "image": ["https://example.test/ref.png"]},
        request_bytes=2_000,
    )
    assert normalized_image["size"] == "2K"
    assert image_reserve == 600_000
    with pytest.raises(ApiError) as model_output_limit:
        prepare_toc_request(
            {**image_model, "requestLimits": {**image_model["requestLimits"], "maxImagesPerRequest": 1}},
            "image", {"model": "seedream-image", "prompt": "x", "n": 2}, request_bytes=100,
        )
    assert model_output_limit.value.code == "toc_image_count_invalid"
    with pytest.raises(ApiError) as model_reference_limit:
        prepare_toc_request(
            {**image_model, "requestLimits": {**image_model["requestLimits"], "maxReferenceImages": 1}},
            "image", {"model": "seedream-image", "prompt": "x", "image": ["a", "b"]}, request_bytes=100,
        )
    assert model_reference_limit.value.code == "toc_image_reference_count_invalid"
    with pytest.raises(ApiError) as large_image:
        prepare_toc_request(image_model, "image", {"model": "seedream-image", "prompt": "x", "size": "4K"}, request_bytes=100)
    assert large_image.value.code == "toc_image_size_invalid"
    with pytest.raises(ApiError) as too_many_images:
        prepare_toc_request(
            image_model, "image",
            {"model": "seedream-image", "prompt": "x", "n": 4, "image": ["https://example.test/ref.png"]},
            request_bytes=100,
        )
    assert too_many_images.value.code == "toc_image_count_invalid"

    video_model = {
        "id": "seedance-video",
        "modality": "video",
        "requestLimits": {"minDurationSeconds": 4, "maxDurationSeconds": 10},
        "prices": [public_price("video_second", "0.050000", dimension="720p", unit_size=1)],
    }
    normalized_video, _, video_reserve, _ = prepare_toc_request(
        video_model,
        "video",
        {"model": "seedance-video", "duration": 10, "resolution": "720p", "content": [{"type": "text", "text": "a short film"}]},
        request_bytes=1_000,
    )
    assert normalized_video["resolution"] == "720p"
    assert video_reserve == 500_000
    with pytest.raises(ApiError) as unsupported_resolution:
        prepare_toc_request(
            {**video_model, "requestLimits": {**video_model["requestLimits"], "supportedResolutions": ["480p"]}},
            "video", {"model": "seedance-video", "duration": 10, "resolution": "720p"}, request_bytes=100,
        )
    assert unsupported_resolution.value.code == "toc_video_resolution_invalid"
    with pytest.raises(ApiError) as high_resolution:
        prepare_toc_request(video_model, "video", {"model": "seedance-video", "duration": 10, "resolution": "1080p"}, request_bytes=100)
    assert high_resolution.value.code == "toc_video_resolution_invalid"
    with pytest.raises(ApiError) as long_video:
        prepare_toc_request(video_model, "video", {"model": "seedance-video", "duration": 11, "resolution": "720p"}, request_bytes=100)
    assert long_video.value.code == "toc_video_duration_invalid"
    with pytest.raises(ApiError) as no_frames:
        prepare_toc_request(video_model, "video", {"model": "seedance-video", "duration": 5, "frames": 120, "resolution": "720p"}, request_bytes=100)
    assert no_frames.value.code == "toc_video_frames_unsupported"
    with pytest.raises(ApiError) as unpriced_video_reference:
        prepare_toc_request(
            video_model, "video",
            {"model": "seedance-video", "duration": 5, "content": [{"type": "video_url", "video_url": {"url": "https://example.test/video.mp4"}}]},
            request_bytes=100,
        )
    assert unpriced_video_reference.value.code == "toc_video_reference_unsupported"


def test_toc_image_model_limit_is_rejected_before_provider_dispatch(tmp_path: Path, client_factory) -> None:
    client = ready_customer_client(tmp_path / "toc-image-preflight.db", client_factory)
    api_key = "vap_live_test-toc-image-key"
    dispatched: list[dict] = []

    class Catalog:
        def get_model(self, project_name: str, model_id: str) -> dict:
            assert project_name == "toc_shared"
            assert model_id == "seedream-image"
            return {
                "id": model_id,
                "modality": "image",
                "requestLimits": {
                    "defaultImageSize": "1024x1024",
                    "maxImagesPerRequest": 1,
                    "maxReferenceImages": 1,
                    "maxOutputPixels": 2_610_000,
                },
                "prices": [public_price("image", "0.200000", dimension="output:le2610000", unit_size=1)],
            }

    with client:
        database = client.app.state.database
        with database.connect() as connection:
            connection.execute(
                "INSERT INTO toc_accounts(id,email,email_normalized,password_hash,status,email_verified_at) "
                "VALUES ('preflight-account','preflight@example.test','preflight@example.test','hash','active',CURRENT_TIMESTAMP)"
            )
            connection.execute("INSERT INTO toc_wallet_accounts(account_id) VALUES ('preflight-account')")
            connection.execute(
                "INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id,status) "
                "VALUES ('preflight-key','preflight','vap_live_test',?,'toc_shared','preflight-account','active')",
                (hash_api_key(api_key),),
            )
        client.app.state.toc_model_catalog = Catalog()
        client.app.state.model_rate.check = lambda _principal, alias, *_args, **_kwargs: alias
        client.app.state.provider_relay.require_enabled = lambda: None
        client.app.state.provider_relay._find_idempotent_task = lambda *_args, **_kwargs: None

        async def fake_generate_image(*_args, **_kwargs):
            dispatched.append({"called": True})
            return {"created": 1, "data": []}

        client.app.state.provider_relay.generate_image = fake_generate_image
        response = client.post(
            "/v1/images/generations",
            headers={"Authorization": f"Bearer {api_key}", "Idempotency-Key": "preflight-image"},
            json={"safety_identifier": "test-user", "model": "seedream-image", "prompt": "a cat", "n": 2},
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "toc_image_count_invalid"
    assert dispatched == []


def test_toc_request_is_atomically_reserved_and_idempotent_per_operation(tmp_path: Path) -> None:
    service = wallet_service(tmp_path / "wallet-request-reservation.db")
    seed_wallet_key(service)
    grant(service, source_id="request-reserve-opening", amount="0.010000")
    model = text_profile()
    payload = {"model": model["id"], "messages": [{"role": "user", "content": "hello"}], "max_tokens": 20}

    first = service.reserve_model_request(
        "wallet-key", "request-one", model, "chat", payload,
        request_bytes=1_000, idempotency_key="same-token",
    )
    replay = service.reserve_model_request(
        "wallet-key", "request-two", model, "chat", payload,
        request_bytes=1_000, idempotency_key="same-token",
    )
    assert first["reservationId"] == replay["reservationId"]
    assert replay["replay"] is True
    assert service.get_wallet("wallet-account")["reservedMicros"] == "2192"
    with pytest.raises(ApiError) as conflict:
        service.reserve_model_request(
            "wallet-key", "request-three", model, "chat",
            {**payload, "messages": [{"role": "user", "content": "different"}]},
            request_bytes=1_000, idempotency_key="same-token",
        )
    assert conflict.value.code == "idempotency_key_conflict"


def test_toc_settlement_uses_actual_usage_releases_difference_and_freezes_overage(tmp_path: Path) -> None:
    class FakeBilling:
        measurements: list[tuple[str, str, Decimal]] | None = None
        reason: str | None = None

        def _sales_measurements(self, _row, _rules):
            return self.measurements, self.reason

    service = wallet_service(tmp_path / "wallet-settlement.db")
    seed_wallet_key(service)
    service.billing = FakeBilling()
    grant(service, source_id="settlement-opening", amount="1.000000")
    model = text_profile()
    reservation = service.reserve_model_request(
        "wallet-key", "request-settle", model, "chat",
        {"model": model["id"], "messages": [{"role": "user", "content": "hello"}], "max_tokens": 8_192},
        request_bytes=65_536,
    )
    service.billing.measurements = [
        ("input_tokens", "", Decimal(100)),
        ("output_tokens", "", Decimal(50)),
    ]
    row = service._reservation(reservation["reservationId"])
    settled = service._settle_usage(row, {"id": "usage-settled"})
    assert settled["status"] == "settled"
    assert settled["actual_micro"] == 600
    assert service.get_wallet("wallet-account") == {
        "availableMicros": "999400", "availableYuan": "0.999400",
        "reservedMicros": "0", "reservedYuan": "0.000000",
    }
    service._settle_usage(row, {"id": "usage-settled"})
    with service.database.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM toc_wallet_ledger WHERE source_id=?", (reservation["reservationId"],)).fetchone()[0] == 3

    second = service.reserve_model_request(
        "wallet-key", "request-overage", model, "chat",
        {"model": model["id"], "messages": [{"role": "user", "content": "hello"}], "max_tokens": 8_192},
        request_bytes=65_536,
    )
    service.billing.measurements = [("input_tokens", "", Decimal(0)), ("output_tokens", "", Decimal(100_000))]
    overage = service._settle_usage(service._reservation(second["reservationId"]), {"id": "usage-overage"})
    assert overage["status"] == "pending_review"
    assert overage["review_reason"] == "actual_charge_exceeds_reservation"
    with service.database.connect() as connection:
        assert connection.execute("SELECT reason FROM toc_wallet_freezes WHERE account_id='wallet-account'").fetchone()[0] == "model_usage_exceeded_reserved_maximum"
    with pytest.raises(ApiError) as frozen:
        service.reserve_model_request(
            "wallet-key", "request-after-freeze", model, "chat",
            {"model": model["id"], "messages": [{"role": "user", "content": "hello"}], "max_tokens": 1},
            request_bytes=1,
        )
    assert frozen.value.code == "toc_wallet_frozen"
