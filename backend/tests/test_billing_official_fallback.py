"""Monthly billing must keep the usage ledger visible throughout repricing."""

import csv
import io
import json
from types import SimpleNamespace

from app.billing import BillingManager
from app.database import Database
from app.mcp.catalog import prices as mcp_prices
from conftest import ADMIN_HEADERS, create_key, create_project
from test_billing import SUPER_ACTOR
from test_provider_relay import provision, relay_client
from test_toc_model_requests import _configure_toc_text


FLASH = "doubao-seedance-2.6-flash"
MINI = "doubao-seedance-2.0-mini"
MONTH = "2026-12"
PROJECT = "drama_prod"
BASE = "/api/internal/billing"
QUERY = f"?projectName={PROJECT}&month={MONTH}"


def seed_flash(db):
    # Exercise a deployed catalog newer than the application's built-in list.
    # When the catalog already contains Flash, use its actual seeded prices.
    if db.execute("SELECT 1 FROM model_catalog WHERE alias=?", (FLASH,)).fetchone():
        return
    db.execute("""
        INSERT INTO model_catalog(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json)
        SELECT ?,?,'volcengine_ark','video',protocol,?,capabilities_json FROM model_catalog WHERE alias=?
    """, (FLASH, FLASH, FLASH, MINI))
    for res, prices in (("480p", (31, 19)), ("720p", (28, 17)), ("1080p", (25, 15))):
        for variant, price in zip(("no_video", "video"), prices, strict=True):
            dimension = f"{res}:{variant}"
            db.execute("""
                INSERT INTO billing_reference_rates(legacy_rate_id,model_alias,metric,dimension,effective_month,
                    unit_size,unit_price_micros,source)
                VALUES (?,?,'output_tokens',?,'2026-12',1000000,?,'system:volcengine:2026-12-24')
            """, ("flash-" + dimension, FLASH, dimension, price * 1_000_000))


def seed_calls(db, key_id):
    seed_flash(db)
    db.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('ark',?,'Ark','volcengine_ark')", (PROJECT,))
    db.execute("INSERT INTO provider_credentials(id,channel_id,secret_ciphertext,secret_hint) VALUES ('cred','ark','mock','mock')")
    for n in range(8):
        alias, tokens = (FLASH, 158_255) if n < 5 else (MINI, 310_500)
        db.execute("""
            INSERT INTO inference_tasks(id,api_key_id,project_name,model_alias,channel_id,credential_id,
                upstream_model,operation,status,request_hash,billing_metadata_json,created_at)
            VALUES (?,?,?,?,'ark','cred','mock','video','succeeded','hash',?,1798333200)
        """, (f"task-{n}", key_id, PROJECT, alias, json.dumps({"containsVideoInput": False, "resolution": "720p"})))
        db.execute("""
            INSERT INTO inference_usage(id,request_id,task_id,api_key_id,project_name,model_alias,channel_id,
                status,output_tokens,total_tokens,created_at)
            VALUES (?,?,?,?,?,?,'ark','succeeded',?,?,'2026-12-27 01:00:00')
        """, (f"usage-{n}", f"request-{n}", f"task-{n}", key_id, PROJECT, alias, tokens, tokens))


def video_rate(price):
    return {"rules": [{"metric": "output_tokens", "dimension": "720p:no_video",
                       "unitSize": 1_000_000, "unitPriceYuan": price}]}


def test_pending_calls_survive_missing_price_then_reprice_once_and_freeze(tmp_path, client_factory, monkeypatch):
    monkeypatch.setattr("app.billing.current_month", lambda: MONTH)
    with client_factory(tmp_path / "billing.db") as client:
        create_project(client)
        key_id, _ = create_key(client)
        billing = client.app.state.billing
        database = client.app.state.database
        with database.connect() as db:
            seed_calls(db, key_id)
            db.execute("UPDATE billing_reference_rates SET effective_month='2027-01' WHERE model_alias=?", (FLASH,))

        def get(path):
            response = client.get(BASE + path, headers=ADMIN_HEADERS)
            assert response.status_code == 200
            return response.json()

        disabled = get("/calls" + QUERY)["items"]
        assert len(disabled) == 8 and all(c["billingStatus"] == "disabled" for c in disabled)
        billing.set_project_terms(PROJECT, MONTH, True, 8000, SUPER_ACTOR)
        billing.set_rate(MINI, MONTH, video_rate("10"), SUPER_ACTOR)
        preview = get("/preview" + QUERY)["statement"]
        path = "/statements/" + preview["id"]
        pending = get(path)["statement"]["pendingItems"]
        assert len(pending) == 5
        assert {item["taskId"] for item in pending} == {f"task-{n}" for n in range(5)}
        assert sum(item["knownTokens"] for item in pending) == 791_275
        assert all(item["pending_reason"].startswith("rate_missing") for item in pending)
        assert "task-0" in billing.csv_bytes(preview["id"]).decode("utf-8-sig")
        calls = get("/calls" + QUERY)["items"]
        assert len(calls) == 8 and sum(c["knownTokens"] for c in calls) == 1_722_775
        assert all(c["billingStatus"] == "pending" and c["netAmountYuan"] is None
                   and c["listAmountYuan"] is None for c in calls if c["model"] == FLASH)
        trend = get("/usage-trend" + QUERY)
        assert trend["days"][0]["calls"] == 8
        assert [(m["model"], m["calls"], m["knownTokens"]) for m in trend["models"]] == [
            (FLASH, 5, 791_275), (MINI, 3, 931_500),
        ]
        exported = list(csv.DictReader(io.StringIO(billing.usage_csv(PROJECT, MONTH).decode("utf-8-sig"))))
        assert len(exported) == 8 and sum(r["月结状态"] == "待核算" and not r["折后金额（元）"] for r in exported) == 5

        with database.connect() as db:
            db.execute("UPDATE billing_reference_rates SET effective_month=? WHERE model_alias=?", (MONTH, FLASH))
        rate = billing.get_rate(FLASH, MONTH)
        assert not rate["configured"] and rate["priceSource"] == "official"
        assert len(rate["effectiveRules"]) == 6 and not rate["rules"]
        quote = billing.public_rates(PROJECT, [{"id": FLASH}])["data"][0]
        assert quote["configured"] and quote["price_source"] == "official"
        assert {r["dimension"]: r["effective_price_yuan"] for r in quote["prices"]} == {
            "480p:no_video": "24.800000", "480p:video": "15.200000", "720p:no_video": "22.400000",
            "720p:video": "13.600000", "1080p:no_video": "20.000000", "1080p:video": "12.000000",
        }
        for _ in range(2):
            detail = client.post(BASE + path + "/recalculate", headers=ADMIN_HEADERS).json()["statement"]
            assert detail["pendingCount"] == 0 and not detail["pendingItems"]
            assert detail["subtotalYuan"] == "31.470700" and detail["totalYuan"] == "25.176560"
            assert {(r["model"], r["quantity"], r["priceSource"]) for r in detail["lines"]} == {
                (FLASH, "791275", "official"), (MINI, "931500", "sales"),
            }
        flash_calls = [c for c in get("/calls" + QUERY)["items"] if c["model"] == FLASH]
        assert len(flash_calls) == 5 and all(
            c["priceSource"] == "official" and c["listAmountYuan"] == "4.431140"
            and c["discountBps"] == 8000 and c["netAmountYuan"] == "3.544912" for c in flash_calls
        )
        assert billing.usage_csv(PROJECT, MONTH).decode("utf-8-sig").count("上游原价") == 5
        assert get("/usage-trend" + QUERY) == trend
        assert "上游原价" in billing.csv_bytes(preview["id"]).decode("utf-8-sig")
        with database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM billing_usage_items").fetchone()[0] == 8
            assert db.execute("SELECT COUNT(*) FROM billing_sales_rates WHERE model_alias=?", (FLASH,)).fetchone()[0] == 0
            assert db.execute("SELECT COUNT(*) FROM billing_usage_components WHERE reference_rate_id IS NOT NULL").fetchone()[0] == 5
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        monkeypatch.setattr("app.billing.current_month", lambda: "2027-01")
        frozen = billing.confirm(preview["id"], SUPER_ACTOR)
        billing.set_rate(FLASH, "2027-01", video_rate("0"), SUPER_ACTOR)
        assert get("/preview" + QUERY)["statement"]["totalYuan"] == "25.176560"
        assert get(path)["statement"]["lines"] == frozen["lines"]


def test_effective_card_versions_conflict_explicit_zero_and_cutover(tmp_path, monkeypatch):
    database = Database(tmp_path / "cards.db")
    database.initialize()
    billing = BillingManager(database)
    monkeypatch.setattr("app.billing.current_month", lambda: MONTH)

    def price(month):
        with database.connect() as db:
            return billing._rate_for(db, MINI, "output_tokens", "720p:no_video", month)

    assert price("2026-11")["unit_price_micros"] == 9_200_000
    assert price(MONTH)["unit_price_micros"] == 23_000_000
    with database.connect() as db:
        db.execute("INSERT INTO platform_meter_cutovers(effective_month) VALUES ('2027-01')")
    assert price("2027-01") is None
    with database.connect() as db:
        db.execute("INSERT INTO billing_sales_migration_conflicts(model_alias,candidates_json) VALUES (?,'[]')", (MINI,))
    assert not billing.get_rate(MINI, MONTH)["effectiveRules"] and price(MONTH) is None
    billing.set_rate(MINI, MONTH, video_rate("0"), SUPER_ACTOR)
    assert price(MONTH)["unit_price_micros"] == 0
    assert billing.get_rate(MINI, MONTH)["priceSource"] == "sales"
    assert price("2026-11")["unit_price_micros"] == 9_200_000


def test_missing_breakdown_and_failed_tasks_never_charge_or_hide_usage(tmp_path, client_factory, monkeypatch):
    monkeypatch.setattr("app.billing.current_month", lambda: MONTH)
    with client_factory(tmp_path / "partial.db") as client:
        create_project(client)
        key_id, _ = create_key(client)
        billing = client.app.state.billing
        billing.set_project_terms(PROJECT, MONTH, True, 8000, SUPER_ACTOR)
        with client.app.state.database.connect() as db:
            seed_calls(db, key_id)
            db.execute("UPDATE inference_usage SET output_tokens=NULL WHERE id='usage-0'")
            db.execute("UPDATE inference_tasks SET billing_metadata_json='{}' WHERE id='task-1'")
            db.execute("UPDATE inference_usage SET total_tokens=NULL,output_tokens=NULL WHERE id='usage-2'")
            db.execute("UPDATE inference_usage SET status='failed' WHERE id='usage-3'")
            db.execute("UPDATE inference_tasks SET status='failed' WHERE id='task-3'")
            db.execute("""UPDATE inference_tasks SET billing_metadata_json='{"resolution":"1080p","containsVideoInput":true}'
                          WHERE id='task-4'""")
        preview = client.get(BASE + "/preview" + QUERY, headers=ADMIN_HEADERS).json()["statement"]
        assert preview["pendingCount"] == 3
        rows = billing.calls(PROJECT, MONTH, 4, 0)
        assert rows["hasMore"]
        calls = {r["taskId"]: r for r in rows["items"] + billing.calls(PROJECT, MONTH, 4, 4)["items"]}
        assert len(calls) == 8
        assert calls["task-0"]["knownTokens"] == 158_255 and calls["task-0"]["pendingReason"] == "usage_unknown"
        assert calls["task-1"]["pendingReason"] == "video_input_unknown"
        assert calls["task-2"]["knownTokens"] is None
        assert calls["task-3"]["billingStatus"] == "excluded"
        assert all(calls[f"task-{n}"]["netAmountYuan"] is None for n in range(4))
        assert calls["task-4"]["listAmountYuan"] == "2.373825"
        assert calls["task-4"]["netAmountYuan"] == "1.899060"
        trend = billing.usage_trend(PROJECT, MONTH)
        assert trend["days"][0]["calls"] == 7
        assert trend["models"][0]["knownTokens"] == 158_255 * 3
        assert trend["models"][0]["incompleteCalls"] == 1
        assert billing.calls("drama_prod", "2026-11", 10, 0)["items"] == []


def test_public_pricing_uses_official_only_for_enterprise_keys(tmp_path, monkeypatch):
    monkeypatch.setattr("app.billing.current_month", lambda: MONTH)
    with relay_client(tmp_path, toc_shared_project_name="toc_shared", toc_public_base_url="https://api.example.test",
                      toc_cookie_secure=False) as client:
        _, business, _ = provision(client, provider="volcengine_ark", alias="glm-5.2", upstream_model="ignored")
        _, personal, _, _ = _configure_toc_text(client)
        with client.app.state.database.connect() as db:
            db.execute("DELETE FROM billing_sales_rates WHERE model_alias='glm-5.2'")
        client.app.state.billing.set_project_terms("relay_project", MONTH, True, 5000, SUPER_ACTOR)

        def quote(secret):
            response = client.get("/v1/pricing?model=glm-5.2", headers={"Authorization": "Bearer " + secret})
            assert response.status_code == 200 and "system:" not in response.text
            return response.json()["data"][0]

        enterprise = quote(business)
        assert enterprise["price_source"] == "official"
        assert {r["metric"]: r["effective_price_yuan"] for r in enterprise["prices"]} == {
            "input_tokens": "4.000000", "cached_input_tokens": "1.000000", "output_tokens": "14.000000",
        }
        request = SimpleNamespace(app=client.app)
        key = SimpleNamespace(project_name="relay_project", toc_account_id=None)
        for references in (True, False):
            rate = mcp_prices(request, SimpleNamespace(key=key), [{"id": "glm-5.2"}], references)["data"][0]
            assert rate["price_source"] == "official" and rate["prices"] == enterprise["prices"]
            assert ("reference_rates" in rate) == references
            key.toc_account_id = "wallet"
            personal_rate = mcp_prices(request, SimpleNamespace(key=key), [{"id": "glm-5.2"}], references)["data"][0]
            assert not personal_rate["configured"] and personal_rate["prices"] == []
            key.toc_account_id = None
        wallet = quote(personal)
        assert not wallet["configured"] and wallet["prices"] == [] and wallet["price_source"] is None


def test_price_source_migration_is_idempotent_and_keeps_old_lines(tmp_path):
    database = Database(tmp_path / "previous.db")
    database.initialize()
    with database.connect() as db:
        db.execute("ALTER TABLE billing_usage_components DROP COLUMN reference_rate_id")
        db.execute("ALTER TABLE billing_statement_lines DROP COLUMN price_source")
        db.execute("INSERT INTO projects(name,display_name) VALUES ('old','Old')")
        db.execute("INSERT INTO billing_statements(id,statement_number,project_name,billing_month,status) "
                   "VALUES ('bill','B','old','2026-10','paid')")
        db.execute("INSERT INTO billing_statement_lines(id,statement_id,model_alias,metric,quantity,unit_size,"
                   "unit_price_micros,list_amount_micros,net_amount_micros) VALUES ('line','bill','old','image','1',1,7,7,7)")
    database.initialize()
    database.initialize()
    with database.connect() as db:
        assert tuple(db.execute("SELECT price_source,net_amount_micros FROM billing_statement_lines").fetchone()) == (None, 7)
        assert db.execute("SELECT reference_rate_id FROM billing_usage_components").fetchall() == []
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
