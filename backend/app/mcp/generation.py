"""Map a deliberately small tool vocabulary to existing authenticated business operations."""
import asyncio
import json
import re
import secrets
import time
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import Request
from pydantic import Field, field_validator

from .. import platform_media_fetch, vega_image
from ..billing import micros_to_yuan
from ..errors import ApiError
from ..routers import ark_compat, openai_compat, vega_images
from ..security import acquire_model_quota
from ..toc_wallet import prepare_toc_request
from ..video_access import require_access
from .access import authenticate, digest, origin
from .finance import checked
from .catalog import Args, prices

Prompt = Annotated[str, Field(min_length=1, max_length=32000)]
Url = Annotated[str, Field(min_length=9, max_length=4096)]
TaskId = Annotated[str, Field(pattern=r"^(?:img|vid)_[a-f0-9]{32}$")]
NOTE = "结果链接可能过期，请及时下载或转存。"
VIDEO = "/api/v3/contents/generations/tasks"


class Paid(Args):
    model: str = Field(min_length=1, max_length=128)
    confirm_quote: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$",
                                       description="首次省略。展示费率并取得用户明确同意后，原参数附上 quote_id。")


class Media(Paid):
    prompt: Prompt
    reference_image_urls: list[Url] = Field(default_factory=list, max_length=30)
    client_request_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,96}$")


class Image(Media):
    size: str | None = Field(default=None, max_length=32)
    n: int = Field(default=1, ge=1, le=15)


class Video(Media):
    first_frame_url: Url | None = None
    last_frame_url: Url | None = None
    reference_video_urls: list[Url] = Field(default_factory=list, max_length=10)
    reference_audio_urls: list[Url] = Field(default_factory=list, max_length=10)
    duration: Annotated[int, Field(ge=1, le=60)] | Literal["auto"] = 5
    resolution: Literal["480p", "720p", "1080p", "4k"] = "720p"
    ratio: Literal["16:9", "9:16", "1:1", "4:3", "3:4", "21:9", "adaptive"] = "16:9"
    generate_audio: bool | None = None
    seed: int | None = Field(default=None, ge=-1, le=4294967295)


class Message(Args):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=64000)


class Chat(Paid):
    messages: list[Message] = Field(min_length=1, max_length=50)
    max_tokens: int = Field(default=2048, ge=1, le=8192)
    temperature: float | None = Field(default=None, ge=0, le=2)
    reasoning_effort: Literal["low", "medium", "high"] | None = None
    target_language: str | None = Field(default=None, pattern=r"^[A-Za-z-]{2,16}$")


class GetTask(Args):
    task_id: TaskId
    wait_seconds: int = Field(default=0, ge=0, le=25)


class Cancel(Args):
    task_id: TaskId
    confirm: Literal[True]

    @field_validator("confirm", mode="before")
    @classmethod
    def explicit_boolean(cls, value):
        if value is not True:
            raise ValueError("Confirm cancellation explicitly")
        return value


def require(condition):
    if not condition:
        raise ApiError("参数与该模型的能力不匹配", 422, "mcp_capability_mismatch")


def validate_urls(urls):
    deadline = time.monotonic() + 5
    hosts = set()
    try:
        for url in urls:
            if "\\" in url or any(c.isspace() for c in url):
                raise ValueError
            host, _ = platform_media_fetch._target(url)
            if host not in hosts:
                platform_media_fetch._resolve(host, deadline)
                hosts.add(host)
    except ValueError:
        raise ApiError("请使用可公开访问的 HTTPS 素材地址", 422, "mcp_reference_invalid") from None


def chat_payload(args, caps):
    require(any(m.role == "user" and m.content.strip() for m in args.messages))
    translation = caps.get("translation") is True
    chat = caps.get("chat") and not translation
    require((chat or caps.get("responses")) and translation == bool(args.target_language))
    data = {"stream": False}
    if translation:
        require(len(args.messages) == 1 and args.temperature is None and not args.reasoning_effort)
        data["input"] = [{"role": "user", "content": [{"type": "input_text", "text": args.messages[0].content,
                         "translation_options": {"target_language": args.target_language}}]}]
    else:
        data["messages" if chat else "input"] = [m.model_dump() for m in args.messages]
        field = "max_completion_tokens" if args.model.startswith(("gpt-5", "o1", "o3", "o4")) else "max_tokens"
        data[field if chat else "max_output_tokens"] = args.max_tokens
    if args.temperature is not None:
        data["temperature"] = args.temperature
    if args.reasoning_effort:
        require(args.reasoning_effort in (caps.get("reasoningEfforts") or []))
        data["reasoning_effort" if chat else "reasoning"] = (
            args.reasoning_effort if chat else {"effort": args.reasoning_effort})
    return ("chat" if chat else "responses"), data


def image_payload(args, caps):
    refs = args.reference_image_urls
    require(caps.get("generations") and args.prompt.strip() and args.n <= caps.get("maxN", 1)
            and len(args.prompt) <= caps.get("maxPromptCharacters", 32000))
    require(refs or not caps.get("imageInputRequired"))
    if refs:
        require(caps.get("imageInput") and len(refs) <= caps.get("maxInputImages", 1)
                and len(refs) + args.n <= caps.get("maxTotalImages", 45))
        validate_urls(refs)
    data = {"prompt": args.prompt, "n": args.n, "response_format": "url"}
    if refs:
        data["image"] = refs
    if args.size:
        require(not caps.get("sizes") or args.size in caps["sizes"] or re.fullmatch(r"\d{2,5}x\d{2,5}", args.size))
        data["size"] = args.size
    return "image", data


def video_payload(args, caps):
    first, last = args.first_frame_url, args.last_frame_url
    images, videos, audio = args.reference_image_urls, args.reference_video_urls, args.reference_audio_urls
    require(args.prompt.strip() and (not last or first) and not (first and (images or videos or audio)))
    parts = [{"type": "text", "text": args.prompt}]
    urls = []
    for kind, role, links in (
        ("image_url", "first_frame", [first] if first else []),
        ("image_url", "last_frame", [last] if last else []),
        ("image_url", "reference_image", images), ("video_url", "reference_video", videos),
        ("audio_url", "reference_audio", audio),
    ):
        urls.extend(links)
        parts.extend({"type": kind, "role": role, kind: {"url": url}} for url in links)
    kinds = [p["type"].removesuffix("_url") for p in parts]
    require(all(caps.get(k) for k in kinds) and len(parts) <= caps.get("maxContent", 51)
            and all(kinds.count(k) <= caps.get(limit, 51) for k, limit in
                    (("image", "maxImages"), ("video", "maxVideos"), ("audio", "maxAudios")))
            and (not caps.get("imageRequired") or "image" in kinds)
            and (not audio or caps.get("audioOnly") or images or videos)
            and args.resolution in caps.get("resolutions", [])
            and (args.generate_audio is None or caps.get("generateAudio"))
            and (args.seed is None or caps.get("seed", True)))
    duration = -1 if args.duration == "auto" else args.duration
    require((duration == -1 and caps.get("smartDuration"))
            or caps.get("durationMin", 1) <= duration <= caps.get("durationMax", 60))
    validate_urls(urls)
    return "video", {"content": parts, "duration": duration, "resolution": args.resolution, "ratio": args.ratio,
                     **args.model_dump(include={"generate_audio", "seed"}, exclude_none=True)}


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def estimate(rules, payload):
    if len(rules) == 1 and not rules[0]["dimension"]:
        price = rules[0]
        count = {"image": payload.get("n"), "video_second": payload.get("duration")}.get(price["metric"])
        if count and count > 0:
            return f'{Decimal(price["effective_price_yuan"]) * count / price["unit_size"]:.6f}'
    return None


def prepare(request, conn, items, args):
    item = next((m for m in items if m["id"] == args.model), None)
    if not item:
        raise ApiError("当前项目未开通该模型", 403, "model_not_enabled")
    kind, builder = {Chat: ("text", chat_payload), Image: ("image", image_payload),
                     Video: ("video", video_payload)}[type(args)]
    require(item["modality"] == kind)
    operation, data = builder(args, item["capabilities"])
    data.update(model=args.model, safety_identifier="mcp_" + digest("mcp:user:" + conn.account)[:40])
    book = prices(request, conn, [item])
    rules = book["data"][0]["prices"]
    reservation = None
    if conn.key.toc_account_id:
        model = request.app.state.toc_model_catalog.get_model(conn.key.project_name, args.model)
        if not model:
            raise ApiError("个人钱包暂不支持此模型", 422, "toc_model_not_billable")
        _, _, micros, _ = prepare_toc_request(model, operation, data, request_bytes=len(encoded(data)))
        reservation = micros_to_yuan(micros)
    # Only the digest of the normalized parameters is needed for confirmation.
    quote = args.confirm_quote or secrets.token_hex(16)
    payload_hash = digest(json.dumps([data, getattr(args, "client_request_id", None)], sort_keys=True))
    rate_hash = digest(json.dumps([book["month"], rules, reservation, book["billing_enabled"]], sort_keys=True))
    with request.app.state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        checked(request, db, conn.id, "generate", conn.account)
        db.execute("DELETE FROM mcp_quotes WHERE expires<=unixepoch()")
        if not args.confirm_quote:
            if db.execute("SELECT COUNT(*) FROM mcp_quotes WHERE connection_id=? AND submitted IS NULL",
                          (conn.id,)).fetchone()[0] >= 100:
                raise ApiError("待确认报价数量已达上限，请等待旧报价过期", 429, "mcp_quote_limit",
                               headers={"Retry-After": "300"})
            db.execute("""INSERT INTO mcp_quotes(id,connection_id,operation,payload_hash,price_hash,expires)
                        VALUES (?,?,?,?,?,unixepoch()+300)""", (quote, conn.id, operation, payload_hash, rate_hash))
            return {"status": "awaiting_confirmation", "model": args.model, "quote_id": quote,
                    "operation": operation, "prices": rules or None, "currency": "CNY", "tax_inclusive": False,
                    "month": book["month"], "expires_in": 300,
                    "estimated_cost_yuan": estimate(rules, data), "reservation_yuan": reservation,
                    "note": "未提交。价格未含税，缺价或总价未知仍可能扣费，按实际使用结算。",
                    "next_action": "展示费用并等待用户明确同意，5 分钟内附 confirm_quote 和原参数提交。"}
        changed = db.execute("""UPDATE mcp_quotes SET submitted=unixepoch()
                    WHERE id=? AND connection_id=? AND operation=? AND payload_hash=? AND price_hash=?
                    AND submitted IS NULL AND expires>unixepoch()""",
                             (quote, conn.id, operation, payload_hash, rate_hash)).rowcount
        if not changed:
            raise ApiError("报价已使用、过期或内容变更，先核对原记录", 409, "mcp_quote_invalid")
    ticket = "mcp-" + digest(getattr(args, "client_request_id", None) or quote)
    use_async = (kind == "image" and args.model in vega_image.MODELS and item["capabilities"].get("asyncTasks")
                 and not conn.key.toc_account_id)
    return operation, data, ticket, use_async, estimate(rules, data)


def business_request(request, path, method, data=None):
    # Give the existing handler its actual method and business payload. Share
    # the outer request's ID, quota lifetime and risk/logging state, not headers.
    request.state.mcp_route = path
    request.state.mcp_method = method
    body = encoded(data) if data else b""

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    return Request({**request.scope, "path": path, "method": method, "headers": [], "query_string": b""}, receive)


def usage(data):
    raw = data.get("usage") or {}
    result = {}
    for name, source in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                         ("total_tokens", "total_tokens"), ("output_images", "output_images"),
                         ("video_seconds", "output_video_seconds")):
        value = raw.get(name, raw.get(source))
        result[name] = value if type(value) in (int, float) and value >= 0 else None
    return result


def media(request, url):
    if isinstance(url, str) and url.startswith("/v1/media/"):
        return origin(request) + url
    if isinstance(url, str) and url.startswith("https://"):
        return url
    return None


def task_result(request, data, operation):
    status = "cancelled" if data["status"] == "canceled" else data["status"]
    result = data.get("result") or data
    if operation == "video":
        raw = [(data.get("content") or {}).get(name) for name in ("video_url", "last_frame_url")]
    else:
        raw = [r.get("url") for r in result.get("data", []) if isinstance(r, dict)]
    urls = [url for value in raw if (url := media(request, value))]
    active = status in ("queued", "running")
    return {"task_id": data["id"], "operation": operation, "model": data.get("model"), "status": status,
            "result_urls": urls, "usage": usage(result), "progress_percent": data.get("progress"),
            "poll_after_seconds": 5 if active else None, "note": NOTE,
            "next_action": "稍后调用 get_task，勿重复创建" if active else ("展示结果" if urls else "核对任务记录")}


async def generate(request, conn, items, args):
    prepared = await asyncio.to_thread(prepare, request, conn, items, args)
    if isinstance(prepared, dict):
        return prepared
    operation, data, ticket, use_async, estimated_cost = prepared
    principal = conn.key
    if operation == "video":
        req = business_request(request, VIDEO, "POST", data)
        response = await ark_compat.create_video_task(req, principal, data, ticket)
        task_id = json.loads(response.body)["id"]
        current = request.app.state.provider_relay.get_local_task(principal, task_id)
        return dict(task_result(request, {"id": task_id, "status": current["status"], "model": args.model}, "video"),
                    estimated_cost_yuan=estimated_cost, next_action="调用 get_task 查看最新状态和结果，勿重复创建")
    if operation == "image":
        if use_async:
            req = business_request(request, "/v1/images/tasks", "POST", data)
            result = await vega_images.create_image_task(req, principal, data, ticket)
            return dict(task_result(request, result, "image"), estimated_cost_yuan=estimated_cost)
        req = business_request(request, "/v1/images/generations", "POST", data)
        response = await openai_compat.images_generations(req, principal, data, ticket)
        output = json.loads(response.body)
        urls = [url for image in output.get("data", []) if (url := media(request, image.get("url")))]
        task_id = request.app.state.toc_wallet.find_task_id(principal.id, "image", ticket)
        return {"model": args.model, "status": "succeeded", "images": [{"url": u} for u in urls],
                "usage": usage(output), "task_id": task_id, "note": NOTE,
                "next_action": "展示结果" if urls else "结果链接暂不可用，请核对任务记录，勿重复生成"}
    chat = operation == "chat"
    req = business_request(request, "/v1/chat/completions" if chat else "/v1/responses", "POST", data)
    handler = openai_compat.chat_completions if chat else openai_compat.responses
    response = await handler(req, principal, data)
    output = json.loads(response.body)
    if chat:
        content = output["choices"][0]["message"]["content"]
    else:
        content = output.get("output_text") or "\n".join(
            block["text"] for entry in output.get("output", []) if entry.get("type") == "message"
            for block in entry.get("content", []) if block.get("type") == "output_text")
    if not isinstance(content, str) or not content:
        raise ApiError("请核对调用记录", 502, "mcp_result_unknown")
    return {"model": args.model, "content": content[:32000], "truncated": len(content) > 32000,
            "usage": usage(output), "status": "succeeded"}


async def task(request, conn, args):
    state, principal, ident = request.app.state, conn.key, args.task_id
    if ident.startswith("vid_"):
        require_access(request, principal)
    row = state.provider_relay.get_local_task(principal, ident)
    video = row["operation"] == "video"
    if (video and not ident.startswith("vid_")) or (not video and row["operation"] != "image"):
        raise ApiError("任务不存在", 404, "mcp_task_not_found")
    if isinstance(args, Cancel):
        require(video)
        if row["status"] in ("queued", "running"):
            req = business_request(request, VIDEO + "/{task_id}", "DELETE")
            await ark_compat.delete_video_task(ident, req, principal)
        row = state.provider_relay.get_local_task(principal, ident)
        return {"task_id": ident, "status": "cancelled" if row["status"] == "canceled" else row["status"]}
    if args.wait_seconds and row["status"] in ("queued", "running"):
        end = time.monotonic() + args.wait_seconds
        while (remaining := end - time.monotonic()) > 0:
            await asyncio.sleep(min(remaining, 2))
            row = state.provider_relay.get_local_task(principal, ident)
            if row["status"] not in ("queued", "running"):
                break
        if (await asyncio.to_thread(authenticate, request)).id != conn.id:
            raise ApiError("连接已失效", 401, "mcp_token_invalid")
    if video:
        req = business_request(request, VIDEO + "/{task_id}", "GET")
        data = await ark_compat.get_video_task(ident, req, principal)
    elif row["model_alias"] in vega_image.MODELS and json.loads(row["metadata_json"] or "{}").get("vegaAsync"):
        req = business_request(request, "/v1/images/tasks/{task_id}", "GET")
        data = await vega_images.get_image_task(req, principal, ident)
    else:
        # Only reissue public links from the saved response. Never resubmit an image.
        req = business_request(request, "/mcp", "GET")
        state.model_rate.check(principal, row["model_alias"], "query", existing_task=True, request_state=req.scope["state"])
        await acquire_model_quota(req, principal)
        data = {"id": ident, "status": row["status"], "model": row["model_alias"]}
        response = json.loads(row["metadata_json"] or "{}").get("response")
        if row["status"] == "succeeded" and isinstance(response, dict):
            data["result"] = await asyncio.to_thread(state.provider_relay._public_image_response, ident, response)
    return task_result(request, data, row["operation"])
