"""Offline operator-only country and prompt-similarity drills."""
import asyncio
import gzip
import json
import os
import sqlite3
import time
from types import SimpleNamespace

import httpx
import pytest
from pydantic import ValidationError

from app import key_risk, prompt_similarity, risk_countries
from app.database import Database
from app.key_risk_delivery import deliver_one
from app.maintenance import MaintenanceGate
from app.prompt_similarity import PromptWindow, user_text, vectorize
from app.risk_countries import CountryIndex, country_index
from conftest import ADMIN_HEADERS, create_key, create_project
from scripts.build_risk_countries import encode_ranges
from test_enterprise_credit import BODY, IMAGE, PHOTO, VIDEO, enterprise, headers
from test_key_risk import PASSWORD, call, decide, enterprise_key, gateway, get, record, scan, seed
from test_provider_relay import provision, relay_client


@pytest.fixture(autouse=True)
def local_defaults(monkeypatch):
    # Never inherit an operator webhook or a non-default threshold in a drill.
    for name in list(os.environ):
        if name.lower().startswith("key_risk_"):
            monkeypatch.delenv(name)


def test_country_index_is_offline_dual_stack_and_skips_nonpublic_addresses():
    index = country_index()
    assert index and index.version >= "2026-12"
    assert index.country("8.8.8.8") == index.country("::ffff:8.8.8.8") == "US"
    assert index.country("2600:1f18::1") == "US"
    assert index.country("223.5.5.5") == index.country("2400:3200::1") == "CN"
    for ip in ("10.0.0.1", "100.64.0.1", "127.0.0.1", "::1", "fc00::1", "fe80::1%eth0", "ff02::1",
               "192.0.2.12", "2001:db8::4", "224.0.0.1", "testclient", "", None):
        assert index.country(ip) is None


def test_offline_country_builder_respects_edges_gaps_and_corruption(tmp_path):
    csv = tmp_path / "input.csv"
    csv.write_text("8.8.8.1,8.8.8.3,US\n8.8.8.5,8.8.8.5,CA\n", encoding="ascii")
    v4 = encode_ranges(csv, 4)
    csv.write_text("2600::1,2600::2,US\n", encoding="ascii")
    v6 = encode_ranges(csv, 6)
    path = tmp_path / "geo.gz"
    header = f"DBIP1 2026-12 {len(v4)} {len(v6)}\n".encode()
    path.write_bytes(gzip.compress(header + v4 + v6))
    index = CountryIndex.load(path)
    assert [index.country(f"8.8.8.{i}") for i in range(7)] == [None, "US", "US", "US", None, "CA", None]
    assert [index.country(f"2600::{i}") for i in range(4)] == [None, "US", "US", None]
    for data in (header + v4, b"BAD\n", b"DBIP1 2026-12 1 2\n", header + v4 + v6 + b"!"):
        path.write_bytes(gzip.compress(data))
        with pytest.raises(ValueError):
            CountryIndex.load(path)
    csv.write_text("8.8.8.1,8.8.8.3,US\n8.8.8.2,8.8.8.9,CA\n", encoding="ascii")
    with pytest.raises(ValueError):
        encode_ranges(csv, 4)


def test_country_and_similarity_configuration(tmp_path, settings_factory):
    valid = settings_factory(tmp_path / "test.db", key_risk_normal_countries=" cn, US ,cn ")
    assert valid.key_risk_normal_countries == "CN,US"
    for invalid in ({"key_risk_normal_countries": "CN,,US"}, {"key_risk_normal_countries": "USA"},
                    {"key_risk_normal_countries": "*"}, {"key_risk_normal_countries": ""},
                    {"key_risk_similar_calls": 1}, {"key_risk_similar_calls": 257},
                    {"key_risk_similar_minutes": 0}, {"key_risk_similar_percent": 101}):
        with pytest.raises(ValidationError):
            settings_factory(tmp_path / "test.db", **invalid)


def test_american_first_call_no_browser_network_mask_and_rearm(tmp_path, settings_factory):
    with gateway(settings_factory, tmp_path) as c:
        create_project(c)
        key, secret = enterprise_key(c)
        request_id = call(c, secret, "8.8.8.8")
        c.portal.call(asyncio.wait_for, c.app.state.key_risk.notify.wait(), 8)
        incident, = get(c, rule="unexpected_country")["items"]
        assert incident["apiKeyId"] == key["id"] and incident["severity"] == "high"
        evidence = incident["evidence"]
        assert evidence["country"] == "US" and evidence["network"] == "8.8.8.0/24"
        assert evidence["requestId"] == request_id and evidence["successfulCalls"] == 1
        assert evidence["statusCode"] == 200 and evidence["windowMinutes"] == 0
        assert "8.8.8.8" not in json.dumps(incident)
        call(c, secret, "::ffff:8.8.8.8")
        call(c, secret, "2600:1f18::1", 403)
        geo = scan(c)["geography"]
        assert geo["normalCountries"] == ["CN"]
        assert geo["identified"] == geo["total"] == 3 and not geo["failures"]
        updated, = get(c, rule="unexpected_country")["items"]
        assert updated["id"] == incident["id"] and updated["evidence"]["calls"] == 3
        assert updated["evidence"]["network"] == "2600:1f18::/48"
        assert not updated["warned"] and not updated["limitedAt"]
        assert decide(c, updated, "dismiss", reason="shared_gateway").is_success
        call(c, secret, "8.8.4.4", 403)
        scan(c)
        assert not get(c, rule="unexpected_country")["items"]
        with c.app.state.database.connect() as db:
            db.execute("UPDATE key_risk_incidents SET closed_at=closed_at-601 WHERE id=?", (updated["id"],))
        call(c, secret, "8.8.8.8")
        scan(c)
        fresh, = get(c, rule="unexpected_country")["items"]
        assert fresh["id"] != incident["id"] and fresh["evidence"]["calls"] == 1


def test_region_policy_denied_key_and_untrusted_headers(tmp_path, settings_factory, client_factory):
    with client_factory(tmp_path / "direct.db") as c:
        create_project(c)
        _, key = create_key(c)
        result = c.get("/api/auth/me", headers={**headers(key), "X-Real-IP": "8.8.8.8",
                       "X-Forwarded-For": "8.8.4.4", "CF-IPCountry": "US"})
        assert result.is_success and scan(c)["pending"] == 0
    with gateway(settings_factory, tmp_path, key_risk_normal_countries="cn,au") as c:
        create_project(c)
        kid, key = create_key(c)
        call(c, key, "223.5.5.5")
        _, australian = create_key(c, name="Australia")
        call(c, australian, "1.1.1.1")
        call(c, "unrecognized", "8.8.8.8", 401)
        assert scan(c)["pending"] == 0
        policy = {"revision": 0, "allowedIps": ["223.5.5.5"], "expiresAt": None, "currentPassword": PASSWORD}
        assert c.put("/api/internal/apikey/" + kid + "/access", headers=ADMIN_HEADERS, json=policy).is_success
        call(c, key, "8.8.8.8", 403)
        scan(c)
        incident, = get(c, rule="unexpected_country")["items"]
        assert incident["evidence"]["denials"] == 1 and incident["evidence"]["successfulCalls"] == 0
        assert incident["evidence"]["errorCode"] == "api_key_ip_denied"
        assert incident["evidence"]["statusCode"] == 403
        call(c, key, "223.5.5.5")


def test_geography_file_failure_does_not_stop_other_rules(tmp_path, settings_factory, monkeypatch):
    monkeypatch.setattr(risk_countries, "INDEX_PATH", tmp_path / "missing.gz")
    country_index.cache_clear()
    try:
        with gateway(settings_factory, tmp_path) as c:
            create_project(c)
            _, key = create_key(c)
            call(c, key, "8.8.8.8")
            for ip in ("8.8.4.4", "8.8.4.5"):
                call(c, key, ip, 403)
            summary = scan(c)
            assert summary["degraded"] and summary["geography"]["version"] is None
            assert {incident["rule"] for incident in get(c)["items"]} == {"access_denied"}
    finally:
        country_index.cache_clear()


def test_features_exclude_shared_context_media_and_sensitive_fields():
    parts = [{"type": "image_url", "image_url": {"url": "https://example.test/private"}},
             {"type": "text", "text": "第一场"}, {"type": "input_text", "text": "窗边"}]
    assert user_text("video", {"content": parts}) == "第一场 窗边"
    assert user_text("image", {"image": "private"}) == ""
    assert user_text("chat", {"messages": [{"role": "system", "content": "shared"},
        {"role": "user", "content": "old"}, {"role": "assistant", "content": "answer"},
        {"role": "user", "content": parts}]}) == "第一场 窗边"
    assert user_text("responses", {"input": "a", "instructions": "secret"}) == "a"
    assert user_text("responses", {"input": [{"role": "developer", "content": "secret"}]}) == ""
    assert user_text("responses", {"input": [{"role": "system", "type": "input_text", "text": "private"}]}) == ""
    assert user_text("responses", {"input": parts}) == "第一场 窗边"
    assert not user_text("chat", {"messages": [None]})
    assert not user_text("video", {"content": parts[:1]})
    assert len(user_text("image", {"prompt": "a" * 80000})) <= prompt_similarity.MAX_TEXT
    assert vectorize("测试问题 ００１。", b"a") == vectorize("测试问题123", b"a")
    assert vectorize("ＡBC！", b"a") == vectorize("abc", b"a")
    assert vectorize("abc", b"a") != vectorize("abc", b"b")
    assert not vectorize("！", b"a")


def test_images_and_video_only_count_new_successes_and_keep_payloads_private(mock_video_grant, enterprise):
    c = enterprise
    c.app.state.settings.key_risk_similar_calls = 3
    template = "镜头{}，一只{}色狐狸在雪地奔跑，镜头跟随角色从左到右移动，电影感"
    for path, kind in ((VIDEO, "video"), (IMAGE, "image")):
        for i, color in enumerate(["红", "蓝", "白"]):
            text = template.format(i, color)
            body = ({**BODY, "content": [{"type": "text", "text": text}]} if path == VIDEO
                    else {**PHOTO, "prompt": text})
            auth = headers(c.token, f"order-{i}")
            result = c.post(path, headers=auth, json=body)
            assert result.is_success and "X-Account-Risk" not in result.headers
            if i == 0:
                for _ in range(4):
                    assert c.post(path, headers=auth, json=body).is_success
                assert c.post(path, headers=auth, json={**body, "seed": 2}).status_code == 409
                if path == VIDEO:
                    assert c.get(path + "/" + result.json()["id"], headers=auth).is_success
            scan(c)
            matches = [case for case in get(c, rule="similar_requests")["items"] if case["evidence"]["kind"] == kind]
            assert len(matches) == int(i == 2)
        evidence = matches[0]["evidence"]
        assert evidence["samples"] == evidence["compared"] == 3
        assert evidence["minPercent"] == 85 and 85 <= evidence["meanPercent"] < 100
        assert evidence["requestId"] == result.headers["x-request-id"]
        assert matches[0]["canSuspend"] and not matches[0]["warned"] and not matches[0]["limitedAt"]
    assert sum(method == "POST" for method, _ in c.calls) == 6
    with c.app.state.database.connect() as db:
        for table in ("request_logs", "key_risk_incidents", "admin_audit_logs"):
            dump = str([tuple(row) for row in db.execute("SELECT * FROM " + table)])
            assert "狐狸" not in dump and c.token not in dump and "order-0" not in dump
            assert "vector" not in dump
    assert "狐狸" not in repr(c.app.state.key_risk.prompts._history)


def test_default_seedance_threshold_two_keys_and_ordinary_shots(mock_video_grant, enterprise):
    c = enterprise
    first, one = enterprise_key(c)
    second, two = enterprise_key(c)

    def submit(i, text):
        data = {**BODY, "content": [{"type": "text", "text": text}]}
        result = c.post(VIDEO, headers=headers(one if i % 2 else two, f"shot-{i}"), json={"safety_identifier": "test-user", **data})
        assert result.is_success and "X-Account-Risk" not in result.headers
        return result.headers["x-request-id"]

    shots = ["车窗倒映雪山", "橘猫翻过矮墙", "舞台上弦乐团谢幕", "橄榄树下的野餐", "特写陶杯中的热气",
             "街道上骑车上班的人们", "池塘的荷花开了", "夜晚天文台望远镜转动", "笛手在石桥独奏", "机器人打羽毛球",
             "水墨动画鱼群穿过芦苇", "俯拍沙漠驼队", "水面漂浮的纸船", "候鸟掠过麦田", "城楼前挂红灯笼",
             "山顶风车随风转动", "油画风格向日葵", "太空站缓慢自转", "潜水员探索珊瑚礁", "厨房的烤箱门被推开"]
    for i, shot in enumerate(shots):
        submit(i, shot)
    assert scan(c)["pending"] == 0

    def template(i):
        return f"分镜 {i}，一只{'橙蓝白绿'[i % 4]}色的纸鹤飞过结冰的湖面，在松树枝头停下。镜头缓慢向左平移，暖色光。"

    for i in range(20, 39):
        submit(i, template(i))
    assert scan(c)["pending"] == 0
    c.portal.call(c.app.state.key_risk.notify.clear)
    last = submit(39, template(39))
    c.portal.call(asyncio.wait_for, c.app.state.key_risk.notify.wait(), 8)
    incident, = get(c)["items"]
    e = incident["evidence"]
    assert incident["rule"] == "similar_requests" and e["kind"] == "video" and e["requestId"] == last
    assert (e["samples"], e["compared"], e["windowMinutes"], e["minPercent"]) == (20, 40, 10, 85)
    assert 85 < e["meanPercent"] < 100
    assert {row["keyId"]: row["samples"] for row in e["contributors"]} == {first["id"]: 10, second["id"]: 10}
    submit(40, template(40))
    assert scan(c)["pending"] == 1
    assert get(c)["items"][0]["evidence"]["samples"] == 21


def test_text_and_stream_split_across_customer_keys_isolated_from_other_customers(tmp_path):
    with relay_client(tmp_path, key_risk_similar_calls=3, key_risk_similar_minutes=4) as c:
        _, _, _ = provision(c, project_name="drama_prod", provider="volcengine_ark",
                            alias="glm-5.2", upstream_model="mock")
        first, one = enterprise_key(c, "C-AA")
        second, two = enterprise_key(c, "C-AA")
        _, other = enterprise_key(c, "C-BB")

        def upstream(request):
            payload = json.loads(request.content)
            if payload.get("stream"):
                return httpx.Response(200, content='data: {"choices":[{"delta":{"content":"result"}}]}\n\ndata: [DONE]\n\n')
            if request.url.path.endswith("/responses"):
                return httpx.Response(200, json={"id": "mock", "output": []})
            return httpx.Response(200, json={"choices": [{"message": {"content": "answer"}}]})

        c.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        message = "请根据所给场景撰写一份完整的灯光器材清单，编号"

        def chat(token, prompt, stream=False):
            data = {"model": "glm-5.2", "stream": stream, "messages": [
                {"role": "system", "content": "shared" * 50}, {"role": "user", "content": prompt}]}
            result = c.post("/v1/chat/completions", headers=headers(token), json={"safety_identifier": "test-user", **data})
            assert result.status_code == 200 and "X-Account-Risk" not in result.headers

        chat(one, message + "1")
        chat(two, "计算下周的交通补助")
        chat(other, message + "2")
        chat(one, message + "3", stream=True)
        assert scan(c)["pending"] == 0
        response = c.post("/v1/responses", headers=headers(two), json={"safety_identifier": "test-user", "model": "glm-5.2", "input": message + "4"})
        assert response.is_success
        scan(c)
        case, = get(c)["items"]
        e = case["evidence"]
        assert e["windowMinutes"] == 4 and e["kind"] == "text" and e["samples"] == 3 and e["compared"] == 4
        assert e["keyCount"] == 2 and {r["keyId"] for r in e["contributors"]} == {first["id"], second["id"]}
        assert case["apiKeyId"] == second["id"] and case["subject"] == "customer:C-AA"
        for n in range(5):
            chat(one, message + str(n))
            scan(c)
        assert len(get(c)["items"]) == 1 and not get(c)["items"][0]["limitedAt"]
        assert message not in str(get(c))
        assert message not in str(c.get("/api/internal/call-logs", headers=ADMIN_HEADERS).json())


def test_vega_async_and_sync_use_one_image_window_across_replays(tmp_path):
    with relay_client(tmp_path, key_risk_similar_calls=2) as c:
        create_project(c, "vega")
        _, key = create_key(c, "vega")
        relay = c.app.state.provider_relay
        channel = relay.create_channel(project_name="vega", name="test", provider="vega",
            config={}, secret=json.dumps({"apiKey": "tokenhub-image-key-123456"}), actor_id="super")
        alias = "vega-image-1.0-lite"
        relay.set_model_channel_group("vega", alias, [{"channelId": channel["id"], "weight": 1}], True, 0, "admin")
        submitted = []

        def respond(request):
            if request.method == "POST":
                submitted.append(1)
                return httpx.Response(200, json={"task_id": f"mock-{len(submitted)}"})
            return httpx.Response(200, json={"status": "completed", "usage": {"total_tokens": 8},
                "data": [{"url": "https://aigc-image.cos.myqcloud.com/result.png"}]})

        relay.transport = httpx.MockTransport(respond)
        data = {"model": alias, "prompt": "画一只雪地里的狐狸", "size": "2K", "aspect_ratio": "16:9"}
        for _ in range(3):
            assert c.post("/v1/images/tasks", headers=headers(key, "first"), json={"safety_identifier": "test-user", **data}).is_success
        assert scan(c)["pending"] == 0
        for _ in range(3):
            assert c.post(IMAGE, headers=headers(key, "second"), json={"safety_identifier": "test-user", **data}).is_success
        scan(c)
        case, = get(c, rule="similar_requests")["items"]
        assert len(submitted) == case["evidence"]["samples"] == 2


def test_similarity_boundaries_key_generations_and_project_isolation(tmp_path, settings_factory):
    settings = settings_factory(tmp_path / "windows.db", key_risk_similar_calls=2,
                                key_risk_similar_minutes=1, key_risk_similar_percent=100)
    window = PromptWindow(settings)
    batch = {}

    def add(index, epoch, project="demo", owner="customer:C-AA", generation=1, success=True):
        rid = f"req_{index}"
        window.capture(rid, "image", {"prompt": f"相同的测试模板 {index}"})
        return window.match({"request_id": rid, "method": "POST", "api_key_id": "key", "key_generation": generation,
                             "subject": owner, "key_prefix": "masked", "epoch": epoch, "project_name": project,
                             "success": success, "status_code": 200}, batch)

    assert add(1, 100) is None
    assert add(2, 101, project="other") is None
    assert add(3, 102, owner="customer:C-BB") is None
    assert add(4, 105, success=False) is None
    assert add(5, 160) is None  # exactly 60 seconds old is outside the window
    assert add(6, 161, generation=2) is None
    match = add(7, 220, generation=2)
    assert match["samples"] == 2 and match["windowStart"] == 161 and match["meanPercent"] == 100
    assert match["contributors"] == [{"generation": 2, "keyId": "key", "prefix": "masked", "samples": 2}]


def test_capacity_expiry_and_failure_counters(tmp_path, settings_factory, monkeypatch):
    settings = settings_factory(tmp_path / "capacity.db", key_risk_similar_calls=2)
    window = PromptWindow(settings)
    now = 100.0
    monkeypatch.setattr(prompt_similarity, "time", SimpleNamespace(monotonic=lambda: now))
    monkeypatch.setattr(prompt_similarity, "MAX_PENDING", 2)
    monkeypatch.setattr(prompt_similarity, "MAX_RECENT", 1)
    for rid in ("a", "b", "c"):
        window.capture(rid, "image", {"prompt": "identical"})
    assert list(window._pending) == ["b", "c"] and window.evictions == 1
    batch = {}
    for rid in ("b", "c"):
        window.match({"request_id": rid, "method": "POST", "api_key_id": "test", "key_generation": 1,
                      "subject": "key:test", "key_prefix": "masked", "epoch": 1234, "project_name": "demo",
                      "success": True, "status_code": 200}, batch)
    window.commit(batch)
    assert not window._pending and len(window._order) == 1 and window.evictions == 2
    window.capture("other", "image", {"prompt": "pending"})
    now += 600
    window.expire()
    assert not window._history and not window._pending and not window._order


def test_busy_customer_cannot_displace_another_with_unused_history(tmp_path, settings_factory, monkeypatch):
    settings = settings_factory(tmp_path / "isolation.db", key_risk_similar_calls=2)
    window = PromptWindow(settings)
    monkeypatch.setattr(prompt_similarity, "MAX_COMPARED", 4)
    monkeypatch.setattr(prompt_similarity, "MAX_RECENT", 5)

    def sample(customer, seq):
        rid = f"{customer}-{seq}"
        window.capture(rid, "image", {"prompt": f"生成一张河畔花园的夕阳照片 {seq}"})
        batch = {}
        match = window.match({"request_id": rid, "method": "POST", "api_key_id": customer, "key_generation": 1,
                              "subject": "customer:" + customer, "key_prefix": "masked", "epoch": seq,
                              "project_name": "demo", "success": True, "status_code": 200}, batch)
        window.commit(batch)
        return match

    assert not sample("small", 1)
    for i in range(2, 52):
        result = sample("large", i)
    assert result["samples"] == result["compared"] == 4
    assert sample("small", 52)["samples"] == 2
    assert not window.evictions
    assert list(window._order) == ["small-1", "large-49", "large-50", "large-51", "small-52"]


def test_feature_probe_failure_never_changes_client_response(enterprise, monkeypatch, caplog):
    c = enterprise

    def fail(*_):
        raise RuntimeError("private failure containing prompt text")

    monkeypatch.setattr(prompt_similarity, "vectorize", fail)
    assert c.post(IMAGE, headers=headers(c.token, "one"), json={"safety_identifier": "test-user", **PHOTO}).is_success
    status = scan(c)
    assert status["similarity"]["failures"] == 1 and status["degraded"]
    assert status["logGaps"] == 0 and len(c.calls) == 1
    assert "private failure" not in caplog.text
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM inference_usage WHERE status='succeeded'").fetchone()[0] == 1


@pytest.mark.asyncio
async def test_one_atomic_batch_rollback_replay_and_signed_minimal_notifications(tmp_path, settings_factory):
    now = int(time.time())
    settings = settings_factory(tmp_path / "events.db", key_risk_similar_calls=3,
                                key_risk_webhook_url="https://collector.example.test",
                                key_risk_webhook_secret="temporary-mock-signing-material-12345")
    database = Database(settings.database_path)
    seed(database)
    monitor = key_risk.KeyRiskMonitor(database, settings, MaintenanceGate())
    with database.connect() as db:
        for i in range(4):
            record(db, i, now, key="a" if i % 2 else "b")
            monitor.prompts.capture(f"test-request-{i}", "chat",
                                    {"messages": [{"role": "user", "content": f"private-batch-{i}"}]})
        db.execute("UPDATE request_logs SET source_ip='8.8.8.8' WHERE api_key_id='a'")
        db.execute("""CREATE TRIGGER fail_incident BEFORE INSERT ON key_risk_incidents
                    WHEN NEW.rule='similar_requests' BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        await monitor.check(full=False)
    assert not monitor.prompts._history and len(monitor.prompts._pending) == 4
    assert monitor.summary()["geography"]["total"] == 0
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM key_risk_incidents").fetchone()[0] == 0
        assert db.execute("SELECT cursor FROM key_risk_state").fetchone()[0] == 0
        db.execute("DROP TRIGGER fail_incident")
    assert await monitor.check(full=True) == 2
    assert await monitor.check(full=True) == 0
    geo = monitor.summary()["geography"]
    assert geo["identified"] == 2 and geo["total"] == 4
    assert monitor.summary()["queued"] == 2 and not monitor.prompts._pending
    with database.connect() as db:
        evidence = {row[0]: json.loads(row[1]) for row in db.execute("SELECT rule,evidence_json FROM key_risk_incidents")}
        assert evidence["unexpected_country"]["calls"] == 2
        assert evidence["similar_requests"]["samples"] == 4
        assert "private-batch" not in " ".join(db.iterdump())
    delivered = []

    def handler(request):
        assert request.headers["X-Star-Signature"].startswith("sha256=")
        event = json.loads(request.content)
        assert set(event) == {"eventId", "incidentId", "rule", "severity", "openedAt"}
        delivered.append(event["rule"])
        return httpx.Response(204)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock:
        assert await deliver_one(monitor, mock)
        assert await deliver_one(monitor, mock)
        assert not await deliver_one(monitor, mock)
    assert set(delivered) == {"unexpected_country", "similar_requests"}
    monitor.reset_detectors()
    assert monitor.summary()["geography"]["total"] == 0
    assert not monitor.prompts._history and not monitor.prompts._pending
    restarted = key_risk.KeyRiskMonitor(database, settings, MaintenanceGate())
    assert await restarted.check(full=True) == 0
    assert restarted.summary()["pending"] == 2 and restarted.summary()["queued"] == 0


def test_comparing_prompts_leaves_sqlite_writable_and_lost_cursor_discards_staging(
    tmp_path, settings_factory, monkeypatch,
):
    settings = settings_factory(tmp_path / "overlap.db", key_risk_similar_calls=2)
    database = Database(settings.database_path)
    seed(database)
    monitor = key_risk.KeyRiskMonitor(database, settings, MaintenanceGate())
    now = int(time.time())
    with database.connect() as db:
        for i in range(2):
            record(db, i, now)
            monitor.prompts.capture(f"test-request-{i}", "responses", {"input": "户外雪景"})
    high = key_risk.latest(database)
    original = key_risk._prepare_signals
    winner = []

    def overlap(*args):
        # A regular client write can proceed while the scanner is preparing
        # evidence. A second scan may also win the same cursor before commit.
        client = sqlite3.connect(database.path, timeout=0)
        try:
            client.execute("BEGIN IMMEDIATE")
            client.rollback()
        finally:
            client.close()
        result = original(*args)
        monkeypatch.setattr(key_risk, "_prepare_signals", original)
        winner.append(key_risk.consume(database, settings, now, high, monitor.prompts, monitor.geo_counts))
        return result

    monkeypatch.setattr(key_risk, "_prepare_signals", overlap)
    assert key_risk.consume(database, settings, now, high, monitor.prompts, monitor.geo_counts) == (0, 0)
    assert winner == [(2, 1)] and monitor.geo_counts["total"] == 2
    assert len(monitor.prompts._order) == 2 and not monitor.prompts._pending
    with database.connect() as db:
        assert db.execute("SELECT SUM(accepted) FROM key_risk_minutes").fetchone()[0] == 2
        assert db.execute("SELECT COUNT(*) FROM key_risk_incidents").fetchone()[0] == 1


@pytest.mark.asyncio
async def test_lookup_errors_are_visible_without_stopping_similarity(tmp_path, settings_factory, monkeypatch):
    settings = settings_factory(tmp_path / "geo-failure.db", key_risk_similar_calls=2)
    database = Database(settings.database_path)
    seed(database)
    monitor = key_risk.KeyRiskMonitor(database, settings, MaintenanceGate())

    def fail(*_):
        raise RuntimeError("synthetic lookup failure")

    monkeypatch.setattr(CountryIndex, "country", fail)
    with database.connect() as db:
        for i in range(2):
            record(db, i, int(time.time()))
            monitor.prompts.capture(f"test-request-{i}", "responses", {"input": "相同测试请求"})
    assert await monitor.check(full=True) == 1
    summary = monitor.summary()
    assert summary["degraded"] and summary["geography"]["failures"] == 2
    assert summary["geography"]["identified"] == 0
    with database.connect() as db:
        assert db.execute("SELECT rule FROM key_risk_incidents").fetchone()[0] == "similar_requests"


def test_cache_and_comparison_errors_keep_country_detection_live(tmp_path, settings_factory, monkeypatch):
    settings = settings_factory(tmp_path / "independent.db", key_risk_similar_calls=2)
    database = Database(settings.database_path)
    seed(database)
    window = PromptWindow(settings)
    with database.connect() as db:
        record(db, 0, int(time.time()))
        db.execute("UPDATE request_logs SET source_ip='8.8.8.8'")

    def fail(*_):
        raise RuntimeError

    monkeypatch.setattr(window, "match", fail)
    assert key_risk.consume(database, settings, int(time.time()), key_risk.latest(database), window) == (1, 1)
    assert window.failures == 1
    with database.connect() as db:
        assert db.execute("SELECT rule FROM key_risk_incidents").fetchone()[0] == "unexpected_country"
