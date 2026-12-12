"""Isolated storage for loopback-only simulated sessions."""
from __future__ import annotations

import os
import secrets
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path


def sandbox_path() -> Path:
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / "StarProxy" / "sandbox"
    return Path.home() / ".local" / "share" / "star-proxy" / "sandbox"


@contextmanager
def demo_storage(persistent: bool, *, directory: Path | None = None):
    if not persistent:
        with tempfile.TemporaryDirectory(prefix="star-proxy-demo-") as temp:
            yield Path(temp)
        return

    folder = directory or sandbox_path()
    if folder.is_symlink():
        raise RuntimeError("本机模拟数据目录不能使用符号链接")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix" and folder.stat().st_mode & 0o077:
        raise RuntimeError("请限制本机模拟数据目录的读取权限")
    if any((folder / name).is_symlink() for name in ("instance.lock", "instance.lock-journal", "demo.db", "simulation.key")):
        raise RuntimeError("本机模拟存储不支持符号链接")
    # Hold a local, process-scoped exclusive lock without modifying the application database.
    with closing(sqlite3.connect(folder / "instance.lock", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            raise RuntimeError("请先关闭正在使用此模拟库的本机进程") from None
        if (folder / "demo.db").exists():
            if not (folder / "simulation.key").is_file():
                raise RuntimeError("无法确认这是模拟数据库，请检查模拟目录和配套密钥")
        elif any(item.name not in {"instance.lock", "instance.lock-journal"} for item in folder.iterdir()):
            raise RuntimeError("模拟目录中已有其他文件，请先检查原数据及备份")
        yield folder


def sandbox_key(directory: Path, resume: bool) -> str:
    path = directory / "simulation.key"
    if resume:
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("模拟数据缺少配套密钥")
        key = path.read_text(encoding="ascii").strip()
        if len(key) != 48:
            raise RuntimeError("本机模拟数据的身份密钥无效")
        return key
    key = secrets.token_urlsafe(36)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write(key)
    return key
