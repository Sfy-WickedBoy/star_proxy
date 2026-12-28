from __future__ import annotations

import re
from threading import Lock
from time import monotonic
from typing import Any

from . import seedream
from .billing import BillingManager
from .deepseek_flash import release_info
from .provider_relay import ProviderRelay


_PUBLIC_BOOLEAN_CAPABILITIES = (
    "chat",
    "responses",
    "stream",
    "vision",
    "imageInput",
    "reasoning",
    "imageGeneration",
    "generations",
    "asyncTasks",
    "cancelSupported",
    "videoGeneration",
    "embeddings",
    "multimodal",
    "speech",
    "transcriptions",
    "outputFormat",
)
_PUBLIC_INTEGER_CAPABILITIES = ("maxInputImages", "maxInputImageBytes", "maxN")
_PUBLIC_PRICE_METRICS = {
    "input_tokens": "Token",
    "cached_input_tokens": "Token",
    "output_tokens": "Token",
    "image": "张",
    "video_second": "秒",
    "characters": "字符",
    "audio_second": "秒",
}
_IMAGE_DIMENSIONED_USAGE_MODELS = frozenset({
    "dola-seedream-5.0-pro",
    "doubao-seedream-5.0-pro",
})
_PUBLIC_DIMENSION = re.compile(
    r"(?:(?:domestic|international):)?(?:text|image|input|output|input:after_(?:first|three|five)"
    r"|output:(?:le|gt|mid|layer_le|layer_gt)\d+|tokens:\d+-\d+|(?:output:)?\d+[pk](?::(?:no_video|video))?)"
    r"|domestic|international|output:(?:standard|video|separation|dubbing)"
)
_REFERENCE_SOURCE = re.compile(
    r"system:(?:volcengine|byteplus|modeltop|vega|vega-image-vl):\d{4}-\d{2}-\d{2}"
)


def _reference_prices(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Show a single dated snapshot. Never combine different source cards or expose their IDs."""
    snapshots = [
        row for row in rows
        if _REFERENCE_SOURCE.fullmatch(row["source"])
        and re.fullmatch(r"\d{4}-\d{2}", row["sourceMonth"])
    ]
    if not snapshots:
        return []
    month, source = max((row["sourceMonth"], row["source"]) for row in snapshots)
    result = []
    for row in snapshots:
        if (row["sourceMonth"], row["source"]) != (month, source):
            continue
        dimension = row["dimension"].removeprefix("modeltop:")
        metric = row["metric"]
        if (
            metric not in _PUBLIC_PRICE_METRICS
            or (dimension and not _PUBLIC_DIMENSION.fullmatch(dimension))
            or row["unitSize"] <= 0
            or not re.fullmatch(r"\d+(?:\.\d+)?", row["unitPriceYuan"])
        ):
            continue
        result.append({
            "metric": metric,
            "dimension": dimension or None,
            "unitSize": row["unitSize"],
            "unit": _PUBLIC_PRICE_METRICS[metric],
            "unitPriceYuan": row["unitPriceYuan"],
            "sourceMonth": month,
        })
    return result


def _specifications(model: dict[str, Any]) -> dict[str, Any]:
    """Catalog specifications are separate from ToC request limits and callable modes."""
    caps = model.get("capabilities")
    if not isinstance(caps, dict):
        return {}
    specs: dict[str, Any] = {}
    for key in ("vision", "reasoning", "audioGenerations", "generateAudio", "draftToFinal",
                "smartDuration", "asyncTasks", "sequentialImages"):
        if caps.get(key) is True:
            specs[key] = True
    for key in ("durationMin", "durationMax", "maxDuration", "maxContent", "maxPromptCharacters",
                "maxImages", "maxVideos", "maxAudios", "maxN", "maxInputImageBytes"):
        value = caps.get(key)
        if type(value) is int and value > 0:
            specs[key] = value
    if caps.get("imageInput") is True:
        specs["imageInput"] = True
        count = caps.get("maxInputImages")
        if type(count) is int and count > 0:
            specs["maxInputImages"] = count
    if model.get("modality") == "video":
        inputs = [key for key in ("text", "image", "video", "audio") if caps.get(key) is True]
        if inputs:
            specs["inputTypes"] = inputs
    for key, pattern in (
        ("resolutions", r"\d{1,4}[pPkK]"),
        ("sizes", r"\d(?:\.\d)?K|\d{2,5}x\d{2,5}"),
        ("formats", r"mp3|pcm|ogg_opus|wav|opus|flac|aac"),
        ("outputFormats", r"mp4|mov|png|jpeg|webp"),
        ("qualityLevels", r"auto|low|medium|high"),
        ("inputTypes", r"text|image|video|audio"),
    ):
        values = caps.get(key)
        if isinstance(values, list):
            safe = [v for v in values if isinstance(v, str) and re.fullmatch(pattern, v)]
            if safe:
                specs[key] = safe
    dimensions = caps.get("dimensions")
    if isinstance(dimensions, list):
        valid = [value for value in dimensions if type(value) is int and value > 0]
        if valid:
            specs["dimensions"] = valid
    return specs


def public_capabilities(model: dict[str, Any]) -> dict[str, Any]:
    source = model.get("capabilities")
    if not isinstance(source, dict):
        return {}

    result: dict[str, Any] = {}
    for key in _PUBLIC_BOOLEAN_CAPABILITIES:
        value = source.get(key)
        if isinstance(value, bool):
            result[key] = value
    for key in _PUBLIC_INTEGER_CAPABILITIES:
        value = source.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            result[key] = value
    # The provider relay's public availability check only emits video models
    # after confirming a callable async video route; the raw model capability
    # key is named `video` in the internal catalog.
    if model.get("modality") == "video" and source.get("video") is True:
        result["videoGeneration"] = True
        result["asyncTasks"] = True
    return result


def _public_prices(rate: dict[str, Any]) -> list[dict[str, Any]]:
    raw_prices = rate.get("prices")
    if not isinstance(raw_prices, list):
        return []

    result = []
    for rule in raw_prices:
        if not isinstance(rule, dict):
            continue
        metric = rule.get("metric")
        dimension = rule.get("dimension")
        unit_size = rule.get("unit_size")
        list_price = rule.get("list_price_yuan")
        effective_price = rule.get("effective_price_yuan")
        if (
            metric not in _PUBLIC_PRICE_METRICS
            or not isinstance(unit_size, int)
            or isinstance(unit_size, bool)
            or unit_size <= 0
            or not isinstance(list_price, str)
            or not isinstance(effective_price, str)
            or (dimension is not None and not isinstance(dimension, str))
        ):
            continue
        result.append({
            "metric": metric,
            "dimension": dimension,
            "unitSize": unit_size,
            "unit": _PUBLIC_PRICE_METRICS[metric],
            "listPriceYuan": list_price,
            "effectivePriceYuan": effective_price,
        })
    return result


def _video_resolutions(model: dict[str, Any], prices: list[dict[str, Any]]) -> set[str]:
    raw_capabilities = model.get("capabilities")
    raw_capabilities = raw_capabilities if isinstance(raw_capabilities, dict) else {}
    resolutions = raw_capabilities.get("resolutions")
    dimensions = {str(price.get("dimension") or "").lower() for price in prices}
    priced_resolutions = {
        dimension for dimension in dimensions
        if dimension.endswith("p") and dimension[:-1].isdigit() and int(dimension[:-1]) <= 720
    }
    return {
        str(value).strip().lower() for value in resolutions
        if isinstance(value, str)
        and value.strip().lower().endswith("p")
        and value.strip().lower()[:-1].isdigit()
        and int(value.strip().lower()[:-1]) <= 720
        and ("" in dimensions or value.strip().lower() in priced_resolutions)
    } if isinstance(resolutions, list) else set()


def _safe_callable_capabilities(
    model: dict[str, Any],
    capabilities: dict[str, Any],
    prices: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Keep only modes with priced usage metrics and a bounded request profile."""
    modality = model.get("modality")
    metrics = {price["metric"] for price in prices}
    if modality == "text":
        if not {"input_tokens", "output_tokens"}.issubset(metrics):
            return None
        if metrics - {"input_tokens", "cached_input_tokens", "output_tokens"}:
            return None
        rate_dimensions: dict[str, set[str]] = {}
        for price in prices:
            rate_dimensions.setdefault(price["metric"], set()).add(str(price.get("dimension") or ""))
        known_text_dimensions = {"", "tokens:0-32000", "tokens:32001-128000"}
        for metric in metrics:
            dimensions = rate_dimensions.get(metric, set())
            if dimensions - known_text_dimensions:
                return None
            if "" not in dimensions and not {
                "tokens:0-32000", "tokens:32001-128000",
            }.issubset(dimensions):
                return None
        result = {
            key: capabilities[key]
            for key in ("chat", "responses")
            if capabilities.get(key) is True
        }
        if not result:
            return None
        if capabilities.get("stream") is True:
            result["stream"] = True
        return result
    if modality == "image":
        if metrics != {"image"} or not (capabilities.get("generations") or capabilities.get("imageGeneration")):
            return None
        dimensions = {str(price.get("dimension") or "").lower() for price in prices}
        if model.get("id") == seedream.V55:
            if dimensions not in ({""}, set(seedream.PRICES[seedream.V55])):
                return None
        elif dimensions - {"", "output:le2610000", "output:gt2610000", "input:after_first"}:
            return None
        if not ("" in dimensions or "output:le2610000" in dimensions):
            return None
        if dimensions - {""} and model.get("id") != seedream.V55 and str(model.get("id") or "") not in _IMAGE_DIMENSIONED_USAGE_MODELS:
            # The billing ledger only records output-size/input-image dimensions
            # for these image adapters; hide other dimensioned rates rather than
            # accepting calls that could never be safely settled.
            return None
        result = {
            key: capabilities[key]
            for key in ("generations", "imageGeneration", "imageInput", "maxInputImages", "maxInputImageBytes", "outputFormat")
            if key in capabilities
        }
        if "maxN" in capabilities:
            result["maxN"] = min(4, int(capabilities["maxN"]))
        if "maxInputImages" in result:
            result["maxInputImages"] = min(4, int(result["maxInputImages"]))
        return result
    if modality == "video":
        if metrics != {"video_second"} or not (capabilities.get("videoGeneration") or capabilities.get("asyncTasks")):
            return None
        dimensions = {str(price.get("dimension") or "").lower() for price in prices}
        priced_resolutions = {
            dimension for dimension in dimensions
            if dimension.endswith("p") and dimension[:-1].isdigit() and int(dimension[:-1]) <= 720
        }
        if not ("" in dimensions or priced_resolutions):
            return None
        if not _video_resolutions(model, prices):
            return None
        raw_capabilities = model.get("capabilities")
        raw_capabilities = raw_capabilities if isinstance(raw_capabilities, dict) else {}
        try:
            duration_min = int(raw_capabilities.get("durationMin", 1))
            duration_max = int(raw_capabilities.get("durationMax"))
        except (TypeError, ValueError):
            return None
        if duration_min < 1 or duration_min > 10 or duration_max < duration_min:
            return None
        return {
            key: capabilities[key]
            for key in ("videoGeneration", "asyncTasks", "cancelSupported")
            if key in capabilities
        }
    # Embedding and audio lack a finite ToC reservation profile today.
    return None


def _request_limits(model: dict[str, Any], prices: list[dict[str, Any]]) -> dict[str, Any]:
    modality = model.get("modality")
    if modality == "text":
        return {
            "maxRequestBytes": 65_536,
            "maxMessages": 32,
            "maxOutputTokens": 8_192,
            "maxReservationYuan": "10.000000",
        }
    if modality == "image":
        caps = model.get("capabilities") if isinstance(model.get("capabilities"), dict) else {}
        model_max = caps.get("maxN")
        maximum_images = min(4, model_max) if isinstance(model_max, int) and not isinstance(model_max, bool) and model_max > 0 else 1
        reference_max = caps.get("maxInputImages")
        maximum_references = 0
        if caps.get("imageInput") is True:
            maximum_references = (
                min(4, reference_max)
                if isinstance(reference_max, int) and not isinstance(reference_max, bool) and reference_max > 0
                else 1
            )
        return {
            "maxRequestBytes": 65_536,
            "maxImagesPerRequest": maximum_images,
            "maxOutputPixels": 2_610_000,
            "defaultImageSize": "1024x1024",
            "maxReferenceImages": maximum_references,
            "maxReservationYuan": "10.000000",
        }
    caps = model.get("capabilities") if isinstance(model.get("capabilities"), dict) else {}
    minimum = max(1, int(caps.get("durationMin") or 1))
    maximum = min(10, int(caps.get("durationMax") or 10))
    raw_resolutions = caps.get("resolutions")
    resolutions = sorted({
        str(value).strip().lower()
        for value in raw_resolutions
        if isinstance(value, str)
        and value.strip().lower().endswith("p")
        and value.strip().lower()[:-1].isdigit()
        and int(value.strip().lower()[:-1]) <= 720
    }) if isinstance(raw_resolutions, list) else []
    return {
        "maxRequestBytes": 65_536,
        "minDurationSeconds": minimum,
        "maxDurationSeconds": maximum,
        "maxResolution": "720p",
        "supportedResolutions": resolutions,
        "maxReservationYuan": "10.000000",
    }


def _public_catalog(models):
    return [model for model in models if model.get("modality") in {"text", "image", "embedding", "audio"}]


class TocModelCatalog:
    """Build the account-independent, public model catalog for one shared project."""

    def __init__(self, provider_relay: ProviderRelay, billing: BillingManager) -> None:
        self.provider_relay = provider_relay
        self.billing = billing
        self._guest_lock = Lock()
        self._guest_snapshot: dict[str, Any] | None = None
        self._guest_until = 0.0

    def guest_catalog(self) -> dict[str, Any]:
        # Build once per minute, regardless of the visitor's headers or session.
        with self._guest_lock:
            if self._guest_snapshot is None or self._guest_until <= monotonic():
                self._guest_snapshot = self.list_models(None)
                self._guest_until = monotonic() + 60
            return self._guest_snapshot

    def list_models(self, project_name: str | None, *, aliases: set[str] | None = None) -> dict[str, Any]:
        catalog = _public_catalog(self.provider_relay.catalog())
        if aliases is not None:
            catalog = [model for model in catalog if model["id"] in aliases]
        price_book = self.billing.public_rates(project_name, catalog, include_references=True, personal_wallet=True)
        rates_by_model = {
            str(rate.get("id")): rate
            for rate in price_book.get("data", [])
            if isinstance(rate, dict) and rate.get("id")
        }

        models = []
        for model in catalog:
            model_id = str(model.get("id") or "").strip()
            rate = rates_by_model.get(model_id)
            capabilities = public_capabilities(model)
            if not model_id:
                continue
            sales = _public_prices(rate) if rate and rate.get("configured") else []
            prices = sales
            if model.get("modality") == "image" and model_id != seedream.V55:
                prices = [
                    price for price in prices
                    if (price.get("dimension") or "") in {"", "output:le2610000", "input:after_first"}
                ]
            elif model.get("modality") == "video":
                callable_resolutions = _video_resolutions(model, prices)
                prices = [
                    price for price in prices
                    if not price.get("dimension")
                    or str(price["dimension"]).lower() in callable_resolutions
                ]
            callable_capabilities = _safe_callable_capabilities(model, capabilities, prices)
            # The ToC plaza is a platform catalog, not a reflection of the
            # shared project's current channel bindings. Only publish prices
            # and request limits when the configured rates support safe
            # metering; keep the model visible if they do not.
            has_safe_price_profile = callable_capabilities is not None
            if not has_safe_price_profile:
                prices = []
            request_model = model
            if has_safe_price_profile and model.get("modality") == "video":
                raw = dict(model)
                raw_capabilities = model.get("capabilities")
                raw["capabilities"] = dict(raw_capabilities) if isinstance(raw_capabilities, dict) else {}
                raw["capabilities"]["resolutions"] = sorted(_video_resolutions(model, prices))
                request_model = raw
            item = {
                "id": model_id,
                **release_info(model_id),
                "displayName": str(model.get("displayName") or model.get("display_name") or model_id),
                "manufacturer": model.get("manufacturer") if isinstance(model.get("manufacturer"), str) else None,
                "modality": model.get("modality"),
                "capabilities": callable_capabilities if has_safe_price_profile else capabilities,
                "prices": prices,
            }
            if has_safe_price_profile:
                item["requestLimits"] = _request_limits(request_model, prices)
            # The wallet reads only prices. Neither a partial sales card nor
            # a reference snapshot may enable reservations or POST examples.
            elif sales:
                display_sales = [
                    rule for rule in sales
                    if not rule["dimension"] or _PUBLIC_DIMENSION.fullmatch(rule["dimension"])
                ]
                if display_sales:
                    item["catalogSalesPrices"] = display_sales
            elif rate and not rate.get("configured"):
                references = _reference_prices(rate.get("reference_rates", []))
                if references:
                    item["referencePrices"] = references
            specs = _specifications(model)
            if specs:
                item["specifications"] = specs
            models.append(item)

        return {
            "month": price_book.get("month"),
            "currency": "CNY",
            "taxInclusive": False,
            "data": models,
        }

    def get_model(self, project_name: str | None, model_id: str) -> dict[str, Any] | None:
        normalized_id = str(model_id or "").strip()
        return next(
            (model for model in self.list_models(project_name, aliases={normalized_id})["data"]
             if model["id"] == normalized_id),
            None,
        )
