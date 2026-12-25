"""Explicit, versioned platform meter coverage for the built-in catalog."""

from dataclasses import dataclass
from typing import Any

from . import deepseek_flash, linkcredit
from .platform_tokenizer import TOKENIZER_VERSION
from .maxmodel_catalog import MAXMODEL_MODEL_CATALOG


@dataclass(frozen=True)
class MeterRule:
    alias: str
    operation: str
    meter_version: str
    tokenizer_version: str | None
    media_method: str | None
    permitted_metrics: frozenset[str]
    required_sales_metrics: frozenset[str]


_FLASH = (deepseek_flash.COMPAT_ALIAS, *deepseek_flash.RELEASE_DATES)
_TEXT = (
    "coze-2.2-turbo",
    *_FLASH, "deepseek-v4-pro", "glm-5.2", "doubao-seed-2.1-pro", "doubao-seed-2.1-turbo",
    "doubao-seed-2.0-pro", "doubao-seed-2.0-lite", "doubao-seed-2.0-mini", "doubao-seed-evolving",
    "doubao-seed-character",
)
_TEXT_WITH_IMAGES = frozenset({
    "coze-2.2-turbo",
    *_FLASH, "doubao-seed-2.1-pro", "doubao-seed-2.1-turbo", "doubao-seed-2.0-pro",
    "doubao-seed-2.0-lite", "doubao-seed-2.0-mini", "doubao-seed-evolving",
})
_IMAGE = (
    "doubao-seedream-5.5", "doubao-seedream-5.0-flash", "doubao-seedream-5.0-pro",
    "doubao-seedream-4.0", "dola-seedream-5.0-pro", "dola-seedream-5.0-flash", "dola-seedream-5.0-lite",
    "gpt-image-2", "gpt-image-2.5-flare", "gpt-image-2.5-sunburst",
    "vega-image-1.0-lite", "vega-image-1.0-flash", "vega-image-1.0-pro",
)
_VIDEO = (
    "doubao-seedance-2.6", "doubao-seedance-2.6-flash", "doubao-seedance-2.5-flash",
    "doubao-seedance-2.5", "doubao-seedance-2.0", "doubao-seedance-2.0-fast", "doubao-seedance-2.0-mini",
    "dreamina-seedance-2.5",
    "dreamina-seedance-2.0", "dreamina-seedance-2.0-fast", "dreamina-seedance-2.0-mini",
    "wan3.0-video", "minimax-h3", "vega-1.0-lite",
)


def _rule(alias: str, operation: str, version: str, media: str | None,
          permitted: tuple[str, ...], required: tuple[str, ...], *, tokenizer: bool = True) -> MeterRule:
    return MeterRule(alias, operation, version, TOKENIZER_VERSION if tokenizer else None, media,
                     frozenset(permitted), frozenset(required))


RULES: dict[tuple[str, str], MeterRule] = {}
for _alias in _TEXT:
    for _operation in ("chat", "responses"):
        _vision = _alias in _TEXT_WITH_IMAGES
        RULES[_alias, _operation] = _rule(
            _alias, _operation, "text-v2", "image-items-v1" if _vision else None,
            ("input_tokens", "output_tokens", "image") if _vision else ("input_tokens", "output_tokens"),
            ("input_tokens", "output_tokens"),
        )
RULES["doubao-seed-translation", "responses"] = _rule(
    "doubao-seed-translation", "responses", "text-v2", None,
    ("input_tokens", "output_tokens"), ("input_tokens", "output_tokens"),
)
for _alias in _IMAGE:
    for _operation in (("image", "image_task") if _alias.startswith("vega-image-") else ("image",)):
        RULES[_alias, _operation] = _rule(_alias, _operation, "image-v1", "image-items-v1",
                                          ("input_tokens", "image"), ("image",))
for _alias in _VIDEO:
    RULES[_alias, "video"] = _rule(_alias, "video", "video-v1", "local-duration-v1",
                                    ("input_tokens", "image", "video_second", "audio_second"), ("video_second",))
RULES["doubao-embedding-vision", "embeddings"] = _rule(
    "doubao-embedding-vision", "embeddings", "embedding-v1", None,
    ("input_tokens",), ("input_tokens",),
)
RULES["doubao-embedding-vision", "embeddings_multimodal"] = _rule(
    "doubao-embedding-vision", "embeddings_multimodal", "embedding-v1", "image-and-duration-v1",
    ("input_tokens", "image", "video_second"), ("input_tokens",),
)
RULES["doubao-seed-tts-2.0", "tts"] = _rule(
    "doubao-seed-tts-2.0", "tts", "tts-v1", "unicode-characters-v1", ("characters",), ("characters",))
RULES["doubao-seedasr-2.0", "transcription"] = _rule(
    "doubao-seedasr-2.0", "transcription", "asr-v1", "local-duration-v1", ("audio_second",), ("audio_second",), tokenizer=False)
RULES["doubao-seed-audio-1.5", "audio_generation"] = _rule(
    "doubao-seed-audio-1.5", "audio_generation", "audio-v1", "local-duration-v1",
    ("input_tokens", "audio_second"), ("audio_second",))
RULES["doubao-seed-audio-1.0", "audio_generation"] = _rule(
    "doubao-seed-audio-1.0", "audio_generation", "audio-v1", "local-duration-v1",
    ("input_tokens", "audio_second"), ("audio_second",))


for _alias, _, _, _modality, _, _, _capabilities in MAXMODEL_MODEL_CATALOG:
    if _modality == "text":
        for _operation in ("chat", "responses"):
            if not _capabilities.get(_operation) or (_alias, _operation) in RULES:
                continue
            _vision = bool(_capabilities.get("imageInput"))
            RULES[_alias, _operation] = _rule(
                _alias, _operation, "text-v2", "image-items-v1" if _vision else None,
                ("input_tokens", "output_tokens", "image") if _vision else ("input_tokens", "output_tokens"),
                ("input_tokens", "output_tokens"),
            )
    elif _modality == "image" and (_alias, "image") not in RULES:
        RULES[_alias, "image"] = _rule(
            _alias, "image", "image-v1", "image-items-v1", ("input_tokens", "image"), ("image",)
        )
    elif _modality == "video" and (_alias, "video") not in RULES:
        RULES[_alias, "video"] = _rule(
            _alias, "video", "video-v1", "local-duration-v1",
            ("input_tokens", "image", "video_second", "audio_second"), ("video_second",),
        )
    elif _modality == "embedding" and (_alias, "embeddings") not in RULES:
        RULES[_alias, "embeddings"] = _rule(
            _alias, "embeddings", "embedding-v1", None, ("input_tokens",), ("input_tokens",)
        )
    elif _modality == "audio" and _capabilities.get("speech") and (_alias, "tts") not in RULES:
        RULES[_alias, "tts"] = _rule(
            _alias, "tts", "tts-v1", "unicode-characters-v1", ("characters",), ("characters",)
        )
    elif _modality == "audio" and _capabilities.get("transcriptions") and (_alias, "transcription") not in RULES:
        RULES[_alias, "transcription"] = _rule(
            _alias, "transcription", "asr-v1", "local-duration-v1",
            ("audio_second",), ("audio_second",), tokenizer=False,
        )


for _alias in linkcredit.ENGINES:
    if (_alias, "chat") not in RULES:
        RULES[_alias, "chat"] = _rule(
            _alias, "chat", "text-v2", None,
            ("input_tokens", "output_tokens"), ("input_tokens", "output_tokens"),
        )


def get_meter_rule(alias: str, operation: str) -> MeterRule | None:
    return RULES.get((alias, operation))


def meter_rule_ready(alias: str, operation: str, sales_rules: list[dict[str, Any]], *,
                     required_dimensions: frozenset[tuple[str, str]],
                     available_algorithms: frozenset[str]) -> bool:
    """Reject unknown operations, incomplete algorithms, and missing prices."""
    rule = get_meter_rule(alias, operation)
    if rule is None or not rule.meter_version or not isinstance(sales_rules, list) or not sales_rules:
        return False
    if "input_tokens" in rule.permitted_metrics and not rule.tokenizer_version:
        return False
    if rule.permitted_metrics & {"image", "video_second", "audio_second", "characters"} and not rule.media_method:
        return False
    if rule.tokenizer_version and rule.tokenizer_version not in available_algorithms:
        return False
    if rule.media_method and rule.media_method not in available_algorithms:
        return False
    found: set[str] = set()
    found_dimensions: set[tuple[str, str]] = set()
    for price in sales_rules:
        if not isinstance(price, dict):
            return False
        metric = price.get("metric")
        dimension = price.get("dimension", "")
        amount = price.get("unit_price_micros")
        size = price.get("unit_size")
        if (not isinstance(metric, str) or metric not in rule.permitted_metrics or not isinstance(dimension, str)
                or (metric, dimension) in found_dimensions or isinstance(amount, bool) or not isinstance(amount, int)
                or amount < 0 or isinstance(size, bool) or not isinstance(size, int) or size <= 0):
            return False
        found.add(metric)
        found_dimensions.add((metric, dimension))
    return (rule.required_sales_metrics <= found and bool(required_dimensions)
            and required_dimensions <= found_dimensions)
