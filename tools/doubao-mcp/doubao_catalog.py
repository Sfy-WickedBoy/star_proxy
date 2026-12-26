# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0"]
# ///
"""Windows MCP adapter. Run with uv run --no-env-file tools/doubao-mcp/doubao_catalog.py."""
import logging
import re
from contextvars import ContextVar
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

import doubao_workspace
import doubao_chat
import doubao_images
import doubao_video
import httpx
import uvicorn
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

ORIGIN = "https://api.richbest.cn"
HOST, PORT = "127.0.0.1", 18766
authorization = ContextVar("authorization")
# HTTP client info logs can include project and model filters in a query string.
logging.getLogger("httpx").setLevel(logging.WARNING)
server = FastMCP(
    "star-catalog", host=HOST, port=PORT, stateless_http=True, json_response=True,
    log_level="WARNING",
    instructions="星辰模型广场查询请使用 list_models，选型用 recommend_models，选择编号后按上次返回的完整 ID 调用 get_model_details，不要重新排序或搜索网页。available 为当前可用，public 为公开目录。reference_prices 仅供参考，不是项目报价。展示完整 ID、能力、计价单位及条件。缺价不代表免费。视频须企业签署责任书并审批，不代签。generate_video 和 generate_image 先报价，必须等待用户明确确认后才可传 confirm_quote。不要自动重试或切换模型。chat_model 需用户确认。财务链接由用户在已登录的浏览器打开，不要求用户提供密码或 Cookie。",
)


async def fetch(client, path):
    try:
        response = await client.get(path)
    except httpx.HTTPError:
        raise ValueError("星辰平台连接失败。") from None
    if response.status_code in (401, 403):
        try:
            code = response.json()["error"]["code"]
        except (ValueError, TypeError, KeyError):
            code = None
        messages = {
            "api_key_ip_denied": "出口 IP 未通过白名单或与 Key 已绑定 IP 不一致，请核对两项设置。",
            "invalid_project_binding": "业务 Key 未绑定有效项目，请联系管理员。",
            "api_key_expired": "业务 Key 已到期。",
            "invalid_api_key": "业务 Key 无效或已禁用。",
            "missing_api_key": "平台未收到业务 Key，请核对连接器配置。",
        }
        if isinstance(code, str) and code in messages:
            raise ValueError(f"{messages[code]} ({code})")
        raise ValueError(f"平台拒绝查询 (HTTP {response.status_code})，请核对平台调用日志。")
    if response.status_code == 429:
        raise ValueError("查询频率超限，请稍后再试。")
    if response.is_success:
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict) and isinstance(data.get("data"), list):
            return data
    raise ValueError("星辰平台查询失败，请稍后重试。")


def price_key(row):
    rule, = row["prices"]
    return Decimal(rule["effective_price_yuan"])


def summarize(rows):
    def counts():
        return {"total": 0, "available": 0, "unavailable": 0}

    summary = counts()
    groups = {name: counts() for name in ("text", "image", "video", "audio", "embedding")}
    for row in rows:
        group = groups.setdefault(row["modality"], counts())
        for bucket in (summary, group):
            bucket["total"] += 1
            bucket["available" if row["available"] else "unavailable"] += 1
    return {**summary, "by_modality": groups}


@server.tool()
async def list_models(
    scope: Literal["available", "public", "combined"] = "available",
    modality: Literal["all", "text", "image", "video", "audio", "embedding"] = "all",
    keyword: Annotated[str, Field(max_length=128)] = "",
    summary_only: bool = False,
    include_prices: bool = True,
    sort_by: Literal["name", "price_asc"] = "name",
    offset: Annotated[int, Field(ge=0)] = 0,
    limit: Annotated[int, Field(ge=1, le=30)] = 10,
) -> dict[str, object]:
    """查询星辰模型广场。统计请传 summary_only=true，直接采用 summary（筛选后、分页前按完整 ID 去重），不要跨页相加。combined 合并公开目录及已授权视频等项目模型。scope=public 列全部公开模型并标明当前 Key 是否可用，available 仅列可用模型。按名称或 ID 搜索。仅相同单一计价规则可升序比较。"""
    return await query(scope, modality, keyword, summary_only, include_prices, sort_by, offset, limit)


async def query(scope, modality, keyword, summary_only, include_prices, sort_by, offset, limit,
                *, exact_id=None, required=(), resolution=None, duration=None, text_only=False):
    async with httpx.AsyncClient(base_url=ORIGIN, trust_env=False, timeout=10,
                                headers={"Authorization": authorization.get()}) as client:
        models = await fetch(client, "/v1/models")
        pricing = await fetch(client, "/v1/pricing") if include_prices and not summary_only else None
    if scope != "available":
        # Public catalog requests never carry business credentials.
        async with httpx.AsyncClient(base_url=ORIGIN, trust_env=False, timeout=10) as public:
            catalog = await fetch(public, "/api/public/models")
    else:
        catalog = models
    try:
        available = {item["id"]: item for item in models["data"]}
        rates = {r["id"]: r for r in pricing["data"]} if pricing else {}
        result = {"scope": scope}
        if pricing:
            result.update({k: pricing[k] for k in ("month", "currency", "tax_inclusive", "billing_enabled")})
        rows = []
        needle = keyword.strip().casefold()
        entries = {entry["id"]: entry for entry in catalog["data"]}
        if scope == "combined":
            for alias, model in available.items():
                entries.setdefault(alias, model)
        for entry in entries.values():
            if exact_id is not None and entry["id"] != exact_id:
                continue
            enabled = entry["id"] in available
            item = available.get(entry["id"], entry)
            if not enabled:
                item = dict(entry, display_name=entry["displayName"])
            if modality != "all" and item["modality"] != modality:
                continue
            if needle not in (item["id"] + " " + item["display_name"]).casefold():
                continue
            row = {k: item[k] for k in ("id", "display_name", "modality", "capabilities")}
            row["available"] = enabled
            caps = row["capabilities"]
            if not all(caps.get(name) is True for name in required):
                continue
            if text_only and caps.get("imageInputRequired"):
                continue
            if resolution and resolution not in (caps.get("resolutions") or []):
                continue
            if duration is not None and not (caps.get("durationMin", duration + 1) <= duration
                                             <= caps.get("durationMax", duration - 1)):
                continue
            if exact_id is not None:
                row["catalog_specifications"] = entry.get("specifications")
                row["catalog_request_limits"] = entry.get("requestLimits")
                row["limits_note"] = "广场限制仅作参考，当前 Key 的能力以 capabilities 为准；未返回的限制未知。"
            if pricing:
                rate = rates.get(item["id"]) if enabled else None
                rules = rate["prices"] if rate and rate["configured"] else []
                row["prices"] = [{k: rule[k] for k in (
                    "metric", "dimension", "unit_size", "effective_price_yuan"
                )} for rule in rules] or None
                if not rules:
                    dated = [p for p in entry.get("referencePrices", []) if isinstance(p, dict)
                             and re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", str(p.get("sourceMonth", "")))]
                    if dated:
                        row["reference_prices"] = dated
                        row["reference_note"] = "广场参考价仅适用于标注月份。实际结算以项目计价规则为准。"
                if scope != "available" and (entry.get("prices") or entry.get("catalogSalesPrices")):
                    row["catalog_prices"] = entry.get("prices") or entry["catalogSalesPrices"]
            rows.append(row)
        result["summary"] = summarize(rows)
        if scope == "public":
            result["scope_note"] = "仅统计公开目录，当前公开目录不含视频。视频权限请另查 available。"
        elif scope == "combined" or modality == "video":
            result["scope_note"] = "视频仅含当前 Key 可用的型号，空列表不代表平台没有视频模型。"
        if modality == "video" and scope != "public" and not any(m["modality"] == "video" for m in available.values()):
            result["scope_note"] = doubao_video.GUIDE
        if summary_only:
            return dict(result, total=len(rows), data=[], next_offset=None)
        rows.sort(key=lambda r: r["id"])
        if sort_by == "price_asc" and rows:
            if not all(len(row.get("prices") or []) == 1 for row in rows):
                raise ValueError("缺价或存在多档价格，无法直接比价。请按名称查看计价规则。")
            units = {(r["modality"], p["metric"], p["dimension"], p["unit_size"])
                     for r in rows for p in r["prices"]}
            if len(units) != 1:
                raise ValueError("计价条件不同，无法直接比价。")
            rows.sort(key=price_key)
        return dict(result, total=len(rows), data=rows[offset:offset + limit],
                    next_offset=offset + limit if offset + limit < len(rows) else None)
    except (TypeError, KeyError, InvalidOperation, AttributeError):
        raise ValueError("模型或价格格式异常，请稍后重试。") from None


@server.tool()
async def recommend_models(
    modality: Literal["image", "video", "text", "audio", "embedding"],
    keyword: Annotated[str, Field(max_length=128)] = "",
    required_capabilities: Annotated[list[str], Field(max_length=12)] | None = None,
    resolution: Annotated[str, Field(max_length=16)] | None = None,
    duration_seconds: Annotated[int, Field(gt=0)] | None = None,
    text_to_image: bool = False,
    sort_by: Literal["name", "price_asc"] = "name",
    offset: Annotated[int, Field(ge=0)] = 0,
    limit: Annotated[int, Field(ge=1, le=20)] = 10,
) -> dict[str, object]:
    """星辰选型。仅推荐当前可用模型。文生图用 image 和 text_to_image，图生图要求 imageInput。
    文本可要求 chat、responses、vision、stream。视频可要求 text、image、generateAudio、分辨率及秒数。
    按完整 ID 稳定排序，同条件单一销售价可选 price_asc。用户选编号后按原列表 ID 查详情。
    """
    if (resolution or duration_seconds is not None) and modality != "video":
        raise ValueError("分辨率和时长筛选仅适用于视频。")
    if text_to_image and modality != "image":
        raise ValueError("文生图请选择 image。")
    required = list(required_capabilities or [])
    if text_to_image:
        required.append("generations")
    result = await query("available", modality, keyword, False, True, sort_by, offset, limit,
                         required=required, resolution=resolution, duration=duration_seconds,
                         text_only=text_to_image)
    for i, row in enumerate(result["data"], start=offset + 1):
        row["number"] = i
    result["selection_note"] = (
        "仅列满足条件的已授权型号。按本次编号对应的 ID 查询详情，缺价不代表免费。"
        if result["total"] else "当前 Key 没有已确认符合条件的模型。可检查授权或放宽筛选条件。"
    )
    return result


@server.tool()
async def get_model_details(model_id: Annotated[str, Field(min_length=1, max_length=160)]) -> dict[str, object]:
    """按星辰完整模型 ID 精确查询能力、参数限制、价格及当前授权。只读，不创建任务。"""
    result = await query("combined", "all", "", False, True, "name", 0, 1, exact_id=model_id.strip())
    if not result["data"]:
        raise ValueError("未找到该完整 ID，或当前 Key 无权查看。请重新查询模型目录。")
    return result


doubao_images.register(server, query, authorization, ORIGIN)
doubao_video.register(server, query, authorization, ORIGIN)
doubao_chat.register(server, query, authorization, ORIGIN)
doubao_workspace.register(server, query, authorization, ORIGIN)
transport = server.streamable_http_app()


async def app(scope, receive, send):
    if scope["type"] != "http":
        return await transport(scope, receive, send)
    values = Headers(scope=scope).getlist("authorization")
    # A dedicated remote MCP key must never be forwarded to the business APIs.
    if len(values) != 1 or not re.fullmatch(r"Bearer vap_live_(?!mcp_)[A-Za-z0-9_-]{1,256}", values[0]):
        return await JSONResponse({"error": "unauthorized"}, 401, headers={
            "WWW-Authenticate": "Bearer"})(scope, receive, send)
    token = authorization.set(values[0])
    try:
        await transport(scope, receive, send)
    finally:
        authorization.reset(token)


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, access_log=False, proxy_headers=False)
