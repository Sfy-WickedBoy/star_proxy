"""Ark API Key split bills. Never rate calls, issue credentials or alter a customer statement."""
import csv
import hashlib
import io
import json
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from fastapi.responses import Response

from .billing import _csv_field, micros_to_yuan, next_month
from .errors import ApiError

FIELDS = ("OriginalBillAmount", "DiscountBillAmount", "PayableAmount")
COLUMNS = ("original", "discounted", "payable")
SECRET_LIKE = re.compile(
    r"vap_live_|aklt|sk-[a-z0-9]|ark-[a-z0-9]{8}-|bearer\s|"
    r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", re.I,
)


class SyncError(Exception):
    """Only constant codes, never upstream payloads."""


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _amount(value):
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,12})?", value):
        raise SyncError("amount")
    return Decimal(value)


def _micros(amount):
    return int((amount * 1_000_000).to_integral_value(rounding=ROUND_HALF_UP))


def _description(row, name):
    text = row.get(name) or ""
    if not isinstance(text, str) or len(text) > 200 or not text.isprintable() or SECRET_LIKE.search(text):
        raise SyncError("scope")
    return text.strip()


@dataclass
class Item:
    count: int = 0
    amounts: list = field(default_factory=lambda: [Decimal(0) for _ in FIELDS])
    usage: Decimal | None = Decimal(0)

    def add(self, row):
        for i, name in enumerate(FIELDS):
            self.amounts[i] += _amount(row.get(name))
        quantity = row.get("SplitItemAmount")
        if quantity in ("", None) or not row.get("Unit"):
            self.usage = None
        elif self.usage is not None:
            self.usage += _amount(quantity)
        self.count += 1


class KeyDay:
    def __init__(self, row):
        self.key_id = row["id"]
        self.project = row["cloud_project"]
        self.local = row["project_name"]
        self.groups = defaultdict(Item)
        self.error = None

    def add(self, row):
        if self.error:
            return
        try:
            # Quarantine this entire resource day, including otherwise valid lines.
            # Other resources have distinct IDs and independent project bindings.
            if row.get("Project") != self.project:
                raise SyncError("scope")
            self.groups[tuple(_description(row, field) for field in ("ConfigName", "Element", "Unit"))].add(row)
        except SyncError as exc:
            self.groups.clear()
            self.error = exc.args[0]

    def record(self, day, stamp):
        # Allocate differences of rounded cumulative amounts in a stable order.
        # Splitting a tiny amount over many items must not add or lose micro-yuan.
        totals = [Decimal(0) for _ in FIELDS]
        details, count = [], 0
        for (model, element, unit), item in sorted(self.groups.items()):
            numbers = []
            for i, value in enumerate(item.amounts):
                before = _micros(totals[i])
                totals[i] += value
                numbers.append(_micros(totals[i]) - before)
            details.append([model, element, unit, None if item.usage is None else format(item.usage, "f"),
                            item.count, *numbers])
            count += item.count
        amounts = [_micros(n) if count else None for n in totals]
        return self.key_id, day, stamp, count, *amounts, json.dumps(details, ensure_ascii=False, separators=(",", ":"))


def targets(database, owner, day):
    with database.connect() as db:
        return {r["resource_hash"]: KeyDay(r) for r in db.execute("""
            SELECT * FROM ark_official_keys WHERE owner_id=? AND start_day<=?
              AND (end_day IS NULL OR end_day>=?)
        """, (owner, day, day))}


def conflicting_channels(db, source, bindings):
    for channel, ids in source["channels"].items():
        for rid in ids:
            resource = digest(rid)
            if resource in bindings and not db.execute(
                "SELECT 1 FROM provider_channels WHERE id=? AND project_name=? AND provider='volcengine_ark'",
                (channel, bindings[resource]),
            ).fetchone():
                yield resource


def publish(database, items, day, error=None, *, check_current=None):
    if not items:
        return
    stamp = int(time.time())
    with database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if check_current:
            check_current(db)
        # An operator may have closed a resource while the remote page was in flight.
        current = {r[0] for r in db.execute(
            "SELECT id FROM ark_official_keys WHERE start_day<=? AND (end_day IS NULL OR end_day>=?)", (day, day))}
        selected = [k for k in items.values() if k.key_id in current]
        failed = [(k.key_id, day, error or k.error) for k in selected if error or k.error]
        db.executemany("""
            INSERT INTO ark_key_days(key_id,expense_date,error_code) VALUES (?,?,?)
            ON CONFLICT(key_id,expense_date) DO UPDATE SET error_code=excluded.error_code
        """, failed)
        db.executemany("""
            INSERT INTO ark_key_days(key_id,expense_date,synced_at,line_count,
                         original_micros,discounted_micros,payable_micros,details_json)
            VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(key_id,expense_date) DO UPDATE SET
                synced_at=excluded.synced_at,line_count=excluded.line_count,
                original_micros=excluded.original_micros,discounted_micros=excluded.discounted_micros,
                payable_micros=excluded.payable_micros,details_json=excluded.details_json,error_code=NULL
        """, (k.record(day, stamp) for k in selected if not error and not k.error))
        db.executemany("UPDATE ark_official_keys SET first_billed_at=? WHERE id=? AND first_billed_at IS NULL",
                       ((stamp, k.key_id) for k in selected if not error and not k.error and k.groups))
    return failed[0][2] if failed else None


def _money(values):
    return {column: micros_to_yuan(n) if n is not None else None for column, n in zip(COLUMNS, values)}


def discardable(db, key):
    # Only an untouched, never-disclosed registration with no bill in *any* month.
    return key["first_billed_at"] is None and key["revision"] == 1 and not key["shared"] and not db.execute("""
        SELECT 1 FROM ark_key_days WHERE key_id=? AND line_count>0
        UNION ALL SELECT 1 FROM ark_key_reviews WHERE key_id=? LIMIT 1
    """, (key["id"], key["id"])).fetchone()


def monthly(db, key, month, latest: date, *, admin=False, details=False):
    """One resource and month. 'empty' is a successful fetch without bill lines, never a zero balance."""
    first = max(key["start_day"], month + "-01")
    last = min(latest.isoformat(), key["end_day"] or "9999-12-31",
               (date.fromisoformat(next_month(month) + "-01") - timedelta(days=1)).isoformat())
    due = max(0, (date.fromisoformat(last) - date.fromisoformat(first)).days + 1)
    rows = db.execute("""
        SELECT * FROM ark_key_days WHERE key_id=? AND expense_date BETWEEN ? AND ? ORDER BY expense_date
    """, (key["id"], first, last)).fetchall()
    review = db.execute("SELECT * FROM ark_key_reviews WHERE key_id=? AND month=?", (key["id"], month)).fetchone()
    lines = sum(r["line_count"] or 0 for r in rows)
    failures = sum(bool(r["error_code"]) for r in rows)
    done = sum(bool(r["synced_at"]) and not r["error_code"] for r in rows)
    amounts = [sum(r[c + "_micros"] for r in rows if r["line_count"]) if lines else None for c in COLUMNS]
    if failures:
        status = "failed"
    elif not due:
        status = "pending"
    elif done < due:
        status = "partial" if done else "missing"
    else:
        status = "ready" if lines else "empty"
    snapshot = digest(json.dumps([key["id"], month, first, last,
                                 [(r["expense_date"], r["details_json"]) for r in rows]]))
    check = "pending"
    if review:
        check = ("stale" if review["snapshot"] != snapshot or status != "ready" else
                 "matched" if review["expected_micros"] == amounts[2] else "different")
    result = {
        "id": key["id"], "label": key["label"], "project": key["project_name"],
        "cloudProject": key["cloud_project"], "start": key["start_day"], "end": key["end_day"],
        "status": status, "lines": lines, "days": done, "dueDays": due, "failedDays": failures,
        "syncedAt": max((r["synced_at"] for r in rows if r["synced_at"]), default=None),
        "review": check, **_money(amounts),
    }
    if admin:
        expected = review["expected_micros"] if review else None
        result.update(ownerId=key["owner_id"], hint=key["resource_hint"], shared=bool(key["shared"]),
                      enterpriseId=key["enterprise_id"], enterpriseName=key["enterprise_name"],
                      revision=key["revision"], canDiscard=discardable(db, key), snapshot=snapshot,
                      reviewedAt=review["reviewed_at"] if review else None,
                      expected=micros_to_yuan(expected) if expected is not None else None,
                      delta=micros_to_yuan(amounts[2] - expected) if expected is not None and lines else None)
    if details:
        daily = {r["expense_date"]: r for r in rows}
        result["details"], result["calendar"] = [], []
        for i in range(due):
            day = (date.fromisoformat(first) + timedelta(days=i)).isoformat()
            row = daily.get(day)
            state = ("missing" if not row else "failed" if row["error_code"] else
                     "ready" if row["line_count"] else "empty")
            result["calendar"].append({
                "day": day, "status": state, "syncedAt": row["synced_at"] if row else None,
                **({"error": row["error_code"]} if admin and row and row["error_code"] else {}),
            })
            if not row or not row["line_count"]:
                continue
            for model, element, unit, usage, count, *numbers in json.loads(row["details_json"]):
                result["details"].append({
                    "day": day, "model": model, "item": element, "unit": unit, "usage": usage, "lines": count,
                    "stale": bool(row["error_code"]), **_money(numbers),
                })
    return result


def visible_keys(db, company, projects, key_id=None):
    # company=None is used only by the business administrator route.
    params = []
    query = """SELECT k.*, e.name AS enterprise_name FROM ark_official_keys k
               JOIN enterprise_workspaces e ON e.id=k.enterprise_id WHERE 1=1"""
    if company is not None:
        query += " AND k.shared=1 AND e.enabled=1 AND k.enterprise_id=?"
        params.append(company["id"])
    if key_id:
        query += " AND k.id=?"
        params.append(key_id)
    for key in db.execute(query + " ORDER BY k.created_at DESC,k.id", params):
        if company is not None:
            local = key["project_name"]
            if local is None:
                if company.get("isMember"):
                    continue
            elif not projects.get(local, {}).get("fullProject"):
                continue
        yield key


def report(db, month, latest, *, key_id=None, company=None, projects=None, export=False):
    data = [monthly(db, key, month, latest, admin=company is None, details=bool(key_id or export))
            for key in visible_keys(db, company, projects, key_id)]
    if key_id and not data:
        raise ApiError("找不到已授权的官 Key", 404, "ark_key_not_found")
    if export:
        return _export(month, data, admin=company is None)
    totals = []
    for c in COLUMNS:
        numbers = [int(Decimal(r[c]) * 1_000_000) for r in data if r[c] is not None]
        totals.append(sum(numbers) if numbers else None)
    return {"month": month, "latest": latest.isoformat(), "keys": data, "totals": _money(totals)}


def _export(month, data, *, admin):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["账期", "费用日期（北京时间）", "官 Key 名称", "方舟项目", "本地项目", "配置名称",
                     "计费项", "分拆项用量", "单位", "分账条数", "原价（元）", "折后（元）", "应付（元）", "数据状态",
                     "已同步天数", "应同步天数", "月度核对", *(["企业", "主账号 ID", "资源提示"] if admin else [])])
    reviews = {"matched": "金额一致", "different": "有差异", "pending": "待核对", "stale": "需重新核对"}
    for key in data:
        for row in key["details"]:
            writer.writerow([_csv_field(str(value)) if value is not None else "" for value in (
                month, row["day"], key["label"], key["cloudProject"], key["project"], row["model"],
                row["item"], row["usage"], row["unit"], row["lines"], row["original"], row["discounted"],
                row["payable"], "同步失败，沿用上次结果" if row["stale"] else "已同步",
                key["days"], key["dueDays"], reviews[key["review"]],
                *([key["enterpriseName"], key["ownerId"], key["hint"]] if admin else []),
            )])
    return Response(output.getvalue().encode("utf-8-sig"), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="ark-keys-{month}.csv"', "Cache-Control": "no-store",
    })
