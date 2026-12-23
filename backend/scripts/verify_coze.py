"""Manually exercise the four Coze text routes without touching a live database."""

import argparse
import base64
import io
import json
import os
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import SecretStr

from app.ark_coze import ALIAS, MODEL
from app.config import Settings
from app.security import generate_api_key, generate_key_id, hash_api_key


class CheckFailed(Exception):
    """Only local, non-sensitive diagnostics may reach the operator."""


def _requests():
    # Inline synthetic images avoid fetching customer media or hosting test files.
    for chat, color in ((True, "red"), (False, "blue")):
        image = io.BytesIO()
        Image.new("RGB", (128, 128), color).save(image, "PNG")
        url = "data:image/png;base64," + base64.b64encode(image.getvalue()).decode("ascii")
        question = "What color is this image? Reply with one English word."
        if chat:
            path = "/v1/chat/completions"
            options = {"max_completion_tokens": 32, "reasoning_effort": "minimal"}
            parts = [{"type": "text", "text": question},
                     {"type": "image_url", "image_url": {"url": url, "detail": "low"}}]
        else:
            path = "/v1/responses"
            options = {"max_output_tokens": 32, "reasoning": {"effort": "minimal"}, "store": False}
            parts = [{"type": "input_text", "text": question},
                     {"type": "input_image", "image_url": url, "detail": "low"}]
        key = "messages" if chat else "input"
        for stream in (False, True):
            content = "Reply only OK." if stream else parts
            body = {"model": ALIAS, "safety_identifier": "coze-check", key: [{"role": "user", "content": content}], "stream": stream, **options}
            yield path, body, "ok" if stream else color


class _CheckTransport(httpx.AsyncBaseTransport):
    """Enforce the paid request budget even if relay retry behaviour changes."""

    def __init__(self, transport: httpx.AsyncBaseTransport):
        self.transport = transport
        self.remaining = 4

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        limits = {
            "https://ark.cn-beijing.volces.com/api/v3/chat/completions": "max_completion_tokens",
            "https://ark.cn-beijing.volces.com/api/v3/responses": "max_output_tokens",
        }
        limit = limits.get(str(request.url))
        if not self.remaining or request.method != "POST" or not limit:
            raise CheckFailed("请求超出本次验收范围")
        payload = json.loads(request.content)
        if payload.get("model") != MODEL[5] or payload.get(limit) != 32:
            raise CheckFailed("上游模型或输出上限不匹配")
        self.remaining -= 1
        try:
            response = await self.transport.handle_async_request(request)
        except httpx.RequestError as error:
            print("方舟连接失败", type(error).__name__, flush=True)
            raise
        if not response.is_success:
            print("方舟 HTTP", response.status_code, flush=True)
        return response

    async def aclose(self) -> None:
        await self.transport.aclose()


def _answer(response: httpx.Response, *, chat: bool, stream: bool) -> str:
    if response.status_code != 200:
        raise CheckFailed(f"HTTP {response.status_code}")
    if not stream:
        data = response.json()
        if data.get("model") != ALIAS or not data.get("usage"):
            raise CheckFailed("缺少模型别名或平台用量")
        if chat:
            return data["choices"][0]["message"]["content"]
        return "".join(part["text"] for item in data["output"] if item["type"] == "message"
                       for part in item["content"] if part["type"] == "output_text")
    if not response.headers.get("content-type", "").startswith("text/event-stream"):
        raise CheckFailed("响应不是 SSE")
    answer = []
    complete = False
    usage = None
    for line in response.iter_lines():
        if not line.startswith("data:"):
            continue
        raw = line[5:].strip()
        if raw == "[DONE]":
            complete = complete or chat
            continue
        event = json.loads(raw)
        if "error" in event:
            raise CheckFailed("流式请求失败")
        if chat:
            if event["model"] != ALIAS:
                raise CheckFailed("Chat 别名不匹配")
            answer.extend(choice["delta"].get("content") or "" for choice in event["choices"])
            usage = event.get("usage") or usage
        elif event["type"] == "response.output_text.delta":
            answer.append(event["delta"])
        elif event["type"] == "response.completed":
            complete = event["response"]["model"] == ALIAS
            usage = event["response"].get("usage")
    if not complete or not usage:
        raise CheckFailed("缺少流式结束事件或平台用量")
    return "".join(answer)


def verify(ark_key: SecretStr, *, transport: httpx.AsyncBaseTransport) -> None:
    # Import the ASGI entry point from an empty working directory so its
    # module-level default app cannot load an operator's .env.
    with TemporaryDirectory(prefix="coze-check-") as directory:
        with chdir(directory):
            from app.main import create_app

        settings = Settings(
            _env_file=None, database_path=Path(directory) / "check.db",
            provider_credential_encryption_key=Fernet.generate_key().decode("ascii"),
            system_monitor_enabled=False, admin_backup_enabled=False,
            key_risk_webhook_url="", key_risk_webhook_secret=None, toc_sms_enabled=False,
            model_generation_timeout_seconds=90, model_stream_idle_timeout_seconds=60,
        )
        with TestClient(create_app(settings), client=("127.0.0.1", 50000)) as client:
            db = client.app.state.database
            relay = client.app.state.provider_relay
            relay.transport = _CheckTransport(transport)
            project = "coze_check"
            db.create_project(project, "Coze check", "")
            key = generate_api_key()
            db.create_api_key(generate_key_id(), "check", key[:16], hash_api_key(key), project)
            headers = {"Authorization": f"Bearer {key}"}
            channel = relay.create_channel(
                project_name=project, name="check", provider="volcengine_ark", config={},
                secret=ark_key.get_secret_value(), actor_id="check",
            )
            relay.set_model_channel_group(
                project, ALIAS, [{"channelId": channel["id"], "weight": 1}], True, 0, "check",
            )
            models = client.get("/v1/models", headers=headers).json()["data"]
            if len(models) != 1 or models[0]["id"] != ALIAS or models[0]["capabilities"] != MODEL[6]:
                raise CheckFailed("模型发现或能力不一致")
            for path, body, expected in _requests():
                print(path, "SSE" if body["stream"] else "JSON + image", flush=True)
                response = client.post(path, json=body, headers=headers)
                answer = _answer(response, chat="messages" in body, stream=body["stream"])
                if answer.strip().lower().rstrip(".!") != expected:
                    raise CheckFailed("未通过输出验证")
                with db.connect() as connection:
                    rows = connection.execute(
                        "SELECT input_tokens,output_tokens,total_tokens FROM inference_usage "
                        "WHERE request_id=? AND model_alias=? AND channel_id=? AND status='succeeded'",
                        (response.headers["x-request-id"], ALIAS, channel["id"]),
                    ).fetchall()
                if len(rows) != 1 or not all(isinstance(n, int) and n > 0 for n in rows[0]):
                    raise CheckFailed("缺少供应商用量")
                print("供应商输入、输出、总 Token", *rows[0])


def main() -> int:
    parser = argparse.ArgumentParser(description="通过临时项目验证 Coze-2.2-Turbo，最多四次付费请求")
    parser.add_argument("--confirm-paid", action="store_true", help="已取得本次付费验收授权")
    args = parser.parse_args()
    if not args.confirm_paid:
        parser.error("需要显式授权 --confirm-paid，未发起请求")
    key = os.environ.get("ARK_API_KEY", "").strip()
    if not key:
        parser.error("请通过进程环境变量 ARK_API_KEY 提供测试渠道凭证，未发起请求")
    try:
        verify(SecretStr(key), transport=httpx.AsyncHTTPTransport(retries=0, trust_env=False))
    except CheckFailed as error:
        print(f"验收失败（{error}），已停止。")
        return 1
    except Exception as error:
        # Never echo upstream bodies, request headers or exception arguments.
        print(f"验收失败（{type(error).__name__}），已停止。")
        return 1
    print("四项验收通过。未修改正式目录、项目或价目。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
