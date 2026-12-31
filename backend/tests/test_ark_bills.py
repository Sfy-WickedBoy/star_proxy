import asyncio
import json
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ark_bills import ArkBills, SHANGHAI, _reference
from app.config import Settings
from app.database import Database
from app.main import create_app
from app.maintenance import MaintenanceGate
from conftest import ADMIN_HEADERS, build_settings, create_key, create_project
from test_billing import PASSWORD, _insert_relay_usage

URL = "/api/internal/billing/ark-reconciliation"
CHANNEL = "billing-channel"
RID = "resource-test"
NOW = datetime.now(SHANGHAI).replace(hour=13, minute=0)
DAY = (NOW.date() - timedelta(days=2)).isoformat()


def settings(channels=None):
    return Settings(_env_file=None, volcengine_bill_accounts_json=json.dumps([{
        "owner_id": "123456", "ak": "mock-bill-ak", "sk": "mock-bill-sk",
        "channels": channels or {CHANNEL: [RID]},
    }]))


def line(i=1, **updates):
    return dict({
        "Product": "ark_bd", "OwnerID": "123456", "SplitItemID": RID, "Currency": "CNY",
        "SplitBillDetailId": str(i), "OriginalBillAmount": "3.5000000000",
        "DiscountBillAmount": "2.8", "PayableAmount": "2.7", "ExpenseDate": DAY, "BillPeriod": DAY[:7],
    }, **updates)


def response(rows, **params):
    return httpx.Response(200, json={"Result": {"List": rows, "Total": len(rows), **params}})


@pytest.fixture
def rig(tmp_path):
    with TestClient(create_app(build_settings(tmp_path / "database.db"))) as client:
        create_project(client)
        key, _ = create_key(client)
        _insert_relay_usage(client.app, key)
        db = client.app.state.database
        with db.connect() as conn:
            conn.execute("UPDATE inference_usage SET cached_input_tokens=0,created_at=?", (DAY + " 15:59:59",))
        replies = []

        def handler(request):
            assert request.url.host == "open.volcengineapi.com"
            assert request.url.params["Action"] == "ListSplitBillDetail"
            assert "/cn-north-1/billing/request" in request.headers["Authorization"]
            payload = json.loads(request.content)
            assert payload["OwnerID"] == [123456] and payload["Product"] == ["ark_bd"]
            assert payload["GroupPeriod"] == 2 and payload["IgnoreZero"] == 0
            assert json.loads(payload["SplitDimension"]) == {"ark_bd": "apikey_id"}
            assert payload["ExpenseDate"] == DAY and payload["BillPeriod"] == DAY[:7]
            answer = replies.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        sync = ArkBills(db, settings(), MaintenanceGate(), transport=httpx.MockTransport(handler))
        client.app.state.ark_bills = sync
        yield client, sync, replies


def run(sync, replies, *answers):
    replies.extend(answers)
    sync.enqueue(NOW.date()-timedelta(days=2))
    day = sync._claim(NOW.replace(hour=9))
    assert day == DAY
    asyncio.run(sync.sync(day))
    assert not replies
    return sync.report()


def test_atomic_snapshot_replay_and_late_correction(rig, monkeypatch):
    client, sync, replies = rig
    monkeypatch.setattr("app.ark_bills.PAGE_SIZE", 1)
    with sync.database.connect() as c:
        c.execute("INSERT INTO billing_usage_items "
                  "(id,source_type,source_id,api_key_id,project_name,model_alias,usage_month,billing_month,"
                  "occurred_at,status,net_amount_micros) "
                  "SELECT 'i','relay',id,api_key_id,project_name,model_alias,?,?,created_at,'rated',1234000 "
                  "FROM inference_usage", (DAY[:7],DAY[:7]))
    first = response([line(OriginalBillAmount="10.9999994")], Total=2)
    second = response([line(2, OriginalBillAmount="0.0000006", DiscountBillAmount="0", PayableAmount="-0.1")],
                      Total=2, Offset=1)
    result = run(sync, replies, first, second)
    row, = result["rows"]
    assert row["status"] == "equal" and row["reference"] == row["original"] == "11.000000"
    assert row["payable"] == "2.600000" and row["discounted"] == "2.800000" and row["sales"] == "1.234000"
    assert row["lines"] == 2 and row["calls"] == 1
    failed = run(sync, replies, first, response([line()], Total=2, Offset=1))
    assert failed["error"] == "pagination" and failed["rows"] == [row]
    corrected = run(sync, replies, response([line(OriginalBillAmount="5.00")]))
    assert corrected["rows"][0]["delta"] == "-6.000000"
    assert corrected["rows"][0]["status"] == "different"
    assert run(sync, replies, response([line(OriginalBillAmount="5.00")]))["rows"] == corrected["rows"]
    sync.database.initialize()
    sync.database.initialize()
    assert sync.report()["rows"] == corrected["rows"]
    with sync.database.connect() as c:
        assert c.execute("SELECT net_amount_micros FROM billing_usage_items").fetchone()[0] == 1234000
        assert not c.execute("PRAGMA foreign_key_check").fetchall()


@pytest.mark.parametrize("reply,error", [
    (response([line(Currency="USD")]), "scope"),
    (response([line(OwnerID="99")]), "scope"),
    (response([line(ExpenseDate="1999-05-01")]), "scope"),
    (response([line(PayableAmount=None)]), "amount"),
    (response([line(OriginalBillAmount="NaN")]), "amount"),
    (response([], Total=1), "pagination"),
    (response([], Warning="mock-bill-sk"), "upstream"),
    (httpx.Response(429), "upstream"),
    (httpx.ConnectTimeout("mock-bill-sk"), "network"),
    (httpx.Response(200, json={}), "invalid"),
])
def test_invalid_bills_never_expose_or_clear_last_success(rig, reply, error, caplog):
    _, sync, replies = rig
    old = run(sync, replies, response([line()]))
    failed = run(sync, replies, reply)
    assert failed["state"] == "failed" and failed["error"] == error
    assert old["rows"] == failed["rows"] and failed["syncedAt"] == old["syncedAt"]
    assert "mock-bill" not in caplog.text + str(failed)


def test_missing_and_unknown_never_look_equal(rig):
    _, sync, replies = rig
    data = run(sync, replies, response([line(SplitItemID="other-resource")]))
    assert data["unmappedLines"] == 1
    assert data["rows"][0]["status"] == "awaiting" and data["rows"][0]["original"] is None
    with sync.database.connect() as c:
        c.execute("UPDATE inference_usage SET output_tokens=NULL")
    row, = run(sync, replies, response([line(PayableAmount="0")]))["rows"]
    assert row["status"] == "incomplete" and row["reference"] is None and row["payable"] == "0.000000"
    with sync.database.connect() as c:
        c.execute("UPDATE inference_usage SET created_at=?", (DAY+" 16:00:00",))
    row, = run(sync, replies, response([line()]))["rows"]
    assert row["status"] == "upstream_only" and row["sales"] is None
    assert run(sync, replies, response([]))["rows"][0]["status"] == "empty"


def test_api_permissions_reauth_and_audit(rig):
    client, sync, replies = rig
    anonymous = TestClient(client.app)
    assert anonymous.get(URL).status_code == 401
    anonymous.close()
    assert client.get(URL, headers=ADMIN_HEADERS).json()["latest"] == DAY
    url = URL+"?day="+DAY
    creds = {"currentPassword": PASSWORD}
    assert client.post(url, json=creds).status_code == 403
    assert client.post(url, headers=ADMIN_HEADERS, json={"currentPassword": "bad"}).status_code == 401
    assert client.post(URL+"?day="+NOW.date().isoformat(), headers=ADMIN_HEADERS, json=creds).status_code == 422
    result = client.post(url, headers=ADMIN_HEADERS, json=creds)
    assert result.status_code == 200 and result.json()["state"] == "queued"
    assert client.get(URL, headers=ADMIN_HEADERS).json()["state"] == "queued"
    with sync.database.connect() as c:
        assert c.execute("SELECT 1 FROM admin_audit_logs WHERE action='billing.ark.sync'").fetchone()
        c.execute("UPDATE admin_users SET role='super_admin'")
    assert client.get(URL, headers=ADMIN_HEADERS).status_code == 403


def test_t_plus_two_and_rechecks(rig):
    _, sync, _ = rig
    assert sync._claim(NOW.replace(hour=11)) is None
    days = []
    for i in range(4):
        days.append(sync._claim(NOW))
        with sync.database.connect() as c:
            c.execute("UPDATE ark_bill_sync SET state='done',synced_at=? WHERE state='running'", (int(NOW.timestamp()),))
    assert days == [(NOW.date()-timedelta(days=i)).isoformat() for i in range(2, 6)]
    assert sync._claim(NOW) is None
    assert sync._claim(NOW+timedelta(days=1)) == (NOW.date()-timedelta(days=1)).isoformat()


def test_disabled_invalid_and_conflicting_config(tmp_path):
    db = Database(tmp_path/"a.db")
    db.initialize()
    for cfg, state in [(Settings(_env_file=None), "disabled"), (settings({"a":[RID],"b":[RID]}), "invalid")]:
        sync = ArkBills(db, cfg, MaintenanceGate())
        assert sync.report()["configuration"] == state
        assert sync._claim(NOW.replace(hour=9)) is None
        assert "mock-bill" not in repr(cfg) + cfg.model_dump_json()


def test_flash_known_tokens_and_missing_input_variant():
    row = dict(status="succeeded", modality="video", model_alias="doubao-seedance-2.6-flash",
               provider="volcengine_ark", output_tokens=87300,
               billing_metadata_json='{"resolution":"720p","containsVideoInput":false}')
    rates = [dict(metric="output_tokens", dimension="720p:no_video", unit_price_micros=28000000, unit_size=1000000)]
    assert str(_reference(row, rates)) == "2.4444"
    row["billing_metadata_json"] = "{}"
    assert _reference(row, rates) is None


@pytest.mark.asyncio
async def test_worker_recovers_interrupted_day_and_retries_after_hour(rig, monkeypatch):
    client, sync, replies = rig
    sync.enqueue(NOW.date() - timedelta(days=2))
    assert sync._claim(NOW.replace(hour=9)) == DAY
    replies.append(response([line()]))
    original = sync._claim
    monkeypatch.setattr(sync, "_claim", lambda now: original(NOW.replace(hour=9)))
    task = asyncio.create_task(sync.run())
    try:
        async with asyncio.timeout(5):
            while sync.report()["state"] != "done":
                await asyncio.sleep(0.02)
        assert not replies and sync.report()["syncedAt"]
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    with sync.database.connect() as db:
        db.execute("UPDATE ark_bill_sync SET state='failed',attempted_at=?", (int(NOW.timestamp()),))
    assert original(NOW+timedelta(minutes=61)) == DAY


def test_unmapped_channel_does_not_steal_bills(rig):
    _, sync, replies = rig
    sync.config.legacy = settings({CHANNEL: [RID], "other": ["other-resource"]}).volcengine_bill_accounts_json
    result = run(sync, replies, response([line()]))
    assert result["state"] == "failed" and result["error"] == "mapping"
    assert result["rows"] == []


def test_two_owners_and_rotated_resource_ids_publish_together(rig):
    _, service, answers = rig
    with service.database.connect() as db:
        db.execute("INSERT INTO provider_channels(id,project_name,name,provider) "
                   "VALUES ('second','drama_prod','other','volcengine_ark')")
    cfg = Settings(_env_file=None, volcengine_bill_accounts_json=json.dumps([
        {"owner_id": "123456", "ak": "mock", "sk": "mock", "channels": {CHANNEL: [RID, "old-id"]}},
        {"owner_id": "777", "ak": "mock", "sk": "mock", "channels": {"second": [RID]}},
    ]))
    requested = []

    def handle(request):
        requested.extend(json.loads(request.content)["OwnerID"])
        return answers.pop(0)

    worker = ArkBills(service.database, cfg, MaintenanceGate(), transport=httpx.MockTransport(handle))
    primary = response([line(), line(2, SplitItemID="old-id")])
    secondary = response([line(OwnerID="777", OriginalBillAmount="1")])
    result = run(worker, answers, primary, secondary)
    rows = {r["channelId"]: r for r in result["rows"]}
    assert requested == [123456, 777]
    assert rows[CHANNEL]["original"] == "7.000000"
    assert rows["second"]["original"] == "1.000000" and rows["second"]["status"] == "upstream_only"
    assert not result["mappingChanged"] and service.report()["mappingChanged"]
    failed = run(worker, answers, response([]), httpx.Response(403))
    assert failed["state"] == "failed" and failed["rows"] == result["rows"]


def test_upgrade_preserves_usage_and_handles_unmapped_channel(rig):
    _, service, replies = rig
    with service.database.connect() as db:
        db.executescript("""
            DROP TABLE ark_bill_comparison;
            DROP TABLE ark_bill_sync;
            DROP INDEX idx_inference_usage_created;
            INSERT INTO provider_channels(id,project_name,name,provider)
                VALUES ('new-channel','drama_prod','new-channel','volcengine_ark');
            UPDATE inference_usage SET channel_id='new-channel';
        """)
    service.database.initialize()
    service.database.initialize()
    result = run(service, replies, response([]))
    rows = {r["channelId"]: r for r in result["rows"]}
    assert rows[CHANNEL]["status"] == "empty"
    assert rows["new-channel"]["calls"] == 1 and rows["new-channel"]["status"] == "unmapped"
    assert rows["new-channel"]["delta"] is None
    assert result["history"][0]["issues"] == 1
