"""Known supplier token counts, without inventing missing totals or details."""
import math
from typing import Any


def token_count(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and (not math.isfinite(value) or not value.is_integer()):
        return None
    return int(value) if 0 <= value <= 2**63 - 1 else None


_TOKEN_FIELDS = (
    "prompt_tokens", "completion_tokens", "input_tokens", "output_tokens", "total_tokens",
    "cached_input_tokens", "prompt_cache_hit_tokens", "prompt_cache_miss_tokens",
)
_TOKEN_DETAILS = ("prompt_tokens_details", "completion_tokens_details", "input_tokens_details", "output_tokens_details")
_MEDIA_TOKENS = ("audio_tokens", "text_tokens", "image_tokens", "video_tokens")


def _counts(source: dict[str, Any], fields: tuple[str, ...]) -> dict[str, int]:
    return {key: count for key in fields if (count := token_count(source.get(key))) is not None}


def reported_tokens(*snapshots: Any) -> dict[str, Any]:
    """Keep each field's last reported count. Never sum cumulative stream snapshots."""
    result: dict[str, Any] = {}
    for usage in snapshots:
        if not isinstance(usage, dict):
            continue
        result.update(_counts(usage, _TOKEN_FIELDS))
        for name in _TOKEN_DETAILS:
            details = usage.get(name)
            if not isinstance(details, dict):
                continue
            counts = _counts(details, ("cached_tokens", "reasoning_tokens", *_MEDIA_TOKENS))
            if counts:
                result.setdefault(name, {}).update(counts)
            cached = details.get("cached_tokens_details")
            if isinstance(cached, dict) and (split := _counts(cached, _MEDIA_TOKENS)):
                result.setdefault(name, {}).setdefault("cached_tokens_details", {}).update(split)
    return result


def token_counts(usage: dict[str, Any]) -> tuple[int | None, int | None, int | None]:
    """Map protocol aliases to the three ledger columns and binary audio headers."""
    incoming = token_count(usage.get("prompt_tokens"))
    outgoing = token_count(usage.get("completion_tokens"))
    return (
        incoming if incoming is not None else token_count(usage.get("input_tokens")),
        outgoing if outgoing is not None else token_count(usage.get("output_tokens")),
        token_count(usage.get("total_tokens")),
    )


def token_summary(input_tokens: Any, output_tokens: Any, total_tokens: Any) -> tuple[int | None, bool]:
    incoming, outgoing, total = map(token_count, (input_tokens, output_tokens, total_tokens))
    if total is not None:
        return total, True
    if incoming is None and outgoing is None:
        return None, False
    return (incoming or 0) + (outgoing or 0), incoming is not None and outgoing is not None


# SQL equivalents for aggregation over historical rows, without changing the
# original NULL fields, frozen bills, or re-reading large response JSON blobs.
_TOTAL = "(typeof(total_tokens)='integer' AND total_tokens>=0)"
_INPUT = "(typeof(input_tokens)='integer' AND input_tokens>=0)"
_OUTPUT = "(typeof(output_tokens)='integer' AND output_tokens>=0)"
KNOWN_TOKENS_SQL = f"""CASE WHEN {_TOTAL} THEN total_tokens
    WHEN {_INPUT} OR {_OUTPUT} THEN
        (CASE WHEN {_INPUT} THEN input_tokens ELSE 0 END) +
        (CASE WHEN {_OUTPUT} THEN output_tokens ELSE 0 END)
    ELSE NULL END"""
COMPLETE_TOKENS_SQL = f"({_TOTAL} OR ({_INPUT} AND {_OUTPUT}))"
