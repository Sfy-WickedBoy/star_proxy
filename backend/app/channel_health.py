"""Persistent, project-scoped circuit breaker for model channels."""

import asyncio
import time
import uuid
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Callable

from .database import Database
from .errors import ApiError


@dataclass(frozen=True)
class FailureClassification:
    category: str | None
    safe_to_retry: bool = False


def classify_failure(error: ApiError) -> FailureClassification:
    if error.code == "provider_channel_capacity_limited":
        return FailureClassification(None)
    if error.code in {"provider_unreachable", "provider_connect_timeout", "provider_response_timeout", "provider_tls_error"}:
        phase = error.details.get("phase")
        if phase == "pool":
            return FailureClassification(None)
        if phase == "connect" and error.details.get("outcomeUnknown") is False:
            return FailureClassification("connect", True)
        return FailureClassification("transport")
    if error.code in {"provider_response_invalid", "provider_task_id_missing", "provider_task_id_invalid"}:
        return FailureClassification("invalid_response")
    if error.code in {"provider_request_failed", "tokenhub_request_failed"}:
        status = getattr(error, "upstream_status", None)
        if status is None and error.code == "provider_request_failed":
            status = error.status_code
        if status == 401:
            return FailureClassification("authentication")
        if status == 429:
            return FailureClassification("rate_limit")
        if status is not None and 500 <= status <= 599:
            return FailureClassification("server")
    return FailureClassification(None)


@dataclass(frozen=True)
class HealthTicket:
    project: str
    model: str
    channel: str
    generation: int
    probe_token: str | None = None
    account_channel: bool = False

    @property
    def table(self) -> str:
        return "asset_channel_health" if self.account_channel else "channel_health"


class ChannelHealth:
    def __init__(self, database: Database, *, threshold: int, cooldown_seconds: int,
                 clock: Callable[[], float] = time.time) -> None:
        self.database = database
        self.threshold = threshold
        self.cooldown_seconds = cooldown_seconds
        self.clock = clock

    def acquire(self, project: str, model: str, channel: str, *, account_channel: bool = False) -> HealthTicket | None:
        now = self.clock()
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if account_channel:
                # Recheck both the granting Ark member and the actual account
                # immediately before dispatch, even after a routing retry.
                allowed = connection.execute(
                    "SELECT 1 FROM project_model_bindings b "
                    "JOIN project_model_channels g USING(project_name,model_alias) "
                    "JOIN provider_channels c ON c.id=g.channel_id AND c.project_name=b.project_name "
                    "JOIN provider_channels target ON target.project_name=b.project_name "
                    "JOIN provider_credentials p ON p.channel_id=c.id AND p.status='active' "
                    "JOIN provider_credentials t ON t.channel_id=target.id AND t.status='active' "
                    "WHERE b.project_name=? AND b.model_alias=? AND target.id=? AND b.enabled=1 "
                    "AND c.provider='volcengine_ark' AND target.provider=c.provider "
                    "AND c.status='active' AND c.deleted_at IS NULL AND c.legacy_retired_at IS NULL "
                    "AND target.status='active' AND target.deleted_at IS NULL AND target.legacy_retired_at IS NULL",
                    (project, model, channel),
                ).fetchone()
            else:
                allowed = connection.execute(
                    "SELECT 1 FROM project_model_channels g JOIN provider_channels c ON c.id=g.channel_id "
                    "JOIN project_model_bindings b ON b.project_name=g.project_name AND b.model_alias=g.model_alias "
                    "WHERE g.project_name=? AND g.model_alias=? AND g.channel_id=? AND b.enabled=1 "
                    "AND c.project_name=g.project_name AND c.status='active' AND c.deleted_at IS NULL",
                    (project, model, channel),
                ).fetchone()
            if not allowed:
                return None
            # A fresh generation prevents late results from a removed and re-added
            # group member from changing the new member's state.
            initial_generation = uuid.uuid4().int & ((1 << 62) - 1)
            table = "asset_channel_health" if account_channel else "channel_health"
            connection.execute(f"INSERT OR IGNORE INTO {table}(project_name,model_alias,channel_id,generation) VALUES (?,?,?,?)",
                               (project, model, channel, initial_generation))
            row = connection.execute(f"SELECT * FROM {table} WHERE project_name=? AND model_alias=? AND channel_id=?",
                                     (project, model, channel)).fetchone()
            if row["state"] == "healthy":
                return HealthTicket(project, model, channel, row["generation"], account_channel=account_channel)
            if row["state"] == "open" and (row["cooldown_until"] or 0) > now:
                return None
            if row["state"] == "half_open" and (row["probe_expires_at"] or 0) > now:
                return None
            token = uuid.uuid4().hex
            generation = row["generation"] + 1
            connection.execute(f"UPDATE {table} SET state='half_open',probe_token=?,probe_expires_at=?,generation=? "
                               "WHERE project_name=? AND model_alias=? AND channel_id=?",
                               (token, now + 3660, generation, project, model, channel))
            return HealthTicket(project, model, channel, generation, token, account_channel)

    def success(self, ticket: HealthTicket) -> None:
        with self.database.connect() as connection:
            connection.execute(
                f"UPDATE {ticket.table} SET state='healthy',failure_count=0,cooldown_until=NULL,probe_token=NULL,"
                "probe_expires_at=NULL,generation=generation+CASE WHEN state='half_open' THEN 1 ELSE 0 END "
                "WHERE project_name=? AND model_alias=? AND channel_id=? "
                "AND generation=? AND (state='healthy' OR (state='half_open' AND probe_token=? AND probe_expires_at>?)) "
                f"AND EXISTS (SELECT 1 FROM provider_channels c WHERE c.id={ticket.table}.channel_id "
                "AND c.status='active' AND c.deleted_at IS NULL)",
                (ticket.project, ticket.model, ticket.channel, ticket.generation, ticket.probe_token, self.clock()),
            )

    def renew(self, ticket: HealthTicket) -> bool:
        if ticket.probe_token is None:
            return True
        now = self.clock()
        with self.database.connect() as connection:
            cursor = connection.execute(
                f"UPDATE {ticket.table} SET probe_expires_at=? WHERE project_name=? AND model_alias=? AND channel_id=? "
                "AND state='half_open' AND generation=? AND probe_token=? AND probe_expires_at>?",
                (now + 3660, ticket.project, ticket.model, ticket.channel, ticket.generation, ticket.probe_token, now),
            )
            return cursor.rowcount == 1

    def abandon(self, ticket: HealthTicket) -> None:
        if ticket.probe_token is None:
            return
        now = self.clock()
        with self.database.connect() as connection:
            connection.execute(
                f"UPDATE {ticket.table} SET state='open',cooldown_until=?,probe_token=NULL,probe_expires_at=NULL,"
                "generation=generation+1 WHERE project_name=? AND model_alias=? AND channel_id=? "
                "AND state='half_open' AND generation=? AND probe_token=? AND probe_expires_at>?",
                (now + self.cooldown_seconds, ticket.project, ticket.model, ticket.channel,
                 ticket.generation, ticket.probe_token, now),
            )

    @asynccontextmanager
    async def hold(self, ticket: HealthTicket):
        async def heartbeat() -> None:
            while True:
                await asyncio.sleep(60)
                try:
                    renewed = self.renew(ticket)
                except Exception:
                    # Health bookkeeping must not break an active provider
                    # request. The lease will expire if the store is unavailable.
                    return
                if not renewed:
                    return

        task = asyncio.create_task(heartbeat()) if ticket.probe_token else None
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await task
                self.abandon(ticket)

    def failure(self, ticket: HealthTicket, error_class: str) -> None:
        now = self.clock()
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                f"SELECT * FROM {ticket.table} WHERE project_name=? AND model_alias=? AND channel_id=? AND generation=?",
                (ticket.project, ticket.model, ticket.channel, ticket.generation),
            ).fetchone()
            if row is None or (row["state"] == "half_open" and
                               (row["probe_token"] != ticket.probe_token or row["probe_expires_at"] <= now)):
                return
            if row["state"] not in ("healthy", "half_open"):
                return
            count = row["failure_count"] + 1
            opened = row["state"] == "half_open" or count >= self.threshold
            connection.execute(
                f"UPDATE {ticket.table} SET state=?,failure_count=?,last_error_class=?,last_failure_at=?,"
                "cooldown_until=?,probe_token=NULL,probe_expires_at=NULL,generation=generation+? "
                "WHERE project_name=? AND model_alias=? AND channel_id=? AND generation=?",
                ("open" if opened else "healthy", count, error_class, now,
                 now + self.cooldown_seconds if opened else None, int(opened),
                 ticket.project, ticket.model, ticket.channel, ticket.generation),
            )
