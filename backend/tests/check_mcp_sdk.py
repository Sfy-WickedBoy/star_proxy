"""Explicit loopback acceptance: run pytest tests/check_mcp_sdk.py in backend.

The SDK runs in a separate uv environment. Its only HTTP transport maps the fixture's
HTTPS issuer to a random loopback port. No provider, real login, or public callback.
"""
import asyncio
import json
import logging
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
from threading import Thread
import time
from urllib.parse import parse_qs, urlsplit


async def check_client():
    import httpx
    from mcp import ClientSession
    from mcp.client.auth import OAuthClientProvider
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared.auth import OAuthClientMetadata

    logging.disable(logging.CRITICAL)
    cfg = json.load(sys.stdin)
    origin = cfg["issuer"]

    class Loopback(httpx.AsyncHTTPTransport):
        def __init__(self):
            ca = cfg.get("ca")
            super().__init__(verify=ssl.create_default_context(cafile=ca) if ca else True, trust_env=False)

        async def handle_async_request(self, req):
            assert str(req.url).startswith(origin + "/")
            scheme = "https" if cfg.get("ca") else "http"
            local = req.url.copy_with(scheme=scheme, host="127.0.0.1", port=cfg["port"])
            return await super().handle_async_request(httpx.Request(
                req.method, local, headers=req.headers, content=await req.aread(),
            ))

    class Memory:
        tokens = info = None

        async def get_tokens(self):
            return self.tokens

        async def get_client_info(self):
            return self.info

        async def set_tokens(self, value):
            self.tokens = value

        async def set_client_info(self, value):
            self.info = value

    callback = {}

    async def approve(url):
        async with httpx.AsyncClient(transport=Loopback(), trust_env=False, cookies=cfg["cookies"]) as browser:
            response = await browser.get(url)
            assert response.status_code == 303
            if cfg.get("ca"):
                page = await browser.get(response.headers["location"])
                assert page.status_code == 200 and page.headers["x-frame-options"] == "DENY"
                assert "no-store" in page.headers["cache-control"]
            params = parse_qs(urlsplit(response.headers["location"]).query)
            path = origin + "/api/customer/mcp/consents/" + params["request"][0]
            assert (await browser.get(path)).json()["client"] == "SDK test"
            answer = await browser.post(path, headers={"Origin": origin, "X-CSRF-Token": cfg["cookies"]["toc_csrf"]},
                                        json={"selection": {"key_id": cfg["key"], "scopes": ["catalog", "generate"]}})
            assert answer.status_code == 200
            callback.update(parse_qs(urlsplit(answer.json()["redirect"]).query))

    async def receive():
        return callback["code"][0], callback["state"][0]

    endpoint = origin + "/mcp"
    storage = Memory()
    auth = OAuthClientProvider(
        endpoint, OAuthClientMetadata(redirect_uris=["https://client.example.test/sdk-callback"],
                                      token_endpoint_auth_method="none", client_name="SDK test", scope="catalog generate"),
        storage, redirect_handler=approve, callback_handler=receive,
    )
    for mode in ("manual", "oauth"):
        opts = {"headers": cfg["headers"]} if mode == "manual" else {"auth": auth}
        async with httpx.AsyncClient(transport=Loopback(), trust_env=False, **opts) as client:
            async with streamable_http_client(endpoint, http_client=client) as (read, write, session_id):
                async with ClientSession(read, write) as session:
                    handshake = await session.initialize()
                    assert handshake.serverInfo.name == "star-proxy" and session_id() is None
                    await session.send_ping()
                    if mode == "manual":
                        assert len((await session.list_tools()).tools) == 5
                        async with httpx.AsyncClient(transport=Loopback(), trust_env=False, cookies=cfg["cookies"]) as web:
                            path = origin + "/api/customer/mcp/connections/" + cfg["connection"] + "/generation"
                            changed = await web.put(path, headers={"Origin": origin, "X-CSRF-Token": cfg["cookies"]["toc_csrf"]},
                                                    json={"enabled": True})
                            assert changed.status_code == 200
                    tools = await session.list_tools()
                    entry = next(t for t in tools.tools if t.name == "open_studio")
                    uri = entry.meta["ui"]["resourceUri"]
                    assert uri in {str(r.uri) for r in (await session.list_resources()).resources}
                    resource = (await session.read_resource(uri)).contents[0]
                    assert resource.mimeType == "text/html;profile=mcp-app" and "ui/initialize" in resource.text
                    assert {"generate", "chat_model", "studio_assistant", "get_studio_context"} <= {
                        t.name for t in tools.tools
                    }
                    assistant = next(t for t in tools.tools if t.name == "studio_assistant")
                    assert assistant.meta["ui"]["visibility"] == ["app"]
                    state = await session.call_tool("studio_assistant", {"action": "read"})
                    assert not state.isError and not state.structuredContent["history"]
                    assert "glm-5.2" in state.structuredContent["models"]
                    private = await session.call_tool("get_studio_context", {})
                    assert private.isError and private.structuredContent["code"] == "mcp_no_handoff"
                    chat = next(t for t in tools.tools if t.name == "chat_model")
                    assert chat.inputSchema["properties"]["model"]["enum"] == ["glm-5.2"]
                    mismatch = await session.call_tool("chat_model", {"model": "unavailable",
                                                        "messages": [{"role": "user", "content": "hello"}]})
                    assert mismatch.isError and mismatch.structuredContent["code"] == "mcp_model_unavailable"
                    assert mismatch.structuredContent["available_models"] == ["glm-5.2"]
                    models = await session.call_tool("list_models", {"summary_only": True})
                    assert not models.isError and models.structuredContent["summary"]["total"] == 1
                    args = {"kind": "text", "prompt": "loopback acceptance"}
                    preview = await session.call_tool("generate", args)
                    assert not preview.isError and preview.structuredContent["status"] == "awaiting_confirmation"
                    confirmed = dict(args, model=preview.structuredContent["model"],
                                     confirm_quote=preview.structuredContent["quote_id"])
                    result = await session.call_tool("generate", confirmed)
                    assert not result.isError and result.structuredContent["content"] == "ok"
                    denied = await session.call_tool("get_usage", {})
                    assert denied.isError and denied.structuredContent["http_status"] == 403
    assert storage.tokens.refresh_token and set(storage.tokens.scope.split()) == {"catalog", "generate"}


if __name__ == "__main__":
    try:
        asyncio.run(check_client())
    except BaseException as exc:
        # Do not print requests, tokens, browser state or chained protocol errors.
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        frame = exc.__traceback__
        while frame:
            print(Path(frame.tb_frame.f_code.co_filename).name, frame.tb_lineno, file=sys.stderr)
            frame = frame.tb_next
        print(type(exc).__name__, file=sys.stderr)
        sys.exit(1)
else:
    import httpx
    import uvicorn
    from test_mcp import CONNECTIONS, client, issue, owner
    from test_billing import PASSWORD
    from test_toc_model_requests import _successful_chat

    def run_sdk(cfg):
        subprocess.run(["uv", "run", "--no-project", "--no-env-file", "--with", "mcp==1.30.0",
                        "python", "-B", str(Path(__file__).resolve())], check=True,
                       input=json.dumps(cfg).encode(), timeout=120)

    def test_sdk_and_admin_sessions(owner, monkeypatch):
        c = owner
        relay = c.app.state.provider_relay
        channel = relay.create_channel(project_name="drama_prod", name="sdk", provider="volcengine_ark",
                                       config={}, secret="mock-ark-channel-abcdefgh", actor_id="test-super-admin")
        relay.set_model_channel_group("drama_prod", "glm-5.2", [{"channelId": channel["id"], "weight": 1}],
                                      True, 0, "test-admin")
        relay.transport = httpx.MockTransport(_successful_chat)
        config = uvicorn.Config(c.app, access_log=False, log_config=None, proxy_headers=False, lifespan="off")
        server = uvicorn.Server(config)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 20
                while not server.started:
                    assert thread.is_alive() and time.monotonic() < deadline
                    time.sleep(0.05)
                cfg = {"port": port, "issuer": c.app.state.settings.toc_public_base_url, "key": c.film,
                       "headers": issue(c, scopes=["catalog"]),
                       "connection": c.get(CONNECTIONS).json()["connections"][0]["id"],
                       "cookies": {k: c.cookies[k] for k in ("toc_session", "toc_csrf")}}
                root = Path(__file__).resolve().parents[2]
                subprocess.run([sys.executable, "-B", str(root / "deploy/volcengine/verify_admin_auth.py"),
                                "--base-url", f"http://127.0.0.1:{port}", "--username", "test-admin", "--expect-no-store"],
                               check=True, env=dict(os.environ, ADMIN_VERIFY_PASSWORD=PASSWORD, NO_PROXY="127.0.0.1"),
                               timeout=30)
                nginx = os.environ.get("MCP_TEST_NGINX")
                if not nginx:
                    run_sdk(cfg)
                else:
                    monkeypatch.syspath_prepend(str(root / "deploy/volcengine"))
                    from verify_gateway_local import echo, gateway
                    with echo() as (unused, calls), gateway(nginx, unused, port, unused) as (tls, _, directory):
                        run_sdk(dict(cfg, port=tls, ca=str(directory / "cert.pem")))
                        assert not calls
                        log = (directory / "logs/access.log").read_bytes()
                        assert b"service=mcp" in log and b"service=oauth" in log
                        if any(marker in log for marker in (b"state=", b"request=", b"vap_live_", b"mcpa_",
                                                            b"mcpc_", b"mcpr_", b"toc_session", b"toc_csrf")):
                            raise AssertionError("Unexpected credential or query in gateway log")
                with c.app.state.database.connect() as db:
                    assert db.execute("SELECT COUNT(*) FROM inference_usage WHERE api_key_id=?", (c.film,)).fetchone()[0] == 2
            finally:
                server.should_exit = True
                thread.join(15)
                assert not thread.is_alive()
