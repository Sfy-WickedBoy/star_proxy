"""Abuse signals from first-party request metadata and ephemeral vectors.

request_logs is the durable queue. The cursor, the minute counters and any new
incidents commit together. A stopped process can replay from its last commit.
Input similarity starts a fresh window after restart. Text is never logged.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import time
from collections import Counter
from ipaddress import IPv6Address, ip_address, ip_network
from itertools import groupby

from .config import Settings
from .database import Database
from .enterprise_credit import CREDIT_RULES, EnterpriseCredit
from .maintenance import MaintenanceGate
from .prompt_similarity import Batch, PromptWindow
from .risk_countries import country_index

logger = logging.getLogger(__name__)

BATCH = 256
SHORT_MINUTES = 10
DAY_MINUTES = 1440
MAX_INPUT_TOKENS = 1024
MIN_SAMPLE_PERCENT = 80
DENIED = {"api_key_ip_denied", "api_key_expired", "invalid_api_key"}
TEXT = {"/v1/chat/completions", "/v1/responses"}
# Keep investigative and credit-only events out of customer responses.
LIMITABLE = ("network_spread", "bulk_generation", "split_generation", "sustained_generation", "video_source")
CUSTOMER_RULES = (*LIMITABLE, "access_denied")
RULES = ("unexpected_country", "similar_requests", *CUSTOMER_RULES, *CREDIT_RULES)


async def run_db(function, *args):
    """Drain a running SQLite job before releasing the maintenance gate."""
    task = asyncio.create_task(asyncio.to_thread(function, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise


def _network(host: str | None) -> str | None:
    try:
        address = ip_address(host or "")
    except ValueError:
        return None
    if isinstance(address, IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return str(ip_network((address, 24 if address.version == 4 else 48), strict=False))


def _accumulate(db: sqlite3.Connection, event: sqlite3.Row) -> None:
    key = event["api_key_id"], event["key_generation"]
    minute, index = event["minute"], event["id"]
    accepted = bool(event["success"]) and 200 <= event["status_code"] < 300
    refused = event["error_code"] in DENIED and event["status_code"] in (401, 403)
    text = accepted and event["method"] == "POST" and event["route_template"] in TEXT
    measured = text and event["input_tokens"] is not None and event["output_tokens"] is not None
    sample = (measured and bool(event["single_turn"])
              and 0 <= event["input_tokens"] <= MAX_INPUT_TOKENS and event["output_tokens"] > 0)
    if accepted and (network := _network(event["source_ip"])):
        db.execute("""
            INSERT INTO key_risk_networks(api_key_id,generation,network,minute,log_id)
            VALUES (?,?,?,?,?) ON CONFLICT(api_key_id,generation,network)
            DO UPDATE SET minute=excluded.minute,log_id=excluded.log_id
        """, (*key, network, minute, index))
    db.execute("""
        INSERT INTO key_risk_minutes(
            api_key_id,generation,minute,project_name,subject,key_prefix,
            accepted,refused,text_calls,measured,samples,sample_tokens,
            last_accepted,last_refused,last_text,last_sample)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(api_key_id,generation,minute) DO UPDATE SET
            accepted=accepted+excluded.accepted,refused=refused+excluded.refused,
            text_calls=text_calls+excluded.text_calls,measured=measured+excluded.measured,
            samples=samples+excluded.samples,sample_tokens=sample_tokens+excluded.sample_tokens,
            last_accepted=max(last_accepted,excluded.last_accepted),
            last_refused=max(last_refused,excluded.last_refused),
            last_text=max(last_text,excluded.last_text),last_sample=max(last_sample,excluded.last_sample)
    """, (*key, minute, event["project_name"], event["subject"], event["key_prefix"],
          accepted, refused, text, measured, sample, event["output_tokens"] if sample else 0,
          index if accepted else 0, index if refused else 0, index if text else 0, index if sample else 0))


def _generation_evidence(row: sqlite3.Row | dict, settings: Settings, *, daily: bool,
                         key_id: str | None = None) -> dict | None:
    volume_limit = settings.key_risk_volume_overrides.get(key_id, settings.key_risk_volume_calls)
    calls = row["text_calls"]
    tokens = settings.key_risk_daily_tokens if daily else settings.key_risk_burst_tokens
    samples = settings.key_risk_daily_calls if daily else settings.key_risk_burst_calls
    matched = (row["samples"] >= samples and row["samples"] * 100 >= calls * MIN_SAMPLE_PERCENT
               and row["sample_tokens"] >= tokens)
    if daily:
        if not matched or row["hours"] < settings.key_risk_daily_hours:
            return None
    elif not matched and calls < volume_limit:
        return None
    return {
        "trigger": "single_turn" if matched else "volume",
        "textCalls": calls, "unmeasured": calls - row["measured"], "samples": row["samples"],
        "sampleTokens": row["sample_tokens"], "minSamples": samples, "minTokens": tokens,
        "minPercent": MIN_SAMPLE_PERCENT, "maxInput": MAX_INPUT_TOKENS,
        **({"hours": row["hours"], "minHours": settings.key_risk_daily_hours, "keyCount": row["key_count"]}
           if daily else {"volumeLimit": volume_limit}),
    }


def _incident(db: sqlite3.Connection, settings: Settings, rule: str, index: int, evidence: dict,
              minute: int, now: int, video_subject: str | None = None) -> bool:
    event = db.execute("""
        SELECT project_name,subject,api_key_id,key_generation,key_prefix,request_id,
               route_template,model_alias,error_code,created_at FROM request_logs WHERE id=?
    """, (index,)).fetchone()
    if not event:
        return False
    long_window = rule == "sustained_generation"
    by_subject = long_window or rule == "split_generation"
    scope = event["subject"] if by_subject else f'{event["api_key_id"]}:{event["key_generation"]}'
    subject = video_subject or event["subject"]
    if video_subject:
        scope = video_subject
    elif rule == "unexpected_country":
        scope += ":" + evidence["country"]
    elif rule == "similar_requests":
        if not subject.startswith("key:"):
            scope = subject
        scope += ":" + evidence["kind"]
    project = event["project_name"]
    previous = db.execute("""
        SELECT id,status,last_log_id,closed_at,closed_through,warned_through,evidence_json FROM key_risk_incidents
        WHERE rule=? AND project_name=? AND scope=? ORDER BY id DESC LIMIT 1
    """, (rule, project, scope)).fetchone()
    if previous:
        if index <= (previous["closed_through"] or previous["last_log_id"]):
            return False
        # Closing a case never disables the detector. Re-arm after one short
        # window, only with new evidence that arrived after the decision.
        if not video_subject and previous["closed_at"] and now < previous["closed_at"] + SHORT_MINUTES * 60:
            return False
    window = evidence.get("windowMinutes", DAY_MINUTES if long_window else SHORT_MINUTES)
    if rule == "unexpected_country" and previous and previous["status"] == "open":
        prior = json.loads(previous["evidence_json"])
        for field in ("calls", "successfulCalls", "denials"):
            evidence[field] += prior.get(field, 0)
    evidence.update(
        windowMinutes=window, windowStart=evidence.get("windowStart", (minute-window+1)*60),
        requestId=event["request_id"], occurredAt=event["created_at"],
        route=event["route_template"], model=event["model_alias"], errorCode=event["error_code"],
    )
    if video_subject:
        evidence["windowMinutes"] = 0
    values = (subject, event["api_key_id"], event["key_generation"], event["key_prefix"],
              json.dumps(evidence, separators=(",", ":")), index, now)
    if previous and previous["status"] == "open":
        db.execute("""
            UPDATE key_risk_incidents SET subject=?,api_key_id=?,generation=?,key_prefix=?,
                evidence_json=?,last_log_id=?,updated_at=?,
                limited_at=CASE WHEN ? AND warned_through < ? THEN COALESCE(limited_at,?) ELSE limited_at END
                WHERE id=?
        """, (*values, rule in LIMITABLE, index, now, previous["id"]))
        return False
    severity = "review" if rule == "access_denied" else "high"
    delivery = "pending" if settings.key_risk_webhook_url else "off"
    db.execute("""
        INSERT INTO key_risk_incidents(rule,severity,scope,project_name,subject,api_key_id,
            generation,key_prefix,evidence_json,last_log_id,updated_at,opened_at,delivery,next_attempt)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (rule, severity, scope, project, *values, now, delivery, now if delivery == "pending" else None))
    return True


_TOTALS = """
    SUM(accepted) accepted, SUM(refused) refused,SUM(text_calls) text_calls,
    SUM(measured) measured,SUM(samples) samples,SUM(sample_tokens) sample_tokens,
    MAX(last_accepted) last_accepted,MAX(last_refused) last_refused,
    MAX(last_text) last_text,MAX(last_sample) last_sample
"""


def _short_check(db: sqlite3.Connection, settings: Settings, key: tuple[str, int],
                 minute: int, now: int) -> int:
    start = minute - SHORT_MINUTES + 1
    row = db.execute(f"""
        SELECT {_TOTALS} FROM key_risk_minutes
        WHERE api_key_id=? AND generation=? AND minute BETWEEN ? AND ?
    """, (*key, start, minute)).fetchone()
    opened = 0
    if (row["accepted"] or 0) >= settings.key_risk_network_calls:
        sources = db.execute("""
            SELECT network,log_id,COUNT(*) OVER() AS total FROM key_risk_networks
            WHERE api_key_id=? AND generation=? AND minute BETWEEN ? AND ?
            ORDER BY log_id DESC LIMIT 5
        """, (*key, start, minute)).fetchall()
        if sources and sources[0]["total"] >= settings.key_risk_networks:
            opened += _incident(db, settings, "network_spread", sources[0]["log_id"], {
                "networks": sources[0]["total"], "calls": row["accepted"],
                "minNetworks": settings.key_risk_networks, "minCalls": settings.key_risk_network_calls,
                "examples": [item["network"] for item in sources],
            }, minute, now)
    if (row["refused"] or 0) >= settings.key_risk_denials:
        opened += _incident(db, settings, "access_denied", row["last_refused"], {
            "denials": row["refused"], "minDenials": settings.key_risk_denials
        }, minute, now)
    if row["text_calls"] and (evidence := _generation_evidence(row, settings, daily=False, key_id=key[0])):
        last = row["last_sample"] if evidence["trigger"] == "single_turn" else row["last_text"]
        opened += _incident(db, settings, "bulk_generation", last, evidence, minute, now)
    return opened


def _split_check(db: sqlite3.Connection, settings: Settings, owner: tuple[str, str],
                 minute: int, now: int) -> int:
    """Catch several small streams from one owner without alerting twice for a single large key."""
    rows = db.execute(f"""
        SELECT api_key_id,generation,key_prefix,{_TOTALS} FROM key_risk_minutes
        WHERE project_name=? AND subject=? AND minute BETWEEN ? AND ? AND text_calls>0
        GROUP BY api_key_id,generation
    """, (*owner, minute-SHORT_MINUTES+1, minute)).fetchall()
    if len(rows) < 2 or any(_generation_evidence(row, settings, daily=False, key_id=row["api_key_id"])
                            for row in rows):
        return 0
    aggregate = {field: sum(row[field] for row in rows)
                 for field in ("text_calls", "measured", "samples", "sample_tokens")}
    if not (evidence := _generation_evidence(aggregate, settings, daily=False)):
        return 0
    # A dedicated high-volume key is counted against its own limit. Still
    # evaluate short-prompt generation across all keys, and independently
    # detect volume split across the other keys of this customer.
    if evidence["trigger"] == "volume" and settings.key_risk_volume_overrides:
        rows = [row for row in rows if settings.key_risk_volume_overrides.get(
            row["api_key_id"], 0) <= settings.key_risk_volume_calls]
        aggregate = {field: sum(row[field] for row in rows) for field in aggregate}
        if len(rows) < 2 or not (evidence := _generation_evidence(aggregate, settings, daily=False)):
            return 0
    field = "samples" if evidence["trigger"] == "single_turn" else "text_calls"
    contributing = sorted((r for r in rows if r[field]), key=lambda r: -r[field])
    evidence["keyCount"] = len({r["api_key_id"] for r in contributing})
    if evidence["keyCount"] < 2:
        return 0
    evidence["contributors"] = [
        {"keyId": r["api_key_id"], "prefix": r["key_prefix"],
         "generation": r["generation"], "samples": r[field]} for r in contributing[:8]
    ]
    latest_field = "last_sample" if field == "samples" else "last_text"
    return _incident(db, settings, "split_generation", max(r[latest_field] for r in rows), evidence, minute, now)


def _prepare_signals(
    events: list[sqlite3.Row], settings: Settings, prompts: PromptWindow | None,
) -> tuple[dict[int, list[tuple[str, dict]]], Batch, Counter[str]]:
    """Do all address lookups and vector comparisons before taking the writer lock."""
    countries = country_index()
    normal = set(settings.key_risk_normal_countries.split(","))
    batch: Batch = {}
    coverage: Counter[str] = Counter()
    signals: dict[int, list[tuple[str, dict]]] = {}
    for event in events:
        coverage["total"] += 1
        try:
            country = countries.country(event["source_ip"]) if countries else None
        except Exception:
            # Keep other rules running without logging customer addresses.
            coverage["failures"] += 1
            country = None
        if country:
            coverage["identified"] += 1
        if country and country not in normal:
            signals[event["id"]] = [("unexpected_country", {
                "country": country, "network": _network(event["source_ip"]),
                "geoVersion": countries.version, "statusCode": event["status_code"],
                "calls": 1, "successfulCalls": int(bool(event["success"]) and 200 <= event["status_code"] < 300),
                "denials": int(event["error_code"] in DENIED and event["status_code"] in (401, 403)),
                "windowMinutes": 0, "windowStart": event["epoch"],
            })]
        if prompts:
            try:
                match = prompts.match(event, batch)
            except Exception:
                prompts.failures += 1
                match = None
            if match:
                signals.setdefault(event["id"], []).append(("similar_requests", match))
    return signals, batch, coverage


def consume(database: Database, settings: Settings, now: int, through: int,
            prompts: PromptWindow | None = None, geo_counts: Counter[str] | None = None) -> tuple[int, int]:
    """Commit a bounded batch only if its starting cursor is still current."""
    with database.connect() as db:
        while True:
            cursor = db.execute("SELECT cursor FROM key_risk_state WHERE id=1").fetchone()[0]
            rows = db.execute("""
                SELECT r.id,r.request_id,r.api_key_id,r.key_generation,r.project_name,r.key_prefix,r.subject,
                    CAST(strftime('%s',r.created_at) AS INTEGER) AS epoch,
                    CAST(strftime('%s',r.created_at) AS INTEGER)/60 AS minute,r.method,r.route_template,
                    r.single_turn,r.success,r.status_code,r.error_code,r.source_ip,u.input_tokens,u.output_tokens
                FROM request_logs r LEFT JOIN inference_usage u ON r.request_id=u.request_id
                    AND r.project_name=u.project_name AND r.api_key_id=u.api_key_id AND u.status='succeeded'
                WHERE r.log_type='http' AND r.key_generation IS NOT NULL AND r.id>? AND r.id<=?
                ORDER BY r.id LIMIT ?
            """, (cursor, through, BATCH)).fetchall()
            if not rows:
                return 0, 0
            recent = [r for r in rows if r["minute"] is not None and r["minute"] > now // 60 - DAY_MINUTES]
            signals, batch, coverage = _prepare_signals(recent, settings, prompts)
            db.execute("BEGIN IMMEDIATE")
            if db.execute("""
                UPDATE key_risk_state SET cursor=?,last_event_at=? WHERE id=1 AND cursor=?
            """, (rows[-1]["id"], now, cursor)).rowcount:
                break
            # Another scan won. Discard all staged features and counters, then
            # read the next unprocessed batch from the newly committed cursor.
            db.rollback()

        opened = 0
        for minute, events in groupby(recent, key=lambda row: row["minute"]):
            keys = set()
            owners = set()
            for event in events:
                _accumulate(db, event)
                for rule, evidence in signals.get(event["id"], ()):
                    opened += _incident(db, settings, rule, event["id"], evidence, minute, now)
                keys.add((event["api_key_id"], event["key_generation"]))
                if event["route_template"] in TEXT and not event["subject"].startswith("key:"):
                    owners.add((event["project_name"], event["subject"]))
            for key in sorted(keys):
                opened += _short_check(db, settings, key, minute, now)
            for owner in sorted(owners):
                opened += _split_check(db, settings, owner, minute, now)
    if geo_counts is not None:
        geo_counts.update(coverage)
    if prompts and batch:
        prompts.commit(batch)
    return len(rows), opened


def review(database: Database, settings: Settings, now: int, mode: str = "scheduled",
           previously_opened: int = 0, gaps: int = 0) -> int:
    """Replay short rules, and review sustained load by customer within a project."""
    minute = now // 60
    day, recent = minute - DAY_MINUTES + 1, minute - SHORT_MINUTES + 1
    with database.connect() as db:
        keys = db.execute("""
            SELECT DISTINCT api_key_id,generation FROM key_risk_minutes WHERE minute BETWEEN ? AND ?
        """, (recent, minute)).fetchall()
        owners = db.execute("""
            SELECT project_name,subject FROM key_risk_minutes WHERE minute BETWEEN ? AND ? AND text_calls>0
            GROUP BY project_name,subject HAVING COUNT(DISTINCT api_key_id)>1
        """, (recent, minute)).fetchall()
        # Group by the immutable, server-recorded subject rather than the shared
        # project. This keeps unrelated personal users out of each other's totals.
        subjects = db.execute(f"""
            SELECT project_name,subject,COUNT(DISTINCT CASE WHEN samples>0 THEN api_key_id END) key_count,
                COUNT(DISTINCT CASE WHEN samples>0 THEN minute/60 END) hours,{_TOTALS}
            FROM key_risk_minutes WHERE minute BETWEEN ? AND ? GROUP BY project_name,subject
        """, (day, minute)).fetchall()
        scanned = db.execute("""
            SELECT COUNT(DISTINCT api_key_id) FROM key_risk_minutes WHERE minute BETWEEN ? AND ?
        """, (day, minute)).fetchone()[0]
    opened = 0
    # Reuse SQLite's statement cache across the sweep. Release the write lock
    # every 32 subjects so active customers can still authenticate and log calls.
    with database.connect() as db:
        for groups, check in ((keys, _short_check), (owners, _split_check)):
            for start in range(0, len(groups), 32):
                db.execute("BEGIN IMMEDIATE")
                for group in groups[start:start + 32]:
                    opened += check(db, settings, tuple(group), minute, now)
                db.commit()
        for row in subjects:
            if not (evidence := _generation_evidence(row, settings, daily=True)):
                continue
            parts = db.execute("""
                SELECT api_key_id,key_prefix,generation,SUM(samples) samples FROM key_risk_minutes
                WHERE project_name=? AND subject=? AND minute BETWEEN ? AND ?
                GROUP BY api_key_id,generation HAVING SUM(samples)>0
                ORDER BY SUM(samples) DESC,api_key_id,generation LIMIT 8
            """, (row["project_name"], row["subject"], day, minute)).fetchall()
            evidence["contributors"] = [
                {"keyId": k["api_key_id"], "prefix": k["key_prefix"],
                 "generation": k["generation"], "samples": k["samples"]} for k in parts
            ]
            db.execute("BEGIN IMMEDIATE")
            opened += _incident(db, settings, "sustained_generation", row["last_sample"], evidence, minute, now)
            db.commit()
        db.execute("DELETE FROM key_risk_minutes WHERE minute<?", (day,))
        opened += EnterpriseCredit(database, settings).check_stalled(db, now)
        db.execute("DELETE FROM key_risk_networks WHERE minute<?", (recent,))
        db.execute("DELETE FROM key_risk_incidents WHERE closed_at<?", (now - 90 * 86400,))
        db.execute("DELETE FROM key_risk_checks WHERE checked_at<?", (now - 30 * 86400,))
        db.execute("DELETE FROM key_risk_retired WHERE expires_at<=CURRENT_TIMESTAMP")
        db.execute("""
            INSERT INTO key_risk_checks(checked_at,mode,success,scanned_keys,scanned_subjects,opened,log_gaps)
            VALUES(?,?,1,?,?,?,?)
        """, (now, mode, scanned, len(subjects), opened + previously_opened, gaps))
        # Also enforce retention on idle installations where the ordinary
        # daily cleanup on write would otherwise never run.
        db.execute("DELETE FROM request_logs WHERE created_at < datetime('now', ?)",
                   (f"-{database.REQUEST_LOG_RETENTION_DAYS} days",))
        db.execute("""
            UPDATE key_risk_state SET last_scan_at=?,scanned_keys=?,scanned_subjects=? WHERE id=1
        """, (now, scanned, len(subjects)))
    return opened


def latest(database: Database) -> int:
    with database.connect() as db:
        return db.execute("""
            SELECT COALESCE(MAX(id),0) FROM request_logs WHERE log_type='http' AND key_generation IS NOT NULL
                AND id>(SELECT cursor FROM key_risk_state WHERE id=1)
        """).fetchone()[0]


class KeyRiskMonitor:
    """Single-instance worker with a durable high-water mark and periodic sweep."""

    def __init__(self, database: Database, settings: Settings, gate: MaintenanceGate):
        self.database = database
        self.settings = settings
        self.gate = gate
        self._event = asyncio.Event()
        self._lock = asyncio.Lock()
        self.notify = asyncio.Event()
        self.reset_detectors()
        self.log_gaps = 0
        self.failed = False
        self.delivery_failed = False

    def record_warning(self, db, index, state):
        # Commit the warning watermark with the completed HTTP log. Replaying
        # old evidence or rescanning an unchanged window cannot escalate it.
        ids = state.get("risk_warning_ids", ())
        if state.get("video_risk_warning"):
            now = int(time.time())
            subject = "video:" + state["ark_video_source"]["fingerprint"]
            if _incident(db, self.settings, "video_source", index, {}, now // 60, now, subject):
                self.notify.set()
            db.execute("""UPDATE key_risk_incidents SET warned_through=?
                          WHERE rule='video_source' AND last_log_id=? AND warned_through IS NULL""", (index, index))
        db.executemany("""UPDATE key_risk_incidents SET warned_through=?
                          WHERE id=? AND status='open' AND warned_through IS NULL""",
                       [(index, i) for i in ids])

    def reset_detectors(self) -> None:
        self.prompts = PromptWindow(self.settings)
        self.geo_counts: Counter[str] = Counter(total=0, identified=0, failures=0)

    def wake(self) -> None:
        self._event.set()

    def record_gap(self) -> None:
        self.log_gaps += 1

    def _log_failure(self, mode: str) -> None:
        try:
            with self.database.connect() as db:
                db.execute("""
                    INSERT INTO key_risk_checks(checked_at,mode,success,log_gaps) VALUES(?,?,0,?)
                """, (int(time.time()), mode, self.log_gaps))
        except sqlite3.Error:
            logger.error("Could not write the risk check status. Check database health.")

    async def check(self, *, full: bool, manual: bool = False) -> int:
        async with self._lock:
            mode = "manual" if manual else "scheduled" if full else "live"
            try:
                self.prompts.expire()
                through = await run_db(latest, self.database)
                opened = 0
                if through:
                    while True:
                        count, new = await run_db(
                            consume, self.database, self.settings, int(time.time()), through, self.prompts, self.geo_counts
                        )
                        opened += new
                        if new:
                            self.notify.set()
                        if count < BATCH:
                            break
                        await asyncio.sleep(0)
                if full:
                    new = await run_db(review, self.database, self.settings, int(time.time()), mode,
                                       opened, self.log_gaps)
                    opened += new
                    if new:
                        self.notify.set()
                if opened:
                    logger.warning("API Key risk review required: %d new incident(s)", opened)
                if full:
                    self.failed = False
                return opened
            except Exception:
                if not self.failed or manual:
                    await run_db(self._log_failure, mode)
                self.failed = True
                raise

    async def run(self) -> None:
        # No browser or logged-in session is needed. Periodic wake-up also
        # recovers an event lost between committing a call and signalling.
        next_scan = 0.0
        while True:
            self._event.clear()
            full = time.monotonic() >= next_scan
            try:
                async with self.gate.background_activity():
                    await self.check(full=full)
                if full:
                    next_scan = time.monotonic() + self.settings.key_risk_scan_seconds
            except Exception:
                logger.error("API Key risk checks delayed. The last committed cursor will be retried.")
                await asyncio.sleep(3)
                continue
            try:
                # Wait in this task. On Python 3.11 wait_for can consume the
                # lifespan cancellation when a final log wakes its child task.
                async with asyncio.timeout(min(10, max(0, next_scan-time.monotonic()))):
                    await self._event.wait()
                await asyncio.sleep(0.15)
            except TimeoutError:
                pass

    def summary(self) -> dict:
        now = int(time.time())
        with self.database.connect() as db:
            row = db.execute("""
                SELECT last_scan_at AS lastScanAt,last_event_at AS lastEventAt,
                    scanned_keys AS scannedKeys,scanned_subjects AS scannedSubjects,
                    (SELECT COUNT(*) FROM key_risk_incidents WHERE status='open') AS pending,
                    (SELECT COUNT(*) FROM key_risk_incidents WHERE status='open' AND severity='high') AS high,
                    (SELECT COUNT(*) FROM key_risk_incidents WHERE delivery='pending') AS queued,
                    (SELECT COUNT(*) FROM key_risk_incidents WHERE delivery='failed') AS failedDeliveries,
                    (SELECT CAST(strftime('%s',created_at) AS INTEGER) FROM request_logs
                        WHERE log_type='http' AND key_generation IS NOT NULL AND request_logs.id>key_risk_state.cursor
                        ORDER BY request_logs.id LIMIT 1) AS oldest_pending
                FROM key_risk_state WHERE id=1
            """).fetchone()
            checks = db.execute("""
                SELECT COUNT(CASE WHEN success=1 AND mode='scheduled' THEN 1 END) scheduled,
                    COUNT(CASE WHEN success=1 AND mode='manual' THEN 1 END) manual,
                    COUNT(CASE WHEN success=0 THEN 1 END) failures,
                    MAX(CASE WHEN success=0 THEN checked_at END) lastFailureAt
                FROM key_risk_checks WHERE checked_at>=?
            """, (now - 86400,)).fetchone()
            history = db.execute("""
                SELECT checked_at AS checkedAt,mode,success,scanned_keys AS scannedKeys,
                    scanned_subjects AS scannedSubjects,opened,log_gaps AS logGaps
                FROM key_risk_checks ORDER BY id DESC LIMIT 8
            """).fetchall()
        interval = self.settings.key_risk_scan_seconds
        late = row["lastScanAt"] and now - row["lastScanAt"] > interval + 60
        stats = dict(row)
        pending_since = stats.pop("oldest_pending")
        lag = max(0, now - pending_since) if pending_since is not None else 0
        countries = country_index()
        return {
            "geography": {**self.geo_counts, "version": countries.version if countries else None,
                          "normalCountries": self.settings.key_risk_normal_countries.split(",")},
            "similarity": {"minutes": self.settings.key_risk_similar_minutes,
                           "minSamples": self.settings.key_risk_similar_calls,
                           "minPercent": self.settings.key_risk_similar_percent,
                           "failures": self.prompts.failures, "evictions": self.prompts.evictions},
            **stats, "history": [dict(h, success=bool(h["success"])) for h in history],
            "checksLastDay": dict(checks), "lagSeconds": lag,
            "catchingUp": pending_since is not None, "intervalSeconds": interval,
            "webhook": bool(self.settings.key_risk_webhook_url), "logGaps": self.log_gaps,
            "degraded": bool(not countries or self.geo_counts["failures"] or self.prompts.failures
                             or self.prompts.evictions or late or lag > 60
                             or self.failed or self.log_gaps or self.delivery_failed or row["failedDeliveries"]
                             or (row["queued"] and not self.settings.key_risk_webhook_url)),
        }
