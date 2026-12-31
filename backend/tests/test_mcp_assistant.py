"""Private assistant through the real relay, with disposable grants, local SQLite and mock inference."""
import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from pydantic import SecretStr

from app.mcp import assistant_context as context
from test_mcp import CONNECTIONS, call, csrf, issue, login, rpc, tools
from test_provider_relay import relay_client
from test_toc_model_requests import _configure_toc_text, _successful_chat
from conftest import create_key, create_project

NAME = "studio_assistant"


@pytest.fixture
def chat(tmp_path):
    with relay_client(tmp_path, toc_shared_project_name="toc_shared",
                      toc_public_base_url="https://api.example.test", toc_cookie_secure=False) as c:
        c.first, _, c.other, _ = _configure_toc_text(c)
        login(c)
        c.h = issue(c, c.first)
        c.calls = []
        c.output = {"answer": "我建议使用第二版。", "memory": {"goal": "汽车广告", "constraints": "保持白色"},
                    "action": {"model": "glm-5.2", "prompt": "城市夜景", "quote": True}}

        def infer(req):
            c.calls.append(json.loads(req.content))
            assert "cookie" not in req.headers
            body = _successful_chat(req).json()
            body["choices"][0]["message"]["content"] = json.dumps(c.output, ensure_ascii=False)
            return httpx.Response(200, json=body)
        c.app.state.provider_relay.transport = httpx.MockTransport(infer)
        yield c


def turn(revision=0, **changes):
    return dict({"action": "ask", "model": "glm-5.2", "turn_id": f"{revision:032x}", "revision": revision,
                 "message": "做个品牌广告", "workspace": {"model": "glm-5.2", "parameters": {"max_tokens": 512},
                                                   "prompt": "保持白色 https://private.invalid/test",
                                                   "references": ["image"]}}, **changes)


def ask(c, args, start=False):
    q = call(c, c.h, NAME, **args)
    assert q["status"] == "awaiting_confirmation" and q["prices"]
    return call(c, c.h, NAME, **args, confirm_quote=q["quote_id"], start_pass=start)


def test_private_history_and_explicit_handoff(chat):
    c = chat
    other = issue(c, c.other)
    manual = issue(c, c.first, ["catalog"])
    assert NAME not in tools(c, manual)
    assert call(c, manual, NAME, fail=True, action="read")["http_status"] == 403
    defs = {t["name"]: t for t in rpc(c, c.h, "tools/list").json()["result"]["tools"]}
    assert defs[NAME]["_meta"]["ui"]["visibility"] == ["app"]
    state = call(c, c.h, NAME, action="read")
    assert not state["history"] and state["models"] == ["glm-5.2"]
    assert call(c, c.h, NAME, fail=True, **turn(model="unknown"))["http_status"] == 403
    assert call(c, c.h, NAME, fail=True, **turn(sponsored=True))["http_status"] == 429
    assert not c.calls
    result = ask(c, turn(), start=True)
    assert result["suggestion"]["prompt"] == "城市夜景" and result["history"][0]["cost_yuan"] == "0.000600"
    assert result["allowance"]["tokens"] == 150 and result["pass_remaining"] == 4
    assert "private.invalid" not in str(c.calls) and "get_usage" in str(c.calls)
    assert call(c, c.h, NAME, fail=True, **turn())["http_status"] == 409
    assert call(c, c.h, "get_studio_context", fail=True)["http_status"] == 404
    assert not call(c, other, NAME, action="read")["history"]
    assert call(c, c.h, NAME, fail=True, **turn(2, use_pass=True, turn_id="0"*32))["http_status"] == 409
    result = call(c, c.h, NAME, **turn(2, use_pass=True, message="改成白天"))
    assert "保持白色" in str(c.calls[-1]) and result["pass_remaining"] == 3
    text = "汽车广告，白天。https://example.invalid/secret 联系 test@example.test"
    shared = call(c, c.h, NAME, action="share", text=text, revision=result["revision"])
    assert shared["shared"]
    assert call(c, other, "get_studio_context", fail=True)["http_status"] == 404
    brief = call(c, c.h, "get_studio_context")
    assert "白天" in brief["summary"] and "example" not in str(brief) and "history" not in brief
    stopped = call(c, c.h, NAME, action="stop", revision=shared["revision"])
    assert stopped["pass_remaining"] == 0
    revoked = call(c, c.h, NAME, action="revoke", revision=stopped["revision"])
    assert call(c, c.h, "get_studio_context", fail=True)["http_status"] == 404
    assert not call(c, c.h, NAME, action="clear", revision=revoked["revision"])["history"]
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT count(*) FROM inference_usage").fetchone()[0] == len(c.calls) == 2
        assert not db.execute("SELECT 1 FROM request_logs WHERE instr(request_params_json,'品牌广告')").fetchone()


def test_lock_price_authorization_and_no_implicit_writes(chat):
    c = chat
    wrong = turn(workspace={"model": "not-current"})
    assert call(c, c.h, NAME, fail=True, **wrong)["http_status"] == 409
    args = turn()
    q = call(c, c.h, NAME, **args)
    assert not c.calls
    for changes in ({"message": "偷换内容"}, {"turn_id": "1"*32}):
        assert call(c, c.h, NAME, fail=True, confirm_quote=q["quote_id"], **(args | changes))["http_status"] == 409
    c.output["action"] = {"name": "generate_image", "confirm_quote": "injected"}
    with ThreadPoolExecutor(2) as pool:
        res = list(pool.map(lambda _: rpc(c, c.h, "tools/call", name=NAME,
                                           arguments=dict(args, confirm_quote=q["quote_id"])).json()["result"], range(2)))
    assert len(c.calls) == 1 and sorted(x["isError"] for x in res) == [False, True]
    assert next(x for x in res if not x["isError"])["structuredContent"]["suggestion"] is None
    h = issue(c, c.first)
    c.app.state.settings.mcp_assistant_daily_turns = 1
    assert call(c, h, NAME, fail=True, **turn())["http_status"] == 429
    assert len(c.calls) == 1
    c.app.state.settings.mcp_assistant_daily_turns = 0
    assert NAME not in tools(c, h)


def test_preference_withdrawal_scope_and_no_plaintext_secret(chat):
    c = chat
    reply = call(c, c.h, NAME, action="preference", revision=0, text="简洁 Bearer private-test")
    assert "private-test" not in str(reply)
    assert call(c, c.h, NAME, fail=True, **turn(1, use_pass=True))["http_status"] == 409
    assert call(c, c.h, NAME, fail=True, **turn(1, start_pass=True))["http_status"] == 422
    result = ask(c, turn(1))
    assert "简洁" in str(c.calls[0]) and "private-test" not in str(c.calls[0])
    call(c, c.h, NAME, action="share", text="仅本连接", revision=result["revision"])
    ident = c.get(CONNECTIONS).json()["connections"][0]["id"]
    assert c.put(f"{CONNECTIONS}/{ident}/generation", json={"enabled": False}, headers=csrf(c)).status_code == 200
    with c.app.state.database.connect() as db:
        assert not db.execute("SELECT 1 FROM mcp_assistant_memory").fetchone()
    assert call(c, c.h, "get_studio_context", fail=True)["http_status"] == 403


def test_platform_sponsored_mode_isolated_and_bounded(chat):
    c = chat
    settings = c.app.state.settings
    settings.mcp_assistant_model = "glm-5.2"
    settings.mcp_assistant_free_turns = 1
    settings.mcp_assistant_sponsor_project = "studio_internal"
    settings.mcp_assistant_sponsor_key = SecretStr("invalid")
    args = turn(sponsored=True)
    assert call(c, c.h, NAME, fail=True, **args)["http_status"] == 403 and not c.calls
    create_project(c, "studio_internal")
    ident, secret = create_key(c, "studio_internal")
    settings.mcp_assistant_sponsor_key = SecretStr(secret)
    relay = c.app.state.provider_relay
    ch = relay.create_channel(project_name="studio_internal", name="internal", provider="volcengine_ark",
                              config={}, secret="mock-channel-abcdefgh", actor_id="test-super-admin")
    relay.set_model_channel_group("studio_internal", "glm-5.2", [{"channelId": ch["id"], "weight": 1}],
                                  True, 0, "test-admin")
    result = call(c, c.h, NAME, **args)
    assert result["allowance"]["free_left"] == 0 and result["history"][0]["sponsored"] is True
    assert secret not in str(result) and secret not in str(c.calls)
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT api_key_id FROM inference_usage").fetchone()[0] == ident
        assert not db.execute("SELECT 1 FROM toc_usage_reservations").fetchone()
    assert call(c, issue(c, c.other), NAME, fail=True, **args)["http_status"] == 429
    assert len(c.calls) == 1


def test_memory_packing_uses_recent_turns_and_never_executes_model_text():
    history = [{"user": str(i), "answer": "建议"*200} for i in range(12)]
    data = context.trim_messages("system", {"模型": [], "前情": "保留车型"}, history, "继续", 4096, 512)
    packed = json.loads(data[-1]["content"])
    assert packed["工作资料"]["前情"] == "保留车型" and 0 < len(packed["近期对话"]) <= 8
    assert packed["近期对话"][-1]["user"] == "11"
    for answer in ('{"answer":"好","action":{"page":"billing"}}', "普通文本", "[]",
                   '{"answer":"好","action":{"model":"wrong"}}'):
        result = context.parse_answer(answer, {"goal": "上次的目标"}, "新问题", set(), set())
        assert result[1]["goal"] == "上次的目标" and result[2] is None

def test_studio_consults_other_available_modalities_without_exposing_receipts(chat):
    from app.billing import current_month
    from test_billing import SUPER_ACTOR

    c = chat
    relay = c.app.state.provider_relay
    image = "doubao-seedream-4.0"
    channel = relay.list_channels("toc_shared")[0]
    relay.set_model_channel_group("toc_shared", image, [{"channelId": channel["id"], "weight": 1}],
                                  True, 0, "test-admin")
    c.app.state.billing.set_rate(image, current_month(), {"rules": [
        {"metric": "image", "dimension": "", "unitSize": 1, "unitPriceYuan": "0.100000"}
    ]}, SUPER_ACTOR)
    c.output["action"] = {"model": image, "parameters": {"n": 2}}
    result = ask(c, turn(workspace={"model": image, "parameters": {"n": 1}}), start=True)
    assert result["suggestion"]["model"] == image
    assert "generate_image" in str(c.calls[0])
    with c.app.state.database.connect() as db:
        db.execute("UPDATE billing_sales_rates SET unit_price_micros=unit_price_micros+1 WHERE model_alias='glm-5.2'")
    assert call(c, c.h, NAME, fail=True, **turn(2, use_pass=True))["code"] == "mcp_pass_expired"
    assert len(c.calls) == 1


def test_assistant_timeout_replay_and_expiry(chat):
    c = chat
    result = ask(c, turn(), start=True)
    call(c, c.h, NAME, action="share", revision=result["revision"], text="临时摘要")
    with c.app.state.database.connect() as db:
        db.execute("UPDATE mcp_assistant_memory SET handoff_expires=0")
    assert call(c, c.h, "get_studio_context", fail=True)["http_status"] == 404

    def offline(req):
        raise httpx.ReadTimeout("unresolved", request=req)

    c.app.state.provider_relay.transport = httpx.MockTransport(offline)
    err = call(c, c.h, NAME, fail=True, **turn(3, use_pass=True))
    assert err["retryable"] is False
    state = call(c, c.h, NAME, action="read")
    assert not state["busy"] and not state["pass_remaining"] and len(state["history"]) == 1
    assert state["allowance"]["successful"] == 1
    with c.app.state.database.connect() as db:
        db.execute("UPDATE mcp_assistant_memory SET updated=0")
    assert not call(c, c.h, NAME, action="read")["history"]


def test_old_excerpts_are_relevant_and_not_financial():
    history = [{"user": "项目松林", "answer": "不要文字", "cost_yuan": "secret"}]
    history += [{"user": "猫", "answer": "夜晚"} for _ in range(8)]
    data = context.trim_messages("system", {"模型": []}, history, "松林", 8192, 512)
    assert "不要文字" in data[-1]["content"] and "secret" not in data[-1]["content"]
