"""Policies for per-key model request rate limits."""

import re
import threading
import logging
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

from .database import BUILTIN_MODEL_ALIAS_MIGRATIONS
from .errors import ApiError

_ALIASES = dict(BUILTIN_MODEL_ALIAS_MIGRATIONS)
_FAST_VARIANT = re.compile(r"(?:^|[-_.])(lite|mini|flash|fast)(?:$|[-_.0-9])", re.IGNORECASE)
logger = logging.getLogger(__name__)


def canonical_model(alias: str) -> str:
    """Return the current public identity of a model alias."""
    current = alias.strip()
    seen = set()
    while current in _ALIASES and current not in seen:
        seen.add(current)
        current = _ALIASES[current]
    return current


def rate_policy(alias: str, modality: str, operation: str) -> tuple[int, int]:
    """Return the default and maximum QPS for a public model operation."""
    if operation == "query":
        return 5, 20
    if operation == "cancel":
        return 2, 20
    if operation != "inference":
        raise ValueError("unknown model operation")
    if modality in {"text", "embedding"}:
        return (10 if _FAST_VARIANT.search(canonical_model(alias)) else 5), 200
    if modality == "video":
        return 1, 10
    return 2, 20


def effective_rate(alias: str, modality: str, operation: str, override: int | None) -> int:
    default, maximum = rate_policy(alias, modality, operation)
    if override is None:
        return default
    if type(override) is not int or not 1 <= override <= maximum:
        raise ValueError("rate outside permitted range")
    return override


class RateSettings:
    """Persist administrative settings and audit changes atomically."""

    def __init__(self, database):
        self.database = database

    def enabled(self) -> bool:
        with self.database.connect() as connection:
            return bool(connection.execute('SELECT enabled FROM model_rate_settings WHERE id=1').fetchone()[0])

    def override(self, key_id: str, alias: str, operation: str) -> int | None:
        with self.database.connect() as connection:
            row = connection.execute(
                'SELECT qps FROM model_rate_overrides WHERE api_key_id=? AND model_alias=? AND operation=?',
                (key_id, canonical_model(alias), operation),
            ).fetchone()
            return row['qps'] if row else None

    def _audit(self, connection, actor, action, target, before, after, audit_context=None):
        audit_context = audit_context or {}
        self.database.write_admin_audit(
            actor=actor, actor_id=audit_context.get('actor_id'), source_ip=audit_context.get('source_ip'), user_agent=audit_context.get('user_agent'),
            action=action, target_type='model_rate', target_id=target,
            before=before, after=after, connection=connection,
        )

    def set_enabled(self, enabled: bool, *, actor: str, audit_context=None) -> None:
        if type(enabled) is not bool:
            raise ValueError('enabled must be boolean')
        with self.database.connect() as connection:
            before = bool(connection.execute('SELECT enabled FROM model_rate_settings WHERE id=1').fetchone()[0])
            connection.execute('UPDATE model_rate_settings SET enabled=? WHERE id=1', (enabled,))
            self._audit(connection, actor, 'model_rate.enabled', 'global', {'enabled': before}, {'enabled': enabled}, audit_context)

    def set_override(self, key_id: str, alias: str, modality: str, operation: str,
                     qps: int | None, *, actor: str, audit_context=None) -> None:
        alias = canonical_model(alias)
        with self.database.connect() as connection:
            model = connection.execute('SELECT modality FROM model_catalog WHERE alias=?', (alias,)).fetchone()
            if model is None or model['modality'] != modality:
                raise ValueError('unknown model or mismatched modality')
            if qps is not None:
                effective_rate(alias, model['modality'], operation, qps)
            else:
                rate_policy(alias, model['modality'], operation)
            old = connection.execute(
                'SELECT qps FROM model_rate_overrides WHERE api_key_id=? AND model_alias=? AND operation=?',
                (key_id, alias, operation),
            ).fetchone()
            if qps is None:
                connection.execute('DELETE FROM model_rate_overrides WHERE api_key_id=? AND model_alias=? AND operation=?',
                                   (key_id, alias, operation))
            else:
                connection.execute(
                    'INSERT INTO model_rate_overrides(api_key_id,model_alias,operation,qps) VALUES (?,?,?,?) '
                    'ON CONFLICT(api_key_id,model_alias,operation) DO UPDATE SET qps=excluded.qps',
                    (key_id, alias, operation, qps),
                )
            self._audit(connection, actor, 'model_rate.override', key_id,
                        {'model': alias, 'operation': operation, 'qps': old['qps'] if old else None},
                        {'model': alias, 'operation': operation, 'qps': qps}, audit_context)


class RateLimiter:
    """In-process, thread-safe token buckets using a monotonic clock."""

    def __init__(self, *, clock=None, idle_seconds=60, prune_batch_size=256):
        import time
        self._clock = clock or time.monotonic
        self._idle_seconds = idle_seconds
        self._lock = threading.Lock()
        if prune_batch_size < 1:
            raise ValueError('prune_batch_size must be positive')
        self._prune_batch_size = prune_batch_size
        self._buckets = OrderedDict()
        self._last_prune = self._clock()

    def _prune_at(self, now):
        for _ in range(min(self._prune_batch_size, len(self._buckets))):
            key, bucket = self._buckets.popitem(last=False)
            if (now - bucket[3] < self._idle_seconds
                    or bucket[0] + max(0.0, now - bucket[1]) * bucket[2] < bucket[2]):
                self._buckets[key] = bucket
        self._last_prune = now

    def consume(self, key: tuple[str, ...], rate: int) -> tuple[bool, int]:
        import math
        if type(rate) is not int or rate <= 0:
            raise ValueError('rate must be a positive integer')
        with self._lock:
            now = self._clock()
            if now - self._last_prune >= 60:
                self._prune_at(now)
            bucket = self._buckets.get(key)
            if bucket is None:
                tokens = float(rate)
            else:
                previous, updated, previous_rate, _ = bucket
                tokens = min(float(previous_rate), previous + max(0.0, now - updated) * previous_rate)
                tokens = min(float(rate), tokens)
            allowed = tokens >= 1.0
            if allowed:
                tokens -= 1.0
            self._buckets[key] = (tokens, now, rate, now)
            self._buckets.move_to_end(key)
            return allowed, 0 if allowed else max(1, math.ceil((1.0 - tokens) / rate))

    def prune(self) -> None:
        with self._lock:
            self._prune_at(self._clock())

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


def check_account_risk(db, principal, state, *, video_source=None, report_only=False):
    # Region and template similarity are investigative signals only. They
    # must not warn or rate-limit every application owned by the customer.
    from .key_risk import CUSTOMER_RULES

    if video_source:
        subject = "video:" + video_source["fingerprint"]
    elif getattr(principal, "toc_account_id", None):
        subject = "account:" + principal.toc_account_id
    elif getattr(principal, "customer_ref", None):
        subject = "customer:" + principal.customer_ref
    else:
        subject = "key:" + principal.id
    included = ",".join("?" for _ in CUSTOMER_RULES)
    rows = db.execute(f"""
        SELECT id,limited_at FROM key_risk_incidents
        WHERE project_name=? AND subject=? AND status='open' AND rule IN ({included})
    """, (principal.project_name, subject, *CUSTOMER_RULES)).fetchall()
    if any(row["limited_at"] is not None for row in rows):
        if report_only:
            state["risk_limited"] = True
            return
        raise ApiError("该账号持续出现异常调用，已暂停新请求。请联系管理员复核后恢复，勿自动重试。",
                       429, "account_risk_limited")
    if rows and state is not None:
        state.setdefault("risk_warning_ids", []).extend(row["id"] for row in rows)


class ModelRateService:
    def __init__(self, database):
        self.database = database
        self.settings = RateSettings(database)
        self.limiter = RateLimiter()
        self.monitor = RateMonitor(database)
        self._lock = threading.RLock()

    def set_enabled(self, enabled: bool, *, actor: str, audit_context=None) -> None:
        with self._lock:
            was_enabled = self.settings.enabled()
            self.settings.set_enabled(enabled, actor=actor, audit_context=audit_context)
            if enabled and not was_enabled:
                self.limiter.reset()

    def set_override(self, key_id: str, alias: str, modality: str, operation: str,
                     qps: int | None, *, actor: str, audit_context=None) -> None:
        with self._lock:
            self.settings.set_override(key_id, alias, modality, operation, qps, actor=actor, audit_context=audit_context)

    def check(self, principal, alias: str, operation: str, *, existing_task=False, request_state=None) -> str:
        with self._lock:
            return self._check_locked(principal, alias, operation, existing_task=existing_task,
                                      request_state=request_state)

    def _check_locked(self, principal, alias: str, operation: str, *, existing_task=False, request_state=None) -> str:
        requested_alias = alias.strip()
        bucket_alias = canonical_model(requested_alias)
        with self.database.connect() as connection:
            if existing_task:
                model = connection.execute('SELECT modality FROM model_catalog WHERE alias=?', (requested_alias,)).fetchone()
            else:
                model = connection.execute(
                    'SELECT m.modality FROM model_catalog m JOIN project_model_bindings b '
                    'ON b.model_alias=m.alias WHERE m.alias=? AND m.enabled=1 '
                    'AND b.project_name=? AND b.enabled=1', (requested_alias, principal.project_name),
                ).fetchone()
            if model is None:
                raise ApiError('当前项目未启用该模型或没有可用渠道', 403, 'model_not_allowed')
            if operation == 'inference' and not existing_task:
                check_account_risk(connection, principal, request_state)
            enabled = connection.execute('SELECT enabled FROM model_rate_settings WHERE id=1').fetchone()[0]
            override = connection.execute(
                'SELECT qps FROM model_rate_overrides WHERE api_key_id=? AND model_alias=? AND operation=?',
                (principal.id, bucket_alias, operation),
            ).fetchone()
        if enabled:
            rate = effective_rate(bucket_alias, model['modality'], operation, override['qps'] if override else None)
            allowed, retry = self.limiter.consume((principal.project_name, principal.id, bucket_alias, operation), rate)
            if not allowed:
                identity = {'project': principal.project_name, 'key': principal.id, 'model': bucket_alias, 'operation': operation}
                if request_state is not None:
                    request_state['model_rate_identity'] = identity
                    request_state['model_rate_outcome'] = 'local_rejected'
                self.monitor.record(**identity, outcome='local_rejected')
                raise ApiError('模型请求过于频繁，请稍后重试', 429, 'model_rate_limited',
                               headers={'Retry-After': str(retry)})
        identity = {'project': principal.project_name, 'key': principal.id, 'model': bucket_alias, 'operation': operation}
        if request_state is not None:
            request_state['model_rate_identity'] = identity
            request_state['model_rate_outcome'] = 'allowed'
        self.monitor.record(**identity, outcome='allowed')
        return requested_alias


class RateMonitor:
    """Bounded minute aggregates; persistence never runs in the request path."""

    RETENTION_DAYS = 30
    CLEANUP_INTERVAL_SECONDS = 3600

    def __init__(self, database, *, max_pending=10000, clock=None):
        self.database = database
        self.max_pending = max_pending
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self._pending = OrderedDict()
        self._incomplete = False
        self._last_flush = None
        self._last_cleanup = None

    def record(self, project, key, model, operation, outcome):
        minute = datetime.fromtimestamp(self._clock(), timezone.utc).replace(second=0, microsecond=0).isoformat()
        identity = (minute, project, key, canonical_model(model), operation)
        column = {'allowed': 0, 'local_rejected': 1, 'upstream_rejected': 2}.get(outcome)
        if column is None:
            return
        with self._lock:
            row = self._pending.get(identity)
            if row is None:
                if len(self._pending) >= self.max_pending:
                    self._incomplete = True
                    return
                row = [0, 0, 0]
                self._pending[identity] = row
            row[column] += 1

    def flush(self):
        with self._lock:
            snapshot = [(key, tuple(value)) for key, value in self._pending.items()]
            self._pending.clear()
        now = self._clock()
        cleanup_due = self._last_cleanup is None or now - self._last_cleanup >= self.CLEANUP_INTERVAL_SECONDS
        if not snapshot and not cleanup_due:
            self._last_flush = datetime.fromtimestamp(self._clock(), timezone.utc).isoformat()
            return
        try:
            with self.database.connect() as connection:
                if snapshot:
                    connection.executemany(
                        'INSERT INTO model_rate_metrics(minute,project_name,api_key_id,model_alias,operation,allowed,local_rejected,upstream_rejected) '
                        'VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(minute,project_name,api_key_id,model_alias,operation) DO UPDATE SET '
                        'allowed=allowed+excluded.allowed,local_rejected=local_rejected+excluded.local_rejected,'
                        'upstream_rejected=upstream_rejected+excluded.upstream_rejected',
                        [(*key, *value) for key, value in snapshot],
                    )
                if cleanup_due:
                    cutoff = (datetime.fromtimestamp(now, timezone.utc) - timedelta(days=self.RETENTION_DAYS)).isoformat()
                    connection.execute('DELETE FROM model_rate_metrics WHERE minute < ?', (cutoff,))
                    # Minute budgets are used only for admission. Never prune live holds.
                    expired = (datetime.fromtimestamp(now, timezone(timedelta(hours=8)))
                               - timedelta(days=1)).isoformat()
                    connection.execute(
                        "DELETE FROM quota_usage_windows WHERE metric IN ('rpm','tpm') AND reserved=0 AND window_start<?",
                        (expired,),
                    )
                    self._last_cleanup = now
            self._last_flush = datetime.fromtimestamp(self._clock(), timezone.utc).isoformat()
        except Exception:
            logger.exception('Failed to flush model rate aggregates')
            with self._lock:
                for key, values in snapshot:
                    if key not in self._pending and len(self._pending) < self.max_pending:
                        self._pending[key] = list(values)
                    elif key in self._pending:
                        self._pending[key] = [a + b for a, b in zip(self._pending[key], values)]
                    else:
                        self._incomplete = True
                self._incomplete = True

    def query(self, *, project=None, key=None, model=None):
        self.flush()
        start = (datetime.fromtimestamp(self._clock(), timezone.utc) - timedelta(hours=24)).replace(second=0, microsecond=0).isoformat()
        clauses = ['minute >= ?']
        params = [start]
        for column, value in (('project_name', project), ('api_key_id', key), ('model_alias', canonical_model(model) if model else None)):
            if value:
                clauses.append(f'{column}=?')
                params.append(value)
        try:
            with self.database.connect() as connection:
                rows = connection.execute(
                    'SELECT minute,project_name,api_key_id,model_alias,operation,SUM(allowed) AS allowed,'
                    'SUM(local_rejected) AS local_rejected,SUM(upstream_rejected) AS upstream_rejected '
                    'FROM model_rate_metrics WHERE ' + ' AND '.join(clauses) +
                    ' GROUP BY minute,project_name,api_key_id,model_alias,operation ORDER BY minute', params,
                ).fetchall()
        except Exception:
            logger.exception('Failed to read model rate aggregates')
            return {'points': [], 'complete': False, 'lastFlush': self._last_flush, 'error': 'monitor_unavailable'}
        points = [
            {'minute': row['minute'], 'projectName': row['project_name'], 'keyId': row['api_key_id'],
             'model': row['model_alias'], 'operation': row['operation'], 'allowed': row['allowed'],
             'localRejected': row['local_rejected'], 'upstreamRejected': row['upstream_rejected']}
            for row in rows
        ]
        with self._lock:
            complete = not self._incomplete
            last_flush = self._last_flush
        return {'points': points, 'complete': complete, 'lastFlush': last_flush}
