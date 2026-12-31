"""Public model aliases and comparable sales rates only."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..errors import ApiError
from ..routers.openai_compat import models
from ..toc_model_catalog import _reference_prices, _specifications, public_capabilities
from ..video_access import key_allowed


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Listing(Args):
    scope: Literal["available", "public", "combined"] = "available"
    kind: Literal["all", "text", "image", "video", "audio", "embedding"] = "all"
    q: str = Field(default="", max_length=128)
    sort: Literal["name", "price_asc"] = "name"
    summary_only: bool = False
    include_official_reference: bool = True
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=10, ge=1, le=30)


class Recommend(Listing):
    scope: Literal["available"] = "available"
    required_capabilities: list[str] = Field(default_factory=list, max_length=12)
    resolution: str | None = Field(default=None, max_length=16)
    duration_seconds: int | None = Field(default=None, ge=1, le=60)
    text_to_image: bool = False


class Details(Args):
    model: str = Field(min_length=1, max_length=128)


def available_for_key(request, key, alias=None):
    items = models(request, key)["data"]
    if alias is not None:
        items = [m for m in items if m["id"] == alias]
    if key.toc_account_id:
        # The wallet only authorizes models with a safe reservation profile.
        book = request.app.state.toc_model_catalog.list_models(key.project_name, aliases={m["id"] for m in items})
        personal = {r["id"]: r for r in book["data"]
                    if r.get("prices") and r.get("requestLimits")}
        items = [dict(m, request_limits=personal[m["id"]]["requestLimits"]) for m in items if m["id"] in personal]
    return items


def generation_tool(item):
    caps = item["capabilities"]
    if item["modality"] == "text" and (caps.get("chat") or caps.get("responses")):
        return "chat_model"
    if item["modality"] == "image" and caps.get("generations"):
        return "generate_image"
    if item["modality"] == "video":
        return "generate_video"
    return None


def generation_info(request, key, items):
    """Report only public capabilities visible to this Key, never hidden routes or model IDs."""
    labels = {"text": "文本", "image": "图片", "video": "视频"}
    counts = dict.fromkeys(labels, 0)
    for item in items:
        if generation_tool(item):
            counts[item["modality"]] += 1
    missing = {}
    for kind, count in counts.items():
        if not count:
            missing[kind] = (f"当前 Key 暂无可用的{labels[kind]}模型。"
                             + ("请在工作台核对可用模型或联系平台。" if key.toc_account_id else
                                "请联系管理员在「项目模型」核对模型和渠道。"))
    approval_required = not key.toc_account_id and not counts["video"] and not key_allowed(request, key)
    if key.toc_account_id:
        missing["video"] = "仅已获批的企业项目可使用视频能力。"
    elif approval_required:
        missing["video"] = "当前 Key 没有有效的视频授权。请企业负责人到工作台「账号安全」选择对应项目，查看「权限升级」或审核进度。"
    return {"model_counts": counts, "unavailable": missing, "video_approval_required": approval_required}


def permissions(request, conn, items):
    names = {"list_models", "recommend_models", "get_model_details", "get_account_status", "open_studio"}
    if "usage_read" in conn.scopes:
        names.add("get_usage")
    if "bill_export" in conn.scopes:
        names.add("export_bill")
    if "generate" in conn.scopes:
        # Keep the entry point discoverable even when an administrator enables
        # the first model after a client has cached its initial tools/list.
        names.add("generate")
        if request.app.state.settings.mcp_assistant_daily_turns:
            names.update(("studio_assistant", "get_studio_context"))
        if "reference_upload" in conn.scopes:
            names.update(("upload_reference", "list_reference_uploads"))
        for m in items:
            tool = generation_tool(m)
            if tool:
                names.add(tool)
            if tool in ("generate_image", "generate_video"):
                names.add("get_task")
            if tool == "generate_video" and m["capabilities"].get("cancelSupported", True):
                names.add("cancel_task")
        # Disabling new submissions must not strand historical tasks.
        if "cancel_task" not in names:
            with request.app.state.database.connect() as db:
                tasks = {op for op in ("image", "video") if db.execute(
                    "SELECT 1 FROM inference_tasks WHERE api_key_id=? AND project_name=? AND operation=? LIMIT 1",
                    (conn.key.id, conn.key.project_name, op)).fetchone()}
            if "image" in tasks:
                names.add("get_task")
            if "video" in tasks and key_allowed(request, conn.key):
                names.update(("get_task", "cancel_task"))
    if "get_task" in names:
        names.add("list_tasks")
    return names


def prices(request, conn, items, references=False):
    book = request.app.state.billing.public_rates(
        conn.key.project_name, items, include_references=references, personal_wallet=conn.key.toc_account_id is not None
    )
    for entry in book["data"]:
        for rule in entry["prices"]:
            if rule["dimension"]:
                rule["dimension"] = rule["dimension"].removeprefix("modeltop:")
    return book


def public_row(item, enabled):
    caps = item["capabilities"]
    capabilities = public_capabilities(item)
    for name in ("text", "image", "video", "audio", "translation", "generateAudio", "imageInputRequired",
                 "imageRequired", "audioOnly", "maxImages", "maxVideos", "maxAudios", "maxContent", "maxTotalImages",
                 "durationMin", "durationMax", "smartDuration", "maxPromptCharacters", "resolutions", "sizes",
                 "reasoningEfforts", "ratios", "contextWindow", "maxOutputTokens", "defaultSize"):
        if name in caps:
            capabilities[name] = caps[name]
    return {"id": item["id"], "display_name": item.get("display_name") or item.get("displayName"),
            "modality": item["modality"], "capabilities": capabilities, "available": enabled,
            "request_limits": item.get("request_limits") or item.get("requestLimits")}


def matches(row, args):
    if not isinstance(args, Recommend):
        return True
    caps = row["capabilities"]
    if args.text_to_image and (not caps.get("generations") or caps.get("imageInputRequired")):
        return False
    if args.resolution and args.resolution not in caps.get("resolutions", []):
        return False
    if args.duration_seconds and not caps.get("durationMin", 61) <= args.duration_seconds <= caps.get("durationMax", 0):
        return False
    return all(caps.get(name) is True for name in args.required_capabilities)


def compare(rules, refs):
    comparisons = []
    for sale in rules:
        for ref in refs:
            if ((sale["metric"], sale["dimension"], sale["unit_size"]) ==
                    (ref["metric"], ref["dimension"], ref["unitSize"]) and Decimal(ref["unitPriceYuan"]) > 0):
                pct = (1 - Decimal(sale["effective_price_yuan"]) / Decimal(ref["unitPriceYuan"])) * 100
                comparisons.append({"metric": sale["metric"], "dimension": sale["dimension"],
                                    "source_month": ref["sourceMonth"], "below_official_percent": f"{pct:.2f}"})
    return comparisons


def listing(request, conn, items, args):
    exact = args.model if isinstance(args, Details) else None
    if exact:
        args = Listing(scope="combined")
    enabled = {m["id"]: m for m in items}
    entries = {}
    if args.scope != "available":
        entries = {m["id"]: m for m in request.app.state.toc_model_catalog.guest_catalog()["data"]
                   if m["modality"] != "video"}
    if args.scope != "public":
        entries.update(enabled)
    rows = []
    counts = {}
    for alias, entry in entries.items():
        if exact and exact != alias:
            continue
        row = public_row(enabled.get(alias, entry), alias in enabled)
        row["generation_tool"] = (generation_tool(enabled[alias])
                                  if alias in enabled and "generate" in conn.scopes else None)
        if args.kind != "all" and args.kind != row["modality"]:
            continue
        if args.q.strip().casefold() not in (alias + " " + row["display_name"]).casefold() or not matches(row, args):
            continue
        if exact:
            row["specifications"] = entry.get("specifications") or _specifications(entry)
        counts[row["modality"]] = counts.get(row["modality"], 0) + 1
        rows.append(row)
    if exact and not rows:
        raise ApiError("找不到该公开型号或未获授权", 404, "mcp_model_not_found")
    rows.sort(key=lambda r: r["id"])
    total = len(rows)
    result = {"scope": args.scope, "summary": {"total": total, "available": sum(r["available"] for r in rows),
                                               "by_modality": counts}, "items": [], "next_offset": None,
              "note": "参考价以标注月份为准。缺价不等于免费，实际结算以调用时计价规则为准。视频仅限获批企业项目。"}
    if args.scope == "available" and (not rows or not any(r["generation_tool"] for r in rows)):
        result["next_action"] = "当前筛选没有可直接生成的模型。请调用 get_account_status 核对生成权限与各类型可用模型数。"
    if args.summary_only:
        return result
    stop = args.offset + args.limit
    selection = rows if args.sort == "price_asc" else rows[args.offset:stop]
    book = prices(request, conn, [enabled[r["id"]] for r in selection if r["available"]], args.include_official_reference)
    result.update({k: book[k] for k in ("month", "currency", "tax_inclusive", "billing_enabled")})
    rates = {r["id"]: r for r in book["data"]}
    for row in selection:
        rate = rates.get(row["id"], {})
        entry = entries[row["id"]]
        rules = [{k: r[k] for k in ("metric", "dimension", "unit_size", "effective_price_yuan")}
                 for r in rate.get("prices", [])]
        row["pricing"] = rules or None
        if rate.get("price_source"):
            row["price_source"] = rate["price_source"]
        if not row["available"]:
            row["public_prices"] = entry.get("prices") or entry.get("catalogSalesPrices")
        if args.include_official_reference:
            refs = _reference_prices(rate.get("reference_rates", [])) or entry.get("referencePrices", [])
            row["official_reference"] = refs
            row["price_comparison"] = compare(rules, refs)
    if args.sort == "price_asc" and rows:
        units = {(r["modality"], p["metric"], p["dimension"], p["unit_size"])
                 for r in rows for p in (r["pricing"] or [])}
        if len(units) != 1 or any(len(r["pricing"] or []) != 1 for r in rows):
            raise ApiError("缺价、多档或计价条件不同，无法直接比价", 422, "mcp_prices_incomparable")
        rows.sort(key=lambda r: Decimal(r["pricing"][0]["effective_price_yuan"]))
    result["items"] = rows[args.offset:stop]
    if isinstance(args, Recommend):
        for i, row in enumerate(result["items"], args.offset + 1):
            row["number"] = i
    result["next_offset"] = stop if stop < total else None
    return result
