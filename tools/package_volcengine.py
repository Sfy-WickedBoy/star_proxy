"""Create a source deployment ZIP from committed paths, never from the working directory."""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import io
from pathlib import Path, PurePosixPath
import stat
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE = "star-proxy/"
LOGIN_GUIDE = "docs/个人工作台登录开通指南.md"
PATHS = (
    ".dockerignore", ".gitattributes", ".openai/hosting.json",
    "package.json", "package-lock.json", "eslint.config.mjs", "next-env.d.ts", "next.config.ts",
    "postcss.config.mjs", "tsconfig.json", "vite.config.ts", "app/", "build/", "public/", "worker/",
    "backend/.dockerignore", "backend/.env.example", "backend/Dockerfile", "backend/pyproject.toml", "backend/uv.lock",
    "backend/app/", "backend/scripts/", "backend/CLIENT_API.md", "backend/CLIENT_API.html", "backend/docs/client-api/",
    "backend/ADMIN_BILLING_API.md", "backend/ADMIN_MODEL_CHANNELS.md", "backend/ADMIN_PROVIDER_CHANNELS.md",
    "backend/DEPLOYMENT.md", "toc-portal/", "user-portal/", "tools/local_demo.py", "tools/demo_storage.py",
    "tools/verify_platform_local.py", "deploy/volcengine/compose.yaml", "deploy/volcengine/station.py",
    "deploy/volcengine/README.md", "deploy/volcengine/Dockerfile.console", "deploy/volcengine/Dockerfile.edge",
    "deploy/volcengine/Dockerfile.toc-workspace", "deploy/volcengine/nginx.conf",
    "deploy/volcengine/toc-workspace-nginx.conf", "deploy/volcengine/api-nginx.conf.template",
    "deploy/volcengine/verify_admin_auth.py", "deploy/volcengine/verify_gateway_local.py",
    "deploy/volcengine/test_station.py",
)
EXCLUDED_DIRS = {".git", ".codex-run", ".venv", "node_modules", "dist", ".next", "__pycache__", ".pytest_cache"}
EXCLUDED_SUFFIXES = {".db", ".sqlite", ".sqlite3", ".db-shm", ".db-wal", ".pem", ".key", ".pfx", ".log",
                     ".env", ".pyc", ".tsbuildinfo", ".bak", ".zip", ".p12", ".crt", ".exe"}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", *args], cwd=ROOT)


def guard(entry: zipfile.ZipInfo) -> None:
    path = PurePosixPath(entry.filename)
    if (path.is_absolute() or ".." in path.parts or "\\" in entry.filename or ":" in entry.filename
            or stat.S_ISLNK(entry.external_attr >> 16)
            or any(part.lower() in EXCLUDED_DIRS for part in path.parts)
            or path.suffix.lower() in EXCLUDED_SUFFIXES
            or (path.name.lower().startswith(".env") and path.name != ".env.example")):
        raise ValueError(f"打包清单包含不允许的路径 {path}")


def build(output: Path) -> Path:
    destination = output.resolve()
    if destination == ROOT or ROOT in destination.parents:
        raise ValueError("请将部署包放到仓库以外的独立目录")
    ref = git("rev-parse", "--verify", "HEAD").decode().strip()
    timestamp = int(git("show", "-s", "--format=%ct", ref).decode())
    date = datetime.fromtimestamp(timestamp, UTC).timetuple()[:6]
    # Older revisions predate the guide. Read it only from the release commit.
    include_guide = git("ls-tree", "-z", "--name-only", ref, "--", LOGIN_GUIDE)
    paths = (*PATHS, LOGIN_GUIDE) if include_guide else PATHS
    archive = git("archive", "--format=zip", ref, "--", *paths)
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"star-proxy-volcengine-{ref[:12]}.zip"
    checksum = target.with_name(target.name + ".sha256")
    if target.exists() or checksum.exists():
        raise FileExistsError("目标版本已存在，请换用新的导出目录")
    with tempfile.TemporaryDirectory(dir=destination) as folder, zipfile.ZipFile(io.BytesIO(archive)) as source:
        files = [entry for entry in source.infolist() if not entry.is_dir()]
        names = {entry.filename for entry in files}
        if any(path not in names for path in paths if not path.endswith("/")):
            raise ValueError("部署包缺少必需文件")
        for path in ("backend/app/data/o200k_base.tiktoken", "toc-portal/scripts/build-public.mjs",
                     "backend/scripts/platform_setup.py"):
            if source.read(path) != git("show", f"{ref}:{path}"):
                raise ValueError(f"源文件校验失败 {path}")
        temporary = Path(folder) / target.name
        with zipfile.ZipFile(temporary, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.comment = ref.encode("ascii")

            def add(name: str, content: bytes):
                file = zipfile.ZipInfo(BASE + name, date)
                file.create_system = 3
                file.external_attr = (stat.S_IFREG | 0o644) << 16
                bundle.writestr(file, content, compress_type=zipfile.ZIP_DEFLATED)

            for entry in files:
                guard(entry)
                add(entry.filename, source.read(entry))
            add("RELEASE.txt", (
                "Star Proxy · 火山引擎单机源码部署包\n"
                f"Git {ref}\n"
                "请先阅读 deploy/volcengine/README.md。\n"
                "在本目录执行 npm run demo 即可使用本机模拟服务。\n"
                "部署镜像需在目标架构构建。包内不含数据库、服务器密钥、TLS 证书或用户数据。\n"
            ).encode())
        with zipfile.ZipFile(temporary) as check:
            if check.testzip() is not None or len(check.namelist()) != len(names) + 1:
                raise ValueError("部署包校验失败")
        digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
        temporary.rename(target)
        with checksum.open("x", encoding="ascii", newline="\n") as file:
            file.write(f"{digest}  {target.name}\n")
    print(f"{len(names) + 1} files, SHA256 {digest}")
    print(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="仓库外的输出目录")
    build(parser.parse_args().output)
