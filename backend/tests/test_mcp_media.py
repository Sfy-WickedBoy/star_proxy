import json
from contextlib import contextmanager

import httpx
import pytest

from app.mcp.catalog import compare
from app.mcp.generation import Chat, chat_payload, estimate
from app.errors import ApiError
from conftest import create_key
from test_enterprises import grant, invite
from test_mcp import call, issue, tools
from test_provider_relay import provision, relay_client
from test_toc_api_keys import seed_customer_session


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
        assert call(c, other, "get_task", fail=True, task_id=task)["http_status"] == 404
        assert call(c, h, "get_task", task_id=task)["status"] == "running"
        assert call(c, h, "get_task", fail=True, task_id=task, wait_seconds=26)["http_status"] == 422
        final = call(c, h, "get_task", task_id=task, wait_seconds=1)
        assert final["status"] == "succeeded" and final["result_urls"] == ["https://aigc-image.cos.myqcloud.com/result.png"]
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
        assert "generate_video" not in tools(c, h)
        assert call(c, h, "generate_video", fail=True, **args)["http_status"] == 403
        with c.app.state.database.connect() as db:
            db.execute("""INSERT INTO enterprise_video_requests
              (id,enterprise_id,project_name,company,registration,contact,phone,purpose,applicant,commitment,
               status,permission_ref,expires)
              SELECT 'mock',id,'drama_prod',name,'mock','mock','mock','mock','owner','mock','approved','grant',
                  unixepoch()+3600 FROM enterprise_workspaces""")
        assert "generate_video" in tools(c, h)
        assert call(c, h, "generate_video", fail=True, duration=1, **args)["http_status"] == 422
        assert call(c, h, "generate_video", fail=True, last_frame_url="https://test.example/a", **args)["http_status"] == 422
        assert call(c, h, "recommend_models", kind="video", resolution="720p", duration_seconds=5)["items"]
        task = submit(c, h, "generate_video", args)["task_id"]
        assert submit(c, h, "generate_video", args)["task_id"] == task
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
