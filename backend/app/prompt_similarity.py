"""Bounded, process-local near-duplicate detection for successful model calls.

Only salted binary feature vectors live in memory. No text, vectors, content
hashes or salts are written to SQLite or sent to an embedding provider.
"""
from __future__ import annotations

import math
import re
import secrets
import threading
import time
import unicodedata
from collections import Counter, OrderedDict, deque
from dataclasses import dataclass, field
from itertools import chain, islice

from .config import Settings

MAX_TEXT = 1024
VECTOR_BITS = 16_384
MAX_PENDING = 4096
MAX_RECENT = 8192
MAX_COMPARED = 256


def _clip(text: str) -> str:
    if len(text) <= MAX_TEXT:
        return text
    return text[:MAX_TEXT // 2] + " " + text[-(MAX_TEXT // 2 - 1):]


def _parts(value: object) -> str:
    if isinstance(value, str):
        return _clip(value)
    if not isinstance(value, list):
        return ""
    result = []
    remaining = MAX_TEXT
    for part in value[:64]:
        if (not isinstance(part, dict) or part.get("type") not in ("text", "input_text")
                or part.get("role") not in (None, "user")):
            continue
        text = part.get("text")
        if isinstance(text, str) and text:
            result.append(_clip(text)[:remaining])
            remaining -= len(result[-1])
            if remaining <= 0:
                break
    return " ".join(result)


def user_text(operation: str, payload: dict) -> str:
    if operation == "video":
        return _parts(payload.get("content"))
    if operation == "image":
        prompt = payload.get("prompt")
        return _clip(prompt) if isinstance(prompt, str) else ""
    messages = payload.get("messages" if operation == "chat" else "input")
    if isinstance(messages, list):
        # A shared system instruction and identical chat history are not
        # evidence that the latest user requests are alike.
        for message in reversed(messages[-64:]):
            if isinstance(message, dict) and message.get("role") == "user":
                return _parts(message.get("content"))
    return _parts(messages) if operation == "responses" else ""


def vectorize(text: str, salt: bytes) -> int:
    text = re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", _clip(text)).casefold())[:MAX_TEXT]
    if not text:
        return 0
    # Ignore changing sequence numbers in sufficiently descriptive templates.
    # Keep short, numeric-only inputs distinct.
    if sum(c.isalpha() for c in text) >= 2:
        text = re.sub(r"\d+", "#", text)
    bits = bytearray(VECTOR_BITS // 8)
    for pos, char in enumerate(text):
        # Longer shingles for Latin text avoid matching on the alphabet alone.
        width = 2 if char.isascii() else 1
        for n in (width, width + 1):
            token = text[pos:pos + n]
            feature = hash((salt, n, token)) % VECTOR_BITS
            bits[feature >> 3] |= 1 << (feature & 7)
    return int.from_bytes(bits, "little")


@dataclass(frozen=True, slots=True)
class Feature:
    kind: str
    vector: int = field(repr=False)
    weight: int
    received: float


@dataclass(frozen=True, slots=True)
class Sample:
    request_id: str
    epoch: int
    key: tuple[str, int, str]
    feature: Feature


Bucket = tuple[str, str, str]
Batch = dict[Bucket, list[Sample]]


class PromptWindow:
    """The HTTP thread offers features, the single scanner owns history.

    A batch is only promoted into history after its SQLite cursor commits.
    Failed scans can retry without counting any input twice.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self._salt = secrets.token_bytes(16)
        self._lock = threading.Lock()
        self._pending: OrderedDict[str, Feature] = OrderedDict()
        self._history: dict[Bucket, deque[Sample]] = {}
        self._order: OrderedDict[str, tuple[float, Bucket]] = OrderedDict()
        self.failures = 0
        self.evictions = 0

    def capture(self, request_id: str, operation: str, payload: dict) -> None:
        """Only called on success, including completion of an SSE stream."""
        try:
            vector = vectorize(user_text(operation, payload), self._salt)
            if vector and request_id:
                kind = "text" if operation in ("chat", "responses") else operation
                with self._lock:
                    self._pending[request_id] = Feature(kind, vector, vector.bit_count(), time.monotonic())
                    if len(self._pending) > MAX_PENDING:
                        self._pending.popitem(last=False)
                        self.evictions += 1
        except Exception:
            # Never log input or exceptions containing customer text. Surface
            # the gap in the operator summary without affecting model results.
            self.failures += 1

    def _evict(self) -> None:
        _, (_, bucket) = self._order.popitem(last=False)
        history = self._history[bucket]
        history.popleft()
        if not history:
            del self._history[bucket]

    def expire(self) -> None:
        cutoff = time.monotonic() - self.settings.key_risk_similar_minutes * 60
        with self._lock:
            while self._pending and next(iter(self._pending.values())).received <= cutoff:
                self._pending.popitem(last=False)
        while self._order and next(iter(self._order.values()))[0] <= cutoff:
            self._evict()

    def commit(self, batch: Batch) -> None:
        now = time.monotonic()
        with self._lock:
            for bucket, entries in batch.items():
                for entry in entries:
                    self._pending.pop(entry.request_id, None)
                    # The next call can only use this many predecessors.
                    # One busy customer must not fill the global cache with
                    # samples that will never be compared again.
                    history = self._history.get(bucket)
                    if history and len(history) >= MAX_COMPARED - 1:
                        del self._order[history.popleft().request_id]
                    if len(self._order) >= MAX_RECENT:
                        self._evict()
                        self.evictions += 1
                    self._history.setdefault(bucket, deque()).append(entry)
                    self._order[entry.request_id] = now, bucket

    def match(self, event, batch: Batch) -> dict | None:
        if not event["success"] or not 200 <= event["status_code"] < 300 or event["method"] != "POST":
            return None
        with self._lock:
            feature = self._pending.get(event["request_id"])
        if not feature:
            return None
        key = event["api_key_id"], event["key_generation"], event["key_prefix"]
        current = Sample(event["request_id"], event["epoch"], key, feature)
        bucket = event["project_name"], event["subject"], feature.kind
        staged = batch.setdefault(bucket, [])
        cutoff = current.epoch - self.settings.key_risk_similar_minutes * 60
        candidates = chain(reversed(staged), reversed(self._history.get(bucket, ())))
        threshold = self.settings.key_risk_similar_percent
        contributors = Counter({key: 1})
        generations = {key[0]: key[1]}
        compared = 1
        matches = []
        for old in islice(candidates, MAX_COMPARED - 1):
            if not cutoff < old.epoch <= current.epoch:
                continue
            if generations.setdefault(old.key[0], old.key[1]) != old.key[1]:
                continue
            compared += 1
            common = (old.feature.vector & feature.vector).bit_count()
            norm = old.feature.weight * feature.weight
            # Binary cosine. Compare squared integers to make equality exact.
            if common * common * 10_000 >= threshold * threshold * norm:
                matches.append(100 * common / math.sqrt(norm))
                contributors[old.key] += 1
        staged.append(current)
        if len(matches) + 1 < self.settings.key_risk_similar_calls:
            return None
        return {
            "kind": feature.kind, "samples": len(matches) + 1, "compared": compared,
            "minSamples": self.settings.key_risk_similar_calls, "minPercent": threshold,
            "meanPercent": round(sum(matches) / len(matches), 1),
            "windowMinutes": self.settings.key_risk_similar_minutes, "windowStart": cutoff + 1,
            "keyCount": len(contributors), "contributors": [
                {"keyId": k[0], "generation": k[1], "prefix": k[2], "samples": count}
                for k, count in contributors.most_common(8)
            ],
        }
