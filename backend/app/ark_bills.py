"""Read-only Ark split bills. Never change usage, customer prices or settlements."""

import asyncio
import hashlib
import json
import logging
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time as clock, timedelta, timezone
from decimal import Decimal

import httpx

from . import ark_key_bills
from .ark_key_bills import FIELDS, SyncError, _amount, _micros
from .billing import BillingManager, SHANGHAI, micros_to_yuan
from .errors import ApiError
from .volcengine import sign_volcengine_post


log = logging.getLogger(__name__)
PAGE_SIZE = 300
LAST_AGE = 5
FIRST_AGE = 2


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError
        result[k] = v
    return result


def accounts(secret):
    """One owner per credential, one domestic channel per upstream resource."""
    sources = json.loads(secret.get_secret_value(), object_pairs_hook=_unique)
    if not isinstance(sources, list) or not sources:
        raise ValueError
    channels, owners = set(), set()
    for source in sources:
        if not isinstance(source, dict) or set(source) != {"owner_id", "ak", "sk", "channels"}:
            raise ValueError
        if not all(isinstance(source[k], str) and re.fullmatch(r"[!-~]{1,256}", source[k])
                   for k in ("owner_id", "ak", "sk")):
            raise ValueError
        owner = source["owner_id"]
        if not re.fullmatch(r"[1-9][0-9]{0,18}", owner) or owner in owners:
            raise ValueError
        owners.add(owner)
        resources = set()
        if not isinstance(source["channels"], dict):
            raise ValueError
        for channel, ids in source["channels"].items():
            if channel in channels or not channel or not isinstance(ids, list) or not ids:
                raise ValueError
            channels.add(channel)
            for rid in ids:
                if (not isinstance(rid, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", rid)
                        or rid in resources or rid.startswith("vap_live_")):
                    raise ValueError
                resources.add(rid)
    return sources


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


async def pull(client, source, day, totals, resources=None):
    mapping = {rid: ch for ch, ids in source["channels"].items() for rid in ids}
    seen = set()
    offset = unmatched = 0
    total = None
    for page in range(500):
        if page:
            await asyncio.sleep(0.25)
        payload = {
            "Product": ["ark_bd"], "OwnerID": [int(source["owner_id"])],
            "SplitDimension": '{"ark_bd":"apikey_id"}', "GroupPeriod": 2,
            "BillPeriod": day[:7], "ExpenseDate": day, "IgnoreZero": 0,
            "Limit": PAGE_SIZE, "Offset": offset, "NeedRecordNum": 1,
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
        if total is None:
            total = result["Total"]
        if (type(total) is not int or total < 0 or result.get("Total") != total
                or result.get("Offset", offset) != offset or not isinstance(rows, list)
                or len(rows) != min(PAGE_SIZE, total - offset)):
            raise SyncError("pagination")
        for row in rows:
            if (row.get("Product") != "ark_bd" or str(row.get("OwnerID")) != source["owner_id"]
                    or row.get("BillPeriod") != day[:7] or row.get("ExpenseDate") != day
                    or row.get("Currency") != "CNY"):
                raise SyncError("scope")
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

    def __init__(self, database, settings, gate, *, transport=None):
        self.database = database
        self.gate = gate
        self.transport = transport
        self.wake = asyncio.Event()
        self.configuration = "disabled"
        self.sources = []
        self.mapping_hash = ""
        if not settings.volcengine_bill_accounts_json:
            return
        try:
            self.sources = accounts(settings.volcengine_bill_accounts_json)
        except (ValueError, TypeError, RecursionError):
            self.configuration = "invalid"
            return
        self.configuration = "ready"
        self.mapped = {ch for src in self.sources for ch in src["channels"]}
        mapping = {s["owner_id"]: s["channels"] for s in self.sources}
        self.mapping_hash = hashlib.sha256(json.dumps(mapping, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def latest():
        return datetime.now(SHANGHAI).date() - timedelta(days=FIRST_AGE)

    def report(self, day=None):
        latest = self.latest()
        selected = (day or latest).isoformat()
        with self.database.connect() as db:
            db.execute("BEGIN")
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
            "configuration": self.configuration, "day": selected, "latest": latest.isoformat(),
            "state": job["state"] if job else "none", "error": job["error_code"] if job else None,
            "syncedAt": job["synced_at"] if job else None, "unmappedLines": job["unmapped_lines"] if job else None,
            "mappingChanged": bool(job and job["mapping_hash"] and job["mapping_hash"] != self.mapping_hash),
            "rows": rows, "history": history,
        }

    def enqueue_range(self, db, first, last):
        if self.configuration != "ready":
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
        self.wake.set()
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
        try:
            totals = defaultdict(Totals)
            unmapped = 0
            failure = None
            async with httpx.AsyncClient(
                transport=self.transport, timeout=25, trust_env=False, follow_redirects=False
            ) as client:
                for index, source in enumerate(self.sources):
                    if index:
                        await asyncio.sleep(0.25)
                    resources = ark_key_bills.targets(self.database, source["owner_id"], day)
                    try:
                        with self.database.connect() as db:
                            bindings = {k: v.local for k, v in resources.items()}
                            for resource in ark_key_bills.conflicting_channels(db, source, bindings):
                                resources[resource].error = "mapping"
                        async with asyncio.timeout(600):
                            unmapped += await pull(client, source, day, totals, resources)
                        issue = await asyncio.to_thread(ark_key_bills.publish, self.database, resources, day)
                        failure = failure or issue
                    except Exception as exc:
                        code = exc.args[0] if isinstance(exc, SyncError) else (
                            "network" if isinstance(exc, (httpx.RequestError, TimeoutError)) else "invalid")
                        await asyncio.to_thread(ark_key_bills.publish, self.database, resources, day, code)
                        failure = failure or code
            # Channel comparisons span all owners. Preserve that whole snapshot on any failure.
            if failure:
                raise SyncError(failure)
            rows = await asyncio.to_thread(compare, self.database, day, totals, self.mapped)
            with self.database.connect() as db:
                db.execute("BEGIN IMMEDIATE")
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
                """, (int(time.time()), unmapped, self.mapping_hash, day))
        except Exception as exc:
            code = exc.args[0] if isinstance(exc, SyncError) else (
                "network" if isinstance(exc, (httpx.RequestError, TimeoutError)) else "invalid")
            with self.database.connect() as db:
                db.execute("UPDATE ark_bill_sync SET state='failed',error_code=? WHERE expense_date=?", (code, day))
            log.warning("Ark bill sync failed for %s (%s)", day, code)

    async def run(self):
        if self.configuration != "ready":
            return
        while True:
            try:
                self.wake.clear()
                async with self.gate.background_activity():
                    # Only this worker owns running rows, including after a restore.
                    with self.database.connect() as db:
                        db.execute("UPDATE ark_bill_sync SET state='queued' WHERE state='running'")
                    day = self._claim(datetime.now(SHANGHAI))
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
