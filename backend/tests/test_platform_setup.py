import json
import secrets
import sqlite3
from contextlib import closing

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.admin_auth import AdminAuthService
from app.backup import BackupManager
from app.database import Database
from app.errors import ApiError
from app.provider_relay import CredentialVault
from app.risk_countries import country_index
from scripts.platform_setup import check_mcp, main, prepare
from conftest import build_settings


def test_preflight_is_read_only_and_prepares_an_offline_snapshot(tmp_path, capsys):
    path = tmp_path / "fresh" / "db.sqlite"
    options = ["--database", str(path)]
    assert main(options) == 2 and not path.exists()
    assert main([*options, "--prepare"]) == 0
    assert json.loads(capsys.readouterr().out)["action"] == "initialize"
    db = Database(path)
    db.create_project("keep_me", "保留项目", "")
    with db.connect() as connection:
        connection.execute("DROP TABLE toc_phone_key_check")
        assert main(options) == 2
        assert main([*options, "--prepare", "--backup-directory", str(tmp_path / "backup")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["action"] == "migrate"
    assert report["tables"]["projects"] == 1 and report["integrity"] == report["foreignKeys"] == "ok"
    with closing(sqlite3.connect(report["rollbackFile"])) as old:
        assert old.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert old.execute("SELECT name FROM projects").fetchone()[0] == "keep_me"
        assert old.execute("PRAGMA table_info(toc_phone_key_check)").fetchall() == []
    assert main(options) == 0
    assert main([*options, "--require-workspace"]) == 1
    assert db.resolve_project_name("keep_me") == "keep_me"


def test_preflight_mcp_previous_partial_and_current(tmp_path):
    settings = build_settings(tmp_path / "mcp.db", toc_public_base_url="https://api.example.test")
    with closing(sqlite3.connect(":memory:")) as db:
        assert not check_mcp(db, settings)["schemaReady"]
    report = prepare(settings, True)
    assert report["mcp"] == {"schemaReady": True, "enabled": True, "oauthEnabled": True, "exportTtlSeconds": 600}
    with Database(settings.database_path).connect() as db:
        db.execute("DROP TRIGGER mcp_disable_key")
    with pytest.raises(ValueError, match="MCP"):
        prepare(settings, False)
    settings.mcp_oauth_enabled = False
    assert prepare(settings, True)["mcp"]["oauthEnabled"] is False
    settings.toc_public_base_url = "http://127.0.0.1"
    assert prepare(settings, False)["mcp"]["enabled"] is False


def test_preflight_requires_request_guards_and_rebuilds_missing_indexes(tmp_path):
    settings = build_settings(tmp_path / "requests.db", toc_key_creation_mode="approval")
    report = prepare(settings, True)
    assert report["personalKeyCreationMode"] == "approval"
    assert report["enterpriseApplications"] is False
    assert report["tables"]["key_requests"] == report["tables"]["key_request_events"] == 0
    with Database(settings.database_path).connect() as db:
        db.execute("DROP INDEX idx_key_requests_first_project")
        db.execute("DROP TRIGGER invalidate_invited_first_requests")
    with pytest.raises(ValueError, match="开通申请"):
        prepare(settings, False)
    assert prepare(settings, True)["tables"] == report["tables"]
    assert prepare(settings, False)["tables"] == report["tables"]


def test_preflight_reports_coverage_without_opening_incidents_or_exposing_configuration(tmp_path):
    secret = secrets.token_urlsafe(36)
    endpoint = "https://alert.example.test/receiver"
    settings = build_settings(tmp_path / "audit.db", key_risk_webhook_url=endpoint,
                              key_risk_webhook_secret=secret, key_risk_scan_seconds=180)
    db = Database(settings.database_path)
    db.initialize()
    db.create_project("acct", "Test", "")
    db.create_api_key("k1", "Test", "masked", "synthetic-hash", "acct")
    db.create_api_key("k2", "Test", "masked", "assigned", "acct", "C-1234")
    report = prepare(settings, False)
    assert report["keyRisk"] == {
        "countryDatabaseVersion": country_index().version,
        "scanSeconds": 180, "webhookConfigured": True, "unassignedEnterpriseKeys": 1, "openIncidents": 0,
    }
    assert secret not in str(report) and endpoint not in str(report)
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM key_risk_checks").fetchone()[0] == 0
        c.execute("DROP TRIGGER api_key_generation")
    with pytest.raises(ValueError, match="版本变更"):
        prepare(settings, False)
    assert prepare(settings, True)["keyRisk"] == report["keyRisk"]
    with db.connect() as c:
        c.execute("DELETE FROM key_risk_state")
    with pytest.raises(ValueError, match="处理进度"):
        prepare(settings, False)
    db.initialize()
    with db.connect() as c:
        c.execute("ALTER TABLE key_risk_incidents DROP COLUMN closed_reason")
    with pytest.raises(ValueError, match="数据结构"):
        prepare(settings, False)
    assert prepare(settings, True)["keyRisk"] == report["keyRisk"]


def test_account_risk_upgrade_preserves_open_incidents_and_holds(tmp_path):
    settings = build_settings(tmp_path / "legacy-risk.db")
    db = Database(settings.database_path)
    db.initialize()
    with db.connect() as c:
        c.execute("ALTER TABLE key_risk_incidents DROP COLUMN warned_through")
        c.execute("ALTER TABLE key_risk_incidents DROP COLUMN limited_at")
        c.execute("DROP INDEX idx_risk_account")
        c.execute("""
            INSERT INTO key_risk_incidents(rule,severity,scope,project_name,subject,api_key_id,
                generation,key_prefix,evidence_json,last_log_id,opened_at,updated_at)
            VALUES ('bulk_generation','high','k:1','acct','customer:C-12','k',1,'mask','{}',10,100,100)
        """)
    with pytest.raises(ValueError, match="数据结构"):
        prepare(settings, False)
    report = prepare(settings, True)
    assert report["keyRisk"]["openIncidents"] == 1
    with closing(sqlite3.connect(report["rollbackFile"])) as old:
        assert old.execute("SELECT last_log_id FROM key_risk_incidents").fetchone()[0] == 10
        assert "limited_at" not in {col[1] for col in old.execute("PRAGMA table_info(key_risk_incidents)")}
    query = "SELECT status,warned_through,limited_at FROM key_risk_incidents"
    with db.connect() as c:
        assert tuple(c.execute(query).fetchone()) == ("open", None, None)
        c.execute("UPDATE key_risk_incidents SET warned_through=11,limited_at=120")
    db.initialize()
    with db.connect() as c:
        assert tuple(c.execute(query).fetchone()) == ("open", 11, 120)
        assert "idx_risk_account" in {row[1] for row in c.execute("PRAGMA index_list(key_risk_incidents)")}


def test_preflight_rejects_unrelated_files_and_mismatched_keys(tmp_path):
    path = tmp_path / "other.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE unrelated(id TEXT)")
    original = path.read_bytes()
    with pytest.raises(ValueError, match="缺少预期表"):
        prepare(build_settings(path), True)
    assert original == path.read_bytes()
    settings = build_settings(tmp_path / "db.sqlite", toc_sms_enabled=True)
    Database(settings.database_path).initialize()
    with Database(settings.database_path).connect() as connection:
        connection.execute("INSERT INTO toc_phone_key_check(id,fingerprint) VALUES(1,'original')")
    with pytest.raises(ValueError, match="HMAC"):
        prepare(settings, False)


def test_production_preflight_does_not_echo_secrets(monkeypatch, tmp_path, capsys):
    options = ["--database", str(tmp_path / "test.db"), "--production", "--prepare"]
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "false")
    assert main(options) == 2
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "true")
    monkeypatch.setenv("TOC_PUBLIC_BASE_URL", "https://api.richbest.cn")
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "192.0.2.5")
    monkeypatch.setenv("TOC_SMS_ENABLED", "true")
    monkeypatch.setenv("TOC_SMS_SECRET_KEY", "unit-test-only")
    assert main(options) == 2
    monkeypatch.setenv("TOC_SMS_ENABLED", "false")
    assert main(options) == 0
    monkeypatch.setenv("ADMIN_IP_ALLOWLIST", "bad-ip-input")
    assert main(options) == 2
    output = capsys.readouterr()
    assert "unit-test-only" not in output.out + output.err and "bad-ip-input" not in output.err


def test_encrypted_upgrade_and_snapshot_refuse_unpaired_credentials(tmp_path):
    settings = build_settings(tmp_path / "station.db", admin_totp_encryption_key="",
                              provider_credential_encryption_key="")
    db = Database(settings.database_path)
    db.initialize()
    db.create_project("example", "Test", "")
    admin = AdminAuthService(db, settings)
    admin.create_initial_super_admin("owner", "Test")
    vault = CredentialVault(settings)
    with db.connect() as connection:
        connection.execute("UPDATE admin_users SET totp_secret_encrypted=?", (admin._encrypt_secret("dummy"),))
        connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) "
                           "VALUES ('c','example','Channel','volcengine_ark')")
        connection.execute("INSERT INTO provider_credentials(id,channel_id,secret_ciphertext,secret_hint) "
                           "VALUES ('cred','c',?,'****')", (vault.encrypt("test-only"),))
    assert prepare(settings, False, production=True)["activeSuperAdmins"] == 1
    backup = BackupManager(db, settings)
    identifier = backup.run_backup()["lastRun"]["backupId"]
    assert backup.validate_backup(identifier)["valid"]
    settings.provider_credential_encryption_key = SecretStr(Fernet.generate_key().decode())
    with pytest.raises(ValueError, match="供应商密文"):
        prepare(settings, True, production=True)
    assert not (tmp_path / "preflight").exists()
    with pytest.raises(ApiError) as error:
        backup.validate_backup(identifier)
    assert error.value.code == "admin_backup_provider_key_mismatch"
    settings.admin_totp_encryption_key = settings.provider_credential_encryption_key
    with pytest.raises(ValueError, match="独立加密"):
        prepare(settings, False, production=True)
    settings.provider_credential_encryption_key = None
    with pytest.raises(ValueError, match="TOTP密文"):
        prepare(settings, True, production=True)
    settings.admin_totp_encryption_key = None
    (tmp_path / "admin_totp.key").rename(tmp_path / "outside.key")
    with pytest.raises(ValueError, match="缺少"):
        prepare(settings, True, production=True)
    assert not (tmp_path / "admin_totp.key").exists()
    settings.admin_totp_encryption_key = SecretStr("invalid")
    with pytest.raises(ValueError, match="格式无效"):
        prepare(settings, False, production=True)


def test_ark_preflight_checks_configuration_and_schema_without_customer_data(tmp_path):
    options = build_settings(tmp_path / "ark-preflight.db")
    key = secrets.token_hex(20)
    options.volcengine_bill_accounts_json = SecretStr(json.dumps([
        {"owner_id": "999000999", "ak": "test-only", "sk": key, "channels": {}}]))
    options.volcengine_provision_accounts_json = SecretStr(json.dumps([
        {"owner_id": "999000999", "ak": "test-iam", "sk": key, "templates": {
            "Example": {"policy": "DemoPolicy", "models": {"deepseek-v4-pro": "test-model"}, "activate": False}}}]))
    report = prepare(options, True)
    assert report["ark"] == {"schema": "ready", "billing": "ready", "billingAccounts": 1, "provision": "ready",
                             "provisionAccounts": 1, "availableTemplates": 1, "registeredKeys": 0, "sharedKeys": 0,
                             "jobsNeedingReview": 0}
    assert not any(s in json.dumps(report) for s in (key, "999000999", "test-only", "DemoPolicy", "test-model"))
    options.volcengine_bill_accounts_json = options.volcengine_provision_accounts_json = SecretStr(key)
    invalid = prepare(options, False)
    assert invalid["ark"]["billing"] == invalid["ark"]["provision"] == "invalid"
    assert key not in json.dumps(invalid)
    with Database(options.database_path).connect() as db:
        db.execute("DROP INDEX idx_ark_job_project")
    with pytest.raises(ValueError, match="方舟开户任务索引"):
        prepare(options, False)
    assert prepare(options, True)["ark"]["schema"] == "ready"
    with Database(options.database_path).connect() as db:
        db.execute("DROP TABLE ark_key_reviews")
    with pytest.raises(ValueError, match="方舟台账"):
        prepare(options, False)
    with Database(options.database_path).connect() as db:
        for name in ("ark_cloud_jobs", "ark_key_days", "ark_official_keys"):
            db.execute("DROP TABLE " + name)
    assert prepare(options, False)["ark"]["schema"] == "pending"
    assert prepare(options, True)["ark"]["schema"] == "ready"
