# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0"]
# ///
"""Offline integration checks. Run with uv run --no-env-file tools/doubao-mcp/check_doubao_catalog.py."""
import asyncio
import json
from urllib.parse import parse_qs, urlsplit
import doubao_workspace
import doubao_chat
import doubao_images
import doubao_video

from unittest.mock import patch

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import doubao_catalog as demo


async def check():
    calls = []
    posts = []
    text_posts = []
    key_id = "a1234567-1234-4567-8901-234567890123"
    video_posts = []
    granted = True
    pro = "doubao-seedream-5.0-pro"
    basic = "doubao-seedream-4.0"
    rate = "0.30"

    def upstream(request):
        assert request.url.host == "api.richbest.cn"
        if request.url.path in ("/v1/account/status", "/v1/usage", "/v1/billing/export"):
            assert "cookie" not in request.headers
            if request.headers["authorization"].endswith("_unavailable"):
                return httpx.Response(404, json={"detail": "Not Found"})
            if not request.headers["authorization"].endswith("_finance"):
                return httpx.Response(403, json={"error": {"code": "finance_access_denied"}})
            if request.url.path.endswith("/status"):
                return httpx.Response(200, json={"balance_available_yuan": "1.234567", "reserved_yuan": "0.000000",
                                                 "internal": "private detail", "workspace_url": "private detail"})
            if request.url.path.endswith("/usage"):
                return httpx.Response(200, json={"statistics": {"models": [{"tokens": None}],
                    "series": [{"requests": 2, "calls": 1, "failed": 1}]}, "billing": [], "usage": []})
            return httpx.Response(200, content=b"\xef\xbb\xbfmodel,amount", headers={"Content-Type": "text/csv"})
        if request.url.path == "/api/auth/me":
            if request.headers["authorization"].endswith("_denied"):
                return httpx.Response(403)
            return httpx.Response(200, json={"authenticated": True, "apiKeyId": key_id})
        if request.url.path in ("/v1/chat/completions", "/v1/responses"):
            payload = json.loads(request.content)
            text_posts.append(payload)
            assert payload["stream"] is False and payload["safety_identifier"] == "test-user"
            if payload["model"] == "timeout":
                raise httpx.ReadTimeout("test")
            if request.url.path.endswith("completions"):
                return httpx.Response(200, json={"choices": [{"message": {"content": "answer"}}],
                                                 "usage": {"prompt_tokens": 7, "completion_tokens": 0}})
            return httpx.Response(200, json={"output": [{"type": "message", "content": [
                {"type": "output_text", "text": "ok"}]}]})
        if request.url.path.startswith(doubao_video.PATH):
            if not granted or not request.headers["authorization"].endswith("_media"):
                return httpx.Response(403)
            if request.method == "POST":
                video_posts.append(request)
                return httpx.Response(200, json={"id": "job_1"})
            assert request.url.path == doubao_video.PATH + "/job_1"
            if request.method == "DELETE":
                return httpx.Response(204)
            return httpx.Response(200, json={"id": "job_1", "status": "succeeded",
                                            "content": {"video_url": "/v1/media/sample"}})
        if request.method == "POST":
            assert request.url.path == "/v1/images/generations"
            posts.append(request)
            if len(posts) == 2:
                raise httpx.ReadTimeout("test")
            if len(posts) == 3:
                return httpx.Response(200, json={"data": [{"url": "/v1/media/photo"}]})
            return httpx.Response(200, json={"data": [{"url": "https://example.org/test.png"}]})
        assert request.method == "GET"
        if request.url.path == "/api/public/models":
            assert "authorization" not in request.headers
            return httpx.Response(200, json={"data": [
                dict(id=model, displayName=model, modality="text", capabilities={},
                     referencePrices=[{"metric": "input_tokens", "unitPriceYuan": "0.125", "unitSize": 1000000,
                                       "sourceMonth": "2026-01"}, {"metric": "undated"}])
                for model in ("A1", "A1", "hidden", "fixture-text-mini")
            ]})
        key = request.headers["authorization"].split("_")[-1]
        calls.append(request.url.path)
        if key == "text" and request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [
                dict(id=m, display_name=m, modality="text", capabilities={
                    "chat": m in ("chat", "timeout"), "responses": True, "translation": m == "translate"})
                for m in ("chat", "response", "translate", "timeout")
            ]})
        if key == "photo":
            if request.url.path == "/v1/models":
                return httpx.Response(200, json={"data": [
                    dict(id=m, display_name=m, modality="image",
                         capabilities=dict(generations=True, imageInput=True, maxInputImages=10))
                    for m in (basic, pro)
                ]})
            def rule(dim, amount):
                return dict(metric="image", dimension=dim, effective_price_yuan=amount, unit_size=1)
            return httpx.Response(200, json=dict(month="2026-12", currency="CNY", tax_inclusive=False,
                billing_enabled=True, data=[
                    dict(id=basic, configured=True, prices=[rule(None, "0.20")]),
                    dict(id=pro, configured=bool(rate), prices=[
                        rule("output:le2610000", rate), rule("output:gt2610000", "0.60"),
                        rule("input:after_first", "0.02")])]))
        if key == "ip":
            return httpx.Response(403, json={"error": {"code": "api_key_ip_denied", "message": "private detail"}})
        if key == "denied":
            return httpx.Response(403, text="private detail")
        if key == "media" and request.url.path == "/v1/pricing":
            return httpx.Response(200, json=dict(month="2026-12", currency="CNY", tax_inclusive=False,
                billing_enabled=True, data=[dict(id="film", configured=True, prices=[
                    dict(metric="output_tokens", dimension="720p:no_video", unit_size=1000000,
                         effective_price_yuan="10.00")])]))
        if request.url.path == "/v1/models" and key == "media" and granted:
            return httpx.Response(200, json={"data": [
                dict(id="film", display_name="视频", modality="video",
                     capabilities=dict(text=True, image=True, resolutions=["720p"], durationMin=4, durationMax=15)),
                dict(id="paint", display_name="绘画", modality="image", capabilities=dict(generations=True)),
                dict(id="edit", display_name="编辑", modality="image",
                     capabilities=dict(generations=True, imageInput=True, imageInputRequired=True)),
            ]})
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [
                dict(id=key + suffix, display_name="测试", modality="image", capabilities={"imageInput": True})
                for suffix in (("1", "2") if key == "sort" else ("1", "2", "3"))
            ]})
        assert request.url.path == "/v1/pricing"
        return httpx.Response(200, json=dict(
            month="2026-01", currency="CNY", billing_enabled=True, tax_inclusive=False,
            data=[dict(id=key + suffix, configured=True, prices=[dict(
                metric="images", dimension=None, unit_size=1, effective_price_yuan=price
            )]) for suffix, price in (("1", "2.00"), ("2", "0.00"), ("hidden", "1.00"))]))

    factory = httpx.AsyncClient
    async with demo.transport.router.lifespan_context(demo.transport), factory(
        transport=httpx.ASGITransport(app=demo.app), base_url="http://127.0.0.1:18766", trust_env=False
    ) as client:
        assert (await client.post("/mcp")).status_code == 401
        for value in ("Bearer demo-only", "Bearer vap_live_mcp_fixture", "Bearer mcpa_fixture"):
            assert (await client.post("/mcp", headers={"Authorization": value})).status_code == 401
        duplicate = [("Authorization", "Bearer vap_live_fixture")] * 2
        assert (await client.post("/mcp", headers=duplicate)).status_code == 401

        async def call(key, tool="list_models", **args):
            response = await client.post("/mcp", headers={
                "Accept": "application/json, text/event-stream",
                "Authorization": "Bearer vap_live_" + key,
            }, json=dict(jsonrpc="2.0", id=1, method="tools/call",
                         params=dict(name=tool, arguments=args)))
            assert "private detail" not in response.text and "vap_live_" not in response.text
            return response.json()["result"]

        def mock_client(**kwargs):
            assert kwargs.get("trust_env") is False
            return factory(transport=httpx.MockTransport(upstream), **kwargs)

        with patch.object(httpx, "AsyncClient", mock_client):
            async with factory(transport=httpx.ASGITransport(app=demo.app), trust_env=False,
                               headers={"Authorization": "Bearer vap_live_fixture"}) as sdk:
                async with streamable_http_client("http://127.0.0.1:18766/mcp", http_client=sdk) as (read, write, _):
                    async with ClientSession(read, write) as session:
                        assert (await session.initialize()).serverInfo.name == "star-catalog"
                        await session.send_ping()
                        tools = (await session.list_tools()).tools
                        assert not (await session.call_tool("list_models", {"summary_only": True})).isError
            assert len(tools) == 11 and {item.name for item in tools} == {
                "list_models", "recommend_models", "get_model_details", "get_account_status",
                "get_usage", "export_bill", "chat_model", "generate_image", "generate_video",
                "get_task", "cancel_task",
            }
            a, b = await asyncio.gather(call("A"), call("B", limit=1))
            rows = a["structuredContent"]["data"]
            assert len(rows) == 3 and rows[2]["prices"] is None
            assert rows[1]["prices"][0]["effective_price_yuan"] == "0.00"
            assert b["structuredContent"]["data"][0]["id"] == "B1"
            assert b["structuredContent"]["next_offset"] == 1
            assert (await call("A", sort_by="price_asc"))["isError"]
            assert (await call("denied"))["isError"]
            denied = await call("ip")
            assert denied["isError"] and "api_key_ip_denied" in denied["content"][0]["text"]
            ranked = await call("sort", sort_by="price_asc")
            assert ranked["structuredContent"]["data"][0]["id"] == "sort2"
            public = (await call("A", scope="public"))["structuredContent"]
            by_id = {r["id"]: r for r in public["data"]}
            assert public["total"] == 3 and by_id["A1"]["available"]
            assert by_id["A1"]["capabilities"]["imageInput"]
            assert not by_id["hidden"]["available"] and by_id["hidden"]["prices"] is None
            mini = by_id["fixture-text-mini"]
            assert mini["prices"] is None and len(mini["reference_prices"]) == 1
            assert mini["reference_prices"][0]["sourceMonth"] == "2026-01"
            assert (await call("A", scope="public", sort_by="price_asc"))["isError"]
            no_prices = (await call("A", scope="public", include_prices=False))["structuredContent"]
            assert all("reference_prices" not in row and "prices" not in row for row in no_prices["data"])
            before = len(calls)
            stats = (await call("A", scope="public", summary_only=True))["structuredContent"]
            assert calls[before:] == ["/v1/models"]
            assert stats["next_offset"] is None and not stats["data"]
            summary = stats["summary"]
            assert summary["total"] == 3 and summary["available"] == 1 and summary["unavailable"] == 2
            assert summary["by_modality"]["text"]["unavailable"] == 2
            assert summary["by_modality"]["image"]["available"] == 1
            assert summary["by_modality"]["video"]["total"] == 0
            for offset in range(3):
                page = (await call("A", scope="public", offset=offset, limit=1))["structuredContent"]
                assert page["summary"] == summary and len(page["data"]) == 1
            filtered = (await call("A", scope="public", keyword="hidden"))["structuredContent"]
            assert filtered["summary"]["total"] == filtered["summary"]["unavailable"] == 1
            before = len(calls)
            assert (await call("A", modality="video", include_prices=False))["structuredContent"]["total"] == 0
            assert calls[before:] == ["/v1/models"]
            assert (await call("A", keyword="a2", sort_by="price_asc"))["structuredContent"]["total"] == 1
            rec, details = "recommend_models", "get_model_details"
            video = dict(modality="video", resolution="720p", duration_seconds=5, required_capabilities=["text"])
            assert (await call("A", rec, **video))["structuredContent"]["total"] == 0
            found = (await call("media", rec, **video))["structuredContent"]["data"]
            assert found[0]["id"] == "film" and found[0]["number"] == 1
            for change in (dict(resolution="4k"), dict(duration_seconds=16), dict(required_capabilities=["audio"])):
                assert (await call("media", rec, **(video | change)))["structuredContent"]["total"] == 0
            assert (await call("media", rec, modality="image", duration_seconds=5))["isError"]
            assert (await call("media", rec, modality="image", text_to_image=True))["structuredContent"]["total"] == 1
            assert (await call("media", details, model_id="fil"))["isError"]
            assert (await call("A", details, model_id="film"))["isError"]
            assert (await call("media", details, model_id="film"))["structuredContent"]["data"][0]["available"]
            assert not (await call("media", details, model_id="hidden"))["structuredContent"]["data"][0]["available"]
            merged = (await call("media", scope="combined", summary_only=True))["structuredContent"]["summary"]
            assert merged["total"] == 6 and merged["by_modality"]["video"]["available"] == 1
            tool = "generate_image"
            args = dict(model_id=pro, prompt="test", reference_urls=["https://example.org/a"] * 2)
            async def preview():
                return (await call("photo", tool, **args))["structuredContent"]
            with patch.object(doubao_images, "approve", return_value=False) as approval, patch.object(
                doubao_images, "local_user", return_value="test-user"
            ):
                assert (await call("media", tool, **args))["isError"]
                rate = None
                assert (await call("photo", tool, **args))["isError"]
                rate = "0.30"
                quote = await preview()
                assert quote["estimated_yuan"] == "0.32"
                ticket = quote["quote_id"]
                assert (await call("A", tool, **args, confirm_quote=ticket))["isError"]
                assert (await call("photo", tool, **(args | {"prompt": "changed"}), confirm_quote=ticket))["isError"]
                cancelled = await call("photo", tool, **args, confirm_quote=ticket)
                assert cancelled["structuredContent"]["status"] == "cancelled" and not posts
                approval.return_value = True
                ticket = (await preview())["quote_id"]
                rate = "0.50"
                assert (await call("photo", tool, **args, confirm_quote=ticket))["isError"] and not posts
                args["size"] = "2048x2048"
                quote = await preview()
                assert quote["estimated_yuan"] == "0.62"
                ticket = quote["quote_id"]
                async def confirm():
                    return await call("photo", tool, **args, confirm_quote=ticket)
                results = await asyncio.gather(confirm(), confirm())
                assert sum(bool(r["isError"]) for r in results) == 1 and len(posts) == 1
                assert posts[0].headers["Idempotency-Key"] == ticket
                sent = json.loads(posts[0].content)
                assert sent["safety_identifier"] == "test-user" and sent["model"] == pro and sent["n"] == 1
                args = dict(model_id=basic, prompt="test")
                quote = await preview()
                assert quote["estimated_yuan"] == "0.20"
                ticket = quote["quote_id"]
                assert (await confirm())["structuredContent"]["status"] == "unknown"
                assert (await confirm())["isError"] and len(posts) == 2
                ticket = (await preview())["quote_id"]
                assert (await confirm())["structuredContent"]["url"] == demo.ORIGIN + "/v1/media/photo"
                assert len(posts) == 3
            video_args = dict(model_id="film", prompt="小船", first_frame="https://example.org/a")
            create = "generate_video"
            with patch.object(doubao_video, "approve", return_value=True) as approve, patch.object(
                doubao_video, "local_user", return_value="test-user"
            ):
                denied = await call("A", create, **video_args)
                assert denied["isError"] and "责任书" in denied["content"][0]["text"]
                assert not approve.called and not video_posts
                assert (await call("media", create, **video_args, reference_images=["https://example.org/b"]))["isError"]
                ticket = (await call("media", create, **video_args))["structuredContent"]["quote_id"]
                granted = False
                assert (await call("media", create, **video_args, confirm_quote=ticket))["isError"]
                assert not video_posts
                granted = True
                ticket = (await call("media", create, **video_args))["structuredContent"]["quote_id"]
                submitted = await call("media", create, **video_args, confirm_quote=ticket)
                assert submitted["structuredContent"]["task_id"] == "job_1"
                assert (await call("media", create, **video_args, confirm_quote=ticket))["isError"]
                assert len(video_posts) == 1 and video_posts[0].headers["Idempotency-Key"] == ticket
                assert (await call("A", "get_task", task_id="job_1"))["isError"]
                assert (await call("media", "get_task", task_id="../job"))["isError"]
                task = (await call("media", "get_task", task_id="job_1"))["structuredContent"]
                assert task["video_url"] == demo.ORIGIN + "/v1/media/sample"
                approve.return_value = False
                assert (await call("media", "cancel_task", task_id="job_1"))["structuredContent"]["status"] == "not_requested"
                approve.return_value = True
                assert (await call("media", "cancel_task", task_id="job_1"))["structuredContent"]["status"] == "cancelled"
            account = (await call("text", "get_account_status"))["structuredContent"]
            assert account["models"]["total"] == 4 and account["balance_available_yuan"] is None
            for tool in ("get_usage", "export_bill"):
                fields = {"month": "2026-01"} if tool == "export_bill" else {}
                fallback = (await call("unavailable", tool, **fields))["structuredContent"]
                assert fallback["status"] == "customer_login_required"
                assert fallback["workspace_url"] == demo.ORIGIN + "/workspace/app/"
            direct = (await call("finance", "get_account_status"))["structuredContent"]
            assert direct["balance_available_yuan"] == "1.234567"
            assert direct["workspace_url"] == demo.ORIGIN + "/workspace/app/" and "internal" not in direct
            report = (await call("finance", "get_usage"))["structuredContent"]
            assert report["requests"] == 2 and report["failed"] == 1 and report["models"][0]["tokens"] is None
            with patch.object(doubao_workspace, "save_bill", return_value={"status": "saved"}) as save:
                assert (await call("finance", "export_bill", month="2026-01"))["structuredContent"]["status"] == "saved"
                save.assert_called_once_with("2026-01", b"\xef\xbb\xbfmodel,amount")
            assert (await call("denied", "export_bill", month="2026-01"))["isError"]
            assert (await call("A", "export_bill", month="2026-13"))["isError"]
            bill = (await call("A", "export_bill", month="2026-01", project_name="测试 & 项目"))["structuredContent"]
            params = parse_qs(urlsplit(bill["download_url"]).query)
            assert params["projectName"] == ["测试 & 项目"] and params["keyId"] == [key_id] and params["format"] == ["csv"]
            history = (await call("A", "get_usage", period="2024-02"))["structuredContent"]
            assert "endDate=2024-02-29" in history["usage_url"] and "keyId=" in history["monthly_bill_urls"][0]
            assert (await call("A", "get_usage", period="2026-13"))["isError"]
            messages = [{"role": "user", "content": "你好"}]
            async def chat(model, **kwargs):
                return await call("text", "chat_model", model_id=model, messages=messages, **kwargs)
            with patch.object(doubao_chat, "approve", return_value=False) as agree, patch.object(
                doubao_chat, "local_user", return_value="test-user"
            ):
                assert (await chat("hidden"))["isError"]
                assert (await chat("chat"))["structuredContent"]["status"] == "awaiting_confirmation"
                assert (await chat("chat", confirm=True))["structuredContent"]["status"] == "not_submitted"
                assert (await chat("translate"))["isError"] and not text_posts
                agree.return_value = True
                answer = (await chat("chat", confirm=True))["structuredContent"]
                assert answer["usage"] == dict(input_tokens=7, output_tokens=0, total_tokens=None)
                assert "messages" in text_posts[-1]
                assert (await chat("response", confirm=True))["structuredContent"]["content"] == "ok"
                assert "max_output_tokens" in text_posts[-1]
                assert (await chat("translate", target_language="en", confirm=True))["structuredContent"]["content"] == "ok"
                assert text_posts[-1]["input"][0]["content"][0]["translation_options"]["target_language"] == "en"
                assert (await chat("timeout", confirm=True))["structuredContent"]["status"] == "unknown"
                assert len(text_posts) == 4
    print("MCP catalog, image, video, text and workspace checks passed")


if __name__ == "__main__":
    asyncio.run(check())
