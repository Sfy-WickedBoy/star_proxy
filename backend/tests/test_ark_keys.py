"""Direct Ark traffic has no relay rows. Scope and money must come from the split bill."""
import asyncio
import csv
import io
import json
from contextlib import closing
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

import httpx
from fastapi.testclient import TestClient

from app.ark_bills import ArkBills, SHANGHAI
from app.config import Settings
from conftest import ADMIN_HEADERS, create_key
from test_billing import PASSWORD
from test_customer_bills import MONTH as STATEMENT_MONTH, bills
from test_enterprises import ADMIN, AUTH, EMAIL, activate, change, client, grant, invite
from test_mcp import call, csrf, issue

LEDGER = "/api/internal/ark-keys"
BILLS = "/api/customer/enterprise/ark-bills"
DAY = ArkBills.latest().isoformat()
MONTH = DAY[:7]
SECRET = {"currentPassword": PASSWORD}
OWNER = "123456789"
RID = "resource-for-testing"


def account(owner=OWNER, **args):
    return {"owner_id": owner, "ak": "mock-ak", "sk": "mock-sk", "channels": {}, **args}


def configure(c, *accounts):
    state = c.app.state
    worker = ArkBills(state.database, Settings(_env_file=None, volcengine_bill_accounts_json=json.dumps(
        accounts or [account()])), state.maintenance_gate)
    state.ark_bills = worker
    return worker


def only_bills(c, email=EMAIL):
    result = c.post(ADMIN, headers=ADMIN_HEADERS, json={**change(email=email), "billsOnly": True})
    assert result.status_code == 201
    return result.json()["id"]


def spec(enterprise, **args):
    return {"ownerId": OWNER, "resourceId": RID, "cloudProject": "film-01", "label": "DeepSeek 创作组",
            "enterpriseId": enterprise, "enterpriseRevision": 1, "start": DAY, **SECRET, **args}


def register(c, enterprise, **args):
    res = c.post(LEDGER, headers=ADMIN_HEADERS, json=spec(enterprise, **args))
    assert res.status_code == 201, res.text
    assert res.json()["shared"] is False
    return res.json()["id"]


def update(c, key, op, revision, **args):
    return c.post(f"{LEDGER}/{key}/change", headers=ADMIN_HEADERS, json={
        **SECRET, "operation": op, "revision": revision, "enterpriseRevision": 1, "confirmAmounts": True, **args})


def row(i=1, **args):
    return {"SplitBillDetailId": str(i), "OwnerID": OWNER, "SplitItemID": RID, "Product": "ark_bd",
            "Currency": "CNY", "ExpenseDate": DAY, "BillPeriod": MONTH, "ConfigName": "DeepSeek",
            "Project": "film-01", "Element": "缓存命中", "SplitItemAmount": "125.75", "Unit": "token",
            "OriginalBillAmount": "3.70000049", "DiscountBillAmount": "2.7", "PayableAmount": "2.2", **args}


def sync(service, *pages, day=DAY):
    answers = iter(pages)

    def reply(request):
        assert request.url.host == "open.volcengineapi.com"
        data = json.loads(request.content)
        assert data["SplitDimension"] == '{"ark_bd":"apikey_id"}'
        rows = next(answers)
        if isinstance(rows, Exception):
            raise rows
        return httpx.Response(200, json={"Result": {"List": rows, "Total": len(rows)}})

    service.transport = httpx.MockTransport(reply)
    service.enqueue(date.fromisoformat(day))
    assert service._claim(datetime.now(SHANGHAI).replace(hour=8)) == day
    asyncio.run(service.sync(day))
    assert next(answers, None) is None


def get(c, key=None, *, admin=True, export=False, month=MONTH):
    params = {"month": month, "export": export}
    if key:
        params["keyId"] = key
    return c.get(LEDGER if admin else BILLS, params=params, headers=ADMIN_HEADERS if admin else {})


def test_direct_key_day_rounding_freshness_and_corrections(client, caplog):
    c = client
    worker = configure(c)
    ent = only_bills(c)
    key = register(c, ent)
    assert get(c).json()["configuration"] == "ready"
    assert get(c, key).json()["keys"][0]["status"] == "missing"
    assert get(c, key, admin=False).status_code == 401
    activate(c)
    assert get(c, admin=False).json()["keys"] == []
    assert get(c, key, admin=False).status_code == 404
    good = [row(), row(2, ConfigName="Seedance", Element="=SUM(1)", SplitItemAmount=None, PayableAmount="0"),
            row(3, SplitItemID="another", OriginalBillAmount="9999")]
    sync(worker, good)
    assert worker.report()["unmappedLines"] == 1
    assert not worker.report()["rows"]
    assert update(c, key, "share", 1, confirmAmounts=False).status_code == 422
    assert update(c, key, "share", 1).status_code == 200
    assert update(c, key, "hide", 1).status_code == 409
    actual = get(c, key, admin=False)
    assert actual.headers["cache-control"] == "no-store"
    data = actual.json()
    assert data["totals"] == {"original": "7.400001", "discounted": "5.400000", "payable": "2.200000"}
    item, = data["keys"]
    assert item["status"] == "ready" and item["lines"] == 2 and item["days"] == item["dueDays"] == 1
    assert [r["usage"] for r in item["details"]] == ["125.75", None]
    assert [r["original"] for r in item["details"]] == ["3.700000", "3.700001"]
    assert not {"enterpriseId", "ownerId", "resourceId", "hint", "snapshot", "expected", "delta"} & item.keys()
    download = get(c, key, export=True, admin=False)
    assert download.content.startswith(b"\xef\xbb\xbf")
    lines = list(csv.reader(io.StringIO(download.content.decode("utf-8-sig"))))
    assert len(lines) == 3 and lines[2][6] == "'=SUM(1)" and lines[2][12] == "0.000000"
    assert RID not in actual.text + download.text + get(c).text
    assert OWNER not in actual.text + download.text
    check = get(c, key).json()["keys"][0]
    review = dict(SECRET, snapshot=check["snapshot"], revision=2, month=MONTH, expected="2.19")
    url = f"{LEDGER}/{key}/review"
    assert c.post(url, headers=ADMIN_HEADERS, json=dict(review, month="")).status_code == 422
    assert c.post(url, headers=ADMIN_HEADERS, json=review).status_code == 200
    reviewed = get(c, key).json()["keys"][0]
    assert reviewed["review"] == "different" and reviewed["delta"] == "0.010000"
    assert c.post(url, headers=ADMIN_HEADERS, json=review).status_code == 409
    sync(worker, list(reversed(good)))
    assert get(c, key).json()["keys"][0]["review"] == "different"
    review.update(revision=3, expected="2.200000")
    assert c.post(url, headers=ADMIN_HEADERS, json=review).status_code == 200
    assert get(c, key).json()["keys"][0]["review"] == "matched"
    sync(worker, [row(Project="other")])
    result = get(c, key, admin=False).json()["keys"][0]
    assert result["review"] == "stale" and result["status"] == "failed"
    assert result["payable"] == "2.200000" and result["details"][0]["stale"]
    assert "error" not in result["calendar"][0]
    sync(worker, [row(PayableAmount="-0.3")])
    revised = get(c, key).json()["keys"][0]
    assert revised["review"] == "stale" and revised["delta"] == "-2.500000"
    assert c.post(url, headers=ADMIN_HEADERS, json=dict(review, revision=4)).status_code == 409
    assert update(c, key, "hide", 4).is_success
    assert get(c, key, admin=False, export=True).status_code == 404
    for _ in range(2):
        worker.database.initialize()
    assert get(c, key).json()["keys"][0]["payable"] == "-0.300000"
    with worker.database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM inference_usage").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM billing_usage_items").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM ark_key_days").fetchone()[0] == 1
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert RID not in " ".join(db.iterdump())
    assert "mock-sk" not in caplog.text


def test_mcp_statement_scope_does_not_confer_ark_disclosure(bills):
    c = bills
    worker = configure(c)
    ent = get(c).json()["companies"][0]["id"]
    day = STATEMENT_MONTH + "-15"
    key = register(c, ent, projectName="drama_prod", label="private-ark-ledger", start=day)
    sync(worker, [row(ExpenseDate=day, BillPeriod=STATEMENT_MONTH, PayableAmount="731.094812")], day=day)
    assert update(c, key, "share", 1).is_success
    direct = get(c, key, admin=False, month=STATEMENT_MONTH).json()
    assert direct["totals"]["payable"] == "731.094812"
    headers = issue(c)
    with closing(TestClient(c.app)) as agent:
        assert agent.get(BILLS, params={"keyId": key, "export": True}, headers=headers).status_code == 401
    usage = call(c, headers, "get_usage", period=STATEMENT_MONTH, detail=True)
    assert usage["total_cost_yuan"] == "0.800001"
    export = call(c, headers, "export_bill", month=STATEMENT_MONTH)
    ticket = urlsplit(export["download"]["url"]).fragment.split("=")[1]
    csv_file = c.post("/api/customer/mcp/download", json={"ticket": ticket}, headers=csrf(c))
    assert csv_file.status_code == 200 and csv_file.content.startswith(b"\xef\xbb\xbf")
    for private in ("private-ark-ledger", key, "731.094812", "arkKeyCount"):
        assert private not in str(usage) + str(export) + csv_file.content.decode("utf-8-sig")


def test_owner_isolation_errors_and_empty(client):
    c = client
    worker = configure(c, account(), account("888"))
    e = only_bills(c)
    other = only_bills(c, "second@example.test")
    first = register(c, e)
    second = register(c, other, ownerId="888")
    assert c.post(LEDGER, headers=ADMIN_HEADERS, json=spec(other, label="重复")).status_code == 409
    for key in (first, second):
        assert update(c, key, "share", 1).is_success
    activate(c)
    sync(worker, [row()], [row(OwnerID="888", PayableAmount="0")])
    assert get(c, admin=False).json()["totals"]["payable"] == "2.200000"
    assert get(c, second, admin=False, export=True).status_code == 404
    assert get(c, second).json()["keys"][0]["payable"] == "0.000000"
    sync(worker, httpx.ReadTimeout("mock-sk"), [row(OwnerID="888", PayableAmount="5.1")])
    assert worker.report()["state"] == "failed"
    assert get(c, second).json()["keys"][0]["payable"] == "5.100000"
    assert get(c, first).json()["keys"][0]["calendar"][0]["error"] == "network"
    sync(worker, [], [row(OwnerID="888", ConfigName="vap_live_mock")])
    assert get(c, first, admin=False).json()["keys"][0]["status"] == "empty"
    assert get(c, first).json()["totals"]["payable"] is None
    assert get(c, second).json()["keys"][0]["status"] == "failed"
    assert get(c, second).json()["keys"][0]["payable"] == "5.100000"
    assert update(c, first, "rename", 2, label="工作组甲").is_success
    assert update(c, first, "close", 3, end="2001-01-01").status_code == 409
    assert update(c, first, "close", 3, end=DAY).is_success
    assert get(c, first).json()["keys"][0]["end"] == DAY
    assert c.put(ADMIN + "/" + e, headers=ADMIN_HEADERS, json=dict(change(revision=1), enabled=False)).is_success
    assert get(c, admin=False).status_code == 401
    assert get(c, first).json()["keys"][0]["shared"] is False


def test_project_member_and_revocation_recheck(client):
    c = client
    company = invite(c, grant(c.film, full=True), grant(c.ads, name="ads", full=True))
    ent = company.rsplit("/", 1)[1]
    key = register(c, ent, projectName="drama_prod")
    private = register(c, ent, label="负责人", resourceId="other-identifier")
    ads = register(c, ent, label="广告", resourceId="group-ads", projectName="ads")
    for k in (key, private, ads):
        assert update(c, k, "share", 1).is_success
    owner, _ = activate(c)
    assert len(get(c, admin=False).json()["keys"]) == 3
    member = "readonly@example.test"
    assert c.put("/api/customer/enterprise/members",
                 headers={"Origin": c.app.state.settings.toc_public_base_url, "X-CSRF-Token": c.cookies["toc_csrf"]},
                 json={"email": member, "projectNames": ["drama_prod"], "currentPassword": owner["password"],
                       "revision": 1}).is_success
    activate(c, member)
    assert [r["id"] for r in get(c, admin=False).json()["keys"]] == [key]
    for forbidden in (private, ads):
        assert get(c, forbidden, admin=False, export=True).status_code == 404
    create_key(c, name="ungranted")
    assert get(c, key, admin=False).status_code == 404
    assert c.put(company, headers=ADMIN_HEADERS, json=change(grant(c.film), revision=2)).is_success
    assert not get(c, key).json()["keys"][0]["shared"]
    assert update(c, key, "share", 3, enterpriseRevision=3).status_code == 409


def test_registration_reauth_validation_mapping_range_and_audit(client):
    c = client
    e = only_bills(c)
    anonymous = TestClient(c.app)
    assert anonymous.get(LEDGER).status_code == 401
    anonymous.close()
    assert c.post(LEDGER, json=spec(e)).status_code == 403
    assert c.post(LEDGER, headers=ADMIN_HEADERS, json=spec(e, currentPassword="wrong")).status_code == 401
    assert c.post(LEDGER, headers=ADMIN_HEADERS, json=spec(e, projectName="ads")).status_code == 409
    for invalid in ({"resourceId": "vap_live_X"}, {"resourceId": "ark-123456789"},
                    {"label": "sk-example"}, {"label": "   "}, {"start": "2000-01-01"},
                    {"resourceId": "00000000-0000-1111-2222-333333333333"}, {"ownerId": "not-an-owner"}):
        result = c.post(LEDGER, headers=ADMIN_HEADERS, json=spec(e, **invalid))
        assert result.status_code == 422 and PASSWORD not in result.text and "vap_live_X" not in result.text
    assert get(c, month="2025-13").status_code == 422
    query = dict(SECRET, start=DAY, end=DAY)
    assert c.post(LEDGER + "/sync", headers=ADMIN_HEADERS, json=query).status_code == 409
    worker = configure(c, account(channels={"reserved": [RID]}))
    assert c.post(LEDGER, headers=ADMIN_HEADERS, json=spec(e)).status_code == 409
    assert c.post(LEDGER + "/sync", headers=ADMIN_HEADERS,
                  json=dict(query, start=(worker.latest() - timedelta(days=31)).isoformat())).status_code == 422
    for _ in range(2):
        assert c.post(LEDGER + "/sync", headers=ADMIN_HEADERS, json=query).is_success
    assert len(get(c).json()["jobs"]) == 1
    with worker.database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM admin_audit_logs WHERE action='ark.key.sync'").fetchone()[0] == 2
        db.execute("UPDATE admin_users SET role='super_admin'")
    assert get(c).status_code == 403
    assert c.post(LEDGER, headers=ADMIN_HEADERS, json=spec(e)).status_code == 403


def test_same_owner_isolates_invalid_resource_but_never_accepts_partial_pages(client):
    c = client
    worker = configure(c)
    company = only_bills(c)
    k1 = register(c, company)
    k2 = register(c, company, label="Seedance", resourceId="resource-two")
    assert update(c, k1, "share", 1).is_success
    activate(c)
    overview = "/api/customer/enterprise/overview"
    assert c.get(overview).json()["arkKeyCount"] == 1
    valid = row(2, SplitItemID="resource-two", PayableAmount="1.5")
    sync(worker, [row(), valid])
    sync(worker, [row(), row(3, Project="mismatch"), dict(valid, PayableAmount="1.25")])
    one = get(c, k1).json()["keys"][0]
    assert one["status"] == "failed" and one["payable"] == "2.200000" and one["lines"] == 1
    assert get(c, k2).json()["keys"][0]["payable"] == "1.250000"
    assert worker.report()["state"] == "failed"
    assert get(c, admin=False).json()["totals"]["payable"] == "2.200000"
    report = get(c, export=True)
    public = get(c, admin=False, export=True)
    assert OWNER in report.text and "主账号 ID" in report.text and "需重新核对" not in report.text
    assert OWNER not in public.text and "主账号 ID" not in public.text and "Seedance" not in public.text
    sync(worker, [valid, row(2)])
    assert get(c, k2).json()["keys"][0]["calendar"][0]["error"] == "pagination"
    assert get(c, k2).json()["totals"]["payable"] == "1.250000"
    sync(worker, [valid, row(3, DiscountBillAmount="not-a-price")])
    assert get(c, k1).json()["keys"][0]["calendar"][0]["error"] == "amount"
    assert get(c, k2).json()["keys"][0]["status"] == "ready"
    assert update(c, k1, "hide", 2).is_success
    assert "arkKeyCount" not in c.get(overview).json()


def test_changed_channel_and_company_never_transfer_disclosure(client):
    c = client
    e = only_bills(c)
    first = register(c, e)
    second = register(c, e, resourceId="different-id", label="Seedance")
    assert update(c, first, "share", 1).is_success
    assert update(c, second, "share", 1).is_success
    worker = configure(c, account(channels={"some-channel": [RID]}))
    sync(worker, [row(), row(2, SplitItemID="different-id")])
    item = get(c, first).json()["keys"][0]
    assert item["calendar"][0]["error"] == "mapping" and item["payable"] is None
    assert get(c, second).json()["keys"][0]["status"] == "ready"
    assert c.put(ADMIN + "/" + e, headers=ADMIN_HEADERS,
                 json=dict(change(email="replacement@example.test", revision=1), billsOnly=True)).is_success
    assert all(not k["shared"] for k in get(c).json()["keys"])
    assert update(c, second, "share", 3, enterpriseRevision=1).status_code == 409
    activate(c, "replacement@example.test")
    assert get(c, admin=False).json()["keys"] == []
    assert get(c, first, admin=False, export=True).status_code == 404


def test_discard_only_pristine_metadata_even_when_latest_bill_is_empty(client):
    c = client
    worker = configure(c)
    e = only_bills(c)
    first = register(c, e)
    sync(worker, [row(Project="mismatch")])
    assert get(c, first).json()["keys"][0]["canDiscard"]
    assert update(c, first, "discard", 1).json() == {"discarded": True}
    assert get(c, first).status_code == 404
    second = register(c, e)
    sync(worker, [row(PayableAmount="0")])
    sync(worker, [])
    assert get(c, second).json()["keys"][0]["status"] == "empty"
    assert not get(c, second).json()["keys"][0]["canDiscard"]
    assert update(c, second, "discard", 1).status_code == 409
    other = register(c, e, label="前期测试", resourceId="was-shared")
    assert update(c, other, "share", 1).is_success
    assert update(c, other, "hide", 2).is_success
    assert update(c, other, "discard", 3).status_code == 409
    with worker.database.connect() as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT COUNT(*) FROM admin_audit_logs WHERE action='ark.key.discard' AND outcome='success'").fetchone()[0] == 1
