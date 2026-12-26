"""Terminal-only local demo. It is intentionally outside both production images."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from contextlib import asynccontextmanager, contextmanager
from urllib.parse import quote

import httpx
import uvicorn
from fastapi import Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from demo_ark import DemoArk
from demo_storage import demo_storage, sandbox_key

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "toc-portal" / "dist"
LAB = ROOT / "user-portal" / "dist" / "local"
HOST = "127.0.0.1"
PROJECT = "demo_personal"
MODEL = "glm-5.2"


def loopback_only(event, args):
    if event == "socket.connect" and isinstance(args[1], tuple) and args[1][0] not in {HOST, "::1"}:
        raise PermissionError("本地演示禁止外部连接")
    if event == "socket.getaddrinfo" and args[0] not in (HOST, "::1", "localhost", None):
        raise PermissionError("本地演示禁止外部 DNS 查询")


def build(origin):
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise SystemExit("请先安装 Node.js 22.13 或更高版本")
    for directory in (ROOT, ROOT / "toc-portal", ROOT / "user-portal"):
        if not (directory / "node_modules").is_dir():
            subprocess.run([npm, "ci"], cwd=directory, check=True)
        if directory == ROOT / "user-portal":
            subprocess.run([npm, "run", "build", "--", "--base=/lab/", "--outDir=dist/local"], cwd=directory,
                           check=True, env=dict(os.environ, VITE_API_BASE_URL="/"))
            (LAB / "loopback-only").touch()
            continue
        # Use the same HTML as the packaged site. Rewrite only the local HTTP response.
        subprocess.run([npm, "run", "build"], cwd=directory, check=True,
                       env=dict(os.environ, NEXT_PUBLIC_API_BASE_URL=origin, TOC_SITE_ORIGIN="https://api.richbest.cn"))


@contextmanager
def console():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    env = {key: value for key, value in os.environ.items()
           if key.upper() in {"SYSTEMROOT", "TEMP", "TMP", "HOME", "LOCALAPPDATA", "PATH", "USERPROFILE", "LANG"}}
    env["NODE_ENV"] = "production"
    command = ["node", "node_modules/vinext/dist/cli.js", "start", "--hostname", HOST, "--port", str(port)]
    process = subprocess.Popen(command, cwd=ROOT, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for _ in range(300):
            if process.poll() is not None:
                raise RuntimeError("本地控制台启动失败，请重新构建")
            try:
                with socket.create_connection((HOST, port), timeout=0.3):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("本地控制台启动超时")
        yield port
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def simulation(request: httpx.Request) -> httpx.Response:
    """Only fixed, local sample data. No prompt, credential or message is recorded."""
    payload = json.loads(request.content) if request.content else {}
    if request.url.path.endswith("/chat/completions"):
        identifier = "chatcmpl-local-" + secrets.token_hex(8)
        summary = {"id": identifier, "model": payload["model"]}
        usage = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        message = {"role": "assistant", "content": "本地模拟响应，已收到模型请求。"}
        if payload.get("stream"):
            parts = [
                {**summary, "choices": [{"index": 0, "delta": message, "finish_reason": None}]},
                {**summary, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": usage},
            ]
            stream = "".join("data: " + json.dumps(part) + "\n\n" for part in parts) + "data: [DONE]\n\n"
            return httpx.Response(200, content=stream, headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json={
            **summary, "choices": [{"index": 0, "message": message, "finish_reason": "stop"}], "usage": usage,
        })
    return httpx.Response(503, json={"error": {"message": "本地演示仅提供 Chat 模拟响应"}})


async def demo_asset_users(client, *, temporary):
    """Only the disposable demo receives sample bindings. Never read real cloud keys."""
    from app.project_credentials import ProjectCredentials
    from app.project_secrets import ProjectKeys

    identities = {client.settings.volcengine_access_key: (10001001, 100, None)}

    def respond(request: httpx.Request):
        action = request.url.params.get("Action")
        access = request.headers["authorization"].split("Credential=", 1)[1].split("/", 1)[0]
        if access not in identities:
            return httpx.Response(403)
        account, uid, allowed = identities[access]
        if action == "GetCallerIdentity":
            return httpx.Response(200, json={"Result": {
                "IdentityType": "User", "AccountId": account, "IdentityId": str(uid),
                "Trn": f"trn:iam::{account}:user/demo_user_{uid}",
            }})
        body = json.loads(request.content) if request.content else request.url.params
        name = body.get("ProjectName")
        if allowed and name != allowed:
            return httpx.Response(403)
        if action == "GetProject":
            return httpx.Response(200, json={"Result": {"ProjectName": name, "AccountID": account}})
        if action == "ListAssetGroups":
            return httpx.Response(200, json={"Result": {"Items": [], "TotalCount": 0}})
        return httpx.Response(503, json={"error": {"message": "本机仅模拟项目校验和素材组列表"}})

    client.transport = httpx.MockTransport(respond)
    from pydantic import SecretStr

    def configure_example(binding):
        client.settings.volcengine_onboarding_accounts_json = SecretStr(json.dumps({
            "example-account": {"project_name": "example-film", "ark_api_key": secrets.token_urlsafe(32), **binding},
        }))

    sample = ProjectKeys(secrets.token_hex(16), secrets.token_urlsafe(32))
    identities[sample.access] = (30003003, 303, "example-film")
    if not temporary:
        configure_example({"access_key_id": sample.access, "secret_access_key": sample.secret})
        return
    store = ProjectCredentials(client)
    cid = await store.stage("example-film", sample)
    await store.change(cid, 1, "activate", {
        "actor": "local-fixture", "actor_id": None, "source_ip": None, "user_agent": None,
    })
    configure_example({"credential_id": cid})
    for account, uid, name in ((10001001, 101, "demo_studio"), (20002002, 202, "demo_studio"),
                               (10001001, 103, "demo_business")):
        keys = ProjectKeys(secrets.token_hex(16), secrets.token_urlsafe(32))
        identities[keys.access] = (account, uid, name)
        cid = await store.stage(name, keys)
        if name == "demo_studio":
            await store.change(cid, 1, "activate", {
                "actor": "local-fixture", "actor_id": None, "source_ip": None, "user_agent": None,
            })


def application(directory, origin, console_port, notify, *, https_proxy=False, persistent=False):
    """Create or reopen an isolated simulator without inheriting production settings."""
    resume = (directory / "demo.db").exists()
    if resume and not persistent:
        raise RuntimeError("演示目录内已有数据库，拒绝继续")
    sys.path.insert(0, str(ROOT / "backend"))
    from app.admin_auth import AdminPrincipal
    from app.billing import current_month
    from app.config import Settings
    from app.credential_checks import verify_deployment_keys
    from app.database import Database
    from app.main import create_app
    from app.toc_phone import sms_key_matches
    from cryptography.fernet import Fernet

    class IsolatedSettings(Settings):
        @classmethod
        def settings_customise_sources(cls, settings_cls, init_settings, **kwargs):
            return (init_settings,)

    ark = DemoArk() if not persistent else None
    settings = IsolatedSettings(
        _env_file=None, database_path=directory / "demo.db", admin_backup_enabled=False, system_monitor_enabled=False,
        admin_cookie_secure=https_proxy, toc_cookie_secure=https_proxy, admin_ip_allowlist=HOST,
        trusted_proxy_cidrs=HOST if https_proxy else "", toc_public_base_url=origin, toc_shared_project_name=PROJECT,
        cors_origins=origin, toc_username_enabled=True, toc_sms_enabled=True, toc_sms_access_key=secrets.token_hex(16),
        toc_sms_secret_key=secrets.token_urlsafe(32),
        toc_sms_hmac_key=sandbox_key(directory, resume) if persistent else secrets.token_urlsafe(36),
        toc_sms_account="local", toc_sms_template_id="test", toc_sms_sign="模拟",
        toc_email_smtp_host="local.invalid", toc_email_from="local@example.test",
        volcengine_access_key=secrets.token_hex(16), volcengine_secret_key=secrets.token_urlsafe(32),
        volcengine_project_encryption_key=None if persistent else Fernet.generate_key().decode(),
        **(ark.config() if ark else {}),
    )
    database = Database(settings.database_path, toc_shared_project_name=settings.toc_shared_project_name)
    if resume:
        with database.connect() as db:
            verify_deployment_keys(settings, db)
            if not sms_key_matches(db, settings):
                raise RuntimeError("模拟库手机身份与配套密钥不匹配")
            if not db.execute("SELECT 1 FROM admin_users WHERE role='super_admin'").fetchone():
                raise RuntimeError("本机模拟库尚未完整初始化，请检查目录和备份")
    else:
        database.initialize()
        database.create_project(PROJECT, "个人工作台", "仅本机有效")
        database.create_project("demo_business", "示例业务项目", "仅本机有效")
    app = create_app(settings)
    original = app.router.lifespan_context

    def sms(request):
        body = json.loads(request.content)
        notify("短信验证码", next(iter(json.loads(body["TemplateParam"]).values())))
        return httpx.Response(200, json={"ResponseMetadata": {}, "Result": {"MessageID": ["local"]}})

    def mail(action):
        if action.purpose == "verify_email":
            notify("邮箱验证码", action.token)
        else:
            notify("重置链接", origin + "/workspace/reset-password?token=" + quote(action.token, safe=""))

    @asynccontextmanager
    async def lifespan(server):
        async with original(server):
            state = server.state
            if ark:
                state.ark_cloud.transport = httpx.MockTransport(ark.respond)
                state.ark_bills.transport = httpx.MockTransport(ark.respond)
            state.toc_email_sender.delivery = mail
            state.toc_phone.sender.transport = httpx.MockTransport(sms)
            await demo_asset_users(state.volcengine, temporary=not persistent)
            relay = state.provider_relay
            relay.transport = httpx.MockTransport(simulation)
            if resume:
                yield
                return
            admin, initial = state.admin_auth.create_initial_super_admin("owner", "本机管理员")
            fixture = AdminPrincipal(admin["id"], "owner", "本机管理员", "super_admin", "fixture", "",
                                     False, True, True)
            for project in (PROJECT, "demo_business"):
                channel = relay.create_channel(project_name=project, name="本机模拟", provider="volcengine_ark",
                                               config={}, secret=secrets.token_urlsafe(30), actor_id=admin["id"])
                relay.set_model_channel_group(project, MODEL, [{"channelId": channel["id"], "weight": 1}],
                                              True, 0, "local-fixture")
            state.billing.set_rate(MODEL, current_month(), {"rules": [
                {"metric": "input_tokens", "dimension": "", "unitSize": 1_000_000, "unitPriceYuan": "2.000000"},
                {"metric": "output_tokens", "dimension": "", "unitSize": 1_000_000, "unitPriceYuan": "8.000000"},
            ]}, fixture)
            notify("本机管理员 owner 的一次性初始密码", initial)
            yield

    app.router.lifespan_context = lifespan

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # A local browser must not be able to reach this demo through an unrelated host name.
        expected_host = origin.split("://", 1)[1]
        if request.headers.get("host") != (HOST if https_proxy else expected_host):
            return Response(status_code=403)
        if request.headers.get("origin") not in (None, origin):
            return Response(status_code=403)
        return await call_next(request)

    if not https_proxy:
        if (LAB / "loopback-only").is_file():
            app.mount("/lab", StaticFiles(directory=LAB, html=True))
        app.mount("/workspace/assets", StaticFiles(directory=DIST / "assets"))
        pages = {"": "index.html", "models": "models/index.html", "studio": "studio/index.html", "docs": "docs/index.html"}

        @app.get("/workspace")
        @app.get("/workspace/studio")
        @app.get("/workspace/docs")
        @app.get("/workspace/models")
        def canonical(request: Request):
            return RedirectResponse(request.url.replace(path=request.url.path + "/"), status_code=308)

        @app.get("/workspace/{path:path}")
        def workspace(path: str):
            html = (DIST / pages.get(path.rstrip("/"), "app/index.html")).read_text(encoding="utf-8")
            if path.rstrip("/") == "studio":
                html = html.replace("<html ", "<html data-local-lab ", 1)
            return HTMLResponse(html.replace("https://api.richbest.cn", origin),
                                headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})

        @app.get("/robots.txt")
        def robots():
            return PlainTextResponse("User-agent: *\nDisallow: /\n")

        @app.get("/{path:path}")
        async def admin(path: str, request: Request):
            if path.startswith(("api/", "v1/")):
                return Response(status_code=404)
            url = f"http://{HOST}:{console_port}/" + quote(path, safe="/-_.~")
            async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
                upstream = await client.get(url, params=request.query_params, headers={"accept": request.headers.get("accept", "*/*")})
            return Response(upstream.content, status_code=upstream.status_code,
                            headers={"Content-Type": upstream.headers.get("content-type", "application/octet-stream"),
                                     "Cache-Control": "no-store", "X-Robots-Tag": "noindex"})

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3818)
    parser.add_argument("--skip-build", action="store_true", help="使用已生成的本地前端")
    parser.add_argument("--keep-data", action="store_true", help="保留本机模拟账号、密钥设置与用量")
    args = parser.parse_args()
    if not sys.stdout.isatty() or not sys.stdin.isatty():
        raise SystemExit("本机演示须从交互终端启动，禁止将临时密码和模拟验证码重定向到日志。")
    if not 1024 <= args.port <= 65535:
        parser.error("请使用 1024 至 65535 的空闲端口")
    origin = f"http://{HOST}:{args.port}"
    if not args.skip_build:
        build(origin)
    if not (DIST / "app" / "index.html").is_file() or not (ROOT / "dist" / "server" / "index.js").is_file():
        raise SystemExit("缺少前端构建，请去掉 --skip-build 后启动")
    sys.addaudithook(loopback_only)
    with demo_storage(args.keep_data) as temp, console() as console_port:
        old = os.getcwd()
        try:
            os.chdir(temp)
            print("仅限本地演示。使用虚构号码和独立密码，模型、短信、邮件均为模拟。")
            if args.keep_data:
                print("按 Ctrl+C 停止。模拟数据将保存在", temp)
            else:
                print("火山开户与分账均为模拟。查账样例为主账号 40004004、项目 demo_film、资源 demo-direct，归属起日选前天。")
                print("按 Ctrl+C 关闭并清除临时演示库。")
            print("游客首页", origin + "/workspace/", "\n管理控制台", origin + "/")
            if (LAB / "loopback-only").is_file():
                print("本地模型测试", origin + "/lab/")
            app = application(temp, origin, console_port, lambda label, value: print(label, value, flush=True),
                              persistent=args.keep_data)
            uvicorn.run(app, host=HOST, port=args.port, proxy_headers=False, access_log=False, log_level="warning")
        finally:
            os.chdir(old)


if __name__ == "__main__":
    main()
