"""Read-only Ark split bills. Never change usage, customer prices or settlements."""

import asyncio
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time as clock, timedelta, timezone
from decimal import Decimal

import httpx

from . import ark_key_bills
from .ark_bill_config import BillConfigStore
from .provider_relay import CredentialVault
from .ark_key_bills import FIELDS, SyncError, _amount, _micros
from .billing import BillingManager, SHANGHAI, micros_to_yuan
from .errors import ApiError
from .volcengine import sign_volcengine_post


log = logging.getLogger(__name__)
PAGE_SIZE = 300
LAST_AGE = 5
FIRST_AGE = 2


@dataclass
class Totals:
    lines: int = 0
    amounts: list = field(default_factory=lambda: [Decimal(0) for _ in FIELDS])
    calls: int = 0
    missing: int = 0
    reference: Decimal = Decimal(0)
    sales: int | None = 0

    def record(self, day, channel, meta, mapped):
        original, discounted, payable = (
            _micros(v) if self.lines else None for v in self.amounts
        )
        local = _micros(self.reference) if self.calls and not self.missing else None
        if not mapped:
            status = "unmapped"
        elif not self.lines:
            status = "awaiting" if self.calls else "empty"
        elif not self.calls:
            status = "upstream_only"
        elif self.missing:
            status = "incomplete"
        else:
            status = "equal" if original == local else "different"
        return (day, channel, meta["project_name"], meta["name"], self.lines, original,
                discounted, payable, self.calls, self.missing, local, self.sales if self.calls else None, status)


async def _bill_page(client, source, day, offset, limit):
    payload = {
        "Product": ["ark_bd"], "OwnerID": [int(source["owner_id"])],
        "SplitDimension": '{"ark_bd":"apikey_id"}', "GroupPeriod": 2,
        "BillPeriod": day[:7], "ExpenseDate": day, "IgnoreZero": 0,
        "Limit": limit, "Offset": offset, "NeedRecordNum": 1,
    }
    url, body, headers = sign_volcengine_post(
        "ListSplitBillDetail", payload, access_key=source["ak"], secret_key=source["sk"],
        host="open.volcengineapi.com", region="cn-north-1", service="billing", version="2022-01-01",
    )
    response = await client.post(url, content=body, headers=headers)
    if response.status_code != 200:
        raise SyncError("upstream")
    data = response.json()
    if data.get("ResponseMetadata", {}).get("Error") or data.get("Result", {}).get("Warning"):
        raise SyncError("upstream")
    result = data["Result"]
    rows = result["List"]
    total = result["Total"]
    if (type(total) is not int or total < 0
            or result.get("Offset", offset) != offset or not isinstance(rows, list)
            or len(rows) != min(limit, total - offset)):
        raise SyncError("pagination")
    for row in rows:
        if (row.get("Product") != "ark_bd" or str(row.get("OwnerID")) != source["owner_id"]
                or row.get("BillPeriod") != day[:7] or row.get("ExpenseDate") != day
                or row.get("Currency") != "CNY"):
            raise SyncError("scope")
    return rows, total


async def pull(client, source, day, totals, resources, *, check_current):
    mapping = {rid: ch for ch, ids in source["channels"].items() for rid in ids}
    seen = set()
    offset = unmatched = 0
    total = None
    for page in range(500):
        if page:
            await asyncio.sleep(0.25)
        check_current()
        rows, reported = await _bill_page(client, source, day, offset, PAGE_SIZE)
        if total is not None and reported != total:
            raise SyncError("pagination")
        total = reported
        for row in rows:
            identity = row.get("SplitBillDetailId")
            if not isinstance(identity, str) or not identity.strip() or identity in seen:
                raise SyncError("pagination")
            seen.add(identity)
            rid = row.get("SplitItemID")
            key = resources.get(ark_key_bills.digest(rid)) if resources and isinstance(rid, str) else None
            if key:
                key.add(row)
            ch = mapping.get(rid)
            if ch is None:
                unmatched += int(key is None)
                continue
            item = totals[ch]
            item.lines += 1
            for i, key in enumerate(FIELDS):
                item.amounts[i] += _amount(row.get(key))
        offset += len(rows)
        if offset == total:
            return unmatched
    raise SyncError("pagination")


def _reference(row, rates):
    if not rates or row["status"] != "succeeded":
        return None
    measurements, error = BillingManager._sales_measurements(row, rates)
    if error or not measurements:
        return None
    prices = {(r["metric"], r["dimension"]): r for r in rates}
    amount = Decimal(0)
    for metric, dimension, quantity in measurements:
        rule = prices.get((metric, dimension))
        if not rule or quantity < 0 or not rule["unit_size"]:
            return None
        amount += quantity * rule["unit_price_micros"] / rule["unit_size"]
    return amount / 1_000_000


def compare(database, day, totals, mapped):
    start = datetime.combine(date.fromisoformat(day), clock(), SHANGHAI).astimezone(timezone.utc)
    bounds = [dt.strftime("%Y-%m-%d %H:%M:%S") for dt in (start, start + timedelta(days=1))]
    with database.connect() as db:
        db.execute("BEGIN")
        channels = {r["id"]: r for r in db.execute(
            "SELECT id,project_name,name FROM provider_channels WHERE provider='volcengine_ark'")}
        if not mapped <= channels.keys():
            raise SyncError("mapping")
        # Select the complete reference card effective in the usage month, independently of sales.
        cards = defaultdict(list)
        for r in db.execute("""
            SELECT * FROM billing_reference_rates WHERE source LIKE 'system:volcengine:%'
            AND effective_month<=? ORDER BY effective_month DESC,source DESC
        """, (day[:7],)):
            card = cards[r["model_alias"]]
            if not card or card[0]["source"] == r["source"]:
                card.append(dict(r))
        for r in db.execute("""
            SELECT u.*,m.modality,m.capabilities_json,c.provider,t.metadata_json,t.billing_metadata_json,
                   b.status AS sales_status,b.net_amount_micros
            FROM inference_usage u JOIN provider_channels c ON c.id=u.channel_id
            JOIN model_catalog m ON m.alias=u.model_alias
            LEFT JOIN inference_tasks t ON t.id=u.task_id
            LEFT JOIN billing_usage_items b ON b.source_type='relay' AND b.source_id=u.id
            WHERE u.created_at>=? AND u.created_at<? AND c.provider='volcengine_ark'
              AND u.status IN ('succeeded','unknown')
        """, bounds):
            t = totals[r["channel_id"]]
            t.calls += 1
            value = _reference(dict(r), cards[r["model_alias"]])
            if value is None:
                t.missing += 1
            else:
                t.reference += value
            if r["sales_status"] != "rated" or r["net_amount_micros"] is None:
                t.sales = None
            elif t.sales is not None:
                t.sales += r["net_amount_micros"]
    return [totals[ch].record(day, ch, channels[ch], ch in mapped) for ch in sorted(mapped | totals.keys())]


def _money(n):
    return micros_to_yuan(n) if n is not None else None


def _public(row):
    delta = None
    if row["original_micros"] is not None and row["reference_micros"] is not None:
        delta = row["original_micros"] - row["reference_micros"]
    return {
        "project": row["project_name"], "channel": row["channel_name"], "channelId": row["channel_id"],
        "status": row["status"], "lines": row["line_count"], "calls": row["local_count"],
        "missing": row["missing_count"], "original": _money(row["original_micros"]),
        "discounted": _money(row["discounted_micros"]), "payable": _money(row["payable_micros"]),
        "reference": _money(row["reference_micros"]), "sales": _money(row["sales_micros"]),
        "delta": _money(delta),
    }


class ArkBills:
    """Single SQLite instance. A queued day survives a crash. Only publish complete snapshots."""

    def __init__(self, database, settings, gate, *, transport=None, vault=None):
        self.database = database
        self.gate = gate
        self.transport = transport
        self.wake = asyncio.Event()
        self.config = BillConfigStore(settings, vault or CredentialVault(settings, database.path))
        self.loop = None

    def notify(self):
        if self.loop is not None:
            self.loop.call_soon_threadsafe(self.wake.set)

    async def probe(self, source):
        try:
            async with asyncio.timeout(20), httpx.AsyncClient(
                transport=self.transport, timeout=15, trust_env=False, follow_redirects=False
            ) as client:
                rows, _ = await _bill_page(client, source, self.latest().isoformat(), 0, 1)
                return bool(rows)
        except (httpx.RequestError, TimeoutError):
            raise ApiError("连接火山账单服务超时或网络异常，请稍后重试", 502, "ark_bill_network") from None
        except Exception:
            raise ApiError("账单查询失败，请检查只读权限、归属账号、AK/SK 和分账开通状态",
                           502, "ark_bill_probe_failed") from None

    @staticmethod
    def latest():
        return datetime.now(SHANGHAI).date() - timedelta(days=FIRST_AGE)

    def report(self, day=None):
        latest = self.latest()
        selected = (day or latest).isoformat()
        with self.database.connect() as db:
            db.execute("BEGIN")
            config = self.config.load(db)
            job = db.execute("SELECT * FROM ark_bill_sync WHERE expense_date=?", (selected,)).fetchone()
            rows = [_public(r) for r in db.execute(
                "SELECT * FROM ark_bill_comparison WHERE expense_date=? ORDER BY status='equal',project_name,channel_name",
                (selected,))]
            history = [dict(r) for r in db.execute("""
                SELECT j.expense_date AS day,j.state,j.unmapped_lines AS unmapped,
                       SUM(CASE WHEN r.status NOT IN ('equal','empty') THEN 1 ELSE 0 END) AS issues
                  FROM ark_bill_sync j LEFT JOIN ark_bill_comparison r USING(expense_date)
                  GROUP BY j.expense_date ORDER BY j.expense_date DESC LIMIT 31
            """)]
        return {
            "configuration": config.status, "day": selected, "latest": latest.isoformat(),
            "state": job["state"] if job else "none", "error": job["error_code"] if job else None,
            "syncedAt": job["synced_at"] if job else None, "unmappedLines": job["unmapped_lines"] if job else None,
            "mappingChanged": bool(job and job["mapping_hash"] and job["mapping_hash"] != config.mapping_hash),
            "rows": rows, "history": history,
        }

    def enqueue_range(self, db, first, last):
        if self.config.load(db).status != "ready":
            raise ApiError("方舟分账同步未配置或配置有误", 409, "ark_sync_unavailable")
        today = datetime.now(SHANGHAI).date()
        if not 0 <= (last - first).days < 31:
            raise ApiError("每次补拉请选择连续 1 至 31 天", 422, "ark_sync_range_invalid")
        if last > self.latest() or (today.year-first.year)*12 + today.month-first.month > 24:
            raise ApiError("请选择 T+2 已到期且不超过 24 个月的日期", 422, "ark_sync_date_invalid")
        db.executemany("""
            INSERT INTO ark_bill_sync(expense_date,state) VALUES (?,'queued')
            ON CONFLICT(expense_date) DO UPDATE SET state='queued',error_code=NULL
            WHERE state NOT IN ('queued','running')
        """, [((first + timedelta(days=i)).isoformat(),) for i in range((last - first).days + 1)])

    def enqueue(self, day):
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.enqueue_range(db, day, day)
            state = db.execute("SELECT state FROM ark_bill_sync WHERE expense_date=?", (day.isoformat(),)).fetchone()[0]
        self.notify()
        return {"state": state}

    def _claim(self, now):
        today = now.date()
        noon = int(datetime.combine(today, clock(12), SHANGHAI).timestamp())
        stamp = int(now.timestamp())
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if now.hour >= 12:
                for age in range(FIRST_AGE, LAST_AGE + 1):
                    day = (today - timedelta(days=age)).isoformat()
                    db.execute("""
                        INSERT INTO ark_bill_sync(expense_date,state) VALUES (?,'queued')
                        ON CONFLICT(expense_date) DO UPDATE SET state='queued'
                        WHERE (state='done' AND synced_at<?) OR (state='failed' AND attempted_at<=?)
                    """, (day, noon, stamp - 3600))
            row = db.execute("""
                SELECT expense_date FROM ark_bill_sync WHERE state='queued'
                ORDER BY expense_date DESC LIMIT 1
            """).fetchone()
            if row:
                db.execute("UPDATE ark_bill_sync SET state='running',attempted_at=?,error_code=NULL WHERE expense_date=?",
                           (stamp, row[0]))
                return row[0]
        return None

    async def sync(self, day):
        with self.database.connect() as db:
            config = self.config.load(db)
            if config.status != "ready":
                db.execute("UPDATE ark_bill_sync SET state='queued' WHERE expense_date=?", (day,))
                return

        def check_current(db=None):
            if db is None:
                with self.database.connect() as connection:
                    return check_current(connection)
            if not self.config.current(db, config.revision):
                raise SyncError("changed")

        try:
            totals = defaultdict(Totals)
            unmapped = 0
            failure = None
            async with httpx.AsyncClient(
                transport=self.transport, timeout=25, trust_env=False, follow_redirects=False
            ) as client:
                for index, source in enumerate(config.active):
                    if index:
                        await asyncio.sleep(0.25)
                    resources = ark_key_bills.targets(self.database, source["owner_id"], day)
                    try:
                        with self.database.connect() as db:
                            bindings = {k: v.local for k, v in resources.items()}
                            for resource in ark_key_bills.conflicting_channels(db, source, bindings):
                                resources[resource].error = "mapping"
                        async with asyncio.timeout(600):
                            unmapped += await pull(client, source, day, totals, resources, check_current=check_current)
                        issue = await asyncio.to_thread(ark_key_bills.publish, self.database, resources, day, check_current=check_current)
                        failure = failure or issue
                    except Exception as exc:
                        code = exc.args[0] if isinstance(exc, SyncError) else (
                            "network" if isinstance(exc, (httpx.RequestError, TimeoutError)) else "invalid")
                        await asyncio.to_thread(ark_key_bills.publish, self.database, resources, day, code, check_current=check_current)
                        failure = failure or code
            # Channel comparisons span all owners. Preserve that whole snapshot on any failure.
            if failure:
                raise SyncError(failure)
            mapped = {ch for src in config.active for ch in src["channels"]}
            rows = await asyncio.to_thread(compare, self.database, day, totals, mapped)
            with self.database.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                check_current(db)
                db.execute("DELETE FROM ark_bill_comparison WHERE expense_date=?", (day,))
                db.executemany("""
                    INSERT INTO ark_bill_comparison
                    (expense_date,channel_id,project_name,channel_name,line_count,original_micros,
                     discounted_micros,payable_micros,local_count,missing_count,reference_micros,sales_micros,status)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, rows)
                db.execute("""
                    UPDATE ark_bill_sync SET state='done',synced_at=?,unmapped_lines=?,mapping_hash=?,error_code=NULL
                    WHERE expense_date=?
                """, (int(time.time()), unmapped, config.mapping_hash, day))
        except Exception as exc:
            code = exc.args[0] if isinstance(exc, SyncError) else (
                "network" if isinstance(exc, (httpx.RequestError, TimeoutError)) else "invalid")
            with self.database.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if not self.config.current(db, config.revision):
                    db.execute("UPDATE ark_bill_sync SET state='queued' WHERE expense_date=?", (day,))
                    return
                db.execute("UPDATE ark_bill_sync SET state='failed',error_code=? WHERE expense_date=?", (code, day))
            log.warning("Ark bill sync failed for %s (%s)", day, code)

    async def run(self):
        self.loop = asyncio.get_running_loop()
        while True:
            try:
                self.wake.clear()
                async with self.gate.background_activity():
                    # Only this worker owns running rows, including after a restore.
                    with self.database.connect() as db:
                        ready = self.config.load(db).status == "ready"
                        if ready:
                            db.execute("UPDATE ark_bill_sync SET state='queued' WHERE state='running'")
                    day = self._claim(datetime.now(SHANGHAI)) if ready else None
                    if day:
                        await self.sync(day)
                if day:
                    await asyncio.sleep(0.25)
                    continue
            except Exception:
                log.warning("Ark bill worker interrupted, retrying")
            try:
                async with asyncio.timeout(60):
                    await self.wake.wait()
            except TimeoutError:
                pass
