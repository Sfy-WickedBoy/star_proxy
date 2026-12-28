import json
from contextlib import contextmanager

import httpx
import pytest

from app.mcp.catalog import compare
from app.mcp.generation import Chat, chat_payload, estimate
from app.errors import ApiError
from conftest import create_key
from test_enterprises import grant, invite
from test_mcp import CONNECTIONS, ROOT, call, csrf, issue, login, rpc, tools
from test_provider_relay import provision, relay_client
from test_toc_api_keys import seed_customer_session
from test_toc_model_requests import _configure_toc_text, _successful_chat


@contextmanager
def enterprise(tmp_path, alias, provider, mock):
    with relay_client(tmp_path, toc_public_base_url="https://api.example.test", toc_cookie_secure=False) as c:
        first, _, _ = provision(c, alias=alias, provider=provider, upstream_model="ignored", project_name="drama_prod")
        other, _ = create_key(c, "drama_prod", "other")
        invite(c, grant(first, other))
        session = seed_customer_session(c, account_id="owner", email="business@example.test")
        c.cookies.set("toc_session", session["session"])
        c.cookies.set("toc_csrf", session["csrf"])
        c.app.state.provider_relay.transport = httpx.MockTransport(mock)
        yield c, issue(c, first, ["catalog", "generate"]), issue(c, other, ["catalog", "generate"])


def submit(c, h, name, args, fail=False):
    quote = call(c, h, name, **args)
    assert quote["status"] == "awaiting_confirmation"
    return call(c, h, name, confirm_quote=quote["quote_id"], fail=fail, **args)


def test_generate_prompt_uses_same_key_wallet_and_revocable_quotes(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.method)
        return _successful_chat(request)

    with relay_client(tmp_path, toc_shared_project_name="toc_shared",
                      toc_public_base_url="https://api.example.test", toc_cookie_secure=False) as c:
        key, _, other, _ = _configure_toc_text(c)
        login(c)
        c.app.state.provider_relay.transport = httpx.MockTransport(handler)
        h = issue(c, key, ["catalog", "usage_read"])
        entry = c.get(CONNECTIONS).json()["connections"][0]
        url = CONNECTIONS + "/" + entry["id"] + "/generation"
        alt = issue(c, other)
        assert "generate" not in tools(c, h)
        listing = call(c, h, "list_models", kind="text")
        assert listing["items"][0]["generation_tool"] is None and "get_account_status" in listing["next_action"]
        assert c.put(url, headers=csrf(c), json={"enabled": True}).status_code == 200
        info = call(c, h, "get_account_status")["generation"]
        assert info["ready"] and info["model_counts"]["text"] == 1
        assert call(c, h, "list_models", kind="text")["items"][0]["generation_tool"] == "chat_model"
        assert "approval_url" not in info
        published = rpc(c, h, "tools/list").json()["result"]["tools"]
        tool = next(t for t in published if t["name"] == "generate")
        assert not tool["annotations"]["readOnlyHint"]
        assert set(tool["inputSchema"]["required"]) == {"kind", "prompt"}
        args = {"kind": "text", "prompt": "test prompt"}
        for extra in ({"project": "other"}, {"api_key": "fixture"}, {"size": "2K"}, {"client_request_id": "x"}):
            assert call(c, h, "generate", fail=True, **args, **extra)["http_status"] == 422
        assert call(c, h, "generate", fail=True, **args, model="hidden")["code"] == "mcp_model_unavailable"
        quote = call(c, h, "generate", **args)
        assert quote["model"] == "glm-5.2" and quote["status"] == "awaiting_confirmation" and not calls
        confirm = dict(args, model=quote["model"], confirm_quote=quote["quote_id"])
        assert call(c, alt, "generate", fail=True, **confirm)["http_status"] == 409
        assert c.put(url, headers=csrf(c), json={"enabled": False}).status_code == 200
        assert "generate" not in tools(c, h) and "chat_model" not in tools(c, h)
        assert call(c, h, "generate", fail=True, **confirm)["http_status"] == 403
        assert c.put(url, headers=csrf(c), json={"enabled": True}).status_code == 200
        assert call(c, h, "generate", fail=True, **confirm)["http_status"] == 409 and not calls
        confirm["confirm_quote"] = call(c, h, "generate", **args)["quote_id"]
        assert call(c, h, "generate", fail=True, **confirm, max_tokens=55)["http_status"] == 409
        result = call(c, h, "generate", **confirm)
        assert result["content"] == "ok" and result["cost_yuan"] == "0.000600"
        assert call(c, h, "generate", fail=True, **confirm)["http_status"] == 409
        assert calls == ["POST"]
        with c.app.state.database.connect() as db:
            assert db.execute("SELECT api_key_id FROM inference_usage").fetchone()[0] == key
            assert not db.execute("SELECT 1 FROM request_logs WHERE request_params_json LIKE '%test prompt%'").fetchone()


def test_generate_no_implicit_choice_or_silent_fallback(tmp_path, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.method)
        return httpx.Response(200, json={"created": 1, "data": [{"url": "https://cdn.example.test/image.png"}]})

    with enterprise(tmp_path, "gpt-image-2", "modeltop", handler) as (c, h, _):
        relay = c.app.state.provider_relay
        models = relay.available_models("drama_prod")
        monkeypatch.setattr(relay, "available_models", lambda project: models)
        models.append(dict(models[0], id="second-image"))
        args = {"kind": "image", "prompt": "test", "client_request_id": "poster"}
        options = call(c, h, "generate", **args)
        assert options["status"] == "choose_model" and options["total"] == 2 and "quote_id" not in options
        assert call(c, h, "generate", fail=True, **args, confirm_quote="a"*32)["http_status"] == 409
        assert call(c, h, "generate", fail=True, **args, model="not-present")["http_status"] == 403
        assert call(c, h, "generate", fail=True, **args, reference_image_urls=["http://localhost/a"])["http_status"] == 422
        assert not calls
        args["model"] = "gpt-image-2"
        result = submit(c, h, "generate", args)
        assert result["images"][0]["url"].endswith("image.png")
        assert submit(c, h, "generate_image", {k: v for k, v in args.items() if k != "kind"})["images"] == result["images"]
        assert calls == ["POST"]
        models.extend(dict(models[0], id=f"extra-image-{i:02d}") for i in range(12))
        models.append({"id": "text-only", "modality": "text", "capabilities": {"chat": True}})
        mismatch = call(c, h, "generate_image", fail=True, model="text-only", prompt="test")
        assert mismatch["code"] == "mcp_model_unavailable" and mismatch["kind"] == "image"
        assert len(mismatch["available_models"]) == 12 and mismatch["total"] == 14
        assert "text-only" not in str(mismatch) and calls == ["POST"]


def test_image_tool_distinguishes_model_selection_from_scope(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.method)
        return httpx.Response(200, json={"data": [{"url": "https://cdn.example.test/sunrise.png",
                                                   "size": "1024x1024"}], "usage": {"generated_images": 1}})

    aliases = ["doubao-seedream-4.0", "doubao-seedream-5.0-flash", "doubao-seedream-5.0-pro", "doubao-seedream-5.5"]
    with enterprise(tmp_path, aliases[0], "volcengine_ark", handler) as (c, h, _):
        relay = c.app.state.provider_relay
        key = c.get(CONNECTIONS).json()["keys"][0]["id"]
        read_only = issue(c, key, ["catalog"])
        project = "drama_prod"
        bound = next(m for m in relay.project_models(project) if m["model"] == aliases[0])
        group = [{"channelId": bound["channels"][0]["channelId"], "weight": 1}]

        def image_ids():
            schemas = rpc(c, h, "tools/list").json()["result"]["tools"]
            image = next(t for t in schemas if t["name"] == "generate_image")
            return image["inputSchema"]["properties"]["model"]["enum"]

        args = {"model": "Seedream 5.0", "prompt": "sunrise"}
        first = call(c, h, "generate_image", fail=True, **args)
        assert first["code"] == "mcp_model_unavailable"
        assert first["available_models"] == image_ids() == aliases[:1]
        for alias in aliases[1:]:
            relay.set_model_channel_group(project, alias, group, True, 0, "business-admin")
        assert image_ids() == aliases
        assert "generate_image" not in tools(c, read_only)
        denied = call(c, read_only, "generate_image", fail=True, **args)
        assert denied["code"] == "mcp_scope_denied" and "available_models" not in denied
        for name, extra in [("generate_image", {}), ("generate", {"kind": "image"})]:
            mismatch = call(c, h, name, fail=True, **args, **extra)
            assert mismatch["code"] == "mcp_model_unavailable" and not mismatch["retryable"]
            assert mismatch["kind"] == "image" and mismatch["available_models"] == aliases
            assert mismatch["total"] == 4 and "task_id" not in mismatch and "quote_id" not in mismatch
            assert args["model"] not in str(mismatch) and args["prompt"] not in str(mismatch)
        selected = call(c, h, "generate", kind="image", prompt=args["prompt"])
        assert selected["status"] == "choose_model" and selected["total"] == 4
        assert not calls
        with c.app.state.database.connect() as db:
            assert not db.execute("SELECT 1 FROM mcp_quotes").fetchone()
        args["model"] = aliases[1]
        quote = call(c, h, "generate_image", **args)
        assert quote["status"] == "awaiting_confirmation" and not calls
        confirm = dict(args, confirm_quote=quote["quote_id"])
        relay.set_model_channel_group(project, aliases[1], group, False, 1, "business-admin")
        assert image_ids() == [aliases[0], *aliases[2:]]
        changed = call(c, h, "generate_image", fail=True, **confirm)
        assert changed["code"] == "mcp_model_unavailable" and aliases[1] not in str(changed)
        assert not calls
        result = submit(c, h, "generate_image", dict(args, model=aliases[0]))
        assert result["status"] == "succeeded" and calls == ["POST"]


def test_mcp_sync_images_idempotent_and_quota(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"created": 1, "data": [{"url": "https://cdn.example.test/image.png"}],
                                         "usage": {"input_tokens": 3, "output_tokens": 7, "total_tokens": 10}})

    with enterprise(tmp_path, "gpt-image-2", "modeltop", handler) as (c, h, other):
        args = {"model": "gpt-image-2", "prompt": "a cat", "client_request_id": "poster"}
        assert "generate_image" in tools(c, h)
        assert call(c, h, "generate_image", fail=True, **args, n=30)["http_status"] == 422
        for url in ("file:///abc.png", "http://wrong.test", "https://127.0.0.1/test.png"):
            assert call(c, h, "generate_image", fail=True, reference_image_urls=[url], **args)["http_status"] == 422
        first = submit(c, h, "generate_image", args)
        assert first["images"][0]["url"] == "https://cdn.example.test/image.png"
        assert first["cost_yuan"] is None
        assert call(c, other, "get_task", fail=True, task_id=first["task_id"])["http_status"] == 404
        replay = call(c, h, "get_task", task_id=first["task_id"])
        assert replay["result_urls"] == [first["images"][0]["url"]] and replay["billed_yuan"] is None
        assert submit(c, h, "generate_image", args)["images"] == first["images"]
        assert submit(c, h, "generate_image", dict(args, prompt="a dog"), True)["http_status"] == 409
        with c.app.state.database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM inference_usage").fetchone()[0] == 1
            db.execute("INSERT INTO project_quotas(project_name,enabled,write_qpm) VALUES ('drama_prod',1,1)")
        submit(c, h, "generate_image", dict(args, client_request_id="second"))
        assert submit(c, h, "generate_image", dict(args, client_request_id="third"), True)["http_status"] == 429
        assert len(calls) == 2


def test_mcp_async_image_no_cross_key_query(tmp_path, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.method == "POST":
            return httpx.Response(200, json={"task_id": "image-123", "request_id": "create-1"})
        if len(calls) == 2:
            return httpx.Response(200, json={"status": "in_progress", "request_id": "query-1"})
        return httpx.Response(200, json={"status": "completed", "request_id": "query-2", "usage": {"total_tokens": 8},
                                         "data": [{"url": "https://aigc-image.cos.myqcloud.com/result.png"}]})

    monkeypatch.setattr("app.mcp.generation.platform_media_fetch._resolve", lambda host, deadline: [])
    alias = "vega-image-1.0-lite"
    with enterprise(tmp_path, alias, "vega", handler) as (c, h, other):
        args = {"model": alias, "prompt": "a lake", "size": "2K", "reference_image_urls": ["https://cdn.example.test/a.png"]}
        created = submit(c, h, "generate_image", args)
        task = created["task_id"]
        assert created["status"] == "queued"
        assert call(c, h, "list_tasks", completed_images=True)["items"] == []
        assert call(c, other, "get_task", fail=True, task_id=task)["http_status"] == 404
        assert call(c, h, "get_task", task_id=task)["status"] == "running"
        assert call(c, h, "get_task", fail=True, task_id=task, wait_seconds=26)["http_status"] == 422
        final = call(c, h, "get_task", task_id=task, wait_seconds=1)
        assert final["status"] == "succeeded" and final["result_urls"] == ["https://aigc-image.cos.myqcloud.com/result.png"]
        assert call(c, h, "list_tasks", completed_images=True)["items"][0]["task_id"] == task
        assert calls == ["POST", "GET", "GET"]


def test_mcp_video_approval_revocation_and_cancel(tmp_path):
    calls = []

    def handler(request):
        calls.append(request.method)
        if request.method == "POST":
            data = json.loads(request.content)
            assert data["duration"] == 5 and data["resolution"] == "720p"
            return httpx.Response(200, json={"id": "private-id"})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(200, json={"id": "private-id", "status": "running"})

    alias = "doubao-seedance-2.5"
    with enterprise(tmp_path, alias, "volcengine_ark", handler) as (c, h, other):
        args = {"model": alias, "prompt": "rain", "client_request_id": "first"}
        key = c.get(CONNECTIONS).json()["keys"][0]["id"]
        preview = ROOT + "/keys/" + key + "/generation"
        assert c.get(preview).json()["video_approval_required"]
        assert "generate" in tools(c, h)
        denied = call(c, h, "generate", fail=True, kind="video", prompt="rain")
        assert denied["code"] == "mcp_video_approval_required" and denied["workspace_url"].endswith("?view=security")
        assert alias not in str(denied) and not calls
        assert "generate_video" not in tools(c, h)
        denied = call(c, h, "generate_video", fail=True, **args)
        assert denied["code"] == "mcp_video_approval_required" and denied["http_status"] == 403
        assert "available_models" not in denied and alias not in str(denied)
        with c.app.state.database.connect() as db:
            db.execute("""INSERT INTO enterprise_video_requests
              (id,enterprise_id,project_name,company,registration,contact,phone,purpose,applicant,commitment,
               status,permission_ref,expires)
              SELECT 'mock',id,'drama_prod',name,'mock','mock','mock','mock','owner','mock','approved','grant',
                  unixepoch()+3600 FROM enterprise_workspaces""")
        assert "generate_video" in tools(c, h)
        assert c.get(preview).json()["model_counts"]["video"] == 1
        assert call(c, h, "get_account_status")["generation"]["ready"]
        assert call(c, h, "generate_video", fail=True, duration=1, **args)["http_status"] == 422
        assert call(c, h, "generate_video", fail=True, last_frame_url="https://test.example/a", **args)["http_status"] == 422
        assert call(c, h, "recommend_models", kind="video", resolution="720p", duration_seconds=5)["items"]
        task = submit(c, h, "generate", dict(kind="video", prompt="rain", client_request_id="first"))["task_id"]
        assert submit(c, h, "generate_video", args)["task_id"] == task
        listed = call(c, h, "list_tasks", limit=1)
        assert listed["items"][0]["task_id"] == task and listed["next_offset"] is None
        assert set(listed["items"][0]) == {"task_id", "model", "operation", "created_at", "progress_percent", "status"}
        assert call(c, other, "list_tasks")["items"] == []
        assert call(c, other, "get_task", task_id=task, fail=True)["http_status"] == 404
        assert call(c, h, "get_task", task_id=task)["status"] == "running"
        assert call(c, h, "cancel_task", task_id=task, fail=True)["http_status"] == 422
        assert call(c, h, "cancel_task", task_id=task, confirm=1, fail=True)["http_status"] == 422
        for _ in range(2):
            assert call(c, h, "cancel_task", task_id=task, confirm=True)["status"] == "cancelled"
        assert submit(c, h, "generate_video", args)["status"] == "cancelled"
        assert calls == ["POST", "GET", "DELETE"]
        with c.app.state.database.connect() as db:
            db.execute("UPDATE enterprise_video_requests SET status='revoked'")
        assert "generate_video" not in tools(c, h) and "get_task" not in tools(c, h)
        assert task not in str(call(c, h, "list_tasks", fail=True))
        assert call(c, h, "generate", fail=True, kind="video", **args)["code"] == "mcp_video_approval_required"


def test_mcp_translation_and_reference_comparison():
    args = Chat(model="a", messages=[{"role": "user", "content": "Hello"}], target_language="zh")
    caps = {"translation": True, "chat": True, "responses": True}
    endpoint, data = chat_payload(args, caps)
    assert endpoint == "responses" and data["input"][0]["content"][0]["translation_options"]["target_language"] == "zh"
    with pytest.raises(ApiError):
        chat_payload(args, {"chat": True})
    args.target_language = None
    args.reasoning_effort = "high"
    with pytest.raises(ApiError):
        chat_payload(args, {"chat": True})
    assert chat_payload(args, {"responses": True, "reasoningEfforts": ["high"]})[1]["reasoning"] == {"effort": "high"}
    price = {"dimension": None, "metric": "image", "unit_size": 1, "effective_price_yuan": "0.075"}
    standard = {"metric": "image", "dimension": None, "unitSize": 1, "unitPriceYuan": "0.1", "sourceMonth": "2026-01"}
    assert compare([price], [standard])[0]["below_official_percent"] == "25.00"
    assert compare([price], [dict(standard, dimension="other"), dict(standard, unitPriceYuan="0")]) == []
    assert estimate([price], {"n": 2}) == "0.150000"
    assert estimate([dict(price, effective_price_yuan="0")], {"n": 1}) == "0.000000"
