"""Explicit release operations for a single Volcengine ECS instance. No automatic deployment."""
from __future__ import annotations

import argparse
import base64
import ipaddress
import os
from pathlib import Path
import secrets
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DOMAIN = "api.richbest.cn"


def generate_environment(home: Path, allowlist: str, project: str):
    """Only initialize a fresh host. Never overwrite existing keys or database files."""
    shared, data = home / "shared", home / "data"
    if any(folder.is_symlink() or ROOT in folder.resolve().parents for folder in (shared, data)):
        raise ValueError("生产配置及数据须放在发布目录之外的独立路径")
    if data.exists() and any(data.iterdir()):
        raise ValueError("已有数据，必须使用与数据库配套的原配置和密钥")
    if (shared / "backend.env").exists():
        raise ValueError("原配置已经存在，未生成或覆盖任何密钥")
    if len(project) > 128 or "\n" in project or "\r" in project or not project.isascii() or any(
        not (ch.isalnum() or ch in "_-.") for ch in project
    ):
        raise ValueError("请填写有效的专用资源项目标识")
    ips = [str(ipaddress.ip_network(item.strip(), strict=True)) for item in allowlist.split(",")] if allowlist else []
    if len(ips) > 64:
        raise ValueError("最多允许 64 条管理端访问规则")
    overrides = {
        "DATABASE_PATH": "/app/data/avatar_proxy.db", "ADMIN_BACKUP_DIRECTORY": "/app/data/backups",
        "VOLCENGINE_ACCESS_KEY": "", "VOLCENGINE_SECRET_KEY": "", "TOS_BUCKET": "", "TOS_PUBLIC_BASE_URL": "",
        "ADMIN_IP_ALLOWLIST": ",".join(ips), "TOC_SHARED_PROJECT_NAME": project,
        "TOC_PUBLIC_BASE_URL": "https://" + DOMAIN, "CORS_ORIGINS": "https://" + DOMAIN,
        "TOC_SMS_ENABLED": "false", "TOC_SMS_HMAC_KEY": secrets.token_urlsafe(36),
        "TOC_WECHAT_ENABLED": "false", "TOC_WECHAT_HMAC_KEY": secrets.token_urlsafe(36),
        "PROVIDER_CREDENTIAL_ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        "VOLCENGINE_PROJECT_ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        "ADMIN_TOTP_ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
    }
    result = []
    for line in (ROOT / "backend" / ".env.example").read_text(encoding="utf-8").splitlines():
        key, separator, _ = line.partition("=")
        if separator and key in overrides:
            line = key + "=" + overrides.pop(key)
        result.append(line)
    if overrides:
        raise ValueError("配置样例缺少必要字段，未创建配置")
    shared.mkdir(mode=0o700, parents=True, exist_ok=True)
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = shared / "backend.env"
    fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(result) + "\n")
    print("已生成独立的服务器配置，请安全备份并补全外部服务参数。微信和短信默认关闭。")


def main():
    parser = argparse.ArgumentParser(description="火山引擎单实例部署工具，每次只执行指定步骤")
    parser.add_argument("command", choices=["init", "config", "build", "prepare", "check", "start", "owner", "status", "project-key"])
    parser.add_argument("--admin-ips", default="", help="仅首次 init 使用，英文逗号分隔的 IPv4、IPv6 或 CIDR")
    parser.add_argument("--project", default="", help="仅首次 init 使用，已核实的个人工作台专用火山项目名")
    parser.add_argument("--username", default="owner")
    parser.add_argument("--display-name", default="平台管理员")
    parser.add_argument("--require-workspace", action="store_true", help="check 时要求管理员及个人工作台就绪")
    parser.add_argument("--existing", action="store_true", help="prepare 时必须找到既有数据库，适合升级")
    args = parser.parse_args()
    if (args.admin_ips or args.project) and args.command != "init":
        parser.error("--admin-ips 和 --project 仅供 init 使用，已有服务器请更新受保护的配置")
    if args.existing and args.command != "prepare":
        parser.error("--existing 仅供 prepare 使用")
    if args.require_workspace and args.command != "check":
        parser.error("--require-workspace 仅供 check 使用")
    home = Path(os.environ.get("PROXY_HOME") or "/opt/avatar-proxy").resolve()
    if args.command == "init":
        generate_environment(home, args.admin_ips, args.project)
        return
    if os.environ.get("PUBLIC_BASE_URL", "https://" + DOMAIN).rstrip("/") != "https://" + DOMAIN:
        raise ValueError("请同步修改证书、网关、公开站点地址和 API 同源检查后再变更域名")
    env_file = home / "shared" / "backend.env"
    if not env_file.is_file() or env_file.is_symlink():
        raise ValueError("缺少独立的 shared/backend.env 配置文件")
    if os.name == "posix" and env_file.stat().st_mode & 0o077:
        raise ValueError("请将 shared/backend.env 权限限制为 0600")
    env = dict(os.environ, PROXY_HOME=str(home), COMPOSE_DISABLE_ENV_FILE="1")

    def compose(*arguments, capture=False):
        cmd = ["docker", "compose", "-p", "avatar-proxy", "-f", str(HERE / "compose.yaml"), *arguments]
        return subprocess.run(cmd, cwd=HERE, check=True, text=True, env=env,
                              stdout=subprocess.PIPE if capture else None).stdout

    compose("config", "--quiet")
    check = ["python", "-m", "scripts.platform_setup", "--production"]
    if args.command == "config":
        print("Compose 配置有效，未启动任何服务")
    elif args.command == "build":
        compose("build")
    elif args.command == "prepare":
        data = home / "data"
        if not data.is_dir() or data.is_symlink():
            raise ValueError("请先确认数据目录及持久卷挂载")
        if args.existing and not (data / "avatar_proxy.db").is_file():
            raise ValueError("没有找到待升级的 avatar_proxy.db，未执行初始化")
        if compose("ps", "-q", "api", capture=True).strip():
            raise ValueError("请等待所有长请求结束，停止旧 API 后再做离线备份和迁移")
        # Only initialize the ownership of an empty data mount. Keep existing volumes unchanged.
        if not any(data.iterdir()):
            compose("run", "--rm", "--no-deps", "-T", "--user", "root", "api", "python", "-c",
                    "import os,pwd; u=pwd.getpwnam('appuser'); os.chown('/app/data',u.pw_uid,u.pw_gid)")
        elif not (data / "avatar_proxy.db").is_file():
            raise ValueError("数据目录非空但缺少 avatar_proxy.db，请检查挂载及原数据库")
        compose("run", "--rm", "--no-deps", "-T", "api", *check, "--prepare")
    elif args.command == "check":
        if args.require_workspace:
            check.append("--require-workspace")
        compose("run", "--rm", "--no-deps", "-T", "api", *check)
    elif args.command == "start":
        certs = Path("/etc/letsencrypt/live") / DOMAIN
        if not all((certs / name).is_file() for name in ("fullchain.pem", "privkey.pem")):
            raise ValueError("未找到网关对应的 HTTPS 证书")
        compose("run", "--rm", "--no-deps", "-T", "api", *check)
        compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "180")
        compose("exec", "-T", "api-gateway", "nginx", "-t")
    elif args.command == "project-key":
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise ValueError("仅允许在交互终端登记火山项目凭证")
        compose("exec", "api", "python", "-m", "app.volcengine_cli")
    elif args.command == "owner":
        if not sys.stdout.isatty():
            raise ValueError("初始密码仅允许在交互终端领取")
        compose("exec", "api", "python", "-m", "app.admin_cli", "create", "--username", args.username,
                "--display-name", args.display_name)
    else:
        compose("ps")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"操作未完成。{error}", file=sys.stderr)
        raise SystemExit(1) from error
