"""One-shot image quotes for the single-user Windows MCP adapter."""
import asyncio
import ctypes
import hashlib
import os
import re
import time
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

import httpx
from pydantic import Field


def local_user():
    path = Path(os.environ["LOCALAPPDATA"]) / "star-proxy" / "mcp-user"
    path.parent.mkdir(exist_ok=True)
    try:
        with path.open("x", encoding="ascii") as file:
            file.write(uuid.uuid4().hex)
    except FileExistsError:
        pass
    return "mcp-" + uuid.UUID(path.read_text(encoding="ascii")).hex


def approve(payload, amount):
    text = (f"生成 1 张图片，预计 {amount} 元（未含税，按实际用量结算）。\n"
            f"模型 {payload['model']}，尺寸 {payload['size']}，参考图 {len(payload.get('image', []))} 张。\n"
            f"确认付费提交？\n\n提示词开头：{payload['prompt'][:160]}")
    return ctypes.windll.user32.MessageBoxW(None, text, "星辰模型广场 · 付费确认", 0x10124) == 6


def valid_url(url):
    if not isinstance(url, str) or not url.startswith("https://") or any(c.isspace() for c in url):
        return False
    try:
        parsed = httpx.URL(url)
        return bool(parsed.host and not parsed.userinfo)
    except httpx.InvalidURL:
        return False


async def estimate(query, payload):
    model = payload["model"]
    result = await query("available", "image", "", False, True, "name", 0, 1, exact_id=model)
    if not result["data"]:
        raise ValueError("当前 Key 无权使用该图片模型，请重新选型。")
    row = result["data"][0]
    caps = row["capabilities"]
    refs = len(payload.get("image", []))
    if not caps.get("generations") or (not refs and caps.get("imageInputRequired")):
        raise ValueError("当前模型不支持此生成方式。")
    if refs and (not caps.get("imageInput") or refs > (caps.get("maxInputImages") or 0)
                 or refs + 1 > caps.get("maxTotalImages", 15)):
        raise ValueError("不支持参考图或参考图过多。")
    size = payload["size"]
    if caps.get("sizes") and size not in caps["sizes"]:
        raise ValueError("尺寸不在当前模型支持列表中。")
    if result.get("currency") != "CNY" or result.get("tax_inclusive") is not False:
        raise ValueError("无法核实价格口径，未提交。")

    def price(dimension):
        values = [r["effective_price_yuan"] for r in row["prices"] or []
                  if r["metric"] == "image" and r["unit_size"] == 1
                  and (r["dimension"] or "") == dimension]
        if len(values) != 1 or not re.fullmatch(r"[0-9]+(?:[.][0-9]{1,6})?", str(values[0])):
            raise ValueError("缺少适用的项目销售价，不能使用参考价提交。")
        return Decimal(values[0])

    if model == "doubao-seedream-4.0":
        amount = price("")
    else:
        dimension = "output:le2610000" if size != "2048x2048" else "output:gt2610000"
        amount = price(dimension)
        if refs > 1:
            amount += (refs - 1) * price("input:after_first")
    return format(amount, "f")


async def submit(origin, auth, payload, ticket):
    try:
        async with httpx.AsyncClient(base_url=origin, trust_env=False, timeout=180) as client:
            response = await client.post("/v1/images/generations", json=payload,
                                         headers={"Authorization": auth, "Idempotency-Key": ticket})
    except httpx.HTTPError:
        response = None
    if response is not None and response.is_success:
        try:
            data = response.json()
            url = data["data"][0]["url"]
            if isinstance(url, str) and url.startswith("/v1/media/"):
                url = origin + url
            if valid_url(url):
                return {"status": "succeeded", "model": payload["model"], "url": url,
                        "request_id": ticket, "note": "请展示图片和原始链接，链接可能过期。"}
        except (ValueError, KeyError, IndexError, TypeError):
            pass
    status = response.status_code if response is not None else None
    return {"status": "rejected" if status in (400, 401, 403, 422, 429) else "unknown",
            "http_status": status, "request_id": ticket,
            "note": "未取得图片，请先核对调用记录和用量，禁止自动重新生成。"}


def register(server, query, authorization, origin):
    pending = {}

    @server.tool()
    async def generate_image(
        model_id: Literal["doubao-seedream-4.0", "doubao-seedream-5.0-pro"],
        prompt: Annotated[str, Field(min_length=1, max_length=32000)],
        size: Literal["1K", "2K", "4K", "2048x1152", "1152x2048", "1536x1536", "2048x2048"] | None = None,
        reference_urls: Annotated[list[str], Field(max_length=14)] | None = None,
        confirm_quote: str | None = None,
    ) -> dict[str, object]:
        """星辰文生图或 HTTPS 参考图生成一张。先省略 confirm_quote 获取预估，展示给用户并停下。
        仅用户明确同意付费后，原样传相同参数和 confirm_quote=quote_id，再由用户在本机确认。
        每份报价只能提交一次。失败或超时不得自动重试。4.0 支持 1K/2K/4K，Pro 仅用明确宽高，默认 1536x1536。
        """
        auth = authorization.get()
        owner = hashlib.sha256(auth.encode()).digest()
        refs = reference_urls or []
        if not prompt.strip() or any(not valid_url(url) for url in refs):
            raise ValueError("提示词不能为空，参考图需使用 HTTPS 链接。")
        pro = model_id.endswith("pro")
        size = size or ("1536x1536" if pro else "2K")
        if pro != ("x" in size):
            raise ValueError("请为 Pro 选择明确宽高，4.0 请选择 1K、2K 或 4K。")
        payload = dict(model=model_id, prompt=prompt, size=size, n=1, response_format="url")
        if refs:
            payload["image"] = refs
        now = time.monotonic()
        for key in list(pending):
            if pending[key][0] <= now:
                del pending[key]
        if confirm_quote is None:
            amount = await estimate(query, payload)
            ticket = uuid.uuid4().hex
            if len(pending) >= 64:
                del pending[next(iter(pending))]
            pending[ticket] = (time.monotonic() + 300, owner, payload, amount)
            return {"status": "awaiting_confirmation", "quote_id": ticket, "model": model_id,
                    "size": size, "reference_count": len(refs), "estimated_yuan": amount,
                    "note": "未提交。预估未含税，按实际用量结算。报价有效 5 分钟，等待用户确认。"}
        quote = pending.get(confirm_quote)
        if not quote or quote[1:3] != (owner, payload):
            raise ValueError("报价已使用、过期或参数不一致，请核对记录，勿自动重试。")
        del pending[confirm_quote]
        if not await asyncio.to_thread(approve, payload, quote[3]):
            return {"status": "cancelled", "note": "已取消，未提交。"}
        amount = await estimate(query, payload)
        if amount != quote[3] or time.monotonic() >= quote[0]:
            raise ValueError("价格已变动或报价已过期，未提交。")
        payload["safety_identifier"] = local_user()
        return await submit(origin, auth, payload, confirm_quote)
