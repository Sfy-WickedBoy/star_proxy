"""Enterprise video tools. Only the platform can grant access or resolve task ownership."""
import asyncio
import ctypes
import hashlib
import re
import time
import uuid
from decimal import Decimal
from typing import Annotated, Literal

import httpx
from pydantic import Field

from doubao_images import local_user, valid_url

PATH = "/api/v3/contents/generations/tasks"
GUIDE = ("当前 Key 未查到可用的视频授权或模型。请由企业授权代表在企业工作台「项目权限」"
         "签署《企业专项服务使用责任书》并提交申请。审核通过后仅对获批项目生效。"
         "如已签署，请核对审批状态、授权有效期、项目 Key 及模型配置。")
TaskId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,160}$")]
Media = Annotated[list[str], Field(max_length=20)]


def approve(text):
    return ctypes.windll.user32.MessageBoxW(None, text, "星辰视频 · 操作确认", 0x10124) == 6


def content(prompt, first, last, images, videos, audio):
    if not prompt.strip() or (last and not first) or (first and (images or videos or audio)):
        raise ValueError("须提供提示词；末帧须搭配首帧，首尾帧不可与多模态参考混用。")
    parts = [{"type": "text", "text": prompt}]
    for kind, role, urls in (
        ("image_url", "first_frame", [first] if first else []),
        ("image_url", "last_frame", [last] if last else []),
        ("image_url", "reference_image", images),
        ("video_url", "reference_video", videos),
        ("audio_url", "reference_audio", audio),
    ):
        for url in urls or []:
            if not valid_url(url):
                raise ValueError("参考素材须为 HTTPS 链接。")
            parts.append({"type": kind, "role": role, kind: {"url": url}})
    return parts


async def quote(query, payload):
    result = await query("available", "video", "", False, True, "name", 0, 1, exact_id=payload["model"])
    if not result["data"]:
        raise ValueError(GUIDE)
    row = result["data"][0]
    caps = row["capabilities"]
    parts = payload["content"]
    kinds = [p["type"].removesuffix("_url") for p in parts]
    resolution = payload["resolution"]
    if (not all(caps.get(k) is True for k in kinds)
            or resolution not in caps.get("resolutions", [])
            or not caps.get("durationMin", 1) <= payload["duration"] <= caps.get("durationMax", 0)
            or len(parts) > caps.get("maxContent", 20)
            or (caps.get("imageRequired") and "image" not in kinds)
            or ("audio" in kinds and not caps.get("audioOnly") and not {"image", "video"}.intersection(kinds))
            or any(kinds.count(k) > caps.get(limit, 20) for k, limit in
                   (("image", "maxImages"), ("video", "maxVideos"), ("audio", "maxAudios")))):
        raise ValueError("素材、时长或分辨率不符合当前视频模型能力，请先查看模型详情。")
    dimension = resolution + (":video" if "video" in kinds else ":no_video")
    rules = row["prices"] or []
    for dim in ("output:" + dimension, dimension, "output", resolution, ""):
        matches = [r for r in rules if (r["dimension"] or "") == dim]
        if matches:
            break
    if len(matches) != 1 or result.get("currency") != "CNY" or result.get("tax_inclusive") is not False:
        raise ValueError("缺少明确的项目销售价，未提交。")
    rule = matches[0]
    price, unit = rule["effective_price_yuan"], rule["unit_size"]
    if not isinstance(unit, int) or unit <= 0 or not re.fullmatch(r"[0-9]+(?:[.][0-9]{1,6})?", str(price)):
        raise ValueError("计价规则无效。")
    if rule["metric"] == "output_tokens":
        return f"{price} 元 / {unit} 输出 Token，提交前无法确定总价"
    if rule["metric"] == "video_second":
        return f"{price} 元 / {unit} 秒，预计 {Decimal(price) * payload['duration'] / unit:.6f} 元"
    raise ValueError("暂不支持此计价方式。")


async def request(origin, auth, method, task_id=None, **kwargs):
    path = PATH if task_id is None else PATH + "/" + task_id
    async with httpx.AsyncClient(base_url=origin, trust_env=False, timeout=60,
                                headers={"Authorization": auth}) as client:
        try:
            response = await client.request(method, path, **kwargs)
            if response.status_code == 403:
                raise PermissionError(GUIDE + " 另请检查 Key 的 IP 限制。")
            if response.is_success:
                if method == "DELETE" and response.status_code == 204:
                    return {"status": "cancelled", "task_id": task_id}
                data = response.json()
                if method == "POST" and re.fullmatch(r"[A-Za-z0-9_-]{1,160}", data["id"]):
                    return {"task_id": data["id"], "status": "submitted", "poll_after_seconds": 5}
                if method == "GET" and data["id"] == task_id:
                    result = {"task_id": task_id, "status": data["status"]}
                    for name in ("video_url", "last_frame_url"):
                        url = (data.get("content") or {}).get(name)
                        if isinstance(url, str) and url.startswith("/v1/media/"):
                            url = origin + url
                        if valid_url(url):
                            result[name] = url
                    result["note"] = "结果链接可能过期。未完成时请稍后再查。"
                    return result
            if response.status_code in (400, 401, 404, 422, 429):
                return {"status": "rejected", "http_status": response.status_code,
                        "note": "请核对授权、任务归属和参数，不要自动重试。"}
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return {"status": "unknown", "note": "结果未知，请核对任务记录，不得自动重新提交。"}


def register(server, query, authorization, origin):
    pending = {}

    @server.tool()
    async def generate_video(
        model_id: Annotated[str, Field(min_length=1, max_length=128)],
        prompt: Annotated[str, Field(min_length=1, max_length=32000)],
        duration: Annotated[int, Field(ge=1, le=60)] = 5,
        resolution: Literal["480p", "720p", "1080p", "4k"] = "720p",
        ratio: Literal["16:9", "9:16", "1:1", "4:3", "3:4", "21:9", "adaptive"] = "16:9",
        first_frame: str | None = None, last_frame: str | None = None,
        reference_images: Media | None = None, reference_videos: Media | None = None,
        reference_audio: Media | None = None, confirm_quote: str | None = None,
    ) -> dict[str, object]:
        """仅限已签署责任书且获批项目。先查授权和报价，不传 confirm_quote。
        用户明确接受费用后原参数附 confirm_quote=quote_id，本机确认后提交一次。禁止自动重试。
        """
        auth = authorization.get()
        owner = hashlib.sha256(auth.encode()).digest()
        parts = content(prompt, first_frame, last_frame, reference_images, reference_videos, reference_audio)
        payload = dict(model=model_id, content=parts, duration=duration, resolution=resolution, ratio=ratio)
        for key in list(pending):
            if pending[key][0] <= time.monotonic():
                del pending[key]
        if confirm_quote is None:
            rate = await quote(query, payload)
            ticket = uuid.uuid4().hex
            if len(pending) >= 64:
                del pending[next(iter(pending))]
            pending[ticket] = (time.monotonic() + 300, owner, payload, rate)
            return {"status": "awaiting_confirmation", "quote_id": ticket, "model": model_id,
                    "rate": rate, "duration": duration, "ratio": ratio, "resolution": resolution,
                    "note": "未提交，未含税，按实际用量结算。报价有效 5 分钟，请等待用户确认。"}
        saved = pending.get(confirm_quote)
        if not saved or saved[1:3] != (owner, payload):
            raise ValueError("视频报价失效或不匹配，勿自动重试。")
        del pending[confirm_quote]
        message = (f"确认付费生成视频？{model_id}，{duration} 秒，{resolution}，{ratio}，参考素材 {len(parts)-1} 项。"
                   f"\n{saved[3]}，未含税，按实际用量结算。\n提示词开头：{prompt[:160]}")
        if not await asyncio.to_thread(approve, message):
            return {"status": "not_submitted"}
        if await quote(query, payload) != saved[3] or time.monotonic() >= saved[0]:
            raise ValueError("报价过期或价格变动，未提交。")
        payload["safety_identifier"] = local_user()
        result = await request(origin, auth, "POST", json=payload, headers={"Idempotency-Key": confirm_quote})
        return dict(result, request_id=confirm_quote)

    @server.tool()
    async def get_task(task_id: TaskId) -> dict[str, object]:
        """用创建任务的业务 Key 查询星辰视频状态和结果链接，禁止重新创建。"""
        return await request(origin, authorization.get(), "GET", task_id)

    @server.tool()
    async def cancel_task(task_id: TaskId) -> dict[str, object]:
        """仅用户明确要求取消该视频任务时调用。需本机确认，实际是否可取消由平台决定。"""
        if not await asyncio.to_thread(approve, f"确认取消视频任务 {task_id}？"):
            return {"status": "not_requested"}
        return await request(origin, authorization.get(), "DELETE", task_id)
