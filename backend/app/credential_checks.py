"""Read-only key checks for offline upgrades and encrypted backup validation."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from .config import Settings
from .project_secrets import verify_project_files


def _key(setting: SecretStr | None, file: Path, label: str) -> bytes | None:
    # Match the application fallback without creating a replacement key on this path.
    try:
        if setting and setting.get_secret_value():
            key = setting.get_secret_value().encode("ascii")
        elif file.is_symlink():
            raise ValueError
        elif file.is_file():
            key = file.read_bytes().strip()
        else:
            return None
        Fernet(key)
        return key
    except (OSError, TypeError, ValueError):
        raise ValueError(f"{label}加密密钥不可读或格式无效") from None


def _verify(connection: sqlite3.Connection, table: str, field: str, key: bytes | None, label: str) -> None:
    # These names are fixed schema constants. Older releases may lack one or both tables.
    if field not in {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}:
        return
    cipher = Fernet(key) if key else None
    for (token,) in connection.execute(f"SELECT {field} FROM {table} WHERE {field} IS NOT NULL"):
        if cipher is None:
            raise ValueError(f"缺少与数据库配套的{label}加密密钥")
        try:
            cipher.decrypt(token)
        except (InvalidToken, TypeError, ValueError):
            raise ValueError(f"{label}密文与加密密钥不匹配") from None


def verify_provider_key(connection: sqlite3.Connection, settings: Settings) -> None:
    if not connection.execute("SELECT 1 FROM provider_credentials LIMIT 1").fetchone():
        return
    key = _key(settings.provider_credential_encryption_key, settings.database_path.parent / "provider_credentials.key",
               "供应商")
    _verify(connection, "provider_credentials", "secret_ciphertext", key, "供应商")


def verify_deployment_keys(settings: Settings, connection: sqlite3.Connection | None = None) -> None:
    directory = settings.database_path.parent
    admin = _key(settings.admin_totp_encryption_key, directory / "admin_totp.key", "TOTP")
    provider = _key(settings.provider_credential_encryption_key, directory / "provider_credentials.key", "供应商")
    if admin and admin == provider:
        raise ValueError("TOTP 与供应商凭据须使用独立加密密钥")
    project = settings.volcengine_project_encryption_key
    if project and project.get_secret_value().encode() in (admin, provider):
        raise ValueError("火山项目加密密钥必须独立")
    if connection is not None:
        verify_project_files(connection, settings)
        _verify(connection, "admin_users", "totp_secret_encrypted", admin, "TOTP")
        _verify(connection, "provider_credentials", "secret_ciphertext", provider, "供应商")
