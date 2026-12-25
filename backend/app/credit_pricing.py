"""Risk quotes and immutable procurement prices, independent of customer sales."""

from __future__ import annotations

import json
from decimal import Decimal, ROUND_CEILING
from typing import Any

from . import seedream
from .billing import BillingManager, yuan_to_micros
from .official_rates import OFFICIAL_VOLCENGINE_RATES, SEEDANCE_VERSION, seedance_rate_version

# Rounded-up planning envelopes, not provider measurements. Ark's published
# 16:9 examples are about 10k, 21.6k, 48.6k and 194.4k tokens/s. Allow for
# different aspect ratios, rounding and an extra second. A real overrun is
# recorded in full and raises an incident. Operators can override per model.
VIDEO_TOKEN_BUDGET = {"480p": 15_000, "720p": 32_000, "1080p": 72_000, "4k": 288_000}
ARK_MEDIA = frozenset({
    "doubao-seedance-2.0", "doubao-seedance-2.0-fast", "doubao-seedance-2.0-mini",
    "doubao-seedance-2.5", "doubao-seedance-2.5-flash", "doubao-seedance-2.6", "doubao-seedance-2.6-flash",
    "doubao-seedream-4.0", *seedream.MODELS,
})
UNITS = {
    "text": ("tokens", "request"), "embedding": ("input_tokens", "request"),
    "image": ("image", "tokens", "request"), "video": ("video_second", "output_tokens", "request"),
    "audio": ("audio_second", "characters", "tokens", "request"),
}


def _ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def _charge(quantity: int | Decimal, price: int, unit: int = 1, bps: int = 10_000) -> int:
    return _ceil(Decimal(quantity) * price * bps / (unit * 10_000))


def _outputs(payload: dict, reference_count: int) -> int:
    if payload.get("layer_decomposition"):
        return seedream.max_outputs(payload)
    count = payload.get("n", 1)
    if type(count) is not int or not 1 <= count <= 15:
        return 15
    if count > 1 or payload.get("sequential_image_generation") != "auto":
        return count
    options = payload.get("sequential_image_generation_options", {})
    maximum = options.get("max_images", 15 - reference_count) if isinstance(options, dict) else None
    return maximum if type(maximum) is int and 1 <= maximum <= 15 else 15


def _inline_options(payload: dict) -> bool:
    raw = payload.get("metadata")
    content = raw.get("content") if isinstance(raw, dict) else payload.get("content")
    return "--" in str(payload.get("prompt", "")) or (isinstance(content, list) and any(
        isinstance(item, dict) and "--" in str(item.get("text", "")) for item in content
    ))


def quote(account, alias: str, operation: str, payload: dict, metadata: dict,
          provider: str | None) -> tuple[int, dict] | None:
    """No implicit zero pricing. Never retain prompts, media or credentials."""
    rule = json.loads(account["rules_json"]).get(alias)
    if rule is not None:
        # A negotiated card applies to all routes for the alias. Its ceiling
        # covers a whole request including all outputs, not one returned item.
        price = yuan_to_micros(rule["unitPriceYuan"])
        unit = rule["unit"]
        reserve = yuan_to_micros(rule["reserveYuan"])
        if unit == "image":
            reserve = max(reserve, price * _outputs(payload, metadata.get("inputImageCount", 0)))
        if unit == "video_second":
            duration = None if _inline_options(payload) else metadata.get("requestedDuration")
            seconds = duration or metadata.get("durationMax")
            if seconds:
                reserve = max(reserve, price * _ceil(Decimal(str(seconds))))
        return reserve, {"unit": unit, "price": price,
                         "inputPrice": yuan_to_micros(rule.get("inputPriceYuan") or "0")}
    if alias not in ARK_MEDIA or provider != "volcengine_ark":
        return None
    bps = account["cost_bps"]
    rates = {dimension: int(price * 1_000_000)
             for _, dimension, _, price in OFFICIAL_VOLCENGINE_RATES[alias]}
    if operation == "image" and alias.startswith("doubao-seedream-"):
        refs = metadata["inputImageCount"]
        out = _outputs(payload, refs)
        extra = max(refs - 1, 0) * rates.get("input:after_first", 0)
        extra += refs * rates.get("input", 0)
        # Reserve the expensive bucket until the actual result can be classified.
        maximum = max(rates.values()) * out + extra
        return _charge(maximum, 1, bps=bps), {
            "rates": rates, "bps": bps, "version": seedream.VERSION if alias in seedream.MODELS else SEEDANCE_VERSION, "unit": "ark_image",
            "imageAlias": alias, "layers": bool(payload.get("layer_decomposition")), "extra": extra,
            "size": BillingManager._image_pixel_bucket(metadata.get("requestedSize")),
        }
    if operation != "video" or not alias.startswith("doubao-seedance-"):
        return None
    variant = "video" if metadata.get("containsVideoInput") else "no_video"
    prices = {dim.split(":")[0]: price for dim, price in rates.items() if dim.endswith(":" + variant)}
    maximum = metadata.get("durationMax") or (15 if alias.startswith("doubao-seedance-2.0") else 30)
    duration = metadata.get("requestedDuration") or maximum
    resolution = metadata.get("resolution")
    # Also cover legacy inline options and adaptive/smart durations. Video
    # references (including inherited Draft inputs) may add a full input clip.
    inline = _inline_options(payload)
    if inline:
        duration = maximum
    choices = [resolution] if not inline and resolution in prices else prices.keys()
    seconds = _ceil(Decimal(str(duration))) + 1 + (maximum if variant == "video" else 0)
    maximum_cost = max(_charge(VIDEO_TOKEN_BUDGET[res] * seconds, prices[res], 1_000_000, bps)
                       for res in choices)
    return maximum_cost, {"unit": "ark_video", "resolution": resolution if not inline else None,
                          "rates": prices, "bps": bps, "version": seedance_rate_version(alias)}


def measured_cost(snapshot: dict, usage: Any, metadata: dict) -> int | None:
    """Only consume original supplier fields from a successful inference_usage."""
    unit = snapshot["unit"]
    if unit == "ark_video":
        tokens = usage["output_tokens"]
        resolution = str(metadata.get("resolution") or snapshot["resolution"]).lower()
        price = snapshot["rates"].get(resolution)
        if price is None and len(set(snapshot["rates"].values())) == 1 and not metadata.get("resolution"):
            price = next(iter(snapshot["rates"].values()))
        if not tokens or price is None:
            return None
        return _charge(tokens, price, 1_000_000, snapshot["bps"])
    if unit == "ark_image":
        images = usage["generated_images"]
        if not images:
            return None
        rates = snapshot["rates"]
        if "" in rates:
            return _charge(images, rates[""], bps=snapshot["bps"])
        output = (metadata.get("response") or {}).get("data") or []
        if snapshot.get("imageAlias") == seedream.V55 or snapshot.get("layers"):
            tiers = seedream.buckets(snapshot["imageAlias"], snapshot["layers"], output, images)
            if not tiers or not tiers.keys() <= rates.keys():
                return None
            return _charge(sum(rates[dim] * n for dim, n in tiers.items()) + snapshot["extra"], 1, bps=snapshot["bps"])
        sizes = [BillingManager._image_pixel_bucket(item.get("size")) or snapshot["size"]
                 for item in output if isinstance(item, dict) and not item.get("error")]
        if len(sizes) != images or any(size not in rates for size in sizes):
            return None
        return _charge(sum(rates[size] for size in sizes) + snapshot["extra"], 1, bps=snapshot["bps"])
    if unit == "request":
        return snapshot["price"]
    if unit == "tokens":
        if usage["input_tokens"] is None or usage["output_tokens"] is None:
            return None
        return (_charge(usage["input_tokens"], snapshot["inputPrice"], 1_000_000)
                + _charge(usage["output_tokens"], snapshot["price"], 1_000_000))
    field = {"image": "generated_images", "video_second": "video_seconds", "characters": "input_characters",
             "audio_second": "audio_seconds", "input_tokens": "input_tokens", "output_tokens": "output_tokens"}[unit]
    value = usage[field]
    if value is None:
        return None
    quantity = Decimal(str(value))
    if not quantity.is_finite() or quantity <= 0:
        return None
    return _charge(quantity, snapshot["price"], 1_000_000 if unit.endswith("_tokens") else 1)
