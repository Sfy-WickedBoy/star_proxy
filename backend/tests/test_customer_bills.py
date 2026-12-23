"""Contracts for the table, export preview and files supplied to customers."""
import csv
from decimal import Decimal
from io import BytesIO, StringIO
from zipfile import ZipFile

import pytest

from app.billing import current_month, previous_month
from conftest import create_key
from test_billing import _insert_relay_usage
from test_enterprises import activate, client, grant, invite
from test_toc_wallet import ready_customer_client, seed_customer_session

URL = "/api/customer/bill-details"
MONTH = previous_month(current_month())


@pytest.fixture
def bills(client):
    c = client
    invite(c, grant(c.film, full=True), grant(c.ads, name="ads", full=True))
    activate(c)
    _insert_relay_usage(c.app, c.film, usage_id="text-1", input_tokens=1234, output_tokens=600)
    _insert_relay_usage(c.app, c.film, usage_id="text-2", input_tokens=0, output_tokens=0)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_keys SET name=' @unsafe' WHERE id=?", (c.film,))
        db.executemany("""INSERT INTO billing_statements(
                            id,statement_number,project_name,billing_month,status,payment_reference,payment_note)
                          VALUES (?,?,?,?,?,'private-bank','private-note')""",
                       [("one", "B1", "drama_prod", MONTH, "confirmed"), ("two", "B2", "ads", MONTH, "paid")])
        db.executemany("""INSERT INTO billing_usage_items(id,statement_id,api_key_id,project_name,model_alias,
                           source_type,source_id,occurred_at,status,list_amount_micros,net_amount_micros,
                           usage_month,billing_month,late_from_month,discount_bps,rate_policy_month)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", [
            ("a", "one", c.film, "drama_prod", "glm-5.2", "relay", "text-1", MONTH + "-01 16:00:00",
             "rated", 1000001, 800001, MONTH, MONTH, None, 8000, MONTH),
            ("b", "one", c.film, "drama_prod", "glm-5.2", "relay", "text-2", MONTH + "-01 15:59:59",
             "rated", 0, 0, MONTH, MONTH, None, 10000, MONTH),
            ("c", "two", c.ads, "ads", "video", "legacy_video", c.ads + ":movie", previous_month(MONTH) + "-08 12:00:00",
             "rated", 30000, 30000, previous_month(MONTH), MONTH, previous_month(MONTH), 10000, MONTH),
            ("d", "two", c.ads, "ads", "video", "legacy_video", c.ads + ":unknown", MONTH + "-01 10:00:00",
             "pending", None, None, MONTH, MONTH, None, 10000, MONTH),
        ])
        db.executemany("""INSERT INTO billing_usage_components(
                         item_id,metric,resolution,quantity,unit_size,unit_price_micros,list_amount_micros,net_amount_micros)
                         VALUES (?,?,?,?,?,?,?,?)""", [
            ("a", "input_tokens", "short", "1234", 1000, 1, 1, 1),
            ("a", "output_tokens", "long", "600", 600, 1000000, 1000000, 800000),
            ("c", "video_second", "1080p", "3", 1, 10000, 30000, 30000),
        ])
        db.execute("""INSERT INTO billing_adjustments(
                       id,statement_id,amount_micros,reason,created_by,created_at) VALUES
                       ('adj','one',-10000,'private-reason','private-actor',?)""", (MONTH + "-01 16:00:01",))
    return c


def get(c, **filters):
    return c.get(URL, params={"month": MONTH, "projectName": ["drama_prod", "ads"], **filters})


def parse(data):
    assert data.startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(StringIO(data.decode("utf-8-sig"))))


def test_multiselect_ranges_and_order(bills):
    data = get(bills, sortBy="amountYuan", order="asc", pageSize=2).json()
    assert data["count"] == data["rowCount"] == 5 and data["totalYuan"] == "0.820001"
    assert [r["id"] for r in data["items"]] == ["adj", "b"]
    assert data["pending"] == 1 and data["dimensions"] == ["1080p", "long", "short"]
    assert len(data["columns"]) >= 35
    assert get(bills, sortBy="amountYuan", order="asc", pageSize=2, page=3).json()["items"][0]["id"] == "d"
    assert get(bills, sortBy="day", minAmount="-0.010000", maxAmount="0").json()["count"] == 2
    assert get(bills, amountType="zero").json()["totalYuan"] == "0.000000"
    assert get(bills, amountType="unknown").json()["totalYuan"] is None
    assert get(bills, amountType="negative").json()["totalYuan"] == "-0.010000"
    assert get(bills, amountType="positive", hasTask=True).json()["totalYuan"] == "0.030000"
    assert get(bills, kind="late", state="paid", modality="video", reference="movie").json()["count"] == 1
    assert get(bills, startDate=MONTH+"-02", endDate=MONTH+"-02", discounted=True).json()["count"] == 1
    assert get(bills, measure="input_tokens", minUsage="0", maxUsage="0").json()["count"] == 1
    assert get(bills, measure="input_tokens", minUsage="1234").json()["count"] == 1
    params = dict(keyId=[bills.film, bills.ads], model=["glm-5.2", "video"], modality=["text", "video"],
                  reference=["request-text-1", "movie"], status=["pending", "rated"], hasTask=False,
                  minAmount="0.800001", maxAmount="0.800001", metric=["input_tokens", "output_tokens"])
    data = get(bills, **params).json()
    assert data["count"] == 1 and data["totalYuan"] == "0.800001"
    assert data["items"][0]["discountYuan"] == "0.200000"
    assert data["items"][0]["discountRate"] == "80.00%"
    assert get(bills, metric="input_tokens", dimension="long").json()["count"] == 0
    preview = get(bills, format="preview", **params).json()
    assert preview["count"] == data["count"] and preview["totalYuan"] == data["totalYuan"]
    assert "items" not in preview
    rows = parse(get(bills, format="csv", column=["amountYuan", "requestId", "keyName"], **params).content)
    assert list(rows[0]) == ["金额（元）", "请求 ID", "Key 名称"]
    assert rows == [{"金额（元）": "0.800001", "请求 ID": "request-text-1", "Key 名称": "' @unsafe"}]


def test_breakdown_and_full_bundle(bills):
    info = get(bills, format="zip", page=2, pageSize=1)
    assert info.status_code == 200 and info.headers["content-type"] == "application/zip"
    assert info.headers["cache-control"] == "no-store"
    with ZipFile(BytesIO(info.content)) as z:
        assert set(z.namelist()) == {"分账汇总.csv", "逐笔账单.csv", "计费项明细.csv", "对账说明.txt"}
        assert "整期" in z.read("对账说明.txt").decode("utf8")
        for n in z.namelist():
            assert b"private-" not in z.read(n) and b"billing-channel" not in z.read(n)
        rows = parse(z.read("逐笔账单.csv"))
        lines = parse(z.read("计费项明细.csv"))
        totals = parse(z.read("分账汇总.csv"))
        assert len(rows) == 5 and len(lines) == 6
        for items, key in [(rows, "金额（元）"), (lines, "计费项金额（元）"), (totals, "金额（元）")]:
            assert sum(Decimal(row[key]) for row in items if row[key]) == Decimal("0.820001")
        assert next(r for r in rows if r["明细 ID"] == "d")["金额（元）"] == ""
        assert next(r for r in rows if r["明细 ID"] == "a")["账单编号"] == "B1"
        assert next(r for r in lines if r["计费项"] == "输入 Token")["计费项金额（元）"] == "0.000001"
    with ZipFile(BytesIO(get(bills, format="zip", metric="input_tokens").content)) as z:
        assert len(parse(z.read("计费项明细.csv"))) == 2
        assert "按条件筛选" in z.read("对账说明.txt").decode("utf8")
    for group, expected in (("project", 2), ("model", 3), ("key", 3), ("day", 3)):
        params = dict(groupBy=group, pageSize=1, sortBy="amountYuan")
        data = get(bills, **params).json()
        assert data["count"] == 5 and data["rowCount"] == expected and len(data["items"]) == 1
        rows = parse(get(bills, format="csv", **params).content)
        assert len(rows) == expected and sum(int(row["记录数"]) for row in rows) == 5
        assert sum(Decimal(row["金额（元）"]) for row in rows) == Decimal(data["totalYuan"])


def test_bill_query_rejects_invalid_fields_and_lost_grants(bills):
    for bad in [dict(column=["model", "model"]), dict(column="provider"), dict(column="requestId", groupBy="day"),
                dict(format="zip", column="model"), dict(sortBy="channel_id"), dict(order="drop"),
                dict(minAmount="0.0000001"), dict(minAmount="1", maxAmount="0"),
                dict(maxUsage="42"), dict(measure="rate"), dict(projectName=""), dict(pageSize=1000)]:
        assert get(bills, **bad).status_code == 422, bad
    assert get(bills, projectName=["ads", "foreign"], format="zip").status_code == 404
    assert get(bills, projectName="ads", keyId=bills.film).status_code == 404
    assert get(bills, projectName="ads", model="glm-5.2").json()["count"] == 0
    create_key(bills, name="unassigned")
    for fmt in ("json", "preview", "csv", "zip"):
        assert get(bills, format=fmt).status_code == 403
        assert get(bills, format=fmt, projectName="ads").status_code == 200


def test_personal_snapshot_is_private_and_must_reconcile(tmp_path, client_factory):
    with ready_customer_client(tmp_path / "personal.db", client_factory) as c:
        headers = {"Cookie": seed_customer_session(c, "owner", "owner@example.test")}
        with c.app.state.database.connect() as db:
            db.execute("""INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id)
                          VALUES ('my-key','my key','prefix','hash','toc_shared','owner')""")
            db.execute("""INSERT INTO provider_channels(id,project_name,name,provider)
                          VALUES ('private-channel','toc_shared','channel','volcengine_ark')""")
            for i in (1, 2):
                db.execute("""INSERT INTO inference_usage(id,request_id,api_key_id,project_name,model_alias,channel_id,
                             status,input_tokens,output_tokens,created_at) VALUES (?,?, 'my-key','toc_shared',
                             'glm-5.2','private-channel','succeeded',1,2,?)""", (str(i), f"r{i}", MONTH+"-02 10:00:00"))
                db.execute("""INSERT INTO toc_usage_reservations(id,account_id,api_key_id,source_request_id,model_alias,
                              operation,pricing_snapshot_json,reserved_micro,actual_micro,status,usage_id) VALUES
                             (?,'owner','my-key',?,'glm-5.2','chat',
                              '{"requestHash":"private-hash","rules":[
                              {"metric":"input_tokens","unitSize":1,"unitPriceMicros":1,"dimension":""},
                              {"metric":"output_tokens","unitSize":1,"unitPriceMicros":2,"dimension":""}]}',
                              10,?,'settled',?)""", (str(i), f"r{i}", 4+i, str(i)))
        path = URL + "?month=" + MONTH
        assert c.get(path + "&format=zip").status_code == 401
        assert c.get(path + "&groupBy=project", headers=headers).status_code == 422
        assert c.get(path + "&column=originalYuan", headers=headers).status_code == 422
        bill = c.get(path + "&sortBy=day&measure=output_tokens&maxUsage=2", headers=headers)
        assert "private-" not in bill.text and "pricing_snapshot" not in bill.text
        assert bill.json()["count"] == 2 and bill.json()["totalYuan"] == "0.000011"
        a, b = sorted(bill.json()["items"], key=lambda r: r["id"])
        assert len(a["lines"]) == 2 and not b["lines"]
        assert a["lines"][1]["componentAmount"] == "0.000004"
        with ZipFile(BytesIO(c.get(path + "&format=zip", headers=headers).content)) as z:
            lines = parse(z.read("计费项明细.csv"))
            assert len(lines) == 3 and "private-" not in str(lines)
            assert next(r for r in lines if r["明细 ID"] == "2")["计费项"] == "未拆分"
        assert not c.get(path + "&keyId=not-owned", headers=headers).json()["items"]

def test_batch_request_preserves_auth_filters_and_full_amount(bills):
    body = {"month": MONTH, "projectName": ["drama_prod", "ads"], "format": "zip", "referenceType": "id",
            "reference": ["a", "adj"] + ["z" * 200 + str(i) for i in range(98)]}
    assert bills.post(URL, json=body).status_code == 403
    headers = {"Origin": bills.app.state.settings.toc_public_base_url, "X-CSRF-Token": bills.cookies.get("toc_csrf")}
    assert bills.post(URL, json=body, headers={**headers, "Origin": "https://unrelated.example.test"}).status_code == 403
    response = bills.post(URL, json=body, headers=headers)
    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as z:
        assert {row["明细 ID"] for row in parse(z.read("逐笔账单.csv"))} == {"a", "adj"}
        assert "合计 0.790001 元" in z.read("对账说明.txt").decode("utf8")
    body["reference"].append("one-too-many")
    assert bills.post(URL, json=body, headers=headers).status_code == 422
    assert bills.post(URL, json={**body, "reference": ["a"], "projectName": ["ads", "foreign"]},
                      headers=headers).status_code == 404
    assert get(bills, reference="B1", referenceType="statementNumber").json()["count"] == 3
    assert get(bills, reference="movie", referenceType="requestId").json()["count"] == 0
    assert get(bills, reference="movie", referenceType="taskId").json()["count"] == 1
    assert get(bills, referenceType="id").status_code == 422


def test_available_columns_sort_export_and_incomplete_breakdown(bills):
    with bills.app.state.database.connect() as db:
        db.execute("""INSERT INTO video_usage(api_key_id,project_name,task_id,output_tokens)
                      VALUES (?, 'ads','movie',372)""", (bills.ads,))
        db.execute("DELETE FROM billing_usage_components WHERE item_id='a' AND metric='input_tokens'")
    rows = get(bills).json()["items"]
    assert next(r for r in rows if r["id"] == "c")["output_tokens"] == 372
    assert next(r for r in rows if r["id"] == "c")["input_tokens"] is None
    assert not next(r for r in rows if r["id"] == "a")["lines"]
    for group in ("detail", "day", "project", "model", "key"):
        columns = get(bills, groupBy=group).json()["columns"]
        for col in columns:
            if col["sortable"]:
                assert get(bills, groupBy=group, sortBy=col["id"], order="asc").status_code == 200
        csv = parse(get(bills, format="csv", groupBy=group, column=[c["id"] for c in columns]).content)
        assert list(csv[0]) == [c["label"] for c in columns]
