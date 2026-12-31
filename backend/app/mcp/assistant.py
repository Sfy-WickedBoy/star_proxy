"""App-only conversation, separate from the host model and from creative confirmations."""
import asyncio
import time
from typing import Literal

from pydantic import Field, model_validator

from ..errors import ApiError
from ..security import authenticate_identity, hash_api_key
from . import assistant_context as context, assistant_store as store, catalog, finance, generation
from .access import digest


class Assistant(catalog.Args):
    action: Literal["read", "ask", "preference", "clear", "stop", "share", "revoke"]
    revision: int | None = Field(None, ge=0)
    text: str = Field("", max_length=1000)
    message: str = Field("", max_length=4000)
    workspace: context.Workspace = Field(default_factory=context.Workspace)
    model: generation.ModelId | None = None
    advanced: bool = False
    sponsored: bool = False
    turn_id: str = Field("", pattern=r"^(?:[a-zA-Z0-9_-]{16,64})?$")
    confirm_quote: generation.QuoteId | None = None
    start_pass: bool = False
    use_pass: bool = False

    @model_validator(mode="after")
    def validate_request(self):
        if self.action != "read" and self.revision is None:
            raise ValueError("revision required")
        if self.action == "ask":
            if not self.model or not self.message.strip() or not self.turn_id:
                raise ValueError("missing turn fields")
            if (self.start_pass and not self.confirm_quote) or (self.confirm_quote and self.use_pass):
                raise ValueError("invalid consent")
            if self.sponsored and (self.confirm_quote or self.advanced or self.use_pass):
                raise ValueError("separate billing modes")
        return self


def eligible(items):
    return {m["id"]: m for m in items if catalog.generation_tool(m) == "chat_model"
            and not m["capabilities"].get("translation")}


def sponsor_enabled(settings, models):
    return bool(settings.mcp_assistant_free_turns and settings.mcp_assistant_sponsor_project
                and settings.mcp_assistant_sponsor_key and settings.mcp_assistant_model in models)


def sponsor(request, conn, alias):
    """Use a separate service-owned identity only for the configured text assistant."""
    state = request.app.state
    settings = state.settings
    secret = settings.mcp_assistant_sponsor_key
    row = state.database.find_api_key(hash_api_key(secret.get_secret_value())) if secret else None
    project = settings.mcp_assistant_sponsor_project
    error = ApiError("免费助手暂不可用，未转为付费调用。", 403, "mcp_sponsor_unavailable")
    if (not row or row["projectName"] != project or project == conn.key.project_name
            or project == settings.toc_shared_project_name or row["customer_ref"] or row["toc_account_id"]
            or row["onboarding_ref"] or alias != settings.mcp_assistant_model):
        raise error
    with state.database.connect() as db:
        if db.execute("SELECT 1 FROM enterprise_key_grants WHERE key_id=?", (row["id"],)).fetchone():
            raise error
    if state.billing.public_rates(project, [])["billing_enabled"]:
        raise error
    # Use the same IP, expiration, quota and usage reporting as an ordinary business key.
    principal = authenticate_identity(request, row)
    item = eligible(catalog.available_for_key(request, principal, alias)).get(alias)
    if not item:
        raise error
    return principal, item


def snapshot(request, conn, models):
    settings = request.app.state.settings
    row, usage = store.read(request, conn)
    standard = settings.mcp_assistant_model
    advanced = settings.mcp_assistant_reasoning_model
    now = time.time()
    if not sponsor_enabled(settings, models):
        usage["free_left"] = 0
    return {
        "revision": row["revision"], "history": row["history"][-context.RECENT:], "preference": row["preference"],
        "summary": context.shareable(context.public_summary(row["summary"])),
        "shared": bool(row["handoff"] and row["handoff_expires"] > now),
        "busy": (row["active_until"] or 0) > now,
        "models": sorted(models), "standard": standard if standard in models else None,
        "advanced": advanced if advanced in models else None, "allowance": usage,
        "pass_remaining": row["pass_remaining"] if (row["pass_expires"] or 0) > now else 0,
    }


def plan(request, conn, args, items, names, registry):
    models = eligible(items)
    if args.action != "ask":
        if args.action != "read":
            store.manage(request, conn, args)
        return snapshot(request, conn, models)
    memory, usage = store.read(request, conn, args.revision)
    if not usage["remaining"] or args.sponsored and not usage["free_left"]:
        raise ApiError("今日助手额度已用完，未切换计费方式。", 429, "mcp_assistant_limit")
    model = models.get(args.model)
    if not model:
        raise ApiError("请选择当前连接可用的通用文本模型。", 403, "mcp_assistant_model")
    chat, question, aliases = context.build_chat(request, conn, args, memory, items, names, registry, model)
    principal = conn.key
    pass_hash, allow_pass = "", False
    if args.sponsored:
        if not sponsor_enabled(request.app.state.settings, models):
            raise ApiError("免费助手未开通。", 403, "mcp_sponsor_unavailable")
        principal, sponsored_model = sponsor(request, conn, args.model)
        operation, payload = generation.chat_payload(chat, sponsored_model["capabilities"])
        payload.update(model=args.model, safety_identifier="mcp_" + digest("mcp:user:" + conn.account)[:40])
    else:
        # Namespace the quote so it cannot authorize a normal chat_model call or another assistant turn.
        scope = f"assistant:{args.revision}:{args.turn_id}:{args.advanced}:"
        chat.confirm_quote = args.confirm_quote
        if not chat.confirm_quote:
            quote = generation.prepare(request, conn, items, chat, quote_scope=scope)
            if not args.use_pass:
                return dict(quote, allow_pass=bool(quote["prices"]), max_tokens=chat.max_tokens)
            chat.confirm_quote = quote["quote_id"]
        operation, payload, rate, allow_pass = generation.prepare(request, conn, items, chat, quote_scope=scope)
        pass_hash = digest(context.encode([args.model, args.advanced, rate, chat.max_tokens]))
    store.claim(request, conn, args, pass_hash, allow_pass)
    return principal, operation, payload, memory, question, aliases


async def handle(request, conn, args, items, names, registry):
    prepared = await asyncio.to_thread(plan, request, conn, args, items, names, registry)
    if isinstance(prepared, dict):
        return prepared
    principal, operation, payload, memory, question, aliases = prepared
    try:
        result = await generation.run_text(request, principal, args.model, operation, payload)
        answer, summary, action = context.parse_answer(result["content"], memory["summary"], question, aliases, names)
        receipt = None if args.sponsored else await asyncio.to_thread(finance.receipt, request, conn, None)
        entry = {"user": question, "answer": answer, "model": args.model, "sponsored": args.sponsored,
                 "tokens": result["usage"]["total_tokens"], "cost_yuan": receipt["amount_yuan"] if receipt else None}
        await asyncio.to_thread(store.finish, request, conn, memory, entry, summary)
    except BaseException:
        await asyncio.shield(asyncio.to_thread(store.finish, request, conn))
        raise
    data = await asyncio.to_thread(snapshot, request, conn, eligible(items))
    return dict(data, status="succeeded", suggestion=action)
