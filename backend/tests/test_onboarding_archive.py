import json
from contextlib import closing

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.credential_checks import verify_deployment_keys
from app.errors import ApiError
from app.onboarding_archive import txt_account
from app.provider_relay import CredentialVault
from test_onboarding import BASE, ISSUE, ORDER, PROJECT, _import_txt, _txt_body, center, txt


SPEC = {k: v for k, v in ORDER.items() if k != "credentialRef"}


def test_txt_migration_original_backup_and_wrong_key(center, txt):
    # Upgrade from the schema that already had reference-based orders.
    with center.db.connect() as db:
        db.execute("DROP TABLE customer_onboarding_txt")
        db.execute("ALTER TABLE customer_onboardings DROP COLUMN iam_credential_id")
        db.execute("INSERT INTO customer_onboardings(id,project_name,credential_ref,spec_json,stage) "
                   "VALUES ('old','Legacy','legacy',?,'cancelled')", (json.dumps(SPEC),))
    center.db.initialize()
    source = _txt_body(txt, encoding="gbk") + b"  \r\n\r\n"
    order = _import_txt(center.owner, source, SPEC).json()["order"]
    assert "credentialRef" not in order["spec"]
    ref = "txt:" + order["id"]
    assert "txtArchived" not in center.owner.get(BASE).json()["orders"][-1]
    center.db.initialize()
    center.db.initialize()
    settings = center.state.settings
    vault = CredentialVault(settings)
    with center.db.connect() as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert not db.execute("SELECT 1 FROM provider_credentials").fetchone()
        dump = "\n".join(db.iterdump())
        assert all(value not in dump for value in txt.values())
        assert txt_account(db, vault, ref, PROJECT, require_ark=True)["ark_api_key"] == txt["apiKey"]
        with pytest.raises(ApiError, match="解密"):
            txt_account(db, vault, ref, PROJECT.lower())
        with pytest.raises(ApiError, match="专用开通凭证"):
            txt_account(db, vault, "txt:missing", PROJECT)
        verify_deployment_keys(settings, db)

    backup = center.state.backup
    backup.run_backup()
    item = backup.list_backups()[0]
    assert backup.validate_backup(item["id"])["valid"]
    with closing(backup._read_only_connection(backup.directory / item["databaseFile"])) as db:
        token = db.execute("SELECT source_ciphertext FROM customer_onboarding_txt").fetchone()[0]
        assert vault.open_record(f"{ref}:{PROJECT}:source", token) == source
        with pytest.raises(ApiError, match="解密"):
            vault.open_record(f"{ref}:{PROJECT}:ark", token)
        settings.provider_credential_encryption_key = SecretStr(Fernet.generate_key().decode())
        with pytest.raises(ValueError, match="开通单"):
            verify_deployment_keys(settings, db)
    with pytest.raises(ApiError) as failure:
        backup.validate_backup(item["id"])
    assert failure.value.code == "admin_backup_provider_key_mismatch"


def test_txt_rollback_retry_and_cancellation(center, txt, monkeypatch):
    source = _txt_body(txt)

    def fail(*args, **kwargs):
        raise ApiError("模拟审计写入失败", 503, "unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(center.db, "write_admin_audit", fail)
        assert _import_txt(center.owner, source, SPEC).status_code == 503
    with center.db.connect() as db:
        for table in ("customer_onboardings", "customer_onboarding_txt"):
            assert not db.execute(f"SELECT 1 FROM {table}").fetchone()
    first = _import_txt(center.owner, source, SPEC).json()["order"]
    cancelled = center.owner.post(BASE + "/" + first["id"] + "/cancel", json={**center.auth(), "stage": "project"})
    assert cancelled.json()["order"]["txtArchived"] is True
    with center.db.connect() as db:
        row = db.execute("SELECT * FROM customer_onboarding_txt").fetchone()
        assert row["source_ciphertext"] and not row["iam_ciphertext"] and not row["ark_ciphertext"]
    second = _import_txt(center.owner, source, SPEC).json()["order"]
    assert second["id"] != first["id"]
    url = BASE + "/" + second["id"]
    assert center.worker.post(url + "/project").is_success
    assert center.owner.post(url + "/channel", json=center.auth()).is_success
    with center.db.connect() as db:
        row = db.execute("SELECT * FROM customer_onboarding_txt WHERE order_id=?", (second["id"],)).fetchone()
        assert row["source_ciphertext"] and row["iam_ciphertext"] and not row["ark_ciphertext"]
        db.execute("UPDATE customer_onboarding_txt SET iam_ciphertext=source_ciphertext WHERE order_id=?",
                   (second["id"],))
        with pytest.raises(ValueError, match="开通单密文"):
            verify_deployment_keys(center.state.settings, db)
    result = center.worker.post(url + "/issue", json=ISSUE)
    assert result.status_code == 503 and not center.db.list_api_keys()
    with center.db.connect() as db:
        db.execute("DELETE FROM customer_onboarding_txt WHERE order_id=?", (second["id"],))
        with pytest.raises(ValueError, match="专用凭证缺失"):
            verify_deployment_keys(center.state.settings, db)
