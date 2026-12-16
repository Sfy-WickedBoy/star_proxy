"""Immutable, encrypted Volcengine secrets outside SQLite. Only opaque refs enter the DB."""
import json
import os
import re
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from .config import Settings
from .errors import ApiError


@dataclass(frozen=True, repr=False)
class ProjectKeys:
    access: str
    secret: str

    def __post_init__(self) -> None:
        if any(not v or not isinstance(v, str) or len(v) > 512 or not v.isascii()
               or not v.isprintable() or " " in v for v in (self.access, self.secret)):
            raise ApiError("请检查 AK 和 SK 是否完整且不含空白", 422, "volc_keys_invalid")


def unavailable() -> ApiError:
    return ApiError("火山项目凭证不可用，请联系管理员检查加密配置和版本文件", 503,
                    "volc_project_credentials_unavailable")


def _cipher(settings: Settings) -> Fernet:
    key = settings.volcengine_project_encryption_key
    if not key:
        raise unavailable()
    return Fernet(key.get_secret_value())


def _directory(settings: Settings) -> Path:
    path = settings.database_path.parent / "volcengine-projects"
    if path.is_symlink():
        raise unavailable()
    return path


def _binding(row: Any, ref: str) -> list[str]:
    return [ref, row["id"], row["account_id"], row["user_id"], row["upstream_name"]]


def seal(settings: Settings, row: dict, keys: ProjectKeys) -> str:
    ref = uuid.uuid4().hex
    payload = {"binding": _binding(row, ref), "access": keys.access, "secret": keys.secret}
    data = _cipher(settings).encrypt(json.dumps(payload, separators=(",", ":")).encode())
    directory = _directory(settings)
    # Publish the DB reference only after the ciphertext has reached durable storage.
    # A crash before commit can only leave an unreferenced encrypted file.
    try:
        directory.mkdir(mode=0o700, exist_ok=True)
        path = directory / (ref + ".sealed")
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if os.name == "posix":
            dirfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
    except OSError:
        raise unavailable() from None
    return ref


def unseal(settings: Settings, row: Any, ref: str | None) -> ProjectKeys:
    if not ref or not re.fullmatch("[0-9a-f]{32}", ref):
        raise unavailable()
    path = _directory(settings) / (ref + ".sealed")
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8192:
            raise unavailable()
        payload = json.loads(_cipher(settings).decrypt(path.read_bytes()))
        if payload["binding"] != _binding(row, ref):
            raise unavailable()
        return ProjectKeys(payload["access"], payload["secret"])
    except (OSError, ValueError, TypeError, KeyError, InvalidToken):
        raise unavailable() from None


def verify_project_files(db: sqlite3.Connection, settings: Settings) -> None:
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='volcengine_credentials'").fetchone():
        return
    cursor = db.execute("SELECT * FROM volcengine_credentials")
    cursor.row_factory = sqlite3.Row
    for row in cursor:
        for ref in (row["active_ref"], row["pending_ref"]):
            if ref is not None:
                try:
                    unseal(settings, row, ref)
                except ApiError:
                    raise ValueError("火山项目密文文件缺失或与加密主密钥、项目身份不匹配") from None
