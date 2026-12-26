"""Optional server-configured, signed notification of new incidents only."""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import time

import httpx

from .key_risk import KeyRiskMonitor, run_db

logger = logging.getLogger(__name__)
RETRY_SECONDS = (15, 60, 300, 1800)


def _next(monitor: KeyRiskMonitor, now: int) -> dict | None:
    with monitor.database.connect() as db:
        row = db.execute("""
            SELECT id,rule,severity,opened_at,attempts FROM key_risk_incidents
            WHERE delivery='pending' AND status='open' AND next_attempt<=?
            ORDER BY next_attempt,id LIMIT 1
        """, (now,)).fetchone()
        return dict(row) if row else None


def _complete(monitor: KeyRiskMonitor, job: dict, success: bool, now: int) -> None:
    attempts = job["attempts"]
    if success:
        state, due = "sent", None
    elif attempts < len(RETRY_SECONDS):
        state, due = "pending", now + RETRY_SECONDS[attempts]
    else:
        state, due = "failed", None
        logger.error("API Key risk notification needs manual retry (incident %d)", job["id"])
    with monitor.database.connect() as db:
        db.execute("""
            UPDATE key_risk_incidents SET delivery=?,next_attempt=?,attempts=attempts+1
            WHERE id=? AND status='open' AND delivery='pending' AND attempts=?
        """, (state, due, job["id"], attempts))


async def deliver_one(monitor: KeyRiskMonitor, client: httpx.AsyncClient) -> bool:
    settings = monitor.settings
    if not settings.key_risk_webhook_url or not settings.key_risk_webhook_secret:
        return False
    now = int(time.time())
    job = await run_db(_next, monitor, now)
    if not job:
        return False
    # Retries and recovery may replay a delivery. The receiver deduplicates by
    # eventId. No customer name, project, IP, request ID, key or prompt leaves.
    payload = json.dumps({
        "eventId": f'key-risk-{job["id"]}-{job["opened_at"]}',
        "incidentId": job["id"], "rule": job["rule"],
        "severity": job["severity"], "openedAt": job["opened_at"],
    }, separators=(",", ":")).encode()
    signed = str(now).encode() + b"." + payload
    signature = hmac.digest(settings.key_risk_webhook_secret.get_secret_value().encode(), signed, "sha256")
    headers = {
        "Content-Type": "application/json", "X-Star-Timestamp": str(now),
        "X-Star-Signature": "sha256=" + signature.hex(),
    }
    try:
        async with asyncio.timeout(6):
            async with client.stream("POST", settings.key_risk_webhook_url, content=payload,
                                     headers=headers, follow_redirects=False) as response:
                success = response.is_success
    except (httpx.HTTPError, TimeoutError):
        success = False
    await run_db(_complete, monitor, job, success, int(time.time()))
    return True


async def delivery_loop(monitor: KeyRiskMonitor) -> None:
    if not monitor.settings.key_risk_webhook_url:
        return
    async with httpx.AsyncClient(timeout=5, trust_env=False, follow_redirects=False) as client:
        while True:
            monitor.notify.clear()
            try:
                async with monitor.gate.background_activity():
                    delivered = await deliver_one(monitor, client)
                monitor.delivery_failed = False
                if delivered:
                    await asyncio.sleep(0.1)
                    continue
            except Exception:
                monitor.delivery_failed = True
                logger.error("API Key risk notification worker unavailable. Retrying.")
            try:
                async with asyncio.timeout(5):
                    await monitor.notify.wait()
            except TimeoutError:
                pass
