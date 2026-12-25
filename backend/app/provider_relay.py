from __future__ import annotations

import base64
import asyncio
import binascii
import hashlib
import json
import logging
import math
import mimetypes
import os
import random
import re
import sqlite3
import ssl
import tempfile
import time
import uuid
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import SimpleNamespace
from typing import Any, AsyncIterator, Awaitable, Callable
from urllib.parse import urlsplit
from weakref import WeakValueDictionary

import httpx
from cryptography.fernet import Fernet, InvalidToken

from . import seedream, ark_audio, ark_coze, ark_endpoints, deepseek_flash, linkcredit
from .config import Settings
from .credential_checks import open_bound_record
from .channel_health import ChannelHealth, classify_failure
from .database import Database
from .dynamic_weights import DynamicWeights
from .enterprise_credit import EnterpriseCredit, uncertain as credit_uncertain
from .errors import ApiError
from .model_rate_limit import check_account_risk
from .modeltop import MODELTOP_MODELS
from .platform_text_meter import ChatStreamMeter, ResponsesStreamMeter, TEXT_METER_VERSION, measure_text, normalized_input
from .platform_tokenizer import TOKENIZER_VERSION, count_segmented_tokens
from .platform_media_meter import (
    MediaMeasurementError,
    count_input_images,
    count_output_images,
    measure_base64_duration,
    measure_local_duration,
    measure_remote_duration,
    input_media_sources,
)
from .platform_media_fetch import MediaFetchError, _target, fetch_media
from .platform_media_proxy import PlatformMediaResources, allowed_output_hosts
from .platform_usage import platform_meter_is_active, record_platform_measurement
from .platform_responses import (
    media_usage,
    serialize_chat_completion,
    serialize_chat_chunk,
    serialize_image_generation,
    serialize_response,
    serialize_response_event,
)
from .security import ApiPrincipal
from .token_usage import reported_tokens, token_count, token_counts, token_summary
from .provider_capacity import ChannelCapacityCoordinator, ChannelCapacityLease, validate_capacity_limit
from . import vega
from . import vega_image
from . import seedance_draft
from .ark_video_safety import echoes_identifier, record_attribution, resolve_source
from .maxmodel_catalog import (
    MAXMODEL_MANUFACTURERS,
    MAXMODEL_MODELS,
    maxmodel_model_capabilities,
)
from .aliyun_bailian_catalog import (
    ALIYUN_BAILIAN_MODELS,
    aliyun_bailian_model,
    aliyun_bailian_model_supports_region,
)


PROVIDERS = {
    "openai",
    *linkcredit.BASE_URLS,
    "deepseek",
    "maxmodel",
    "modeltop",
    "volcengine_ark",
    "byteplus_modelark",
    "volcengine_speech",
    "aliyun_bailian",
    "minimax",
    "vega",
}
ARK_PROVIDERS = frozenset({"volcengine_ark", "byteplus_modelark", "modeltop"})
DEEPSEEK_MODELS = {deepseek_flash.COMPAT_ALIAS: "deepseek-flash", "deepseek-v4-pro": "deepseek-v4-pro"}
TOKENHUB_TEXT_MODELS = {alias: alias for alias in (deepseek_flash.COMPAT_ALIAS, "deepseek-v4-pro", "glm-5.2")}
TOKENHUB_SEEDREAM_MODELS = {
    "doubao-seedream-5.0-pro": "seedream-image-v5.0-pro",
    "dola-seedream-5.0-pro": "seedream-image-v5.0-pro",
    "dola-seedream-5.0-flash": "seedream-image-v5.0-flash",
}
TERMINAL_TASK_STATUSES = {"succeeded", "failed", "canceled"}
ACTIVE_TASK_STATUSES = {"queued", "running"}
logger = logging.getLogger(__name__)
ALIYUN_REGIONS = {
    "cn-beijing": "cn-beijing",
    "ap-southeast-1": "ap-southeast-1",
    "ap-northeast-1": "ap-northeast-1",
    "eu-central-1": "eu-central-1",
    "us-east-1": "us-east-1",
}
VIDEO_OUTPUT_HOSTS = {
    # Server-side duration measurement reads only provider domains documented
    # and approved for that provider; result URLs themselves are passed through.
    provider: allowed_output_hosts(provider, "video")
    for provider in ("vega", "volcengine_ark", "byteplus_modelark", "aliyun_bailian")
    if allowed_output_hosts(provider, "video")
}


def _public_media_usage(metrics: dict[str, Any]) -> dict[str, int | float]:
    """Project measured media quantities only. Token counts come from the provider."""
    def number(value: Any) -> int | float | None:
        if isinstance(value, bool):
            return None
        try:
            parsed = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError):
            return None
        if not parsed.is_finite() or parsed < 0:
            return None
        if parsed == parsed.to_integral_value():
            return int(parsed)
        return float(parsed)

    def duration(base_key: str) -> int | float | None:
        dimensioned = [number(value) for key, value in metrics.items() if key.startswith(base_key + ":")]
        dimensioned = [value for value in dimensioned if value is not None]
        if dimensioned:
            return _usage_decimal_number(sum((Decimal(str(value)) for value in dimensioned), Decimal(0)))
        return number(metrics.get(base_key))

    usage: dict[str, int | float] = {}
    for metric, key in (("image:input", "input_images"), ("image:output", "output_images"),
                        ("video_second:input", "input_video_seconds"),
                        ("audio_second:input", "input_audio_seconds"), ("characters", "characters")):
        if metric in metrics:
            parsed = number(metrics[metric])
            if parsed is not None:
                usage[key] = parsed
    for metric, key in (("image:output", "output_images"), ("video_second:output", "output_video_seconds"),
                        ("audio_second:output", "output_audio_seconds")):
        parsed = duration(metric)
        if parsed is not None:
            usage[key] = parsed
    return usage


def _usage_decimal_number(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def _add_media_usage(result: dict[str, Any], provider_usage: Any, metrics: dict[str, Any] | None) -> None:
    usage = reported_tokens(provider_usage)
    if metrics is None:
        result["platform_usage_status"] = "pending"
    else:
        usage.update(_public_media_usage(metrics))
    if usage:
        result["usage"] = usage


def _image_tokens(provider: str, alias: str, response: dict[str, Any]) -> dict[str, Any]:
    if provider == "vega" and alias in TOKENHUB_SEEDREAM_MODELS:
        tokens = reported_tokens(response.get("tokenhub_usage"))
        if tokens:
            return tokens
    return reported_tokens(response.get("usage"))


def _serialize_embeddings(data: dict[str, Any], alias: str) -> dict[str, Any]:
    rows = data.get("data")
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        raise ApiError("模型供应商返回了无效向量", 502, "provider_response_invalid")
    normalized_rows = []
    for position, item in enumerate(rows):
        if not isinstance(item, dict):
            raise ApiError("模型供应商返回了无效向量", 502, "provider_response_invalid")
        vector = item.get("embedding")
        if not isinstance(vector, (list, str)):
            raise ApiError("模型供应商返回了无效向量", 502, "provider_response_invalid")
        index = item.get("index", position)
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            index = position
        row: dict[str, Any] = {"object": "embedding", "index": index, "embedding": vector}
        sparse = item.get("sparse_embedding")
        if isinstance(sparse, dict):
            indices, values = sparse.get("indices"), sparse.get("values")
            if isinstance(indices, list) and isinstance(values, list):
                row["sparse_embedding"] = {"indices": indices, "values": values}
        normalized_rows.append(row)
    return {"object": "list", "data": normalized_rows, "model": alias}


ARK_IMAGE_FIELDS = {
    "prompt",
    "image",
    "size",
    "response_format",
    "output_format",
    "sequential_image_generation",
    "sequential_image_generation_options",
    "watermark",
    "optimize_prompt_options",
    "tools",
    "guidance_scale",
    "seed",
    "stream",
}


def _now_epoch() -> int:
    return int(time.time())


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _channel_model(
    alias: str, provider: str, upstream: str, capabilities: str,
    channel_config: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    if alias in deepseek_flash.RELEASE_DATES and provider != "volcengine_ark":
        raise ApiError("固定版本与渠道不兼容", 422, "model_provider_mismatch")
    if provider == "volcengine_ark" and alias in ark_endpoints.SEEDANCE_MODELS:
        # Resolve before reserving the task so its effective model is pinned just like the credential.
        endpoints = (channel_config or {}).get("arkEndpoints", {})
        return ark_endpoints.validate_endpoints(endpoints).get(alias, upstream), _loaded(capabilities, {})
    if provider in linkcredit.BASE_URLS:
        if alias not in linkcredit.ENGINES:
            raise ApiError("LinkCredit 不支持该模型", 422, "model_provider_mismatch")
        return linkcredit.ENGINES[alias], dict(linkcredit.CAPABILITIES)
    if provider == "maxmodel":
        model_capabilities = maxmodel_model_capabilities(alias)
        if model_capabilities is None:
            raise ApiError("模型不在 MaxModel 已审核目录中", 422, "model_provider_mismatch")
        return alias, model_capabilities
    if provider == "aliyun_bailian":
        model = aliyun_bailian_model(alias)
        if model is None:
            if alias == "wan3.0-video":
                # Retain the separately cataloged legacy video adapter while
                # adding only same-name Qwen models from the MaxModel group.
                return upstream, _loaded(capabilities, {})
            raise ApiError("模型不在阿里百炼当前可调用的同名目录中", 422, "model_provider_mismatch")
        region = str((channel_config or {}).get("region", "cn-beijing"))
        if not aliyun_bailian_model_supports_region(alias, region):
            raise ApiError("该阿里百炼模型未在渠道地域开放", 422, "provider_model_region_unavailable")
        return model["upstreamModel"], model["capabilities"]
    if provider == "vega" and alias in TOKENHUB_TEXT_MODELS:
        return TOKENHUB_TEXT_MODELS[alias], {"chat": True, "responses": True, "stream": True}
    if provider == "vega" and alias in TOKENHUB_SEEDREAM_MODELS:
        return TOKENHUB_SEEDREAM_MODELS[alias], {"generations": True, "imageInput": True, "maxInputImages": 10, "maxInputImageBytes": 30 * 1024 * 1024, "maxN": 1, "outputFormat": True}
    if provider == "deepseek" and alias in DEEPSEEK_MODELS:
        return DEEPSEEK_MODELS[alias], {"chat": True, "responses": True, "stream": True,
                                      "imageInput": alias == deepseek_flash.COMPAT_ALIAS}
    if provider == "modeltop" and alias in MODELTOP_MODELS:
        model = MODELTOP_MODELS[alias]
        return model[5], dict(model[6])
    return upstream, _loaded(capabilities, {})


def _model_providers(alias: str, default: str) -> list[str]:
    providers = [default]
    if alias in linkcredit.ENGINES:
        providers.extend(linkcredit.BASE_URLS)
    if alias in MODELTOP_MODELS:
        providers.append("modeltop")
    if alias in DEEPSEEK_MODELS:
        providers.append("deepseek")
    if alias in TOKENHUB_TEXT_MODELS or alias in TOKENHUB_SEEDREAM_MODELS:
        providers.append("vega")
    if alias in MAXMODEL_MODELS:
        providers.append("maxmodel")
    if alias in ALIYUN_BAILIAN_MODELS:
        providers.append("aliyun_bailian")
    return list(dict.fromkeys(providers))


def _model_manufacturer(alias: str) -> str | None:
    """Describe model ownership independently of the upstream adapter."""
    if alias in MAXMODEL_MANUFACTURERS:
        return MAXMODEL_MANUFACTURERS[alias]
    prefixes = (
        (("deepseek-",), "deepseek"),
        (("glm-",), "zhipu"),
        (("doubao-", "dreamina-", "dola-", "coze-"), "bytedance"),
        (("gemini-",), "google"),
        (("claude-",), "anthropic"),
        (("gpt-",), "openai"),
        (("vega-", "wand-vega-"), "tencent"),
        (("wan", "qwen"), "alibaba"),
        (("minimax-",), "minimax"),
    )
    return next((manufacturer for names, manufacturer in prefixes if alias.startswith(names)), None)


def _loaded(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _secret_hint(secret: str) -> str:
    stripped = secret.strip()
    if len(stripped) <= 8:
        return "****"
    return f"{stripped[:3]}****{stripped[-4:]}"


def _request_hash(operation: str, payload: dict[str, Any], *, legacy: bool = False,
                  user_hash: str | None = None) -> str:
    if user_hash:
        payload = {**payload, "safety_identifier": user_hash}
    # Object member order may change when a client serializes a retry. Array order matters.
    canonical = json.dumps({"operation": operation, "payload": payload}, ensure_ascii=False,
                           separators=(",", ":"), sort_keys=not legacy)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _decoded_image_data_url_size(value: str, maximum: int | None) -> int:
    header, separator, encoded = value.partition(",")
    parameters = header[5:].split(";") if header.lower().startswith("data:") else []
    if (
        not separator
        or not parameters
        or not parameters[0].lower().startswith("image/")
        or "base64" not in {item.lower() for item in parameters[1:]}
        or not encoded
    ):
        raise ApiError("参考图片Data URL格式无效", 422, "image_input_invalid")

    # Reject obviously oversized payloads before decoding so an authenticated
    # caller cannot force a large temporary allocation. The exact decoded size
    # is checked again after strict Base64 validation.
    padding = min(len(encoded) - len(encoded.rstrip("=")), 2)
    estimated_size = max(0, (len(encoded) * 3) // 4 - padding)
    if maximum is not None and estimated_size > maximum:
        raise ApiError(
            "参考图片超过当前模型允许的单张大小",
            422,
            "image_input_too_large",
            details={"maxBytes": maximum, "actualBytes": estimated_size},
        )
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ApiError("参考图片Data URL格式无效", 422, "image_input_invalid") from error
    actual_size = len(decoded)
    if maximum is not None and actual_size > maximum:
        raise ApiError(
            "参考图片超过当前模型允许的单张大小",
            422,
            "image_input_too_large",
            details={"maxBytes": maximum, "actualBytes": actual_size},
        )
    return actual_size


def _contains_image_input(value: Any) -> bool:
    if isinstance(value, dict):
        if value.get("type") in {"image_url", "input_image"}:
            return True
        return any(_contains_image_input(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_image_input(item) for item in value)
    return False


def _text_image_data_sizes(value: Any) -> list[int]:
    if isinstance(value, dict):
        return [size for item in value.values() for size in _text_image_data_sizes(item)]
    if isinstance(value, list):
        return [size for item in value for size in _text_image_data_sizes(item)]
    if isinstance(value, str) and value.lower().startswith("data:image/"):
        return [_decoded_image_data_url_size(value, None)]
    return []


def _text_image_count(value: Any) -> int:
    if isinstance(value, dict):
        return int(value.get("type") in {"image_url", "input_image"}) + sum(
            _text_image_count(item) for item in value.values()
        )
    if isinstance(value, list):
        return sum(_text_image_count(item) for item in value)
    return 0


def _contains_file_reference(value: Any) -> bool:
    if isinstance(value, dict):
        if isinstance(value.get("file_id"), str) or value.get("type") in {"file", "input_file"}:
            return True
        return any(_contains_file_reference(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_file_reference(item) for item in value)
    return False


def _tool_choice_targets(value: Any, names: set[str]) -> bool:
    if isinstance(value, str):
        return value in names
    if isinstance(value, dict):
        return any(
            (key == "name" and isinstance(item, str) and item in names)
            or _tool_choice_targets(item, names)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_tool_choice_targets(item, names) for item in value)
    return False


def _contains_asset_reference(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_contains_asset_reference(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_asset_reference(item) for item in value)
    return isinstance(value, str) and value.startswith("asset://")


def _provider_request_id(headers: httpx.Headers, data: dict[str, Any] | None = None) -> str | None:
    for name in ("x-request-id", "request-id", "x-tt-logid", "x-log-id"):
        value = headers.get(name)
        if value:
            return value[:256]
    if isinstance(data, dict):
        for key in ("request_id", "requestId", "RequestId", "id"):
            value = data.get(key)
            if isinstance(value, str) and value:
                return value[:256]
    return None


class CredentialVault:
    KEY_FILE_NAME = "provider_credentials.key"

    def __init__(self, settings: Settings, database_path: Path | None = None) -> None:
        self.settings = settings
        self.key_path = Path(database_path or settings.database_path).parent / self.KEY_FILE_NAME
        self._cached_fernet: Fernet | None = None

    def _load_or_create_local_key(self) -> bytes:
        key_path = self.key_path
        key_path.parent.mkdir(parents=True, exist_ok=True)
        if key_path.is_symlink():
            raise ApiError(
                "供应商凭证主密钥文件不能是符号链接",
                503,
                "provider_encryption_key_invalid",
            )
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            descriptor = os.open(key_path, flags, 0o600)
        except FileExistsError:
            try:
                return key_path.read_bytes().strip()
            except OSError as error:
                raise ApiError(
                    "无法读取供应商凭证主密钥文件",
                    503,
                    "provider_encryption_key_unavailable",
                ) from error
        except OSError as error:
            raise ApiError(
                "无法创建供应商凭证主密钥文件",
                503,
                "provider_encryption_key_unavailable",
            ) from error
        key = Fernet.generate_key()
        try:
            with os.fdopen(descriptor, "wb") as output:
                output.write(key + b"\n")
                output.flush()
                os.fsync(output.fileno())
            try:
                os.chmod(key_path, 0o600)
            except OSError:
                pass
        except Exception:
            try:
                key_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return key

    def _fernet(self) -> Fernet:
        if self._cached_fernet is not None:
            return self._cached_fernet
        configured = self.settings.provider_credential_encryption_key
        try:
            key = (
                configured.get_secret_value().encode("ascii")
                if configured is not None and configured.get_secret_value()
                else self._load_or_create_local_key()
            )
            self._cached_fernet = Fernet(key)
            return self._cached_fernet
        except (TypeError, ValueError, UnicodeError) as error:
            raise ApiError(
                "多供应商凭证加密密钥格式无效",
                503,
                "provider_encryption_key_invalid",
            ) from error

    def encrypt(self, secret: str) -> str:
        value = secret.strip()
        if len(value) < 8 or len(value) > 4096:
            raise ApiError("供应商凭证长度无效", 422, "provider_secret_invalid")
        return self._fernet().encrypt(value.encode("utf-8")).decode("ascii")

    def seal_record(self, context: str, data: bytes) -> str:
        """Authenticate the record identity alongside binary data, without normalizing it."""
        return self._fernet().encrypt(context.encode() + b"\0" + data).decode("ascii")

    def open_record(self, context: str, token: str) -> bytes:
        try:
            return open_bound_record(self._fernet(), context, token)
        except (InvalidToken, TypeError, ValueError):
            raise ApiError("开通凭证无法解密，请核对供应商加密密钥和备份", 503,
                           "onboarding_decrypt_failed") from None

    def encrypt_media_value(self, value: str) -> str:
        """Encrypt short-lived media URLs and capability tokens at rest."""
        if not isinstance(value, str) or not value or len(value) > 8192:
            raise ApiError("媒体资源数据无效", 422, "platform_media_invalid")
        return self._fernet().encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt_media_value(self, ciphertext: str) -> str:
        try:
            return self._fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError, ValueError) as error:
            raise ApiError("媒体资源暂时不可用", 410, "platform_media_expired") from error

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError) as error:
            raise ApiError(
                "供应商凭证无法解密，主密钥与创建渠道时不一致，请重新录入该渠道凭证",
                503,
                "provider_secret_decrypt_failed",
            ) from error


@dataclass(frozen=True)
class ModelRoute:
    alias: str
    display_name: str
    provider: str
    modality: str
    protocol: str
    capabilities: dict[str, Any]
    upstream_model: str
    channel_id: str
    channel_name: str
    channel_config: dict[str, Any]
    credential_id: str
    secret: str
    max_qps: int | None = None
    max_concurrency: int | None = None
    capacity_lease: ChannelCapacityLease | None = None


class _BorrowedTransport(httpx.AsyncBaseTransport):
    """Each request owns its cookies and timeout. Only the relay closes the pool."""

    def __init__(self, pool: httpx.AsyncBaseTransport) -> None:
        self.pool = pool

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return await self.pool.handle_async_request(request)


class ProviderRelay:
    @staticmethod
    def validate_deepseek_text_payload(route: ModelRoute, operation: str, payload: dict[str, Any]) -> None:
        if route.provider != "deepseek":
            return
        unsupported = set()
        if operation == "responses":
            unsupported.update(set(payload) & {
                "background", "context_management", "conversation", "include", "max_tool_calls",
                "metadata", "parallel_tool_calls", "previous_response_id", "prompt",
                "prompt_cache_key", "prompt_cache_retention", "safety_identifier", "service_tier",
                "store", "stream_options", "truncation",
            })
        elif operation == "chat":
            unsupported.update(set(payload) & {"frequency_penalty", "presence_penalty"})
        if unsupported:
            operation_name = "Responses" if operation == "responses" else "Chat"
            raise ApiError(
                f"DeepSeek 官方渠道不支持这些{operation_name}参数", 422,
                "text_parameter_unsupported", details={"fields": sorted(unsupported)},
            )

    def __init__(self, settings: Settings, database: Database, routing_random: Callable[[], float] | None = None) -> None:
        from .model_rate_limit import ModelRateService
        self.settings = settings
        self.routing_random = routing_random or random.random
        self.database = database
        self.billing = None
        self.model_rate = ModelRateService(database)
        self.channel_health = ChannelHealth(database, threshold=settings.model_channel_failure_threshold,
                                            cooldown_seconds=settings.model_channel_cooldown_seconds)
        self.channel_capacity = ChannelCapacityCoordinator()
        self.vault = CredentialVault(settings, database.path)
        self.media_resources = PlatformMediaResources(database, self.vault)
        self.transport: httpx.AsyncBaseTransport | None = None
        self._pool: httpx.AsyncHTTPTransport | None = None
        self._image_jobs: set[asyncio.Task] = set()
        self._video_cancel_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
        self.dynamic_weights = DynamicWeights(database)
        self.credit = EnterpriseCredit(database, settings)

    def _release_capacity_reservation(self, route: ModelRoute) -> None:
        lease = route.capacity_lease
        if lease is None:
            return
        lease.release()
        if route.capacity_lease is lease:
            object.__setattr__(route, "capacity_lease", None)

    def _begin_capacity_dispatch(self, route: ModelRoute) -> ChannelCapacityLease:
        lease = route.capacity_lease
        if lease is not None and (lease.released or lease.expired):
            self._release_capacity_reservation(route)
            lease = None
        if lease is None:
            lease = self.channel_capacity.reserve_specific(
                route.channel_id,
                max_qps=validate_capacity_limit(route.max_qps, "最大 QPS"),
                max_concurrency=validate_capacity_limit(route.max_concurrency, "最大并发数"),
            )
            object.__setattr__(route, "capacity_lease", lease)
        try:
            lease.mark_started()
        except RuntimeError:
            # A concurrent reservation may have pruned an expired provisional lease
            # between the fast expiry check and this lock acquisition.
            if not lease.released:
                raise
            self._release_capacity_reservation(route)
            lease = self.channel_capacity.reserve_specific(
                route.channel_id,
                max_qps=validate_capacity_limit(route.max_qps, "最大 QPS"),
                max_concurrency=validate_capacity_limit(route.max_concurrency, "最大并发数"),
            )
            object.__setattr__(route, "capacity_lease", lease)
            lease.mark_started()
        return lease

    @asynccontextmanager
    async def _capacity_dispatch(self, route: ModelRoute):
        lease = self._begin_capacity_dispatch(route)
        try:
            yield
        finally:
            lease.release()
            if route.capacity_lease is lease:
                object.__setattr__(route, "capacity_lease", None)

    @staticmethod
    def _platform_meter_operation(operation: str, *, multimodal: bool = False) -> str:
        if operation == "asr":
            return "transcription"
        if operation == "embeddings" and multimodal:
            return "embeddings_multimodal"
        return operation

    def _platform_meter_active_now(self) -> bool:
        return platform_meter_is_active(self.database, _now_epoch())

    def _platform_operation_ready(self, alias: str, operation: str, *, multimodal: bool = False) -> bool:
        from .billing import BillingManager, current_month
        from .platform_meter_readiness import platform_operation_paused, platform_operation_ready

        operation = self._platform_meter_operation(operation, multimodal=multimodal)
        if platform_operation_paused(self.database, alias, operation):
            return False
        billing = self.billing or BillingManager(self.database)
        return platform_operation_ready(billing, alias, operation, current_month(), source="live")

    def _require_platform_operation_ready(self, alias: str, operation: str, *, multimodal: bool = False) -> None:
        if not self._platform_meter_active_now():
            return
        from .platform_meter_readiness import platform_operation_paused

        meter_operation = self._platform_meter_operation(operation, multimodal=multimodal)
        if platform_operation_paused(self.database, alias, meter_operation):
            raise ApiError("该模型操作已临时停用，请稍后重试", 503, "model_operation_paused")
        if not self._platform_operation_ready(alias, operation, multimodal=multimodal):
            raise ApiError("该模型操作的平台计量规则或有效价目尚未就绪", 503, "model_meter_not_ready")

    def _dynamic_weights(self, project: str, alias: str, operation: str = "chat", mode: str = "sync") -> dict[str, Any]:
        return self.dynamic_weights.snapshot(project, alias, operation, mode)

    def _model_timeout(self, *, generation: bool = False, stream: bool = False,
                       connect_budget: float | None = None) -> httpx.Timeout:
        read = self.settings.upstream_timeout_seconds
        if generation:
            read = self.settings.model_generation_timeout_seconds
        elif stream:
            read = self.settings.model_stream_idle_timeout_seconds
        return httpx.Timeout(
            read, connect=min(self.settings.model_connect_timeout_seconds, connect_budget) if connect_budget is not None else self.settings.model_connect_timeout_seconds,
            write=self.settings.model_write_timeout_seconds, pool=10.0,
        )

    @staticmethod
    def _transport_error(error: httpx.RequestError, *, submitted: bool) -> ApiError:
        # Do not include str(error): it may contain credentials or signed URLs.
        uncertain = submitted and not isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))
        phase = (
            "connect" if isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout)) else
            "pool" if isinstance(error, httpx.PoolTimeout) else
            "write" if isinstance(error, (httpx.WriteError, httpx.WriteTimeout)) else "read"
        )
        if isinstance(error, httpx.TimeoutException):
            code = "provider_connect_timeout" if phase == "connect" else "provider_response_timeout"
            message = "连接供应商超时" if phase == "connect" else "等待供应商响应超时"
            status = 504
        else:
            code, message, status = "provider_unreachable", "供应商连接或响应传输失败", 502
        if uncertain:
            message += "；上游可能仍在执行，请勿更换幂等键重新提交，费用需核对"
        return ApiError(message, status, code, details={
            "phase": phase, "outcomeUnknown": uncertain, "automaticRetry": False,
        })

    @staticmethod
    def _ssl_error(*, submitted: bool) -> ApiError:
        message = "供应商 TLS 安全连接失败"
        if submitted:
            message += "；上游可能仍在执行，请勿更换幂等键重新提交，费用需核对"
        return ApiError(message, 502, "provider_tls_error", details={
            "phase": "unknown" if submitted else "connect",
            "outcomeUnknown": submitted, "automaticRetry": False,
        })

    def _request_transport(self) -> httpx.AsyncBaseTransport:
        if self.transport is not None:
            return self.transport
        if self._pool is None:
            self._pool = httpx.AsyncHTTPTransport(
                limits=httpx.Limits(max_connections=5000, max_keepalive_connections=256, keepalive_expiry=30),
                retries=0,
            )
        return _BorrowedTransport(self._pool)

    async def aclose(self) -> None:
        # Deployment must drain requests first. If shutdown still interrupts a
        # job, retain an ambiguous outcome rather than silently allowing a retry.
        jobs = list(self._image_jobs)
        for job in jobs:
            job.cancel()
        if jobs:
            await asyncio.gather(*jobs, return_exceptions=True)
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None

    def recover_interrupted_images(self) -> None:
        """Single-instance restart recovery: never replay a possibly paid POST."""
        with self.database.connect() as connection:
            tasks = connection.execute(
                "SELECT * FROM inference_tasks WHERE operation='image' AND status IN ('queued','running') "
                "AND NOT (model_alias LIKE 'vega-image-%' AND upstream_task_id IS NOT NULL)"
            ).fetchall()
            for task in tasks:
                connection.execute(
                    "UPDATE inference_tasks SET status='failed',error_code='provider_outcome_unknown',"
                    "error_message='服务重启前的生图结果未确认，请联系管理员核对，勿重复提交',"
                    "metadata_json=?,completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (_json({"outcomeUnknown": True}), task["id"]),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO inference_usage "
                    "(id,request_id,task_id,api_key_id,project_name,model_alias,channel_id,status) "
                    "VALUES (?,?,?,?,?,?,?,'unknown')",
                    (uuid.uuid4().hex, task["id"], task["id"], task["api_key_id"],
                     task["project_name"], task["model_alias"], task["channel_id"]),
                )

    def recover_interrupted_video_submissions(self) -> None:
        """At single-instance startup, a POST without a saved upstream ID cannot be polled."""
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE inference_tasks SET status='failed',error_code='provider_outcome_unknown',"
                "error_message='服务重启前的视频提交结果未确认，请联系管理员核对',"
                "completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP "
                "WHERE operation='video' AND status IN ('queued','running') AND upstream_task_id IS NULL"
            )

    def _image_job_done(self, job: asyncio.Task) -> None:
        self._image_jobs.discard(job)
        if not job.cancelled():
            job.exception()  # Retrieve errors even if the original client disconnected.

    def require_enabled(self) -> None:
        self.vault._fernet()

    @staticmethod
    def _validate_provider_config(provider: str, config: dict[str, Any]) -> dict[str, Any]:
        if provider not in PROVIDERS:
            raise ApiError("不支持的供应商类型", 422, "provider_not_supported")
        if not isinstance(config, dict):
            raise ApiError("渠道配置必须是对象", 422, "provider_config_invalid")
        if provider == "vega":
            if config:
                raise ApiError("TokenHub Vega渠道不接受VOD站点或SubAppId配置", 422, "provider_config_field_forbidden")
            return {}
        allowed: dict[str, set[str]] = {
            "openai": {"organization", "project"},
            **{site: set() for site in linkcredit.BASE_URLS},
            "deepseek": set(),
            "maxmodel": set(),
            "modeltop": set(),
            "volcengine_ark": {"projectName"},
            "byteplus_modelark": set(),
            "volcengine_speech": set(),
            "aliyun_bailian": {"workspaceId", "region"},
            "minimax": set(),
        }
        unknown = sorted(set(config) - allowed[provider])
        if unknown:
            raise ApiError(
                "渠道配置包含不允许的字段",
                422,
                "provider_config_field_forbidden",
                details={"fields": unknown},
            )
        normalized = {key: str(value).strip() for key, value in config.items() if str(value).strip()}
        if provider == "aliyun_bailian":
            workspace = normalized.get("workspaceId", "")
            if not workspace or len(workspace) > 128 or not all(ch.isalnum() or ch in "-_" for ch in workspace):
                raise ApiError("阿里百炼渠道必须填写有效的 Workspace ID", 422, "aliyun_workspace_invalid")
            region = normalized.get("region", "cn-beijing")
            if region not in ALIYUN_REGIONS:
                raise ApiError("不支持的阿里百炼地域", 422, "aliyun_region_invalid")
            normalized["region"] = region
        for value in normalized.values():
            if len(value) > 256:
                raise ApiError("渠道配置字段过长", 422, "provider_config_invalid")
        return normalized

    def _channel_view(self, row: Any) -> dict[str, Any]:
        result = dict(row)
        config = _loaded(result.get("config_json"), {})
        # This view is also used by business admins. Only the dedicated super-admin route returns IDs.
        endpoints = config.pop("arkEndpoints", {})
        config.pop("arkEndpointVersion", None)
        return {
            "id": result["id"],
            "projectName": result["project_name"],
            "name": result["name"],
            "provider": result["provider"],
            "config": config,
            **({"arkEndpointCount": len(endpoints)} if endpoints else {}),
            "status": result["status"],
            "maxQps": result.get("max_qps"),
            "maxConcurrency": result.get("max_concurrency"),
            "secretHint": result.get("secret_hint"),
            "credentialId": result.get("credential_id"),
            "lastTestStatus": result.get("last_test_status"),
            "lastTestAt": result.get("last_test_at"),
            "lastTestLatencyMs": result.get("last_test_latency_ms"),
            "lastTestError": result.get("last_test_error"),
            "createdAt": result.get("created_at"),
            "updatedAt": result.get("updated_at"),
            "legacyRetired": bool(result.get("legacy_retired_at")),
            "legacyRetiredAt": result.get("legacy_retired_at"),
        }

    def list_channels(self, project_name: str | None = None) -> list[dict[str, Any]]:
        sql = """
            SELECT c.*, pc.id AS credential_id, pc.secret_hint
            FROM provider_channels c
            LEFT JOIN provider_credentials pc ON pc.channel_id=c.id AND pc.status='active'
            WHERE c.deleted_at IS NULL
        """
        params: tuple[Any, ...] = ()
        if project_name:
            sql += " AND c.project_name=?"
            params = (project_name,)
        sql += " ORDER BY c.created_at DESC"
        with self.database.connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [self._channel_view(row) for row in rows]

    def get_channel(self, channel_id: str) -> dict[str, Any] | None:
        with self.database.connect() as connection:
            row = connection.execute(
                """
                SELECT c.*, pc.id AS credential_id, pc.secret_hint
                FROM provider_channels c
                LEFT JOIN provider_credentials pc ON pc.channel_id=c.id AND pc.status='active'
                WHERE c.id=? AND c.deleted_at IS NULL
                """,
                (channel_id,),
            ).fetchone()
        return self._channel_view(row) if row else None

    def create_channel(
        self,
        *,
        project_name: str,
        name: str,
        provider: str,
        config: dict[str, Any],
        secret: str,
        actor_id: str,
        max_qps: int | None = None,
        max_concurrency: int | None = None,
    ) -> dict[str, Any]:
        with self.database.connect() as connection:
            channel_id = self.insert_channel(
                connection, project_name=project_name, name=name, provider=provider, config=config,
                secret=secret, actor_id=actor_id, max_qps=max_qps, max_concurrency=max_concurrency,
            )
        return self.get_channel(channel_id) or {}

    def insert_channel(
        self, connection: sqlite3.Connection, *, project_name: str, name: str, provider: str,
        config: dict[str, Any], secret: str, actor_id: str,
        max_qps: int | None = None, max_concurrency: int | None = None,
    ) -> str:
        self.require_enabled()
        max_qps = validate_capacity_limit(max_qps, "最大 QPS")
        max_concurrency = validate_capacity_limit(max_concurrency, "最大并发数")
        project = connection.execute(
            "SELECT p.name,COALESCE(v.upstream_name,p.name) AS upstream_name FROM projects p "
            "LEFT JOIN volcengine_credentials v ON v.id=p.volc_credential_id WHERE p.name=? COLLATE NOCASE",
            (project_name,),
        ).fetchone()
        if project is None:
            raise ApiError("项目不存在", 404, "project_not_found")
        canonical_project = project["name"]
        normalized_name = name.strip()
        if not normalized_name or len(normalized_name) > 100:
            raise ApiError("渠道名称长度无效", 422, "provider_channel_name_invalid")
        endpoints = {}
        if provider == "volcengine_ark" and isinstance(config, dict) and "arkEndpoints" in config:
            config = dict(config)
            endpoints = ark_endpoints.validate_endpoints(config.pop("arkEndpoints"), ark_endpoints.enabled_models(connection))
        normalized_config = self._validate_provider_config(provider, config)
        if endpoints:
            normalized_config.update(arkEndpoints=endpoints, arkEndpointVersion=1)
        if provider == "vega":
            vega.tokenhub_api_key(secret)
        # The customer project is already bound to the canonical Volcengine
        # ProjectName. Never trust or require a second client-supplied value.
        if provider in {"volcengine_ark", "volcengine_speech"}:
            normalized_config["projectName"] = project["upstream_name"]
        channel_id = f"pch_{uuid.uuid4().hex}"
        credential_id = f"pcr_{uuid.uuid4().hex}"
        ciphertext = self.vault.encrypt(secret)
        try:
            connection.execute(
                "INSERT INTO provider_channels "
                "(id,project_name,name,provider,config_json,created_by,max_qps,max_concurrency) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (channel_id, canonical_project, normalized_name, provider, _json(normalized_config), actor_id,
                 max_qps, max_concurrency),
            )
            connection.execute(
                "INSERT INTO provider_credentials "
                "(id,channel_id,secret_ciphertext,secret_hint,created_by) VALUES (?,?,?,?,?)",
                (credential_id, channel_id, ciphertext, "Vega凭证已加密" if provider == "vega" else _secret_hint(secret), actor_id),
            )
        except Exception as error:
            if "UNIQUE constraint" in str(error):
                raise ApiError("项目中已存在同名渠道", 409, "provider_channel_exists") from error
            raise
        return channel_id

    def update_channel_capacity(self, channel_id: str, updates: dict[str, int | None]) -> dict[str, Any]:
        allowed_columns = {"max_qps": "最大 QPS", "max_concurrency": "最大并发数"}
        if not updates or any(key not in allowed_columns for key in updates):
            raise ApiError("至少需要提交一个渠道容量字段", 422, "provider_channel_capacity_update_invalid")
        normalized = {
            key: validate_capacity_limit(value, allowed_columns[key])
            for key, value in updates.items()
        }
        assignments = ",".join(f"{column}=?" for column in normalized)
        values = (*normalized.values(), channel_id)
        with self.database.connect() as connection:
            cursor = connection.execute(
                f"UPDATE provider_channels SET {assignments},updated_at=CURRENT_TIMESTAMP "
                "WHERE id=? AND deleted_at IS NULL",
                values,
            )
            if cursor.rowcount != 1:
                raise ApiError("供应商渠道不存在", 404, "provider_channel_not_found")
        return self.get_channel(channel_id) or {}

    def rotate_channel_secret(self, channel_id: str, secret: str, actor_id: str) -> dict[str, Any]:
        self.require_enabled()
        new_id = f"pcr_{uuid.uuid4().hex}"
        with self.database.connect() as connection:
            channel = connection.execute(
                "SELECT id,provider,legacy_retired_at FROM provider_channels WHERE id=? AND deleted_at IS NULL", (channel_id,)
            ).fetchone()
            if channel is None:
                raise ApiError("供应商渠道不存在", 404, "provider_channel_not_found")
            if channel["legacy_retired_at"]:
                raise ApiError("历史 MaxModel 渠道仅保留历史记录，不能轮换凭证", 409, "provider_channel_legacy")
            if channel["provider"] == "vega":
                vega.tokenhub_api_key(secret)
                secret = _json(vega.credentials(secret))
            ciphertext = self.vault.encrypt(secret)
            connection.execute(
                "UPDATE provider_credentials SET status='retired',retired_at=CURRENT_TIMESTAMP "
                "WHERE channel_id=? AND status='active'",
                (channel_id,),
            )
            connection.execute(
                "INSERT INTO provider_credentials "
                "(id,channel_id,secret_ciphertext,secret_hint,created_by) VALUES (?,?,?,?,?)",
                (new_id, channel_id, ciphertext, "Vega凭证已加密" if channel["provider"] == "vega" else _secret_hint(secret), actor_id),
            )
            connection.execute(
                "UPDATE provider_channels SET updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (channel_id,),
            )
            connection.execute(
                "UPDATE channel_health SET generation=generation+1,"
                "state=CASE WHEN state='half_open' THEN 'open' ELSE state END,"
                "probe_token=NULL,probe_expires_at=NULL WHERE channel_id=?", (channel_id,)
            )
            connection.execute("DELETE FROM asset_channel_health WHERE channel_id=?", (channel_id,))
        return self.get_channel(channel_id) or {}

    def rename_channel(self, channel_id: str, name: str) -> dict[str, Any]:
        normalized_name = name.strip()
        if not normalized_name or len(normalized_name) > 100:
            raise ApiError("渠道名称长度无效", 422, "provider_channel_name_invalid")
        with self.database.connect() as connection:
            try:
                cursor = connection.execute(
                    "UPDATE provider_channels SET name=?,updated_at=CURRENT_TIMESTAMP "
                    "WHERE id=? AND deleted_at IS NULL",
                    (normalized_name, channel_id),
                )
            except Exception as error:
                if "UNIQUE constraint" in str(error):
                    raise ApiError("项目中已存在同名渠道", 409, "provider_channel_exists") from error
                raise
            if cursor.rowcount != 1:
                raise ApiError("供应商渠道不存在", 404, "provider_channel_not_found")
        return self.get_channel(channel_id) or {}

    def set_channel_status(self, channel_id: str, enabled: bool) -> dict[str, Any]:
        with self.database.connect() as connection:
            cursor = connection.execute(
                "UPDATE provider_channels SET status=?,updated_at=CURRENT_TIMESTAMP "
                "WHERE id=? AND deleted_at IS NULL AND (?=0 OR legacy_retired_at IS NULL)",
                ("active" if enabled else "disabled", channel_id, int(enabled)),
            )
            if cursor.rowcount != 1:
                if enabled and connection.execute(
                    "SELECT 1 FROM provider_channels WHERE id=? AND deleted_at IS NULL AND legacy_retired_at IS NOT NULL",
                    (channel_id,),
                ).fetchone():
                    raise ApiError("历史 MaxModel 渠道仅保留历史记录，不能重新启用", 409, "provider_channel_legacy")
                raise ApiError("供应商渠道不存在", 404, "provider_channel_not_found")
            connection.execute(
                "UPDATE channel_health SET generation=generation+1,"
                "state=CASE WHEN state='half_open' THEN 'open' ELSE state END,"
                "probe_token=NULL,probe_expires_at=NULL WHERE channel_id=?", (channel_id,)
            )
            connection.execute("DELETE FROM asset_channel_health WHERE channel_id=?", (channel_id,))
        return self.get_channel(channel_id) or {}

    def delete_channel(self, channel_id: str) -> None:
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute(
                "SELECT 1 FROM customer_onboardings WHERE channel_id=? AND stage='issue'", (channel_id,)
            ).fetchone():
                raise ApiError("请先完成或撤销使用该渠道的客户开通单", 409, "onboarding_pending")
            channel = connection.execute(
                "SELECT id FROM provider_channels WHERE id=? AND deleted_at IS NULL", (channel_id,)
            ).fetchone()
            if channel is None:
                raise ApiError("供应商渠道不存在", 404, "provider_channel_not_found")
            bindings = connection.execute(
                "SELECT COUNT(*) FROM project_model_channels WHERE channel_id=?",
                (channel_id,),
            ).fetchone()[0]
            active_tasks = connection.execute(
                "SELECT COUNT(*) FROM inference_tasks WHERE channel_id=? AND status IN ('queued','running')",
                (channel_id,),
            ).fetchone()[0]
            if bindings or active_tasks:
                raise ApiError(
                    "渠道仍有模型绑定或未完成任务，不能删除",
                    409,
                    "provider_channel_in_use",
                    details={"bindingCount": bindings, "activeTaskCount": active_tasks},
                )
            connection.execute(
                "UPDATE provider_credentials SET status='retired',retired_at=COALESCE(retired_at,CURRENT_TIMESTAMP) "
                "WHERE channel_id=? AND status='active'",
                (channel_id,),
            )
            connection.execute(
                "UPDATE provider_channels SET status='disabled',deleted_at=CURRENT_TIMESTAMP,"
                "name=name || '-deleted-' || substr(id,-8),updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (channel_id,),
            )

    def catalog(self) -> list[dict[str, Any]]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM model_catalog WHERE enabled=1 ORDER BY modality,alias"
            ).fetchall()
        return [
            {
                "id": row["alias"],
                "displayName": row["display_name"],
                "provider": row["provider"],
                "manufacturer": _model_manufacturer(row["alias"]),
                "endpoint": MAXMODEL_MODELS.get(row["alias"], {}).get("endpoint"),
                "directoryCapabilities": MAXMODEL_MODELS.get(row["alias"], {}).get("capabilities"),
                "modality": row["modality"],
                "protocol": row["protocol"],
                "providers": _model_providers(row["alias"], row["provider"]),
                "upstreamModel": row["upstream_model"],
                "capabilities": _loaded(row["capabilities_json"], {}),
                "enabled": bool(row["enabled"]),
            }
            for row in rows
        ]

    def project_models(self, project_name: str) -> list[dict[str, Any]]:
        canonical = self.database.resolve_project_name(project_name)
        if canonical is None:
            raise ApiError("项目不存在", 404, "project_not_found")
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT m.*,b.enabled AS binding_enabled,b.version,b.routing_mode FROM model_catalog m "
                "LEFT JOIN project_model_bindings b ON b.model_alias=m.alias AND b.project_name=? "
                "WHERE m.enabled=1 ORDER BY m.modality,m.alias", (canonical,),
            ).fetchall()
            members = connection.execute(
                "SELECT g.project_name,g.model_alias,g.channel_id,g.weight,c.name,c.provider,c.status,"
                "m.upstream_model,m.capabilities_json,h.state AS health_state,h.failure_count,"
                "h.last_error_class,h.last_failure_at,h.cooldown_until,h.probe_expires_at "
                "FROM project_model_channels g JOIN provider_channels c ON c.id=g.channel_id "
                "JOIN model_catalog m ON m.alias=g.model_alias "
                "LEFT JOIN channel_health h ON h.project_name=g.project_name AND h.model_alias=g.model_alias AND h.channel_id=g.channel_id "
                "WHERE g.project_name=? AND c.deleted_at IS NULL AND c.legacy_retired_at IS NULL "
                "AND NOT (c.provider='modeltop' AND m.modality='video') ORDER BY c.name,c.id", (canonical,),
            ).fetchall()
        grouped: dict[str, list[dict[str, Any]]] = {}
        for member in members:
            grouped.setdefault(member["model_alias"], []).append({
                "channelId": member["channel_id"], "name": member["name"], "provider": member["provider"],
                "status": member["status"], "weight": member["weight"],
                "health": {"state": member["health_state"] or "healthy", "failureCount": member["failure_count"] or 0,
                           "lastErrorClass": member["last_error_class"], "lastFailureAt": member["last_failure_at"],
                           "cooldownUntil": member["cooldown_until"], "probeExpiresAt": member["probe_expires_at"]},
                "capabilities": _channel_model(member["model_alias"], member["provider"],
                                                member["upstream_model"], member["capabilities_json"])[1],
            })
        result = [{
            "model": row["alias"], "displayName": row["display_name"], "provider": row["provider"],
            "manufacturer": _model_manufacturer(row["alias"]),
            "providers": _model_providers(row["alias"], row["provider"]),
            "channelCapabilities": {
                provider: _channel_model(row["alias"], provider, row["upstream_model"], row["capabilities_json"])[1]
                for provider in _model_providers(row["alias"], row["provider"])
            },
            "upstreamModels": {provider: _channel_model(row["alias"], provider, row["upstream_model"], row["capabilities_json"])[0]
                               for provider in _model_providers(row["alias"], row["provider"])},
            "modality": row["modality"], "version": row["version"] or 0,
            "routingMode": row["routing_mode"] or "manual",
            "channels": grouped.get(row["alias"], []),
            "enabled": bool(row["binding_enabled"]) if row["binding_enabled"] is not None else False,
        } for row in rows]
        protocols = {row["alias"]: row["protocol"] for row in rows}
        for model in result:
            if model["routingMode"] != "automatic" or not model["channels"]:
                continue
            caps = [channel["capabilities"] for channel in model["channels"]]
            profiles: list[tuple[str, str]] = []
            if model["modality"] == "text":
                for operation in ("chat", "responses"):
                    if any(cap.get(operation) for cap in caps):
                        profiles.append((operation, "sync"))
                        if any(cap.get(operation) and cap.get("stream") for cap in caps):
                            profiles.append((operation, "stream"))
            elif model["modality"] == "image":
                if any(cap.get("generations") or cap.get("asyncTasks") for cap in caps):
                    profiles.append(("image", "sync"))
                if any(cap.get("asyncTasks") for cap in caps):
                    profiles.append(("image", "async_submit"))
            elif model["modality"] == "video":
                profiles.append(("video", "async_submit"))
            elif model["modality"] == "embedding":
                profiles.append(("embeddings", "sync"))
                if any(cap.get("multimodal") for cap in caps):
                    profiles.append(("embeddings_multimodal", "sync"))
            elif model["modality"] == "audio":
                operation = {"speech_tts": "tts", "speech_asr": "asr", "speech_audio_generation": "audio_generation"}.get(protocols[model["model"]])
                if operation:
                    profiles.append((operation, "async_submit" if operation == "asr" else "sync"))
            snapshots = []
            for operation, mode in profiles:
                snapshot = self._dynamic_weights(canonical, model["model"], operation, mode)
                values = {channel["channelId"]: dict(snapshot["channels"].get(channel["channelId"],
                          {"factor": 1.0, "status": "error", "sampleCount": None, "durationCount": None}))
                          for channel in model["channels"]}
                total = sum(channel["weight"] * values[channel["channelId"]]["factor"] for channel in model["channels"])
                for channel in model["channels"]:
                    item = values[channel["channelId"]]
                    item["effectivePercent"] = channel["weight"] * item["factor"] * 100 / total
                snapshots.append({"id": f"{operation}:{mode}", "operation": operation, "responseMode": mode,
                                  "latencyKind": "first_text" if mode == "stream" else "submit" if mode == "async_submit" else "complete",
                                  "channels": values, "updatedAt": snapshot["updatedAt"], "error": bool(snapshot.get("error"))})
            if not snapshots:
                continue
            default = snapshots[0]
            model["defaultScoreProfile"] = default["id"]
            model["scoreProfiles"] = snapshots
            model["weightUpdatedAt"] = default["updatedAt"]
            model["weightError"] = default["error"]
            for channel in model["channels"]:
                channel["dynamicWeight"] = dict(default["channels"][channel["channelId"]])
        return result

    def set_project_models(
        self, project_name: str, bindings: list[dict[str, Any]], actor_id: str
    ) -> list[dict[str, Any]]:
        raise ApiError("请升级客户端并使用渠道组管理接口", 409, "channel_group_update_required")

    def set_model_channel_group(
        self, project_name: str, alias: str, channels: list[dict[str, Any]],
        enabled: bool, version: int, actor_id: str, routing_mode: str | None = None,
    ) -> dict[str, Any]:
        canonical = self.database.resolve_project_name(project_name)
        if canonical is None:
            raise ApiError("项目不存在", 404, "project_not_found")
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.database.check_project_ready(connection, canonical)
            mode = self.write_model_channel_group(
                connection, canonical, alias, channels, enabled, version, actor_id, routing_mode
            )
        if mode == "manual":
            self.dynamic_weights.clear_group(canonical, alias)
        return next(item for item in self.project_models(canonical) if item["model"] == alias)

    @staticmethod
    def write_model_channel_group(
        connection: sqlite3.Connection, canonical: str, alias: str, channels: list[dict[str, Any]],
        enabled: bool, version: int, actor_id: str, routing_mode: str | None = None,
    ) -> str:
        binding = connection.execute(
            "SELECT version,enabled,routing_mode FROM project_model_bindings WHERE project_name=? AND model_alias=?",
            (canonical, alias),
        ).fetchone()
        if version != (binding["version"] if binding else 0):
            raise ApiError("配置已更新，请刷新后重试", 409, "model_binding_conflict")
        if routing_mode not in (None, "manual", "automatic"):
            raise ApiError("选路模式无效", 422, "model_binding_invalid")
        mode = routing_mode or (binding["routing_mode"] if binding else "manual")
        model = connection.execute(
            "SELECT provider,upstream_model FROM model_catalog WHERE alias=? AND enabled=1", (alias,)
        ).fetchone()
        if model is None:
            raise ApiError("模型不存在", 404, "model_or_channel_not_found")
        if not channels:
            raise ApiError("渠道组不能为空", 422, "model_binding_invalid")
        seen: set[str] = set()
        normalized: list[tuple[str, int]] = []
        has_active_channel = False
        for item in channels:
            channel_id, weight = item.get("channelId"), item.get("weight")
            if not isinstance(channel_id, str) or not channel_id or channel_id in seen or type(weight) is not int or not 1 <= weight <= 10000:
                raise ApiError("渠道或权重无效", 422, "model_binding_invalid")
            seen.add(channel_id)
            channel = connection.execute(
                "SELECT c.project_name,c.provider,c.config_json,c.legacy_retired_at,c.status,"
                "EXISTS(SELECT 1 FROM provider_credentials pc WHERE pc.channel_id=c.id "
                "AND pc.status='active') AS has_credential FROM provider_channels c "
                "WHERE c.id=? AND c.deleted_at IS NULL", (channel_id,)
            ).fetchone()
            if channel is None:
                raise ApiError("渠道不存在", 404, "model_or_channel_not_found")
            if channel["project_name"] != canonical:
                raise ApiError("不能绑定其他项目的渠道", 403, "cross_project_channel_forbidden")
            if channel["legacy_retired_at"]:
                raise ApiError("历史 MaxModel 渠道仅保留历史记录，不能加入模型组", 409, "provider_channel_legacy")
            if channel["provider"] not in _model_providers(alias, model["provider"]):
                raise ApiError("模型与渠道不兼容", 422, "model_provider_mismatch")
            upstream = str(_channel_model(
                alias, channel["provider"], model["upstream_model"], "{}",
                _loaded(channel["config_json"], {}),
            )[0] or "").strip()
            if not upstream or len(upstream) > 256:
                raise ApiError("模型目录中的上游模型ID无效", 500, "model_catalog_invalid")
            if channel["status"] == "active" and channel["has_credential"]:
                has_active_channel = True
            normalized.append((channel_id, weight))
        if enabled and not (binding and binding["enabled"]) and not has_active_channel:
            raise ApiError("所选渠道已停用或缺少有效凭证，请刷新后重新选择", 409, "model_channel_unavailable")
        connection.execute(
            "INSERT INTO project_model_bindings(project_name,model_alias,enabled,updated_by,version,routing_mode) "
            "VALUES (?,?,?, ?,1,?) ON CONFLICT(project_name,model_alias) DO UPDATE SET "
            "enabled=excluded.enabled,updated_by=excluded.updated_by,routing_mode=excluded.routing_mode,"
            "updated_at=CURRENT_TIMESTAMP,version=version+1",
            (canonical, alias, int(enabled), actor_id, mode),
        )
        if binding is not None and bool(binding["enabled"]) != bool(enabled):
            # Results from requests admitted under the previous binding
            # state must not change health after an administrator toggles it.
            connection.execute(
                "UPDATE channel_health SET generation=generation+1,"
                "state=CASE WHEN state='half_open' THEN 'open' ELSE state END,"
                "probe_token=NULL,probe_expires_at=NULL "
                "WHERE project_name=? AND model_alias=?",
                (canonical, alias),
            )
        connection.execute(
            "DELETE FROM asset_channel_health WHERE project_name=? AND model_alias=?", (canonical, alias)
        )
        existing = connection.execute(
            "SELECT channel_id FROM project_model_channels WHERE project_name=? AND model_alias=?", (canonical, alias)
        ).fetchall()
        connection.executemany(
            "DELETE FROM project_model_channels WHERE project_name=? AND model_alias=? AND channel_id=?",
            [(canonical, alias, row["channel_id"]) for row in existing if row["channel_id"] not in seen],
        )
        connection.executemany(
            "INSERT INTO project_model_channels(project_name,model_alias,channel_id,weight) VALUES (?,?,?,?) "
            "ON CONFLICT(project_name,model_alias,channel_id) DO UPDATE SET weight=excluded.weight",
            [(canonical, alias, channel_id, weight) for channel_id, weight in normalized],
        )
        return mode

    def resolve(
        self, principal: ApiPrincipal, alias: str, *, operation: str | None = None,
        stream: bool = False, multimodal: bool = False,
        response_mode: str | None = None,
        score_operation: str | None = None,
        compatible: Callable[[ModelRoute], bool] | None = None,
        resource_bound: bool = False,
        resilient: bool = False,
        excluded_channels: set[str] | None = None,
    ) -> ModelRoute:
        self.require_enabled()
        if operation:
            self._require_platform_operation_ready(alias, operation, multimodal=multimodal)
        with self.database.connect() as connection:
            rows = connection.execute(
                """
                  SELECT m.alias,m.display_name,m.provider AS model_provider,m.modality,m.protocol,m.capabilities_json,
                       m.upstream_model,g.weight,b.routing_mode,c.provider,c.id AS channel_id,c.name AS channel_name,c.config_json,
                         pc.id AS credential_id,pc.secret_ciphertext,c.max_qps,c.max_concurrency,
                         h.state AS health_state,
                         h.cooldown_until,h.probe_expires_at,
                         (SELECT COUNT(*) FROM project_model_channels members
                          WHERE members.project_name=b.project_name AND members.model_alias=b.model_alias) AS group_size
                FROM model_catalog m
                JOIN project_model_bindings b ON b.model_alias=m.alias AND b.project_name=? AND b.enabled=1
                JOIN project_model_channels g ON g.project_name=b.project_name AND g.model_alias=b.model_alias
                JOIN provider_channels c ON c.id=g.channel_id AND c.project_name=b.project_name
                    AND c.status='active' AND c.deleted_at IS NULL AND c.legacy_retired_at IS NULL
                  AND NOT (c.provider='modeltop' AND m.modality='video')
                JOIN provider_credentials pc ON pc.channel_id=c.id AND pc.status='active'
                LEFT JOIN channel_health h ON h.project_name=g.project_name AND h.model_alias=g.model_alias AND h.channel_id=g.channel_id
                WHERE m.alias=? AND m.enabled=1
                ORDER BY c.id
                """,
                (principal.project_name, alias),
            ).fetchall()
            if resource_bound and rows and int(rows[0]["group_size"]) > 1:
                raise ApiError(
                    "asset://素材绑定原渠道，当前多渠道组无法确认资源归属；请改用HTTP(S)素材URL",
                    422, "provider_resource_route_ambiguous",
                )
            if resource_bound and rows and rows[0]["provider"] == "volcengine_ark":
                self.settings.check_asset_channel(principal.id, principal.project_name, rows[0]["channel_id"])
        if not rows:
            raise ApiError("当前项目未启用该模型或没有可用渠道", 403, "model_not_allowed")
        candidates: list[tuple[float, ModelRoute]] = []
        unsupported = False
        unavailable = False
        compatibility_errors: list[ApiError] = []
        for row in rows:
            try:
                secret = self.vault.decrypt(row["secret_ciphertext"])
                if row["provider"] == "vega":
                    vega.tokenhub_api_key(secret)
                config = _loaded(row["config_json"], {})
                upstream_model, capabilities = _channel_model(
                    alias, row["provider"], row["upstream_model"], row["capabilities_json"], config
                )
                route = ModelRoute(
                    alias=row["alias"], display_name=row["display_name"], provider=row["provider"],
                    modality=row["modality"], protocol=row["protocol"], capabilities=capabilities,
                    upstream_model=upstream_model, channel_id=row["channel_id"],
                    channel_name=row["channel_name"], channel_config=config,
                    credential_id=row["credential_id"], secret=secret,
                    max_qps=row["max_qps"], max_concurrency=row["max_concurrency"],
                )
            except ApiError as error:
                if error.code == "provider_model_region_unavailable":
                    unsupported = True
                    compatibility_errors.append(error)
                continue
            except (ValueError, TypeError):
                continue
            if operation and not self._route_supports_operation(route, operation, stream=stream, multimodal=multimodal):
                unsupported = True
                expected_modality = {"chat": "text", "responses": "text", "embeddings": "embedding", "image": "image", "video": "video", "tts": "audio", "audio_generation": "audio", "asr": "audio"}.get(operation)
                if expected_modality and route.modality != expected_modality:
                    compatibility_errors.append(ApiError("模型不支持该接口类型", 422, "model_modality_mismatch"))
                elif operation in {"tts", "audio_generation", "asr"}:
                    compatibility_errors.append(ApiError("模型不支持该接口类型", 422, "model_modality_mismatch"))
                elif stream and self._route_supports_operation(route, operation, stream=False, multimodal=multimodal):
                    compatibility_errors.append(ApiError("模型不支持流式调用", 422, "model_stream_unsupported"))
                continue
            if compatible is not None:
                try:
                    if not compatible(route):
                        unsupported = True
                        continue
                except ApiError as error:
                    unsupported = True
                    compatibility_errors.append(error)
                    continue
            if resilient:
                state = row["health_state"]
                now = time.time()
                blocked = (route.channel_id in (excluded_channels or set()) or
                           state == "open" and (row["cooldown_until"] or 0) > now or
                           state == "half_open" and (row["probe_expires_at"] or 0) > now)
                if blocked:
                    unavailable = True
                    continue
            candidates.append((int(row["weight"]), route))
        if not candidates:
            if unavailable:
                raise ApiError("当前模型没有可用的健康渠道，请稍后重试", 503, "model_channels_unavailable")
            if unsupported:
                if compatibility_errors and len(compatibility_errors) == len(rows) and all(
                    error.code == compatibility_errors[0].code for error in compatibility_errors
                ):
                    raise compatibility_errors[0]
                raise ApiError("没有渠道确认支持此请求的操作或参数", 422, "model_operation_unsupported")
            raise ApiError("当前项目模型没有有效渠道凭证", 403, "model_not_allowed")
        if rows[0]["routing_mode"] == "automatic" and operation:
            mode = response_mode or ("stream" if stream else "async_submit" if operation in {"video", "asr"} else "sync")
            profile_operation = score_operation or operation
            valid_profiles = {"chat": {"sync", "stream"}, "responses": {"sync", "stream"},
                              "image": {"sync", "async_submit"}, "video": {"async_submit"},
                              "embeddings": {"sync"}, "embeddings_multimodal": {"sync"},
                              "tts": {"sync"}, "audio_generation": {"sync"}, "asr": {"async_submit"}}
            if mode in valid_profiles.get(profile_operation, set()):
                snapshot = self._dynamic_weights(principal.project_name, alias, profile_operation, mode)
                candidates = [(weight * snapshot["channels"].get(route.channel_id, {}).get("factor", 1.0), route) for weight, route in candidates]
        return self.channel_capacity.reserve_weighted(candidates, self.routing_random)

    def available_models(self, project_name: str) -> list[dict[str, Any]]:
        """Project catalog shared by discovery, pricing, the workspace and the admin preview."""
        self.require_enabled()
        meter_active = self._platform_meter_active_now()
        with self.database.connect() as connection:
            rows = connection.execute(
                """
                SELECT m.alias,m.display_name,m.modality,m.protocol,m.capabilities_json,m.upstream_model,m.provider AS model_provider,
                       c.provider,c.id AS channel_id,c.config_json,pc.secret_ciphertext
                FROM model_catalog m
                JOIN project_model_bindings b ON b.model_alias=m.alias AND b.project_name=? AND b.enabled=1
                JOIN project_model_channels g ON g.project_name=b.project_name AND g.model_alias=b.model_alias
                JOIN provider_channels c ON c.id=g.channel_id AND c.project_name=b.project_name
                  AND c.status='active' AND c.deleted_at IS NULL AND c.legacy_retired_at IS NULL
                  AND NOT (c.provider='modeltop' AND m.modality='video')
                JOIN provider_credentials pc ON pc.channel_id=c.id AND pc.status='active'
                WHERE m.enabled=1 ORDER BY m.alias,c.id
                """, (project_name,),
            ).fetchall()
        grouped: dict[str, list[tuple[Any, dict[str, Any]]]] = {}
        for row in rows:
            try:
                if row["provider"] == "vega":
                    vega.tokenhub_api_key(self.vault.decrypt(row["secret_ciphertext"]))
                capabilities = _channel_model(row["alias"], row["provider"], row["upstream_model"],
                                              row["capabilities_json"], _loaded(row["config_json"], {}))[1]
            except ApiError:
                continue
            grouped.setdefault(row["alias"], []).append((row, capabilities))
        result = []
        for candidates in grouped.values():
            row = candidates[0][0]
            keys = set.intersection(*(set(capabilities) for _, capabilities in candidates))
            capabilities: dict[str, Any] = {}
            for key in keys:
                values = [candidate[1][key] for candidate in candidates]
                if all(isinstance(value, bool) for value in values):
                    capabilities[key] = all(values)
                elif all(isinstance(value, list) for value in values):
                    capabilities[key] = [item for item in values[0] if all(item in value for value in values[1:])]
                elif all(value == values[0] for value in values):
                    capabilities[key] = values[0]
            if meter_active:
                from .platform_meter_readiness import catalog_operations

                model = {"alias": row["alias"], "modality": row["modality"],
                         "protocol": row["protocol"], "capabilities": capabilities}
                ready = {operation for operation in catalog_operations(model)
                         if self._platform_operation_ready(row["alias"], operation,
                                                           multimodal=operation == "embeddings_multimodal")}
                if row["modality"] == "text":
                    for operation in ("chat", "responses"):
                        if operation in capabilities and operation not in ready:
                            capabilities[operation] = False
                    if not ({"chat", "responses"} & ready):
                        continue
                elif row["modality"] == "image":
                    if "image" not in ready:
                        continue
                    if "image_task" not in ready:
                        capabilities["asyncTasks"] = False
                elif row["modality"] == "video":
                    if "video" not in ready:
                        continue
                elif row["modality"] == "embedding":
                    if "embeddings" not in ready:
                        continue
                    capabilities["multimodal"] = "embeddings_multimodal" in ready
                elif row["modality"] == "audio":
                    operation = {"speech_tts": "tts", "speech_asr": "transcription",
                                 "speech_audio_generation": "audio_generation"}.get(row["protocol"])
                    if operation not in ready:
                        continue
            result.append({
                "id": row["alias"], "object": "model", "created": 0, "owned_by": "richbest",
                "display_name": row["display_name"], "modality": row["modality"],
                "manufacturer": _model_manufacturer(row["alias"]), "capabilities": capabilities,
            })
        return result

    @staticmethod
    def _route_supports_operation(
        route: ModelRoute, operation: str, *, stream: bool = False, multimodal: bool = False
    ) -> bool:
        capabilities = route.capabilities
        if operation in {"chat", "responses"}:
            return route.modality == "text" and bool(capabilities.get(operation)) and (not stream or bool(capabilities.get("stream")))
        if operation == "embeddings":
            return route.modality == "embedding" and bool(capabilities.get("embeddings")) and (not multimodal or bool(capabilities.get("multimodal")))
        if operation == "image":
            return route.modality == "image" and (
                capabilities.get("generations") is True or capabilities.get("asyncTasks") is True
            )
        if operation == "video":
            return route.modality == "video" and route.protocol in {"async_video", "modeltop_video"}
        if operation in {"tts", "audio_generation", "asr"}:
            expected = {"tts": "speech_tts", "audio_generation": "speech_audio_generation", "asr": "speech_asr"}[operation]
            return route.modality == "audio" and route.protocol == expected
        return False

    def validate_text_operation(
        self, principal: ApiPrincipal, alias: str, operation: str, *, stream: bool,
        payload: dict[str, Any] | None = None,
        resilient: bool = False, excluded_channels: set[str] | None = None,
    ) -> ModelRoute:
        request = payload or {}
        has_image = _contains_image_input(request)
        image_count = _text_image_count(request)
        image_data_sizes = _text_image_data_sizes(request)
        def compatible(route: ModelRoute) -> bool:
            if route.alias == ark_coze.ALIAS:
                ark_coze.validate_input(request.get("messages" if operation == "chat" else "input"))
            if has_image and not route.capabilities.get("imageInput"):
                raise ApiError("模型不支持图片输入", 422, "model_image_input_unsupported")
            if image_count:
                maximum_images = route.capabilities.get("maxInputImages") or {
                    "deepseek": 600, "volcengine_ark": 3600,
                }.get(route.provider)
                if maximum_images is None or image_count > maximum_images:
                    return False
            if image_data_sizes:
                maximum_bytes = route.capabilities.get("maxInputImageBytes") or {
                    "deepseek": 32 * 1024 * 1024, "volcengine_ark": 50_000_000,
                }.get(route.provider)
                if maximum_bytes is None:
                    return False
                if any(size > maximum_bytes for size in image_data_sizes):
                    return False
            if _contains_file_reference(request) and not (
                route.provider == "deepseek" and route.alias == deepseek_flash.COMPAT_ALIAS
            ):
                return False
            if operation == "responses":
                if route.provider != "deepseek" and {"safety_check", "title"} & set(request):
                    return False
                tools = request.get("tools")
                if tools is not None:
                    if not isinstance(tools, list):
                        return False
                    tool_types = []
                    for tool in tools:
                        if not isinstance(tool, dict):
                            return False
                        tool_type = tool.get("type")
                        if not isinstance(tool_type, str):
                            return False
                        tool_types.append(tool_type)
                        if tool_type == "function":
                            continue
                        if tool_type == "tool_search":
                            if not (route.provider == "deepseek" and route.alias == deepseek_flash.COMPAT_ALIAS
                                    and tool.get("execution") == "client"):
                                return False
                            continue
                        if tool_type == "web_search":
                            if not (route.provider == "deepseek" and route.alias == "deepseek-v4-pro"):
                                return False
                            continue
                        if tool_type in {"deepseek_web_search", "deepseek_read_url"}:
                            if route.provider != "deepseek" or route.alias != deepseek_flash.COMPAT_ALIAS:
                                return False
                            continue
                        if tool_type == "custom" and route.provider == "deepseek" and tool.get("name") == "apply_patch":
                            continue
                        return False
                    if "web_search" in tool_types and {"deepseek_web_search", "deepseek_read_url"} & set(tool_types):
                        return False
                    deepseek_tools = {"deepseek_web_search", "deepseek_read_url"} & set(tool_types)
                    if deepseek_tools and (
                        set(tool_types) - deepseek_tools
                        or "functions" in request
                        or "function_call" in request
                        or {"safety_check", "title"} & set(request)
                        or _tool_choice_targets(request.get("tool_choice"), deepseek_tools)
                    ):
                        return False
            elif operation == "chat":
                tools = request.get("tools")
                if tools is not None:
                    if not isinstance(tools, list) or any(not isinstance(tool, dict) for tool in tools):
                        return False
                    tool_types = [tool.get("type") for tool in tools]
                    if any(
                        not isinstance(tool_type, str)
                        or tool_type not in {"function", "deepseek_web_search", "deepseek_read_url"}
                        for tool_type in tool_types
                    ):
                        return False
                    deepseek_tools = {"deepseek_web_search", "deepseek_read_url"} & set(tool_types)
                    if deepseek_tools and (
                        route.provider != "deepseek"
                        or route.alias != deepseek_flash.COMPAT_ALIAS
                        or set(tool_types) - deepseek_tools
                        or "functions" in request
                        or "function_call" in request
                        or _tool_choice_targets(request.get("tool_choice"), deepseek_tools)
                    ):
                        return False
            self.validate_deepseek_text_payload(route, operation, request)
            if {"thinking_enabled", "reasoning_split"} & set(request):
                return False
            return True
        return self.resolve(principal, alias, operation=operation, stream=stream, compatible=compatible,
                            resilient=resilient, excluded_channels=excluded_channels)

    def _base_url(self, route: ModelRoute) -> str:
        if route.provider in linkcredit.BASE_URLS:
            return linkcredit.BASE_URLS[route.provider]
        if route.provider == "vega" and route.modality == "text" and route.alias in TOKENHUB_TEXT_MODELS:
            return "https://tokenhub.tencentmaas.com/v1"
        if route.provider == "modeltop":
            # New ModelTop video routes are excluded; retain this URL for polling
            # tasks pinned to ModelTop before video support was retired.
            return "https://modeltop.ai/api/v3" if route.modality == "video" else "https://modeltop.ai/v1"
        if route.provider == "openai":
            return "https://api.openai.com/v1"
        if route.provider == "deepseek":
            return "https://api.deepseek.com"
        if route.provider == "maxmodel":
            return "https://api.maxmodel.com/v1"
        if route.provider == "volcengine_ark":
            return "https://ark.cn-beijing.volces.com/api/v3"
        if route.provider == "byteplus_modelark":
            return "https://ark.ap-southeast.bytepluses.com/api/v3"
        if route.provider == "volcengine_speech":
            return "https://openspeech.bytedance.com"
        if route.provider == "minimax":
            return "https://api.minimax.cn"
        if route.provider == "aliyun_bailian":
            workspace = route.channel_config.get("workspaceId", "")
            region = route.channel_config.get("region", "cn-beijing")
            if not workspace or region not in ALIYUN_REGIONS:
                raise ApiError("阿里百炼渠道配置不完整", 503, "aliyun_channel_invalid")
            return f"https://{workspace}.{region}.maas.aliyuncs.com"
        raise ApiError("供应商适配器不存在", 503, "provider_adapter_missing")

    @staticmethod
    def _headers(route: ModelRoute) -> dict[str, str]:
        if route.provider == "vega":
            return {"authorization": f"Bearer {vega.tokenhub_api_key(route.secret)}", "content-type": "application/json"}
        if route.provider == "volcengine_speech":
            return {"x-api-key": route.secret, "content-type": "application/json"}
        headers = {"authorization": f"Bearer {route.secret}", "content-type": "application/json"}
        if route.provider == "openai":
            organization = route.channel_config.get("organization")
            project = route.channel_config.get("project")
            if organization:
                headers["openai-organization"] = organization
            if project:
                headers["openai-project"] = project
        return headers

    @staticmethod
    def _provider_path(route: ModelRoute, path: str) -> str:
        if route.provider != "aliyun_bailian":
            return path
        if path in {"/chat/completions", "/responses", "/embeddings", "/embeddings/multimodal"}:
            return "/compatible-mode/v1" + path
        if path.startswith(("/services/", "/tasks/")):
            return "/api/v1" + path
        return path

    async def _request(
        self, route: ModelRoute, method: str, path: str, payload: dict[str, Any] | None = None,
        *, extra_headers: dict[str, str] | None = None, connect_budget: float | None = None,
    ) -> tuple[httpx.Response, dict[str, Any]]:
        if route.provider == "vega" and route.modality != "text":
            if not vega.is_tokenhub_secret(route.secret):
                raise ApiError("腾讯云点播渠道已退役；旧任务不再查询，请为新请求配置 TokenHub API Key",
                               410, "legacy_vod_retired")
            if route.modality not in {"video", "image"}:
                raise ApiError("TokenHub Vega 文本模型已退役", 410, "vega_model_retired")
            return await self._tokenhub_request(route, method, path, payload or {}, connect_budget=connect_budget)
        submitted = False
        try:
            async with httpx.AsyncClient(
                timeout=self._model_timeout(connect_budget=connect_budget, generation=method == "POST" and (
                    route.modality in {"text", "image", "audio"} or path == "/contents/generations/tasks"
                )),
                transport=self._request_transport(),
            ) as client:
                submitted = method == "POST"
                async with self._capacity_dispatch(route):
                    response = await client.request(
                        method,
                        f"{self._base_url(route)}{self._provider_path(route, path)}",
                        headers={
                            **self._headers(route),
                            **({"x-dashscope-async": "enable"} if (
                                route.provider == "aliyun_bailian" and method == "POST"
                                and path == "/services/aigc/video-generation/video-synthesis"
                            ) else {}),
                            **(extra_headers or {}),
                        },
                        json=payload,
                    )
        except httpx.RequestError as error:
            raise self._transport_error(error, submitted=method == "POST") from error
        except ssl.SSLError as error:
            raise self._ssl_error(submitted=submitted) from error
        try:
            data = response.json()
        except ValueError:
            data = {}
            if response.status_code < 400 and response.content:
                raise ApiError("模型供应商返回了无效响应", 502, "provider_response_invalid")
        if response.status_code >= 400:
            if route.alias == ark_audio.ALIAS:
                raise ApiError("音频生成请求被拒绝，请核对素材、权限及额度", response.status_code, "provider_request_failed")
            message = "模型供应商拒绝了请求"
            error_data = data.get("error") if isinstance(data, dict) else None
            if (route.provider == "volcengine_ark" and method == "POST" and path == "/contents/generations/tasks"
                    and response.status_code == 429 and isinstance(error_data, dict)
                    and error_data.get("param") == "safety_identifier"):
                # A rejection explicitly scoped to one user must not open the
                # shared channel's circuit or trigger a retry on another account.
                raise ApiError(
                    "当前用户的视频生成请求已被限流。请暂停提交，保留原脱敏 ID，稍后再试。"
                    "若持续受限，请联系平台管理员排查。", 429, "safety_identifier_rate_limited",
                    details={"param": "safety_identifier"},
                )
            if isinstance(data, dict):
                if isinstance(error_data, dict) and isinstance(error_data.get("message"), str):
                    message = error_data["message"][:500]
                elif isinstance(data.get("message"), str):
                    message = data["message"][:500]
                elif isinstance(data.get("msg"), str) and data["msg"]:
                    message = data["msg"][:500]
            if route.provider == "vega":
                message = message.replace(vega.tokenhub_api_key(route.secret), "[REDACTED]")
            elif route.provider == "maxmodel":
                message = message.replace(route.secret, "[REDACTED]")
            elif route.provider == "volcengine_ark" and route.modality == "video" and (
                echoes_identifier(message) or ark_endpoints.echoes_endpoint(message)
            ):
                message = "视频服务拒绝了该请求"
            raise ApiError(
                message,
                response.status_code if 400 <= response.status_code < 600 else 502,
                "provider_request_failed",
                details={"upstreamRequestId": _provider_request_id(response.headers, data)},
            )
        if not isinstance(data, dict):
            raise ApiError("模型供应商返回了无效响应", 502, "provider_response_invalid")
        return response, data

    @staticmethod
    def _is_tokenhub_route(route: ModelRoute) -> bool:
        return route.provider == "vega" and vega.is_tokenhub_secret(route.secret)

    async def _tokenhub_request(
        self, route: ModelRoute, method: str, path: str, payload: dict[str, Any], *, connect_budget: float | None = None
    ) -> tuple[httpx.Response, dict[str, Any]]:
        valid_paths = {
            ("POST", "/v1/wand/vega-videos/tasks"),
            ("POST", "/v1/wand/vega-images/generations"),
            ("POST", "/v1/wand/si-image/generation"),
        }
        is_task_query = method == "GET" and re.fullmatch(
            r"/v1/wand/vega-(?:videos|images)/tasks/[A-Za-z0-9_-]{1,512}", path
        )
        if (method, path) not in valid_paths and not is_task_query:
            raise ApiError("TokenHub请求路径无效", 500, "provider_adapter_invalid")
        url = "https://tokenhub.tencentmaas.com" + path
        headers = {"Authorization": f"Bearer {vega.tokenhub_api_key(route.secret)}",
                   "Content-Type": "application/json"}
        submitted = False
        try:
            async with httpx.AsyncClient(timeout=self._model_timeout(generation=method == "POST", connect_budget=connect_budget),
                                         transport=self._request_transport()) as client:
                submitted = method == "POST"
                async with self._capacity_dispatch(route):
                    response = await client.request(method, url, headers=headers,
                                                    json=payload if method != "GET" else None)
        except httpx.RequestError as error:
            raise self._transport_error(error, submitted=method == "POST") from error
        except ssl.SSLError as error:
            raise self._ssl_error(submitted=submitted) from error
        try:
            data = response.json()
        except ValueError as error:
            raise ApiError("TokenHub返回了无效响应", 502, "provider_response_invalid") from error
        if not isinstance(data, dict):
            raise ApiError("TokenHub返回了无效响应", 502, "provider_response_invalid")
        task_error = (
            method == "GET" and str(data.get("status") or "").lower() == "failed"
            and isinstance(data.get("error"), dict)
        )
        if response.status_code >= 400 or (isinstance(data.get("error"), dict) and not task_error):
            detail = data.get("error") if isinstance(data.get("error"), dict) else data
            message = str(detail.get("message") or data.get("message") or "TokenHub请求失败")[:500]
            message = message.replace(vega.tokenhub_api_key(route.secret), "[REDACTED]")
            status = 429 if response.status_code == 429 else 502
            error = ApiError(message, status, "tokenhub_request_failed", details={
                "upstreamCode": str(detail.get("code") or "upstream_error")[:128],
                "upstreamRequestId": data.get("request_id") if isinstance(data.get("request_id"), str) else None,
                "automaticRetry": False,
                "outcomeUnknown": method == "POST" and response.status_code >= 500,
            })
            error.upstream_status = response.status_code
            raise error
        if task_error:
            detail = dict(data["error"])
            detail["message"] = str(detail.get("message") or "TokenHub任务失败").replace(
                vega.tokenhub_api_key(route.secret), "[REDACTED]"
            )[:500]
            data["error"] = detail
        return response, data

    async def test_channel(self, channel_id: str) -> dict[str, Any]:
        self.require_enabled()
        with self.database.connect() as connection:
            row = connection.execute(
                """
                SELECT c.*,pc.id AS credential_id,pc.secret_ciphertext
                FROM provider_channels c JOIN provider_credentials pc
                  ON pc.channel_id=c.id AND pc.status='active'
                WHERE c.id=? AND c.deleted_at IS NULL
                """,
                (channel_id,),
            ).fetchone()
        if row is None:
            raise ApiError("供应商渠道不存在", 404, "provider_channel_not_found")
        if row["legacy_retired_at"]:
            raise ApiError("历史 MaxModel 渠道仅保留历史记录，不能执行测试", 409, "provider_channel_legacy")
        route = ModelRoute(
            alias="channel-test",
            display_name="channel-test",
            provider=row["provider"],
            modality="text",
            protocol="test",
            capabilities={},
            upstream_model="",
            channel_id=row["id"],
            channel_name=row["name"],
            channel_config=_loaded(row["config_json"], {}),
            credential_id=row["credential_id"],
            secret=self.vault.decrypt(row["secret_ciphertext"]),
            max_qps=row["max_qps"],
            max_concurrency=row["max_concurrency"],
        )
        if route.provider in {"volcengine_speech", "byteplus_modelark", "modeltop", "vega"}:
            provider_name = {
                "volcengine_speech": "豆包语音",
                "byteplus_modelark": "BytePlus ModelArk",
                "modeltop": "ModelTop",
                "vega": "Vega（腾讯云 TokenHub）",
            }[route.provider]
            message = f"{provider_name}没有可靠的免费凭证探测接口，请绑定模型后从用户端发起一次真实测试"
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE provider_channels SET last_test_status='manual',last_test_at=CURRENT_TIMESTAMP,"
                    "last_test_latency_ms=NULL,last_test_error=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (message, channel_id),
                )
            return {"status": "manual", "latencyMs": None, "message": message}
        path = "/v1/models" if route.provider == "minimax" else "/models"
        started = time.monotonic()
        status = "success"
        error_message: str | None = None
        try:
            await self._request(route, "GET", path)
        except ApiError as error:
            status = "failed"
            error_message = error.message[:500]
        latency = round((time.monotonic() - started) * 1000)
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE provider_channels SET last_test_status=?,last_test_at=CURRENT_TIMESTAMP,"
                "last_test_latency_ms=?,last_test_error=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (status, latency, error_message, channel_id),
            )
        return {"status": status, "latencyMs": latency, "message": error_message}

    def _record_usage(
        self,
        *,
        request_id: str,
        principal: ApiPrincipal,
        route: ModelRoute,
        status: str,
        task_id: str | None = None,
        provider_request_id: str | None = None,
        usage: dict[str, Any] | None = None,
        generated_images: int | None = None,
        video_seconds: float | None = None,
        width: int | None = None,
        height: int | None = None,
        input_characters: int | None = None,
        audio_seconds: float | None = None,
        usage_dimension: str | None = None,
        shadow_measurement: dict[str, Any] | None = None,
        operation: str | None = None,
        meter_policy_started_at: int | None = None,
        transaction=None,
    ) -> None:
        usage = usage or {}
        platform_policy_active = bool(
            shadow_measurement is not None and meter_policy_started_at is not None
            and platform_meter_is_active(self.database, meter_policy_started_at)
        )
        measurement_method = (shadow_measurement or {}).get("measurement_method", "shadow_tokenizer")
        if platform_policy_active:
            measurement_method = {
                "shadow_tokenizer": "platform_tokenizer",
                "shadow_media": "platform_media",
            }.get(measurement_method, measurement_method)
        input_tokens, output_tokens, total_tokens = token_counts(usage)
        token_details = usage.get("prompt_tokens_details")
        if not isinstance(token_details, dict):
            token_details = usage.get("input_tokens_details")
        token_details = token_details if isinstance(token_details, dict) else {}
        cached_input_tokens = token_count(token_details.get(
            "cached_tokens", usage.get("cached_input_tokens", usage.get("prompt_cache_hit_tokens"))
        ))
        with (self.database.connect() if transaction is None else nullcontext(transaction)) as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO inference_usage
                (id,request_id,task_id,api_key_id,project_name,model_alias,channel_id,
                 provider_request_id,status,input_tokens,cached_input_tokens,output_tokens,total_tokens,usage_dimension,
                 generated_images,video_seconds,video_width,video_height,input_characters,
                 audio_seconds,meter_policy_started_at,settled_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
                """,
                (
                    f"ius_{uuid.uuid4().hex}", request_id, task_id, principal.id,
                    principal.project_name, route.alias, route.channel_id,
                    provider_request_id, status,
                    input_tokens, cached_input_tokens, output_tokens, total_tokens,
                    usage_dimension, generated_images, video_seconds, width, height,
                    input_characters, audio_seconds, meter_policy_started_at,
                ),
            )
            # Procurement uses the original supplier quantities in this same transaction.
            self.credit.finish(connection, request_id)
            if shadow_measurement is not None and operation is not None and status == "succeeded":
                savepoint = False
                try:
                    connection.execute("SAVEPOINT platform_shadow_usage")
                    savepoint = True
                    parent = connection.execute(
                        "SELECT id FROM inference_usage WHERE request_id=? AND api_key_id=? "
                        "AND project_name=? AND model_alias=? AND channel_id=? AND status='succeeded'",
                        (request_id, principal.id, principal.project_name, route.alias, route.channel_id),
                    ).fetchone()
                    if parent is None:
                        raise ValueError("平台影子计量缺少关联用量")
                    record_platform_measurement(
                        connection, usage_id=parent["id"], model_alias=route.alias,
                        channel_id=route.channel_id, operation=operation,
                        metrics=shadow_measurement.get("metrics") if "metrics" in shadow_measurement else {
                            key: shadow_measurement[key] for key in ("input_tokens", "output_tokens", "total_tokens")
                        },
                        meter_version=shadow_measurement["meter_version"],
                        tokenizer_version=shadow_measurement["tokenizer_version"],
                        measurement_method=measurement_method,
                        pending_reason=shadow_measurement.get("pending_reason"),
                    )
                    connection.execute("RELEASE SAVEPOINT platform_shadow_usage")
                    savepoint = False
                except Exception as error:
                    if savepoint:
                        connection.execute("ROLLBACK TO SAVEPOINT platform_shadow_usage")
                        connection.execute("RELEASE SAVEPOINT platform_shadow_usage")
                    logger.warning("平台影子计量记录失败（%s）", type(error).__name__)

    @staticmethod
    def _shadow_text_measurement(operation: str, payload: dict[str, Any], response: dict[str, Any]) -> dict[str, Any] | None:
        try:
            return measure_text(operation, payload, response)
        except Exception:
            # Diagnostics deliberately omit prompts, outputs, and exception text.
            logger.warning("平台影子文本计量失败")
            return None

    @staticmethod
    def _attach_text_media_metrics(
        measurement: dict[str, Any] | None, payload: dict[str, Any], route: ModelRoute
    ) -> dict[str, Any] | None:
        if measurement is None:
            return None
        result = dict(measurement)
        metrics = {key: result[key] for key in ("input_tokens", "output_tokens", "total_tokens") if key in result}
        if route.capabilities.get("imageInput"):
            try:
                metrics["image:input"] = count_input_images(payload)
            except Exception:
                result["metrics"] = {}
                result["pending_reason"] = "text_image_measurement_unknown"
                return result
        result["metrics"] = metrics
        return result

    @staticmethod
    def _channel_request_status(error: BaseException) -> str:
        if isinstance(error, asyncio.CancelledError):
            return "unknown"
        if isinstance(error, ApiError) and error.details.get("outcomeUnknown") is True:
            return "unknown"
        return "failed"

    @staticmethod
    def _stream_event_has_text(operation: str, event: dict[str, Any]) -> bool:
        if operation == "chat":
            choices = event.get("choices")
            if not isinstance(choices, list):
                return False
            for choice in choices:
                if not isinstance(choice, dict):
                    continue
                delta = choice.get("delta")
                if isinstance(delta, dict) and any(
                    isinstance(delta.get(name), str) and bool(delta[name])
                    for name in ("content", "reasoning_content")
                ):
                    return True
            return False
        return (event.get("type") in {"response.output_text.delta", "response.reasoning_text.delta", "response.reasoning_summary_text.delta"}
                and isinstance(event.get("delta"), str) and bool(event["delta"]))

    def _record_channel_request(
        self,
        *,
        principal: ApiPrincipal,
        route: ModelRoute,
        operation: str,
        status: str,
        duration_ms: int,
        response_mode: str | None = None,
        score_duration_ms: int | None = None,
        score_status: str | None = None,
        score_operation: str | None = None,
    ) -> str | None:
        try:
            metric_id = f"prm_{uuid.uuid4().hex}"
            with self.database.connect() as connection:
                connection.execute(
                    """
                    INSERT INTO provider_request_metrics
                    (id,api_key_id,project_name,model_alias,channel_id,channel_name,provider,
                     operation,status,duration_ms,response_mode,score_duration_ms,score_status,score_operation)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        metric_id, principal.id, principal.project_name,
                        route.alias, route.channel_id, route.channel_name, route.provider,
                        operation, status, max(0, duration_ms), response_mode, score_duration_ms, score_status, score_operation,
                    ),
                )
            return metric_id
        except Exception:
            # Telemetry is best-effort and must not change a customer's model result.
            logger.warning("Could not persist provider channel request metric", exc_info=True)
            return None

    async def _track_channel_request(
        self,
        principal: ApiPrincipal,
        route: ModelRoute,
        operation: str,
        call: Callable[[], Any],
        *, response_mode: str = "sync", score_duration: bool = True,
        metric_reference: dict[str, Any] | None = None,
        score_operation: str | None = None,
    ) -> Any:
        started = time.monotonic()
        status = "unknown"
        failure: BaseException | None = None
        try:
            result = await call()
        except BaseException as error:
            failure = error
            status = self._channel_request_status(error)
            raise
        else:
            status = "succeeded"
            return result
        finally:
            elapsed = round((time.monotonic() - started) * 1000)
            capacity_rejected = isinstance(failure, ApiError) and failure.code == "provider_channel_capacity_limited"
            if not capacity_rejected:
                metric_id = self._record_channel_request(
                    principal=principal,
                    route=route,
                    operation=operation,
                    status=status,
                    duration_ms=elapsed,
                    response_mode=response_mode,
                    score_duration_ms=elapsed if score_duration else None,
                    score_status="unknown" if not score_duration and status == "succeeded" else None,
                    score_operation=score_operation,
                )
                if metric_reference is not None:
                    metric_reference.update(id=metric_id, started=started)
            self._release_capacity_reservation(route)

    def channel_request_stats(
        self,
        *,
        project_name: str | None,
        key_id: str | None,
        model: str | None,
        provider: str | None,
        start: str | None,
        end: str | None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_name:
            clauses.append("m.project_name=?")
            params.append(project_name)
        if key_id:
            clauses.append("m.api_key_id=?")
            params.append(key_id)
        if model:
            clauses.append("m.model_alias=?")
            params.append(model)
        if provider:
            clauses.append("m.provider=?")
            params.append(provider)
        if start:
            clauses.append("m.created_at>=?")
            params.append(start)
        if end:
            clauses.append("m.created_at<?")
            params.append(end)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.database.connect() as connection:
            rows = connection.execute(
                """
                SELECT m.channel_id,COALESCE(c.name,MAX(m.channel_name)) AS channel_name,
                       m.provider,COUNT(*) AS request_count,
                       SUM(CASE WHEN m.status='succeeded' THEN 1 ELSE 0 END) AS success_count,
                       SUM(CASE WHEN m.status='failed' THEN 1 ELSE 0 END) AS failure_count,
                       SUM(CASE WHEN m.status='unknown' THEN 1 ELSE 0 END) AS unknown_count,
                       AVG(m.duration_ms) AS average_response_ms
                FROM provider_request_metrics m
                LEFT JOIN provider_channels c ON c.id=m.channel_id
                """ + where + " GROUP BY m.channel_id,m.provider,c.name ORDER BY request_count DESC,channel_name",
                params,
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            success = int(row["success_count"] or 0)
            failed = int(row["failure_count"] or 0)
            known = success + failed
            average = row["average_response_ms"]
            result.append({
                "channelId": row["channel_id"],
                "channelName": row["channel_name"],
                "provider": row["provider"],
                "requestCount": int(row["request_count"] or 0),
                "successCount": success,
                "failureCount": failed,
                "unknownCount": int(row["unknown_count"] or 0),
                "successRate": round(success * 100 / known, 2) if known else None,
                "averageResponseMs": round(average) if average is not None else None,
            })
        return result

    def _speech_headers(
        self, route: ModelRoute, *, resource_id: str | None, request_id: str, require_usage: bool = False
    ) -> dict[str, str]:
        headers = self._headers(route)
        headers.update({
            "x-api-request-id": request_id,
            "x-api-sequence": "-1",
        })
        if resource_id:
            headers["x-api-resource-id"] = resource_id
        if require_usage:
            headers["x-control-require-usage-tokens-return"] = "*"
        return headers

    async def _maxmodel_audio_request(
        self,
        route: ModelRoute,
        path: str,
        *,
        json_payload: dict[str, Any] | None = None,
        form_data: dict[str, str] | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
        binary_response: bool = False,
        connect_budget: float | None = None,
    ) -> tuple[httpx.Response, dict[str, Any], bytes | None]:
        if route.provider != "maxmodel" or path not in {"/audio/speech", "/audio/transcriptions"}:
            raise ApiError("MaxModel音频请求路径无效", 500, "provider_adapter_invalid")
        headers = self._headers(route)
        if files:
            headers.pop("content-type", None)
        try:
            async with httpx.AsyncClient(
                timeout=self._model_timeout(generation=True, connect_budget=connect_budget),
                transport=self._request_transport(),
            ) as client:
                async with self._capacity_dispatch(route):
                    response = await client.post(
                        f"{self._base_url(route)}{self._provider_path(route, path)}",
                        headers=headers,
                        json=json_payload,
                        data=form_data,
                        files=files,
                    )
        except httpx.RequestError as error:
            raise self._transport_error(error, submitted=True) from error
        except ssl.SSLError as error:
            raise self._ssl_error(submitted=True) from error

        data: dict[str, Any] = {}
        if not binary_response or response.status_code >= 400:
            try:
                decoded = response.json()
            except ValueError:
                decoded = {}
            if isinstance(decoded, dict):
                data = decoded
        if response.status_code >= 400:
            message = "MaxModel拒绝了音频请求"
            error_data = data.get("error")
            if isinstance(error_data, dict) and isinstance(error_data.get("message"), str):
                message = error_data["message"][:500]
            elif isinstance(data.get("message"), str):
                message = data["message"][:500]
            message = message.replace(route.secret, "[REDACTED]")
            raise ApiError(
                message,
                response.status_code if 400 <= response.status_code < 600 else 502,
                "provider_request_failed",
                details={"upstreamRequestId": _provider_request_id(response.headers, data)},
            )
        if binary_response:
            content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if not response.content or not (content_type.startswith("audio/") or content_type == "application/octet-stream"):
                raise ApiError("MaxModel未返回有效音频", 502, "provider_response_invalid")
            return response, data, response.content
        if not data:
            raise ApiError("MaxModel返回了无效音频响应", 502, "provider_response_invalid")
        return response, data, None

    def _fetch_transcription_audio(self, url: str) -> tuple[bytes, Decimal, str, str]:
        metadata: dict[str, str] = {}
        with tempfile.NamedTemporaryFile(prefix="maxmodel-asr-", suffix=".media") as local:
            fetch_media(url, local, response_metadata=metadata)
            local.flush()
            duration = measure_local_duration(
                Path(local.name), "audio", ffprobe_path=self.settings.ffprobe_path,
            )
            local.seek(0)
            content = local.read()

        content_type = metadata.get("content_type", "application/octet-stream")
        extension_by_type = {
            "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/mp4": ".m4a",
            "audio/x-m4a": ".m4a", "audio/wav": ".wav", "audio/wave": ".wav",
            "audio/x-wav": ".wav", "audio/webm": ".webm", "audio/ogg": ".ogg",
            "application/ogg": ".ogg", "audio/flac": ".flac", "audio/x-flac": ".flac",
            "video/mp4": ".mp4",
        }
        extension = extension_by_type.get(content_type)
        if extension is None and content_type == "application/octet-stream":
            source_extension = Path(urlsplit(url).path).suffix.lower()
            if source_extension in {".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".wav", ".webm", ".ogg", ".oga", ".flac"}:
                extension = source_extension
            elif content.startswith(b"RIFF") and content[8:12] == b"WAVE":
                extension = ".wav"
            elif content.startswith(b"ID3"):
                extension = ".mp3"
            elif content.startswith(b"OggS"):
                extension = ".ogg"
            elif content.startswith(b"fLaC"):
                extension = ".flac"
            elif content[4:8] == b"ftyp":
                extension = ".m4a"
            elif content.startswith(b"\x1aE\xdf\xa3"):
                extension = ".webm"
        if extension is None:
            raise MediaFetchError("音频格式无法识别")
        mime_type = content_type if content_type != "application/octet-stream" else (
            mimetypes.guess_type("audio" + extension)[0] or "application/octet-stream"
        )
        return content, duration, "audio" + extension, mime_type

    async def _speech_request(
        self,
        route: ModelRoute,
        path: str,
        payload: dict[str, Any],
        *,
        request_id: str,
        resource_id: str | None,
        require_usage: bool = False,
        connect_budget: float | None = None,
    ) -> tuple[httpx.Response, dict[str, Any]]:
        try:
            async with httpx.AsyncClient(
                timeout=self._model_timeout(generation=not path.endswith("/query"), connect_budget=connect_budget),
                transport=self._request_transport(),
            ) as client:
                async with self._capacity_dispatch(route):
                    response = await client.post(
                        f"{self._base_url(route)}{self._provider_path(route, path)}",
                        headers=self._speech_headers(
                            route,
                            resource_id=resource_id,
                            request_id=request_id,
                            require_usage=require_usage,
                        ),
                        json=payload,
                    )
        except httpx.RequestError as error:
            raise self._transport_error(error, submitted=True) from error
        status_code = response.headers.get("x-api-status-code")
        status_ok = not status_code or status_code == "0" or status_code.startswith("2000000")
        if response.status_code >= 400 or not status_ok:
            message = response.headers.get("x-api-message")
            if not message:
                try:
                    error_body = response.json()
                except ValueError:
                    error_body = {}
                if isinstance(error_body, dict):
                    message = error_body.get("message") or error_body.get("error")
            message = str(message or "豆包语音服务拒绝了请求")
            raise ApiError(
                message[:500],
                response.status_code if response.status_code >= 400 else 502,
                "provider_request_failed",
                details={"upstreamRequestId": response.headers.get("x-tt-logid") or request_id},
            )
        try:
            data = response.json() if response.content else {}
        except ValueError as error:
            raise ApiError("豆包语音服务返回了无效响应", 502, "provider_response_invalid") from error
        if not isinstance(data, dict):
            raise ApiError("豆包语音服务返回了无效响应", 502, "provider_response_invalid")
        return response, data

    @staticmethod
    def _embedding_usage_dimension(payload: dict[str, Any]) -> str | None:
        kinds: set[str] = set()

        def visit(value: Any) -> None:
            if isinstance(value, dict):
                kind = value.get("type")
                if isinstance(kind, str):
                    if kind == "text":
                        kinds.add("text")
                    elif kind in {"image", "image_url", "input_image"}:
                        kinds.add("image")
                    elif kind in {"video", "video_url", "input_video"}:
                        kinds.add("video")
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)
            elif isinstance(value, str) and not kinds:
                kinds.add("text")

        visit(payload.get("input"))
        return next(iter(kinds)) if len(kinds) == 1 else "mixed" if kinds else None

    async def embeddings(
        self, principal: ApiPrincipal, alias: str, payload: dict[str, Any], *, multimodal: bool,
        request_id: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        request_id = request_id or f"req_{uuid.uuid4().hex}"
        meter_policy_started_at = _now_epoch()
        score_operation = "embeddings_multimodal" if multimodal else "embeddings"
        route = self.resolve(principal, alias, operation="embeddings", multimodal=multimodal, resilient=True,
                             score_operation=score_operation)
        if route.modality != "embedding" or not route.capabilities.get("embeddings"):
            raise ApiError("该模型不支持向量化接口", 422, "model_modality_mismatch")
        if multimodal and not route.capabilities.get("multimodal"):
            raise ApiError("该模型不支持多模态向量化", 422, "model_operation_unsupported")
        input_value = payload.get("input")
        has_video = multimodal and self._contains_embedding_video(input_value)
        video_input_seconds: Decimal | None = None
        if has_video:
            try:
                sources = input_media_sources({"input": input_value}, "video")
                if not sources:
                    raise MediaMeasurementError("视频输入未提供可测量地址")
                durations: list[Decimal] = []
                for source in sources:
                    if source.startswith("data:"):
                        duration = measure_base64_duration(
                            source, "video", ffprobe_path=self.settings.ffprobe_path,
                        )
                    else:
                        duration = measure_remote_duration(
                            source, "video", ffprobe_path=self.settings.ffprobe_path,
                        )
                    durations.append(duration)
                video_input_seconds = sum(durations, Decimal(0))
            except Exception as error:
                logger.info("多模态向量化输入视频无法通过平台时长校验")
                raise ApiError("输入视频无法安全读取或测量，请检查素材后重试", 422,
                               "embedding_video_measurement_failed") from error
        async def send(candidate: ModelRoute, connect_budget: float | None):
            upstream = dict(payload)
            upstream["model"] = candidate.upstream_model
            # Ark's current embedding-vision release accepts text through the
            # multimodal endpoint. Preserve the compatible surface by adapting
            # one text input and normalizing the provider response.
            adapt_vision_text = not multimodal and candidate.upstream_model.startswith(
                "doubao-embedding-vision-"
            )
            if adapt_vision_text:
                input_value = upstream.get("input")
                if isinstance(input_value, list):
                    if len(input_value) != 1 or not isinstance(input_value[0], str):
                        raise ApiError("当前模型的文本向量化一次仅支持一个字符串", 422, "embedding_batch_unsupported")
                    input_value = input_value[0]
                if not isinstance(input_value, str):
                    raise ApiError("当前模型的文本向量化仅支持字符串输入", 422, "embedding_input_invalid")
                upstream["input"] = [{"type": "text", "text": input_value}]
                upstream.pop("sparse_embedding", None)
            response, data = await self._request(
                candidate, "POST", "/embeddings/multimodal" if multimodal or adapt_vision_text else "/embeddings",
                upstream, connect_budget=connect_budget,
            )
            if adapt_vision_text:
                provider_data = data.get("data")
                vector = provider_data.get("embedding") if isinstance(provider_data, dict) else None
                if not isinstance(vector, list):
                    raise ApiError("模型供应商返回了无效向量", 502, "provider_response_invalid")
                data = {
                    "object": "list",
                    "data": [{"object": "embedding", "index": 0, "embedding": vector}],
                    "model": candidate.alias,
                    "usage": data.get("usage") if isinstance(data.get("usage"), dict) else {},
                }
            else:
                data["model"] = candidate.alias
            return response, data, adapt_vision_text

        route, (response, data, adapt_vision_text) = await self._call_resilient(
            principal, route, "embeddings", send,
            compatible=lambda candidate: self._route_supports_operation(
                candidate, "embeddings", multimodal=multimodal,
            ),
            multimodal=multimodal, score_operation=score_operation,
        )
        provider_request_id = _provider_request_id(response.headers, data)
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        shadow = await asyncio.to_thread(self._shadow_text_measurement, "embeddings", payload, data)
        if shadow is not None:
            shadow["metrics"] = {
                key: shadow[key] for key in ("input_tokens", "output_tokens", "total_tokens") if key in shadow
            }
        dimension = "text" if adapt_vision_text else self._embedding_usage_dimension(payload)
        if shadow is not None:
            try:
                shadow["metrics"]["image:input"] = count_input_images(payload)
                if has_video:
                    if video_input_seconds is None:
                        raise MediaMeasurementError("视频输入时长缺失")
                    shadow["metrics"]["video_second:input"] = video_input_seconds
                    shadow["measurement_method"] = "shadow_media"
                else:
                    shadow["metrics"]["video_second:input"] = 0
            except Exception:
                shadow = None
        if shadow is None:
            shadow = {
                "metrics": {}, "meter_version": "embedding-v1", "tokenizer_version": TOKENIZER_VERSION,
                "measurement_method": "shadow_tokenizer", "pending_reason": "embedding_measurement_unknown",
            }
        data = _serialize_embeddings(data, route.alias)
        _add_media_usage(data, usage, None if shadow.get("pending_reason") else shadow["metrics"])
        self._record_usage(
            request_id=request_id,
            principal=principal,
            route=route,
            status="succeeded",
            provider_request_id=provider_request_id,
            usage=usage,
            usage_dimension=dimension,
            shadow_measurement=shadow,
            operation="embeddings",
            meter_policy_started_at=meter_policy_started_at,
        )
        return data, request_id

    @staticmethod
    def _contains_embedding_video(value: Any) -> bool:
        if isinstance(value, list):
            return any(ProviderRelay._contains_embedding_video(item) for item in value)
        if isinstance(value, dict):
            if value.get("type") in {"video", "video_url", "input_video"}:
                return True
            return any(ProviderRelay._contains_embedding_video(item) for item in value.values())
        return False

    async def synthesize_speech(
        self, principal: ApiPrincipal, alias: str, payload: dict[str, Any], *, request_id: str | None = None
    ) -> tuple[bytes, str, dict[str, str]]:
        request_id = request_id or f"req_{uuid.uuid4().hex}"
        meter_policy_started_at = _now_epoch()
        route = self.resolve(principal, alias, operation="tts", resilient=True)
        if route.modality != "audio" or route.protocol != "speech_tts":
            raise ApiError("该模型不支持语音合成接口", 422, "model_modality_mismatch")
        text = str(payload.get("input") or "").strip()
        voice = str(payload.get("voice") or "").strip()
        if not text or len(text) > 10000:
            raise ApiError("input不能为空或过长", 422, "audio_input_invalid")
        if not voice or len(voice) > 128:
            raise ApiError("voice必须填写TTS 2.0音色ID", 422, "audio_voice_invalid")
        output_format = str(payload.get("response_format") or "mp3")
        if output_format not in {"mp3", "pcm", "ogg_opus"}:
            raise ApiError("response_format仅支持mp3、pcm或ogg_opus", 422, "audio_format_invalid")
        sample_rate = payload.get("sample_rate", 24000)
        speed = payload.get("speed", 0)
        if not isinstance(sample_rate, int) or isinstance(sample_rate, bool) or sample_rate not in {8000, 16000, 22050, 24000, 32000, 44100, 48000}:
            raise ApiError("sample_rate不受支持", 422, "audio_sample_rate_invalid")
        if not isinstance(speed, int) or isinstance(speed, bool) or not -50 <= speed <= 100:
            raise ApiError("speed必须是-50到100的整数", 422, "audio_speed_invalid")
        upstream_request_id = str(uuid.uuid4())
        body = {
            "user": {"uid": principal.id},
            "req_params": {
                "text": text,
                "speaker": voice,
                "sample_rate": sample_rate,
                "audio_params": {
                    "format": output_format,
                    "speech_rate": speed,
                },
                "additions": _json({"disable_markdown_filter": False}),
            },
        }
        async def send(candidate: ModelRoute, connect_budget: float | None):
            if candidate.provider == "maxmodel":
                upstream = {
                    "model": candidate.upstream_model,
                    "input": text,
                    "voice": voice,
                    "response_format": "opus" if output_format == "ogg_opus" else output_format,
                    "speed": 1 + speed / 100,
                }
                response, _, audio = await self._maxmodel_audio_request(
                    candidate, "/audio/speech", json_payload=upstream,
                    binary_response=True, connect_budget=connect_budget,
                )
                return audio or b"", _provider_request_id(response.headers), {}
            try:
                async with httpx.AsyncClient(
                    timeout=self._model_timeout(generation=True, connect_budget=connect_budget),
                    transport=self._request_transport(),
                ) as client:
                    async with self._capacity_dispatch(candidate):
                        response = await client.post(
                            f"{self._base_url(candidate)}/api/v3/tts/unidirectional/sse",
                            headers=self._speech_headers(candidate, resource_id=candidate.upstream_model,
                                                         request_id=upstream_request_id, require_usage=True),
                            json=body,
                        )
            except httpx.RequestError as error:
                raise self._transport_error(error, submitted=True) from error
            if response.status_code >= 400:
                raise ApiError(response.headers.get("x-api-message") or "豆包语音服务拒绝了请求",
                               response.status_code, "provider_request_failed")
            chunks: list[bytes] = []
            usage: dict[str, Any] = {}
            provider_request_id = response.headers.get("x-tt-logid") or upstream_request_id
            for line in response.text.splitlines():
                if not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if not isinstance(event, dict):
                    continue
                code = event.get("code")
                if code not in {None, 0, 20000000}:
                    raise ApiError(str(event.get("message") or "语音合成失败")[:500], 502, "provider_request_failed")
                if isinstance(event.get("usage"), dict):
                    usage = reported_tokens(usage, event["usage"])
                encoded = event.get("data")
                if isinstance(encoded, str) and encoded:
                    try:
                        chunks.append(base64.b64decode(encoded, validate=True))
                    except (ValueError, binascii.Error) as error:
                        raise ApiError("语音数据格式无效", 502, "provider_response_invalid") from error
            if not chunks:
                raise ApiError("语音服务未返回音频数据", 502, "provider_response_invalid")
            return b"".join(chunks), provider_request_id, usage

        route, (audio, provider_request_id, usage) = await self._call_resilient(principal, route, "tts", send)
        try:
            text_tokens = await asyncio.to_thread(count_segmented_tokens, text)
            shadow = {"metrics": {"characters": len(text), "input_tokens": text_tokens},
                      "meter_version": "tts-v1", "tokenizer_version": TOKENIZER_VERSION,
                      "measurement_method": "shadow_media"}
        except Exception:
            logger.warning("语音影子计量失败")
            shadow = {"metrics": {}, "meter_version": "tts-v1", "tokenizer_version": TOKENIZER_VERSION,
                      "measurement_method": "shadow_media", "pending_reason": "tts_measurement_unknown"}
        self._record_usage(
            request_id=request_id, principal=principal, route=route,
            status="succeeded", provider_request_id=provider_request_id,
            input_characters=len(text), usage=usage,
            shadow_measurement=shadow, operation="tts", meter_policy_started_at=meter_policy_started_at,
        )
        media_types = {"mp3": "audio/mpeg", "pcm": "audio/L16", "ogg_opus": "audio/ogg"}
        headers = {
            "X-Request-Id": request_id,
            "X-Platform-Request-Id": request_id,
            "X-Platform-Usage-Status": "pending" if shadow.get("pending_reason") else "complete",
            "X-Platform-Meter-Version": "tts-v1",
        }
        if not shadow.get("pending_reason"):
            headers["X-Platform-Usage-Characters"] = str(shadow["metrics"]["characters"])
        for label, count in zip(("Input", "Output", "Total"), token_counts(usage)):
            if count is not None:
                headers[f"X-Platform-Usage-{label}-Tokens"] = str(count)
        return audio, media_types[output_format], headers

    async def _ark_audio(self, principal, route, payload, request_id):
        body, dimension = ark_audio.request_body(payload)
        started = _now_epoch()

        async def send(candidate, connect_budget):
            if candidate.provider != "volcengine_ark" or candidate.upstream_model != ark_audio.MODEL:
                raise ApiError("该渠道不支持此型号", 422, "model_provider_mismatch")
            return await self._request(candidate, "POST", "/contents/generations", body,
                                       connect_budget=connect_budget)

        route, (response, data) = await self._call_resilient(principal, route, "audio_generation", send)
        public, seconds = ark_audio.parse_result(data, body, dimension)
        # Multi-track billing uses summed track time. The final timeline can be shorter.
        shadow = {"metrics": {}, "meter_version": "audio-v1", "tokenizer_version": TOKENIZER_VERSION,
                  "measurement_method": "shadow_media"}
        # Customer metering stays independent of the supplier's duration_ms.
        try:
            hosts = allowed_output_hosts(route.provider, "audio")
            if not hosts:
                raise MediaFetchError("音频计量域名未配置")
            durations = []
            for track in public["data"]:
                duration = await asyncio.to_thread(
                    measure_remote_duration, track["url"], "audio", ffprobe_path=self.settings.ffprobe_path,
                    allowed_hosts=hosts,
                )
                durations.append(Decimal(str(duration)))
            metrics = {"audio_second:" + dimension: sum(durations)}
            if payload.get("prompt"):
                metrics["input_tokens"] = await asyncio.to_thread(count_segmented_tokens, payload["prompt"])
            shadow["metrics"] = metrics
            for track, duration in zip(public["data"], durations):
                track["duration"] = float(duration)
        except Exception:
            shadow["pending_reason"] = "audio_output_measurement_unknown"
        _add_media_usage(public, {}, shadow["metrics"] or None)
        self._record_usage(
            request_id=request_id, principal=principal, route=route, status="succeeded",
            provider_request_id=_provider_request_id(response.headers, data),
            audio_seconds=float(seconds) if seconds is not None else None, usage_dimension=dimension,
            shadow_measurement=shadow, operation="audio_generation", meter_policy_started_at=started,
        )
        return {"id": request_id, "created": _now_epoch(), "model": route.alias, **public}, request_id

    async def generate_audio(
        self, principal: ApiPrincipal, alias: str, payload: dict[str, Any], *, request_id: str | None = None
    ) -> tuple[dict[str, Any], str]:
        route = self.resolve(principal, alias, operation="audio_generation", resilient=True)
        if route.modality != "audio" or route.protocol != "speech_audio_generation":
            raise ApiError("该模型不支持音频生成接口", 422, "model_modality_mismatch")
        if route.alias == ark_audio.ALIAS:
            return await self._ark_audio(principal, route, payload, request_id or f"req_{uuid.uuid4().hex}")
        prompt = str(payload.get("prompt") or "").strip()
        if not prompt or len(prompt) > 4000:
            raise ApiError("prompt不能为空或过长", 422, "audio_prompt_invalid")
        request_id = request_id or f"req_{uuid.uuid4().hex}"
        meter_policy_started_at = _now_epoch()
        async def send(candidate: ModelRoute, connect_budget: float | None):
            upstream = {key: value for key, value in payload.items() if key in {
                "speaker", "audio_url", "audio_data", "image_url", "image_data", "duration", "format"
            }}
            upstream["text_prompt"] = prompt
            upstream["model"] = candidate.upstream_model
            return await self._speech_request(candidate, "/api/v3/tts/create", upstream,
                                              request_id=request_id, resource_id=None,
                                              connect_budget=connect_budget)
        route, (response, data) = await self._call_resilient(principal, route, "audio_generation", send)
        content = data.get("data") if isinstance(data.get("data"), dict) else data
        duration = content.get("original_duration") if isinstance(content, dict) else None
        try:
            provider_seconds = float(duration) if duration is not None else None
        except (TypeError, ValueError):
            provider_seconds = None
        provider_id = response.headers.get("x-tt-logid") or request_id
        try:
            input_tokens = await asyncio.to_thread(count_segmented_tokens, prompt)
            measured_seconds = None
            audio_data = content.get("audio") if isinstance(content, dict) else None
            audio_url = content.get("url") if isinstance(content, dict) else None
            if isinstance(audio_data, str) and audio_data:
                measured_seconds = await asyncio.to_thread(
                    measure_base64_duration, audio_data, "audio", ffprobe_path=self.settings.ffprobe_path
                )
            elif isinstance(audio_url, str) and audio_url:
                output_hosts = allowed_output_hosts(route.provider, "audio")
                if output_hosts:
                    measured_seconds = await asyncio.to_thread(
                        measure_remote_duration, audio_url, "audio",
                        ffprobe_path=self.settings.ffprobe_path, allowed_hosts=output_hosts,
                    )
            shadow = {
                "metrics": {"input_tokens": input_tokens, **(
                    {"audio_second:output": measured_seconds} if measured_seconds is not None else {}
                )},
                "meter_version": "audio-v1", "tokenizer_version": TOKENIZER_VERSION,
                "measurement_method": "shadow_media",
                **({} if measured_seconds is not None else {"pending_reason": "audio_output_measurement_unknown"}),
            }
        except Exception:
            logger.warning("音频生成平台计量失败")
            measured_seconds = None
            shadow = {"metrics": {}, "meter_version": "audio-v1", "tokenizer_version": TOKENIZER_VERSION,
                      "measurement_method": "shadow_media", "pending_reason": "audio_output_measurement_unknown"}
        provider_usage = reported_tokens(content.get("usage"), data.get("usage"))
        self._record_usage(
            request_id=request_id, principal=principal, route=route,
            status="succeeded", provider_request_id=provider_id, audio_seconds=provider_seconds,
            usage=provider_usage,
            shadow_measurement=shadow, operation="audio_generation", meter_policy_started_at=meter_policy_started_at,
        )
        item = content if isinstance(content, dict) else {}
        public_item = {key: item[key] for key in ("url", "audio", "subtitle") if item.get(key) is not None}
        media_unavailable = False
        if isinstance(public_item.get("url"), str):
            public_url = self._issue_public_media(
                owner_id=request_id, media_kind="audio", position=0,
                api_key_id=principal.id, project_name=principal.project_name,
                model_alias=route.alias, provider=route.provider, source_url=public_item["url"],
            )
            if public_url:
                public_item["url"] = public_url
            else:
                public_item.pop("url", None)
                media_unavailable = not (isinstance(public_item.get("audio"), str) and public_item["audio"])
        if measured_seconds is not None:
            public_item["duration"] = float(measured_seconds)
        result = {"id": request_id, "created": _now_epoch(), "model": route.alias, "data": [public_item]}
        if media_unavailable:
            result["platform_media_status"] = "unavailable"
        _add_media_usage(result, provider_usage, shadow["metrics"] if measured_seconds is not None else None)
        return result, request_id

    async def create_transcription(
        self,
        principal: ApiPrincipal,
        alias: str,
        payload: dict[str, Any],
        idempotency_key: str | None,
        *, acquire_quota=None, request_state=None,
    ) -> dict[str, Any]:
        audio_url = str(payload.get("url") or "").strip()
        if not audio_url.startswith("https://") or len(audio_url) > 2048:
            raise ApiError("url必须是公网可访问的HTTPS音频地址", 422, "audio_url_invalid")
        normalized = {
            "model": alias,
            "url": audio_url,
            "language": str(payload.get("language") or "").strip() or None,
            "enable_speaker_info": bool(payload.get("enable_speaker_info", False)),
        }
        if idempotency_key:
            existing = self._find_idempotent_task(
                principal, "transcription", idempotency_key, normalized
            )
            if existing:
                if existing['project_name'] != principal.project_name:
                    raise ApiError('录音识别任务不存在', 404, 'transcription_task_not_found')
                if request_state is not None:
                    request_state["model_task_replayed"] = True
                self.model_rate.check(principal, existing['model_alias'], 'inference', existing_task=True, request_state=request_state)
                if acquire_quota is not None:
                    await acquire_quota()
                return self._transcription_public(existing)
        self.require_enabled()
        alias = self.model_rate.check(principal, alias, 'inference', request_state=request_state)
        if acquire_quota is not None:
            await acquire_quota()
        route = self.resolve(principal, alias, operation="asr", resilient=True)
        maxmodel_audio: tuple[bytes, str, str] | None = None
        try:
            if route.provider == "maxmodel":
                audio_content, input_seconds, audio_filename, audio_content_type = await asyncio.to_thread(
                    self._fetch_transcription_audio, audio_url
                )
                maxmodel_audio = (audio_content, audio_filename, audio_content_type)
            else:
                input_seconds = await asyncio.to_thread(
                    measure_remote_duration, audio_url, "audio", ffprobe_path=self.settings.ffprobe_path
                )
        except Exception as error:
            self._release_capacity_reservation(route)
            logger.info("输入音频无法通过平台时长校验")
            raise ApiError("无法读取并测量音频，请提供可访问且有效的音频文件", 422,
                           "audio_measurement_failed") from error
        platform_input_metrics = {"audio_second:input": str(input_seconds)}
        task, created = self._create_task(
            principal, route, "transcription", normalized, idempotency_key, request_state=request_state
        )
        if not created:
            return self._transcription_public(task)
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE inference_tasks SET metadata_json=? WHERE id=?",
                (_json({"platformInputMetrics": platform_input_metrics, "meterVersion": "asr-v1"}), task["id"]),
            )
        upstream_id = str(uuid.uuid4())
        request_body: dict[str, Any] = {
            "user": {"uid": principal.id},
            "audio": {"url": audio_url},
            "request": {
                "model_name": "bigmodel",
                "enable_punc": True,
                "enable_itn": True,
                "enable_speaker_info": normalized["enable_speaker_info"],
            },
        }
        if normalized["language"]:
            request_body["request"]["language"] = normalized["language"]
        try:
            async def send(candidate: ModelRoute, connect_budget: float | None):
                with self.database.connect() as connection:
                    changed = connection.execute(
                        "UPDATE inference_tasks SET channel_id=?,credential_id=?,upstream_model=? "
                        "WHERE id=? AND status='queued' AND upstream_task_id IS NULL",
                        (candidate.channel_id, candidate.credential_id, candidate.upstream_model, task["id"]),
                    ).rowcount
                if changed != 1:
                    raise ApiError("识别任务状态已改变，不能重新提交", 409, "task_route_changed")
                if candidate.provider == "maxmodel":
                    if maxmodel_audio is None:
                        raise ApiError("音频上传数据不可用", 500, "audio_upload_unavailable")
                    audio_content, audio_filename, audio_content_type = maxmodel_audio
                    form_data = {"model": candidate.upstream_model, "response_format": "json"}
                    if normalized["language"]:
                        form_data["language"] = normalized["language"]
                    response, data, _ = await self._maxmodel_audio_request(
                        candidate,
                        "/audio/transcriptions",
                        form_data=form_data,
                        files={"file": (audio_filename, audio_content, audio_content_type)},
                        connect_budget=connect_budget,
                    )
                    return response, data, True
                response, data = await self._speech_request(
                    candidate, "/api/v3/auc/bigmodel/submit", request_body,
                    request_id=upstream_id, resource_id=candidate.upstream_model,
                    connect_budget=connect_budget,
                )
                return response, data, False
            route, (response, result, is_synchronous) = await self._call_resilient(
                principal, route, "asr", send
            )
        except (Exception, asyncio.CancelledError) as error:
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE inference_tasks SET status='failed',progress=100,error_code='provider_submit_failed',"
                    "error_message='录音文件识别任务提交失败',completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (task["id"],),
                )
                self.credit.failed(connection, task["id"], unknown=credit_uncertain(error))
            raise
        if is_synchronous:
            transcription = result.get("text")
            if not isinstance(transcription, str):
                with self.database.connect() as connection:
                    connection.execute(
                        "UPDATE inference_tasks SET status='failed',progress=100,error_code='provider_response_invalid',"
                        "error_message='录音识别服务返回了无效响应',completed_at=CURRENT_TIMESTAMP,"
                        "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                        (task["id"],),
                    )
                    self.credit.failed(connection, task["id"], unknown=True)
                raise ApiError("MaxModel返回了无效转写结果", 502, "provider_response_invalid")
            provider_id = _provider_request_id(response.headers, result)
            provider_usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
            provider_seconds_value = provider_usage.get("seconds")
            try:
                provider_seconds = float(provider_seconds_value)
                if not math.isfinite(provider_seconds) or provider_seconds < 0:
                    provider_seconds = None
            except (TypeError, ValueError):
                provider_seconds = None
            metadata = {
                "text": transcription,
                "duration": float(input_seconds),
                "usage": reported_tokens(provider_usage),
                "platformInputMetrics": platform_input_metrics,
                "meterVersion": "asr-v1",
            }
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE inference_tasks SET status='succeeded',progress=100,metadata_json=?,"
                    "provider_request_id=?,completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (_json(metadata), provider_id, task["id"]),
                )
            self._record_usage(
                request_id=task["id"], task_id=task["id"], principal=principal, route=route,
                status="succeeded", provider_request_id=provider_id, usage=provider_usage,
                audio_seconds=provider_seconds,
                shadow_measurement={
                    "metrics": platform_input_metrics,
                    "meter_version": "asr-v1", "tokenizer_version": None,
                    "measurement_method": "shadow_media",
                },
                operation="transcription", meter_policy_started_at=task.get("created_at"),
            )
            return self._transcription_public(self.get_local_task(principal, task["id"]))
        provider_id = response.headers.get("x-tt-logid") or upstream_id
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE inference_tasks SET upstream_task_id=?,status='queued',provider_request_id=?,"
                "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (upstream_id, provider_id, task["id"]),
            )
        return self._transcription_public(self.get_local_task(principal, task["id"]))

    @staticmethod
    def _transcription_public(task: dict[str, Any]) -> dict[str, Any]:
        metadata = _loaded(task.get("metadata_json"), {})
        result: dict[str, Any] = {
            "id": task["id"],
            "object": "audio.transcription",
            "model": task.get("model_alias"),
            "status": task.get("status", "queued"),
            "created_at": task.get("created_at"),
        }
        if isinstance(metadata.get("text"), str):
            result["text"] = metadata["text"]
        if isinstance(metadata.get("duration"), (int, float)):
            result["duration"] = metadata["duration"]
        platform_metrics = metadata.get("platformInputMetrics")
        if task.get("status") == "succeeded":
            _add_media_usage(result, metadata.get("usage"), platform_metrics if isinstance(platform_metrics, dict) else None)
        if task.get("error_message"):
            result["error"] = {"code": "audio_transcription_failed", "message": "录音识别失败"}
        return result

    async def refresh_transcription(
        self, principal: ApiPrincipal, task_id: str
    ) -> dict[str, Any]:
        task = self.get_local_task(principal, task_id)
        if task.get("operation") != "transcription":
            raise ApiError("录音识别任务不存在", 404, "transcription_task_not_found")
        if task["status"] in TERMINAL_TASK_STATUSES or not task.get("upstream_task_id"):
            return self._transcription_public(task)
        route = self._task_route(task)
        response, data = await self._speech_request(
            route,
            "/api/v3/auc/bigmodel/query",
            {},
            request_id=task["upstream_task_id"],
            resource_id=route.upstream_model,
        )
        result = data.get("result") if isinstance(data.get("result"), dict) else {}
        text = result.get("text") if isinstance(result.get("text"), str) else None
        audio_info = data.get("audio_info") if isinstance(data.get("audio_info"), dict) else {}
        duration_ms = audio_info.get("duration")
        try:
            provider_seconds = float(duration_ms) / 1000 if duration_ms is not None else None
        except (TypeError, ValueError):
            provider_seconds = None
        header_status = response.headers.get("x-api-status-code")
        message = response.headers.get("x-api-message") or ""
        complete = bool(text is not None or result) and header_status == "20000000"
        running = header_status in {"20000001", "20000002"} or "processing" in message.lower()
        status = "succeeded" if complete else "running" if running or header_status == "20000000" else "failed"
        old_metadata = _loaded(task.get("metadata_json"), {})
        platform_metrics = old_metadata.get("platformInputMetrics") if isinstance(old_metadata, dict) else None
        seconds_value = platform_metrics.get("audio_second:input") if isinstance(platform_metrics, dict) else None
        try:
            public_seconds = float(seconds_value) if seconds_value is not None else None
        except (TypeError, ValueError):
            public_seconds = None
        metadata = {"text": text, "duration": public_seconds, "platformInputMetrics": platform_metrics,
                    "meterVersion": "asr-v1"}
        if status == "succeeded":
            metadata["usage"] = reported_tokens(result.get("usage"), data.get("usage"))
        provider_id = response.headers.get("x-tt-logid") or task.get("provider_request_id")
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE inference_tasks SET status=?,progress=?,metadata_json=?,provider_request_id=?,"
                "error_code=?,error_message=?,completed_at=CASE WHEN ? IN ('succeeded','failed') "
                "THEN COALESCE(completed_at,CURRENT_TIMESTAMP) ELSE completed_at END,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (
                    status, 100 if status in TERMINAL_TASK_STATUSES else 50, _json(metadata), provider_id,
                    "provider_task_failed" if status == "failed" else None,
                    message[:500] if status == "failed" else None,
                    status, task_id,
                ),
            )
            if status == "failed":
                self.credit.failed(connection, task_id)
        if status == "succeeded":
            self._record_usage(
                request_id=task_id, task_id=task_id, principal=principal, route=route,
                status="succeeded", provider_request_id=provider_id, audio_seconds=provider_seconds, usage=metadata["usage"],
                shadow_measurement={
                    "metrics": platform_metrics if isinstance(platform_metrics, dict) else {},
                    "meter_version": "asr-v1", "tokenizer_version": None,
                    "measurement_method": "shadow_media",
                    **({} if isinstance(platform_metrics, dict) else {"pending_reason": "audio_input_measurement_unknown"}),
                },
                operation="transcription", meter_policy_started_at=task.get("created_at"),
            )
        return self._transcription_public(self.get_local_task(principal, task_id))

    async def text_json(
        self, principal: ApiPrincipal, alias: str, operation: str, payload: dict[str, Any],
        *, user_session_id: str | None = None, route: ModelRoute | None = None, request_id: str | None = None,
    ) -> tuple[dict[str, Any], str | None]:
        request_id = request_id or f"req_{uuid.uuid4().hex}"
        meter_policy_started_at = _now_epoch()
        if {"thinking_enabled", "reasoning_split"} & set(payload):
            if route is not None:
                self._release_capacity_reservation(route)
            raise ApiError("该模型不支持Vega-VL推理参数", 422, "text_parameter_unsupported")
        path = "/chat/completions" if operation == "chat" else "/responses"
        attempted: set[str] = set()
        deadline = time.monotonic() + self.settings.model_connect_timeout_seconds
        last_error: ApiError | None = None
        while len(attempted) < 3:
            remaining = deadline - time.monotonic()
            if remaining <= 0 and last_error is not None:
                raise last_error
            try:
                candidate = route or self.validate_text_operation(
                    principal, alias, operation, stream=False, payload=payload,
                    resilient=True, excluded_channels=attempted,
                )
            except ApiError:
                if last_error is not None:
                    raise last_error
                raise
            route = None
            attempted.add(candidate.channel_id)
            try:
                self.validate_deepseek_text_payload(candidate, operation, payload)
            except BaseException:
                self._release_capacity_reservation(candidate)
                raise
            if _contains_image_input(payload) and not candidate.capabilities.get("imageInput"):
                self._release_capacity_reservation(candidate)
                raise ApiError("该模型不支持图片理解", 422, "model_image_input_unsupported")
            ticket = self.channel_health.acquire(
                principal.project_name, alias, candidate.channel_id,
            )
            if ticket is None:
                self._release_capacity_reservation(candidate)
                continue
            upstream_payload = dict(payload)
            upstream_payload["model"] = candidate.upstream_model
            upstream_payload["stream"] = False
            async with self.channel_health.hold(ticket):
                try:
                    response, data = await self._track_channel_request(
                        principal,
                        candidate,
                        operation,
                        lambda: self._request(
                            candidate, "POST", path, upstream_payload,
                            connect_budget=max(0.001, remaining) if last_error else None,
                        ),
                    )
                except ApiError as error:
                    classification = classify_failure(error)
                    if classification.category:
                        self.channel_health.failure(ticket, classification.category)
                    if not classification.safe_to_retry:
                        raise
                    last_error = error
                    continue
                self.channel_health.success(ticket)
            route = candidate
            break
        else:
            if last_error is not None:
                raise last_error
            raise ApiError("当前模型没有可用的健康渠道，请稍后重试", 503, "model_channels_unavailable")
        provider_id = _provider_request_id(response.headers, data)
        provider_usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
        shadow = await asyncio.to_thread(self._shadow_text_measurement, operation, payload, data)
        shadow = self._attach_text_media_metrics(shadow, payload, route)
        usage = reported_tokens(provider_usage) or None
        usage_pending = shadow is None or bool(shadow.get("pending_reason"))
        response_id = f"chatcmpl-{uuid.uuid4().hex}" if operation == "chat" else f"resp_{uuid.uuid4().hex}"
        try:
            data = (serialize_chat_completion if operation == "chat" else serialize_response)(
                data, alias=route.alias, response_id=response_id, usage=usage, usage_pending=usage_pending,
            )
        except ValueError as error:
            raise ApiError("模型服务暂时不可用", 502, "provider_response_invalid") from error
        self._record_usage(
            request_id=request_id,
            principal=principal,
            route=route,
            status="succeeded",
            provider_request_id=provider_id,
            usage=provider_usage or {},
            shadow_measurement=shadow,
            operation=operation,
            meter_policy_started_at=meter_policy_started_at,
        )
        return data, request_id

    async def text_stream(
        self, principal: ApiPrincipal, alias: str, operation: str, payload: dict[str, Any],
        *, user_session_id: str | None = None, route: ModelRoute | None = None, request_id: str | None = None,
    ) -> AsyncIterator[bytes]:
        request_id = request_id or f"req_{uuid.uuid4().hex}"
        meter_policy_started_at = _now_epoch()
        attempted: set[str] = set()
        deadline = time.monotonic() + self.settings.model_connect_timeout_seconds
        last_error: ApiError | None = None
        while len(attempted) < 3:
            remaining = deadline - time.monotonic()
            if remaining <= 0 and last_error is not None:
                raise last_error
            try:
                candidate = route or self.validate_text_operation(
                    principal, alias, operation, stream=True, payload=payload,
                    resilient=True, excluded_channels=attempted,
                )
            except ApiError:
                if last_error is not None:
                    raise last_error
                raise
            route = None
            attempted.add(candidate.channel_id)
            ticket = self.channel_health.acquire(
                principal.project_name, alias, candidate.channel_id,
            )
            if ticket is None:
                self._release_capacity_reservation(candidate)
                continue
            emitted = False
            stream_result: dict[str, bool] = {}
            async with self.channel_health.hold(ticket):
                try:
                    async for chunk in self._text_stream_once(
                        principal, alias, operation, payload, user_session_id=user_session_id,
                        route=candidate, connect_budget=max(0.001, remaining) if last_error else None,
                        health_result=stream_result,
                        meter_policy_started_at=meter_policy_started_at,
                        request_id=request_id,
                    ):
                        emitted = True
                        yield chunk
                except ApiError as error:
                    classification = classify_failure(error)
                    if classification.category:
                        self.channel_health.failure(ticket, classification.category)
                    if emitted or not classification.safe_to_retry:
                        raise
                    last_error = error
                    continue
                if not stream_result.get("error"):
                    self.channel_health.success(ticket)
            return
        if last_error is not None:
            raise last_error
        raise ApiError("当前模型没有可用的健康渠道，请稍后重试", 503, "model_channels_unavailable")

    async def _text_stream_once(
        self, principal: ApiPrincipal, alias: str, operation: str, payload: dict[str, Any],
        *, user_session_id: str | None = None, route: ModelRoute | None = None,
        connect_budget: float | None = None,
        health_result: dict[str, bool] | None = None,
        meter_policy_started_at: int | None = None,
        request_id: str | None = None,
    ) -> AsyncIterator[bytes]:
        route = route or self.validate_text_operation(principal, alias, operation, stream=True, payload=payload)
        try:
            self.validate_deepseek_text_payload(route, operation, payload)
            if {"thinking_enabled", "reasoning_split"} & set(payload):
                raise ApiError("该模型不支持Vega-VL推理参数", 422, "text_parameter_unsupported")
            if _contains_image_input(payload) and not route.capabilities.get("imageInput"):
                raise ApiError("该模型不支持图片理解", 422, "model_image_input_unsupported")
        except BaseException:
            self._release_capacity_reservation(route)
            raise
        path = "/chat/completions" if operation == "chat" else "/responses"
        upstream_payload = dict(payload)
        upstream_payload["model"] = route.upstream_model
        upstream_payload["stream"] = True
        if (route.alias == ark_coze.ALIAS or route.provider in linkcredit.BASE_URLS) and operation == "chat":
            # The provider omits final token counts by default. Only the upstream copy
            # needs the option, since the public stream has its own usage event.
            options = upstream_payload.get("stream_options")
            if options is None or isinstance(options, dict):
                upstream_payload["stream_options"] = {**(options or {}), "include_usage": True}
        try:
            client = httpx.AsyncClient(
                timeout=self._model_timeout(stream=True, connect_budget=connect_budget),
                transport=self._request_transport(),
            )
        except ssl.SSLError as error:
            raise self._ssl_error(submitted=False) from error
        provider_request_id: str | None = None
        usage: dict[str, Any] = {}
        request_id = request_id or f"req_{uuid.uuid4().hex}"
        meter_policy_started_at = meter_policy_started_at or _now_epoch()
        response_id = f"chatcmpl-{uuid.uuid4().hex}" if operation == "chat" else f"resp_{uuid.uuid4().hex}"
        tool_call_ids: dict[tuple[int, int], str] = {}
        item_ids: dict[str, str] = {}
        call_ids: dict[str, str] = {}
        stream_completed = False
        stream_error = False
        stream_meter = ChatStreamMeter() if operation == "chat" else ResponsesStreamMeter()
        response_shadow: dict[str, Any] | None = None
        known_unsent = False
        capacity_rejected = False
        metric_started = time.monotonic()
        metric_status = "unknown"
        first_text_ms: int | None = None
        capacity_lease: ChannelCapacityLease | None = None
        try:
            capacity_lease = self._begin_capacity_dispatch(route)
            async with client.stream(
                "POST",
                f"{self._base_url(route)}{self._provider_path(route, path)}",
                headers=self._headers(route),
                json=upstream_payload,
            ) as response:
                provider_request_id = _provider_request_id(response.headers)
                if response.status_code >= 400:
                    body = await response.aread()
                    try:
                        data = json.loads(body)
                    except ValueError:
                        data = {}
                    message = data.get("message") if isinstance(data, dict) else None
                    rejection = ApiError(
                        str(message or "模型供应商拒绝了流式请求")[:500],
                        response.status_code,
                        "provider_request_failed",
                    )
                    # The stream's finally block records incomplete streams as
                    # unknown. A direct rejection never started a paid stream.
                    if not credit_uncertain(rejection):
                        self.credit.fail_sync(request_id, rejection)
                    raise rejection
                async for line in response.aiter_lines():
                    if not line:
                        yield b"\n"
                        continue
                    if line.startswith("data:") and line[5:].strip() == "[DONE]":
                        if operation == "chat":
                            stream_completed = True
                            # Persist the terminal outcome before yielding [DONE]. A client
                            # commonly closes the stream as soon as it receives this chunk,
                            # which can cancel this generator before the `else` block runs.
                            metric_status = "failed" if stream_error else "succeeded"
                            try:
                                if stream_meter is None:
                                    raise ValueError("stream meter unavailable")
                                input_count = await asyncio.to_thread(
                                    lambda: count_segmented_tokens(normalized_input(operation, payload))
                                )
                                output_count = await asyncio.to_thread(stream_meter.finish)
                                response_shadow = {
                                    "input_tokens": input_count, "output_tokens": output_count,
                                    "total_tokens": input_count + output_count, "meter_version": TEXT_METER_VERSION,
                                    "tokenizer_version": TOKENIZER_VERSION,
                                }
                            except Exception:
                                logger.warning("平台影子流式计量结束失败")
                                response_shadow = {
                                    "metrics": {}, "meter_version": TEXT_METER_VERSION,
                                    "tokenizer_version": TOKENIZER_VERSION, "pending_reason": "text_stream_measurement_unknown",
                                }
                            response_shadow = self._attach_text_media_metrics(response_shadow, payload, route)
                            pending = bool(response_shadow.get("pending_reason"))
                            if not stream_error and (usage or pending):
                                terminal = serialize_chat_chunk(
                                    {}, alias=alias, response_id=response_id, usage=usage or None,
                                    tool_call_ids=tool_call_ids, usage_pending=pending,
                                )
                                yield f"data: {_json(terminal)}\n\n".encode("utf-8")
                        yield b"data: [DONE]\n\n"
                        break
                    elif line.startswith("data:"):
                        try:
                            event = json.loads(line[5:].strip())
                            if not isinstance(event, dict):
                                raise ValueError("Invalid stream event")
                        except ValueError:
                            stream_error = True
                            safe_error = {"error": {"code": "model_service_unavailable",
                                                     "message": "模型服务返回了无效的流式数据"},
                                          "request_id": request_id}
                            yield f"data: {_json(safe_error)}\n\n".encode("utf-8")
                            break
                        else:
                            if first_text_ms is None and self._stream_event_has_text(operation, event):
                                first_text_ms = round((time.monotonic() - metric_started) * 1000)
                            if event.get("error"):
                                stream_error = True
                                metric_status = "failed"
                            elif stream_meter is not None:
                                try:
                                    await asyncio.to_thread(stream_meter.feed, event)
                                except Exception:
                                    logger.warning("平台影子流式计量失败")
                                    stream_meter = None
                            if isinstance(event.get("usage"), dict):
                                usage = reported_tokens(usage, event["usage"])
                            nested = event.get("response")
                            if operation == "responses" and event.get("type") == "response.completed" and isinstance(nested, dict):
                                stream_completed = True
                                metric_status = "failed" if stream_error else "succeeded"
                                if isinstance(nested.get("output"), list):
                                    response_shadow = await asyncio.to_thread(self._shadow_text_measurement, operation, payload, nested)
                                    response_shadow = self._attach_text_media_metrics(response_shadow, payload, route)
                                usage = reported_tokens(usage, nested.get("usage"))
                                if response_shadow is None and isinstance(stream_meter, ResponsesStreamMeter) and stream_meter.has_items:
                                    try:
                                        input_count = await asyncio.to_thread(
                                            lambda: count_segmented_tokens(normalized_input(operation, payload))
                                        )
                                        output_count = await asyncio.to_thread(stream_meter.finish)
                                        response_shadow = {
                                            "input_tokens": input_count, "output_tokens": output_count,
                                            "total_tokens": input_count + output_count, "meter_version": TEXT_METER_VERSION,
                                            "tokenizer_version": TOKENIZER_VERSION,
                                        }
                                        response_shadow = self._attach_text_media_metrics(response_shadow, payload, route)
                                    except Exception:
                                        logger.warning("平台影子流式计量结束失败")
                                if response_shadow is None:
                                    response_shadow = {
                                        "metrics": {}, "meter_version": TEXT_METER_VERSION,
                                        "tokenizer_version": TOKENIZER_VERSION,
                                        "pending_reason": "text_stream_measurement_unknown",
                                    }
                                event = serialize_response_event(
                                    event, alias=alias, response_id=response_id, usage=None if stream_error else usage or None,
                                    item_ids=item_ids, call_ids=call_ids,
                                    usage_pending=not stream_error and bool(response_shadow.get("pending_reason")),
                                )
                            elif operation == "chat":
                                if not event.get("choices") and isinstance(event.get("usage"), dict) and not stream_error:
                                    continue
                                event = serialize_chat_chunk(
                                    event, alias=alias, response_id=response_id, usage=None,
                                    tool_call_ids=tool_call_ids,
                                )
                            else:
                                event = serialize_response_event(
                                    event, alias=alias, response_id=response_id, usage=None,
                                    item_ids=item_ids, call_ids=call_ids,
                                )
                        if stream_error:
                            metric_status = "failed"
                        elif stream_completed:
                            metric_status = "succeeded"
                        yield f"data: {_json(event)}\n".encode("utf-8")
                    else:
                        if line.startswith("event: ") and operation == "responses":
                            event_name = line[7:].strip()
                            if event_name.startswith("response.") and len(event_name) <= 128:
                                yield f"event: {event_name}\n".encode("utf-8")
        except httpx.RequestError as error:
            failure = self._transport_error(error, submitted=True)
            known_unsent = classify_failure(failure).safe_to_retry
            metric_status = self._channel_request_status(failure)
            raise failure from error
        except ssl.SSLError as error:
            failure = self._ssl_error(submitted=True)
            metric_status = self._channel_request_status(failure)
            raise failure from error
        except ApiError as error:
            metric_status = self._channel_request_status(error)
            capacity_rejected = error.code == "provider_channel_capacity_limited"
            raise
        else:
            metric_status = "failed" if stream_error else "succeeded" if stream_completed else "unknown"
        finally:
            if capacity_lease is not None:
                capacity_lease.release()
                if route.capacity_lease is capacity_lease:
                    object.__setattr__(route, "capacity_lease", None)
            await client.aclose()
            if health_result is not None:
                health_result["error"] = stream_error
            if not known_unsent and not capacity_rejected:
                self._record_channel_request(
                    principal=principal,
                    route=route,
                    operation=operation,
                    status=metric_status,
                    duration_ms=round((time.monotonic() - metric_started) * 1000),
                    response_mode="stream",
                    score_duration_ms=first_text_ms,
                )
                shadow = response_shadow
                if (stream_completed and not stream_error and stream_meter is not None and response_shadow is None
                        and (operation == "chat" or stream_meter.has_items)):
                    try:
                        input_count = await asyncio.to_thread(lambda: count_segmented_tokens(normalized_input(operation, payload)))
                        output_count = await asyncio.to_thread(stream_meter.finish)
                        shadow = {"input_tokens": input_count, "output_tokens": output_count,
                                  "total_tokens": input_count + output_count, "meter_version": TEXT_METER_VERSION,
                                  "tokenizer_version": TOKENIZER_VERSION}
                    except Exception:
                        logger.warning("平台影子流式计量结束失败")
                shadow = self._attach_text_media_metrics(shadow, payload, route)
                self._record_usage(
                    request_id=request_id,
                    principal=principal,
                    route=route,
                    status="succeeded" if stream_completed and not stream_error else "unknown",
                    provider_request_id=provider_request_id,
                    usage=usage,
                    shadow_measurement=shadow if stream_completed and not stream_error else None,
                    operation=operation,
                    meter_policy_started_at=meter_policy_started_at,
                )

    def _task_by_key(
        self, principal: ApiPrincipal, operation: str, idempotency_key: str,
        *, transaction=None,
    ) -> dict[str, Any] | None:
        with (self.database.connect() if transaction is None else nullcontext(transaction)) as connection:
            row = connection.execute(
                "SELECT * FROM inference_tasks WHERE api_key_id=? AND operation=? AND idempotency_key=?",
                (principal.id, operation, idempotency_key),
            ).fetchone()
        return dict(row) if row else None

    def _find_idempotent_task(
        self, principal: ApiPrincipal, operation: str, idempotency_key: str, payload: dict[str, Any],
        *, transaction=None,
    ) -> dict[str, Any] | None:
        result = self._task_by_key(principal, operation, idempotency_key, transaction=transaction)
        if result is None:
            return None
        # Old rows only contain the digest of the original, unsorted JSON.
        if (result["request_hash"] != _request_hash(operation, payload, user_hash=principal.model_user_hash)
                and result["request_hash"] != _request_hash(operation, payload, legacy=True, user_hash=principal.model_user_hash)):
            raise ApiError(
                "同一个Idempotency-Key不能用于不同请求",
                409,
                "idempotency_key_conflict",
            )
        return result

    def _create_task(
        self, principal: ApiPrincipal, route: ModelRoute, operation: str,
        payload: dict[str, Any], idempotency_key: str | None, *,
        billing_context: dict[str, Any] | None = None,
        request_state: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        # A competing request can win while we validate or measure input.
        # Only the owner of the new task will dispatch and consume the slot.
        created = False
        try:
            task, created = self._insert_task(
                principal, route, operation, payload, idempotency_key, billing_context=billing_context,
            )
            if request_state is not None:
                if created:
                    request_state["created_model_task_id"] = task["id"]
                elif operation == "video":
                    request_state["video_task_replayed"] = True
                else:
                    request_state["model_task_replayed"] = True
            return task, created
        finally:
            if not created:
                self._release_capacity_reservation(route)

    def _insert_task(
        self,
        principal: ApiPrincipal,
        route: ModelRoute,
        operation: str,
        payload: dict[str, Any],
        idempotency_key: str | None,
        *,
        billing_context: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], bool]:
        request_hash = _request_hash(operation, payload, user_hash=principal.model_user_hash)
        prefix = {"video": "vid", "image": "img", "transcription": "asr"}.get(operation, "tsk")
        task_id = f"{prefix}_{uuid.uuid4().hex}"
        billing_metadata: dict[str, Any] = {}
        if operation == "video":
            metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
            resolution = metadata.get("resolution")
            if resolution is None and route.provider == "aliyun_bailian":
                resolution = "1080p"
            elif resolution is None and route.provider == "minimax":
                resolution = "768p"
            if resolution is not None:
                billing_metadata["resolution"] = str(resolution).lower()
            duration = payload.get("duration")
            if isinstance(duration, (int, float)) and not isinstance(duration, bool) and duration > 0:
                billing_metadata["requestedDuration"] = duration
            content = metadata.get("content") if isinstance(metadata.get("content"), list) else []
            billing_metadata["containsVideoInput"] = any(
                isinstance(item, dict) and item.get("type") == "video_url" for item in content
            )
            if route.provider == "vega":
                billing_metadata["providerTransport"] = "tokenhub"
        elif operation == "image":
            if route.provider == "vega":
                billing_metadata["providerTransport"] = "tokenhub"
            image = payload.get("image")
            if payload.get("layer_decomposition"):
                billing_metadata["layerDecomposition"] = True
            billing_metadata["inputImageCount"] = len(image) if isinstance(image, list) else int(
                isinstance(image, str) and bool(image.strip())
            )
            if payload.get("size") is not None:
                billing_metadata["requestedSize"] = str(payload["size"])
        if billing_context:
            billing_metadata.update(billing_context)
        with self.database.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if idempotency_key:
                existing = self._find_idempotent_task(
                    principal, operation, idempotency_key, payload, transaction=connection,
                )
                if existing:
                    return existing, False
            denial = self.credit.reserve(
                connection, principal, task_id, route.alias, operation, payload,
                {**billing_metadata, "durationMax": route.capabilities.get("durationMax")}, route.provider,
            )
            if denial is None:
                connection.execute(
                    """
                    INSERT INTO inference_tasks
                    (id,api_key_id,project_name,model_alias,channel_id,credential_id,upstream_model,
                     operation,status,request_hash,idempotency_key,billing_metadata_json,created_at)
                    VALUES (?,?,?,?,?,?,?,?,'queued',?,?,?,?)
                    """,
                    (
                        task_id, principal.id, principal.project_name, route.alias,
                        route.channel_id, route.credential_id, route.upstream_model, operation, request_hash,
                        idempotency_key, _json(billing_metadata), _now_epoch(),
                    ),
                )
                if operation == "video" and route.provider == "volcengine_ark":
                    record_attribution(connection, task_id, principal, metadata)
        if denial:
            raise denial
        return {
            "id": task_id,
            "status": "queued",
            "request_hash": request_hash,
            "metadata_json": "{}",
            "billing_metadata_json": _json(billing_metadata),
        }, True

    @staticmethod
    def _validated_image_sources(route: ModelRoute, value: Any) -> str | list[str] | None:
        if value is None:
            return None
        if not route.capabilities.get("imageInput"):
            raise ApiError("该模型不支持参考图片", 422, "model_image_input_unsupported")
        if isinstance(value, str):
            sources = [value]
            normalized: str | list[str] = value
        elif isinstance(value, list) and all(isinstance(item, str) for item in value):
            sources = value
            normalized = value
        else:
            raise ApiError("image必须是图片URL或URL数组", 422, "image_input_invalid")
        maximum = int(route.capabilities.get("maxInputImages") or 1)
        if not sources or len(sources) > maximum:
            raise ApiError(
                f"该模型最多支持{maximum}张参考图片",
                422,
                "image_input_count_invalid",
                details={"maxImages": maximum},
            )
        configured_maximum = route.capabilities.get("maxInputImageBytes")
        maximum_bytes = int(configured_maximum) if configured_maximum is not None else None
        for source in sources:
            stripped = source.strip()
            if not stripped or not (
                stripped.startswith("https://") or stripped.startswith("http://") or stripped.startswith("data:image/")
            ):
                raise ApiError("参考图片必须是HTTP(S) URL或图片Data URL", 422, "image_input_invalid")
            if stripped.startswith("data:image/"):
                _decoded_image_data_url_size(stripped, maximum_bytes)
        return normalized

    def _image_upstream_payload(self, route: ModelRoute, payload: dict[str, Any]) -> dict[str, Any]:
        if payload.get("stream") is True:
            raise ApiError("图片流式输出暂未开放", 422, "image_stream_unsupported")
        image = self._validated_image_sources(route, payload.get("image"))
        if route.capabilities.get("imageInputRequired") and image is None:
            raise ApiError("该模型必须提供一张参考图片", 422, "image_input_required")
        count = payload.get("n", 1)
        maximum = int(route.capabilities.get("maxN") or 1)
        if count > maximum:
            raise ApiError(
                f"该模型单次最多生成{maximum}张图片",
                422,
                "image_count_unsupported",
                details={"maxImages": maximum},
            )
        if route.provider == "modeltop":
            return self._modeltop_image_payload(route, payload)
        if route.provider == "vega" and route.alias in TOKENHUB_SEEDREAM_MODELS:
            allowed = {"model", "prompt", "image", "n", "size", "response_format", "output_format", "watermark", "stream"}
            unsupported = sorted(set(payload) - allowed)
            if unsupported:
                raise ApiError("TokenHub图片模型不支持这些参数", 422, "image_parameter_unsupported", details={"fields": unsupported})
            prompt = payload.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 600:
                raise ApiError("TokenHub图片提示词须为1到600个字符", 422, "image_prompt_invalid")
            size = payload.get("size", "2K")
            if not isinstance(size, str):
                raise ApiError("TokenHub图片尺寸无效", 422, "image_size_invalid")
            if size not in {"1K", "1.5K", "2K"}:
                match = re.fullmatch(r"(\d{1,5})x(\d{1,5})", size)
                width, height = (int(match[1]), int(match[2])) if match else (0, 0)
                if not width or not height or not 921600 <= width * height <= 4624220 or max(width, height) > 16 * min(width, height):
                    raise ApiError("TokenHub图片尺寸无效", 422, "image_size_invalid")
            if payload.get("output_format", "png") not in {"png", "jpeg"}:
                raise ApiError("TokenHub图片格式仅支持png或jpeg", 422, "image_output_format_unsupported")
            if "watermark" in payload and not isinstance(payload["watermark"], bool):
                raise ApiError("watermark必须为布尔值", 422, "image_parameter_unsupported")
            upstream = {key: payload[key] for key in ("prompt", "size", "response_format", "output_format", "watermark") if key in payload}
            upstream["model"] = route.upstream_model
            if image is not None:
                upstream["images"] = [image] if isinstance(image, str) else image
            if len(_json(upstream).encode("utf-8")) > 20_000_000:
                raise ApiError("TokenHub图片请求体不能超过20 MB", 422, "image_input_too_large")
            return upstream
        if route.alias in seedream.MODELS and route.provider == "volcengine_ark":
            seedream.validate(route.alias, payload, image)
        elif seedream.LAYER_FIELDS.intersection(payload):
            raise ApiError("当前渠道不支持图层拆分", 422, "image_parameter_unsupported")
        if route.provider not in ARK_PROVIDERS:
            upstream = dict(payload)
            upstream["model"] = route.upstream_model
            return upstream

        if any(key in payload for key in ("sequential_image_generation", "sequential_image_generation_options")) and not route.capabilities.get("sequentialImages"):
            raise ApiError("该模型不支持组图生成", 422, "image_sequence_unsupported")
        if "output_format" in payload and not route.capabilities.get("outputFormat"):
            raise ApiError("该模型不支持指定输出格式", 422, "image_output_format_unsupported")
        if "tools" in payload and not route.capabilities.get("webSearch"):
            raise ApiError("该模型不支持图片生成工具", 422, "image_tools_unsupported")
        if "seed" in payload and not route.capabilities.get("seed"):
            raise ApiError("该模型不支持指定随机种子", 422, "image_seed_unsupported")
        if "guidance_scale" in payload and not route.capabilities.get("guidanceScale"):
            raise ApiError("该模型不支持guidance_scale", 422, "image_guidance_scale_unsupported")

        upstream = {key: value for key, value in payload.items() if key in ARK_IMAGE_FIELDS}
        if image is not None:
            upstream["image"] = image
        if count > 1:
            if not route.capabilities.get("sequentialImages"):
                raise ApiError("该模型不支持多图输出", 422, "image_count_unsupported")
            upstream["sequential_image_generation"] = "auto"
            options = upstream.get("sequential_image_generation_options")
            options = dict(options) if isinstance(options, dict) else {}
            options["max_images"] = count
            upstream["sequential_image_generation_options"] = options
        upstream["stream"] = False
        upstream["model"] = route.upstream_model
        if route.provider == "byteplus_modelark":
            self._validate_ark_image_payload(route, payload, upstream)
        if route.provider == "volcengine_ark" and route.alias in seedream.MODELS:
            for key in seedream.LAYER_FIELDS | {"background"}:
                if key in payload:
                    upstream[key] = payload[key]
            if payload.get("background") == "transparent":
                upstream["output_format"] = "png"
            if payload.get("layer_decomposition"):
                if not payload.get("prompt"):
                    upstream.pop("prompt", None)
                if set(payload) - ARK_IMAGE_FIELDS - seedream.LAYER_FIELDS - {"n", "model"}:
                    raise ApiError("图层拆分参数无效", 422, "image_parameter_unsupported")
            elif route.alias != seedream.PRO:
                self._validate_ark_image_payload(route, {k: v for k, v in payload.items()
                                                        if k not in seedream.LAYER_FIELDS | {"background"}}, upstream)
        if route.capabilities.get("sequentialImages"):
            total_limit = int(route.capabilities.get("maxTotalImages", maximum))
            self._validate_image_sequence(payload, upstream, image, count, total_limit)
        return upstream

    @staticmethod
    def _validate_image_sequence(
        payload: dict[str, Any], upstream: dict[str, Any], image: str | list[str] | None,
        count: int, limit: int,
    ) -> None:
        mode = upstream.get("sequential_image_generation", "disabled")
        if mode not in ("auto", "disabled"):
            raise ApiError("组图模式无效", 422, "image_sequence_unsupported")
        original_options = payload.get("sequential_image_generation_options", {})
        if not isinstance(original_options, dict) or set(original_options) - {"max_images"}:
            raise ApiError("组图参数无效", 422, "image_sequence_unsupported")
        options = upstream.get("sequential_image_generation_options", {})
        if not isinstance(options, dict) or set(options) - {"max_images"}:
            raise ApiError("组图参数无效", 422, "image_sequence_unsupported")
        input_count = len(image) if isinstance(image, list) else int(image is not None)
        maximum = options.get("max_images", limit - input_count if mode == "auto" else count)
        if isinstance(maximum, bool) or not isinstance(maximum, int) or not 1 <= maximum <= limit:
            raise ApiError("组图数量无效", 422, "image_count_unsupported")
        if input_count + maximum > limit:
            raise ApiError(f"参考图片和生成图片合计不能超过{limit}张", 422, "image_input_count_invalid")
        if mode == "auto":
            upstream["sequential_image_generation_options"] = {"max_images": maximum}

    @staticmethod
    def _modeltop_image_payload(route: ModelRoute, payload: dict[str, Any]) -> dict[str, Any]:
        # Only the documented synchronous text-to-image contract. Reference
        # image editing is multipart /images/edits, not a JSON passthrough.
        allowed = {"model", "prompt", "n", "size", "quality", "background", "output_format", "output_compression", "response_format", "stream"}
        unknown = sorted(set(payload) - allowed)
        if unknown:
            raise ApiError("ModelTop图片模型不支持部分参数", 422, "image_parameter_unsupported", details={"fields": unknown})
        size = payload.get("size", "auto")
        sizes = {"auto", "1024x1024", "1536x1024", "1024x1536", "2048x2048", "2048x1152", "3840x2160", "2160x3840"}
        if not isinstance(size, str):
            raise ApiError("ModelTop图片尺寸无效", 422, "image_size_invalid")
        if size not in sizes:
            match = re.fullmatch(r"(\d{1,5})x(\d{1,5})", str(size))
            width, height = (int(match[1]), int(match[2])) if match else (0, 0)
            if not (route.capabilities["customSizes"] and width and height and max(width, height) <= 3840
                    and width % 16 == height % 16 == 0 and max(width, height) <= 3 * min(width, height)
                    and 655360 <= width * height <= 8294400):
                raise ApiError("ModelTop图片尺寸无效", 422, "image_size_invalid")
        quality = payload.get("quality", "auto")
        if not isinstance(quality, str) or quality not in route.capabilities["qualityLevels"]:
            raise ApiError("ModelTop图片质量档位无效", 422, "image_quality_invalid")
        background = payload.get("background", "auto")
        if not isinstance(background, str) or background not in {"auto", "opaque", "transparent"} or (background == "transparent" and not route.capabilities["customSizes"]):
            raise ApiError("ModelTop图片背景参数无效", 422, "image_parameter_unsupported")
        output_format = payload.get("output_format", "png")
        if not isinstance(output_format, str) or output_format not in {"png", "jpeg", "webp"} or ("output_format" in payload and not route.capabilities["outputFormat"]):
            raise ApiError("ModelTop图片输出格式无效", 422, "image_output_format_unsupported")
        if background == "transparent" and output_format == "jpeg":
            raise ApiError("透明背景需要png或webp格式", 422, "image_output_format_unsupported")
        compression = payload.get("output_compression")
        if "output_compression" in payload and (not route.capabilities["outputFormat"] or output_format == "png"
                or isinstance(compression, bool) or not isinstance(compression, int) or not 0 <= compression <= 100):
            raise ApiError("ModelTop图片压缩参数无效", 422, "image_parameter_unsupported")
        # GPT Image returns Base64 natively. Do not send the legacy DALL-E
        # response_format flag; expose the returned b64_json without uploading it.
        upstream = {key: value for key, value in payload.items() if key not in {"response_format", "stream"}}
        upstream.update(model=route.upstream_model, size=size, quality=quality)
        return upstream

    @staticmethod
    def _validate_ark_image_payload(
        route: ModelRoute, payload: dict[str, Any], upstream: dict[str, Any],
    ) -> None:
        unsupported = sorted(set(payload) - ARK_IMAGE_FIELDS - {"n", "model"})
        if unsupported:
            raise ApiError("当前图片模型不支持部分参数", 422, "image_parameter_unsupported", details={"fields": unsupported})
        size = payload.get("size", route.capabilities["defaultSize"])
        if size not in route.capabilities["sizes"]:
            match = re.fullmatch(r"(\d{1,5})x(\d{1,5})", size) if isinstance(size, str) else None
            width, height = (int(match[1]), int(match[2])) if match else (0, 0)
            if (
                not width or not height or width > height * 16 or height > width * 16
                or not route.capabilities["minPixels"] <= width * height <= route.capabilities["maxPixels"]
            ):
                raise ApiError("当前模型不支持该图片尺寸", 422, "image_size_invalid")
        upstream["size"] = size
        if "output_format" in payload and payload["output_format"] not in ("png", "jpeg"):
            raise ApiError("图片输出格式仅支持png或jpeg", 422, "image_output_format_unsupported")
        if "watermark" in payload and not isinstance(payload["watermark"], bool):
            raise ApiError("watermark必须是布尔值", 422, "image_parameter_unsupported")
        options = payload.get("optimize_prompt_options")
        if options is not None and (
            not isinstance(options, dict) or set(options) - {"mode"}
            or options.get("mode", "standard") not in route.capabilities["optimizePromptModes"]
        ):
            raise ApiError("当前模型不支持该提示词优化模式", 422, "image_parameter_unsupported")

    @staticmethod
    def _maxmodel_image_response(
        response: httpx.Response, envelope: dict[str, Any], *, secret: str | None = None,
    ) -> tuple[dict[str, Any], str | None]:
        provider_id = _provider_request_id(response.headers, envelope)
        if "code" in envelope:
            try:
                numeric_code = int(envelope.get("code"))
            except (TypeError, ValueError):
                numeric_code = None
            if numeric_code != 200:
                message = str(envelope.get("msg") or envelope.get("message") or "MaxModel拒绝了图片请求")
                if secret:
                    message = message.replace(secret, "[REDACTED]")
                status_code = numeric_code if numeric_code is not None and 400 <= numeric_code < 600 else 502
                raise ApiError(
                    message[:500],
                    status_code,
                    "provider_request_failed",
                    details={"upstreamRequestId": provider_id},
                )
            nested = envelope.get("data")
            data = nested if isinstance(nested, dict) else envelope
        else:
            # The published API is OpenAI Images compatible and returns
            # `created` plus the standard top-level `data` list.
            data = envelope
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise ApiError("MaxModel返回了无效图片响应", 502, "provider_response_invalid")
        return data, provider_id

    async def generate_image(
        self,
        principal: ApiPrincipal,
        alias: str,
        payload: dict[str, Any],
        idempotency_key: str | None,
        *,
        request_state: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Historical MaxModel requests must be replayable after retirement,
        # but may never trigger a new upstream request or bypass model access.
        self.require_enabled()
        legacy = None
        if idempotency_key:
            with self.database.connect() as connection:
                legacy = connection.execute(
                    "SELECT b.enabled AS binding_enabled,m.enabled AS model_enabled FROM inference_tasks t JOIN provider_channels c ON c.id=t.channel_id "
                    "JOIN project_model_bindings b ON b.project_name=t.project_name AND b.model_alias=t.model_alias "
                    "JOIN model_catalog m ON m.alias=t.model_alias "
                    "WHERE t.api_key_id=? AND t.project_name=? AND t.model_alias=? AND t.operation='image' "
                    "AND t.idempotency_key=? AND c.provider='maxmodel'",
                    (principal.id, principal.project_name, alias, idempotency_key),
                ).fetchone()
        if legacy:
            if not legacy["binding_enabled"] or not legacy["model_enabled"]:
                raise ApiError("当前项目未启用该模型", 403, "model_not_allowed")
            existing = self._find_idempotent_task(principal, "image", idempotency_key, payload)
            if existing is None:
                raise ApiError("历史生图任务不存在", 404, "image_task_not_found")
        else:
            from .vega_image import MODELS as VEGA_IMAGE_MODELS
            if alias in VEGA_IMAGE_MODELS:
                from .vega_image_relay import VegaImages
                # VegaImages.public already serializes the result for both entry points.
                return await VegaImages(self).generate(
                    principal, alias, payload, idempotency_key, request_state=request_state
                )
            existing = self._find_idempotent_task(principal, "image", idempotency_key, payload) if idempotency_key else None
            if not existing:
                route = self.resolve(
                    principal, alias, operation="image",
                    compatible=lambda candidate: self._image_upstream_payload(candidate, payload) is not None,
                    resilient=True,
                )
        if existing:
            task, created = existing, False
        else:
            self._image_upstream_payload(route, payload)
            if len(self._image_jobs) >= self.settings.model_image_max_inflight:
                self._release_capacity_reservation(route)
                raise ApiError("生图并发已满，本次尚未提交供应商，请稍后使用相同幂等键重试", 503,
                               "model_capacity_exceeded", details={"outcomeUnknown": False},
                               headers={"Retry-After": "10"})
            task, created = self._create_task(
                principal, route, "image", payload, idempotency_key, request_state=request_state
            )
        if not created:
            metadata = _loaded(task.get("metadata_json"), {})
            if task["status"] == "succeeded" and isinstance(metadata.get("response"), dict):
                return self._public_image_response(task["id"], metadata["response"])
            if task["status"] in ACTIVE_TASK_STATUSES:
                raise ApiError("上次生图仍在处理中；稍后使用相同幂等键查询，不会重新生成", 409,
                               "idempotency_request_in_progress", details={"taskId": task["id"], "automaticRetry": False})
            if metadata.get("outcomeUnknown", task.get("error_code") in {
                "provider_response_timeout", "provider_unreachable", "provider_outcome_unknown",
            }):
                raise ApiError("上次生图结果尚未确认，请联系管理员核对，勿更换幂等键重复付费生成", 409,
                               "idempotency_outcome_unknown", details={"taskId": task["id"], "outcomeUnknown": True})
            raise ApiError("相同幂等请求此前执行失败", 409, "idempotency_request_failed")
        job = asyncio.create_task(self._execute_image(principal, route, task, payload))
        self._image_jobs.add(job)
        job.add_done_callback(self._image_job_done)
        # A closed browser connection must not abort an already submitted paid
        # generation. The same idempotency key can retrieve the cached response.
        result = await asyncio.shield(job)
        return self._public_image_response(task["id"], result)

    def _public_image_response(self, task_id: str, response: dict[str, Any]) -> dict[str, Any]:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT t.model_alias,t.created_at,t.api_key_id,t.project_name,t.channel_id,c.provider,"
                "t.metadata_json,p.status,p.metrics_json FROM inference_tasks t "
                "JOIN provider_channels c ON c.id=t.channel_id "
                "LEFT JOIN inference_usage u ON u.task_id=t.id LEFT JOIN platform_usage_measurements p ON p.usage_id=u.id "
                "WHERE t.id=? ORDER BY u.created_at DESC LIMIT 1", (task_id,),
            ).fetchone()
        if row is None:
            raise ApiError("图片任务计量记录不存在", 503, "platform_usage_unavailable")
        metadata = _loaded(row["metadata_json"], {})
        # Async Vega stores usage beside its response. A historical response may
        # have been serialized previously, including a local prompt estimate.
        usage = (reported_tokens(metadata.get("usage")) if isinstance(metadata, dict) and metadata.get("vegaAsync")
                 else _image_tokens(row["provider"], row["model_alias"], response))
        usage_pending = row["status"] != "complete"
        if not usage_pending:
            usage.update(_public_media_usage(json.loads(row["metrics_json"])))
        public_response = dict(response)
        raw_items = response.get("data")
        media_unavailable = response.get("platform_media_status") == "unavailable"
        if isinstance(raw_items, list):
            items = []
            for position, raw_item in enumerate(raw_items):
                if not isinstance(raw_item, dict):
                    items.append(raw_item)
                    continue
                item = dict(raw_item)
                source_url = item.get("url")
                if isinstance(source_url, str) and not source_url.startswith("/v1/media/"):
                    public_url = self._issue_public_media(
                        owner_id=task_id, media_kind="image", position=position,
                        api_key_id=row["api_key_id"], project_name=row["project_name"],
                        model_alias=row["model_alias"], provider=row["provider"], source_url=source_url,
                    )
                    if public_url:
                        item["url"] = public_url
                    else:
                        item.pop("url", None)
                        media_unavailable = True
                items.append(item)
            public_response["data"] = items
            # Keep the original usage with the cached response on URL updates.
            if isinstance(metadata, dict) and metadata.get("response") != public_response:
                metadata["response"] = public_response
                with self.database.connect() as connection:
                    connection.execute(
                        "UPDATE inference_tasks SET metadata_json=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                        (_json(metadata), task_id),
                    )
        public_result = serialize_image_generation(
            public_response,
            alias=row["model_alias"],
            response_id=f"img_{task_id}",
            usage=usage or None,
            usage_pending=usage_pending,
            created_fallback=int(row["created_at"]),
        )
        if media_unavailable:
            public_result["platform_media_status"] = "unavailable"
        return public_result

    def _issue_public_media(
        self, *, owner_id: str, media_kind: str, position: int, api_key_id: str,
        project_name: str, model_alias: str, provider: str, source_url: str,
    ) -> str | None:
        """Return a provider's HTTPS result URL without proxying or fetching it.

        Metering has its own provider allowlist. A result must remain available
        to the customer even when its host is not eligible for server-side reads.
        """
        try:
            _target(source_url)
            return source_url
        except MediaFetchError:
            logger.info("A generated media result did not contain a valid HTTPS URL")
            return None

    def _provider_for_task(self, task: dict[str, Any]) -> str:
        provider = task.get("provider")
        if isinstance(provider, str) and provider:
            return provider
        with self.database.connect() as connection:
            row = connection.execute("SELECT provider FROM provider_channels WHERE id=?", (task.get("channel_id"),)).fetchone()
        return str(row["provider"]) if row else ""

    async def _submit_resilient_task(
        self, principal: ApiPrincipal, initial: ModelRoute, task: dict[str, Any], operation: str,
        prepare: Callable[[ModelRoute], tuple[str, dict[str, Any]]], *,
        compatible: Callable[[ModelRoute], bool] | None = None, resource_bound: bool = False,
        original_payload: dict[str, Any] | None = None,
        validate_response: Callable[[ModelRoute, httpx.Response, dict[str, Any]], None] | None = None,
        response_mode: str | None = None,
        score_submission: bool = True,
        metric_reference: dict[str, Any] | None = None,
    ) -> tuple[ModelRoute, httpx.Response, dict[str, Any]]:
        attempted: set[str] = set()
        deadline = time.monotonic() + self.settings.model_connect_timeout_seconds
        candidate: ModelRoute | None = initial
        task.setdefault("channel_id", initial.channel_id)
        task.setdefault("credential_id", initial.credential_id)
        last_error: ApiError | None = None
        while len(attempted) < 3:
            remaining = deadline - time.monotonic()
            if remaining <= 0 and last_error is not None:
                raise last_error
            if candidate is None:
                try:
                    candidate = self.resolve(principal, initial.alias, operation=operation, resilient=True,
                                             excluded_channels=attempted, compatible=compatible,
                                             resource_bound=resource_bound, response_mode=response_mode)
                except ApiError:
                    if last_error is not None:
                        raise last_error
                    raise
            attempted.add(candidate.channel_id)
            try:
                if initial.provider == "volcengine_ark" and candidate.provider != initial.provider:
                    # A new supplier could have been enabled after the initial
                    # hold. An automatic Ark quote cannot follow that change.
                    with self.database.connect() as connection:
                        if connection.execute("""
                            SELECT 1 FROM enterprise_credit_entries WHERE request_id=?
                              AND json_extract(quote_json,'$.unit') IN ('ark_video','ark_image')
                        """, (task["id"],)).fetchone():
                            raise ApiError("模型渠道已变化，请联系管理员核对企业成本", 403,
                                           "enterprise_cost_unconfigured",
                                           details={"automaticRetry": False, "outcomeUnknown": False})
                path, upstream = prepare(candidate)
            except BaseException:
                self._release_capacity_reservation(candidate)
                raise
            ticket = self.channel_health.acquire(
                principal.project_name, initial.alias, candidate.channel_id,
            )
            if ticket is None:
                self._release_capacity_reservation(candidate)
                candidate = None
                continue
            metadata = _loaded(task.get("billing_metadata_json"), {})
            if candidate.provider == "vega":
                metadata["providerTransport"] = "tokenhub"
            else:
                metadata.pop("providerTransport", None)
            if operation == "video" and original_payload is not None:
                original_metadata = original_payload.get("metadata")
                original_metadata = original_metadata if isinstance(original_metadata, dict) else {}
                if original_metadata.get("resolution") is None:
                    default_resolution = {"aliyun_bailian": "1080p", "minimax": "768p"}.get(candidate.provider)
                    if default_resolution is None:
                        metadata.pop("resolution", None)
                    else:
                        metadata["resolution"] = default_resolution
            with self.database.connect() as connection:
                changed = connection.execute(
                    "UPDATE inference_tasks SET channel_id=?,credential_id=?,upstream_model=?,billing_metadata_json=? "
                    "WHERE id=? AND status='queued' AND upstream_task_id IS NULL AND channel_id=? AND credential_id=?",
                    (candidate.channel_id, candidate.credential_id, candidate.upstream_model, _json(metadata),
                     task["id"], task["channel_id"], task["credential_id"]),
                ).rowcount
            if changed != 1:
                self.channel_health.abandon(ticket)
                self._release_capacity_reservation(candidate)
                raise ApiError("任务状态已改变，不能重新提交", 409, "task_route_changed")
            task.update(channel_id=candidate.channel_id, credential_id=candidate.credential_id,
                        upstream_model=candidate.upstream_model, billing_metadata_json=_json(metadata),
                        _selected_route=candidate)
            async with self.channel_health.hold(ticket):
                try:
                    async def send_attempt():
                        response, data = await self._request(
                            candidate, "POST", path, upstream,
                            connect_budget=max(0.001, remaining) if last_error else None,
                        )
                        if validate_response is not None:
                            validate_response(candidate, response, data)
                        return response, data

                    response, data = await self._track_channel_request(
                        principal, candidate, operation, send_attempt,
                        response_mode=response_mode or ("async_submit" if operation == "video" else "sync"),
                        score_duration=score_submission,
                        metric_reference=metric_reference,
                    )
                except ApiError as error:
                    classification = classify_failure(error)
                    if classification.category:
                        self.channel_health.failure(ticket, classification.category)
                    if not classification.safe_to_retry:
                        raise
                    last_error = error
                    candidate = None
                    continue
                self.channel_health.success(ticket)
                return candidate, response, data
        if last_error is not None:
            raise last_error
        raise ApiError("当前模型没有可用的健康渠道，请稍后重试", 503, "model_channels_unavailable")

    async def _call_resilient(
        self, principal: ApiPrincipal, initial: ModelRoute, operation: str,
        send: Callable[[ModelRoute, float | None], Awaitable[Any]], *,
        compatible: Callable[[ModelRoute], bool] | None = None,
        multimodal: bool = False, score_operation: str | None = None,
    ) -> tuple[ModelRoute, Any]:
        """Run a provider operation with project-scoped health and safe connect failover."""
        attempted: set[str] = set()
        deadline = time.monotonic() + self.settings.model_connect_timeout_seconds
        candidate: ModelRoute | None = initial
        last_error: ApiError | None = None
        while len(attempted) < 3:
            remaining = deadline - time.monotonic()
            if remaining <= 0 and last_error is not None:
                raise last_error
            if candidate is None:
                try:
                    candidate = self.resolve(principal, initial.alias, operation=operation, resilient=True,
                                             excluded_channels=attempted, compatible=compatible,
                                             multimodal=multimodal, score_operation=score_operation)
                except ApiError:
                    if last_error is not None:
                        raise last_error
                    raise
            attempted.add(candidate.channel_id)
            ticket = self.channel_health.acquire(
                principal.project_name, initial.alias, candidate.channel_id,
            )
            if ticket is None:
                self._release_capacity_reservation(candidate)
                candidate = None
                continue
            async with self.channel_health.hold(ticket):
                try:
                    result = await self._track_channel_request(
                        principal, candidate, operation,
                        lambda: send(candidate, max(0.001, remaining) if last_error else None),
                        response_mode="async_submit" if operation == "asr" else "sync",
                        score_operation=score_operation,
                    )
                except ApiError as error:
                    classification = classify_failure(error)
                    if classification.category:
                        self.channel_health.failure(ticket, classification.category)
                    if not classification.safe_to_retry:
                        raise
                    last_error = error
                    candidate = None
                    continue
                self.channel_health.success(ticket)
                return candidate, result
        if last_error is not None:
            raise last_error
        raise ApiError("当前模型没有可用的健康渠道，请稍后重试", 503, "model_channels_unavailable")

    async def _execute_image(
        self, principal: ApiPrincipal, route: ModelRoute, task: dict[str, Any], payload: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            return await self._generate_reserved_image(principal, route, task, payload)
        except (Exception, asyncio.CancelledError):
            # Also catch a crash while processing a successful supplier response.
            # A known rejection has already released the reservation.
            with self.database.connect() as connection:
                self.credit.interrupted(connection, task["id"])
            raise

    async def _generate_reserved_image(
        self, principal: ApiPrincipal, route: ModelRoute, task: dict[str, Any], payload: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            def prepare(candidate: ModelRoute) -> tuple[str, dict[str, Any]]:
                path = "/v1/wand/si-image/generation" if candidate.provider == "vega" and candidate.alias in TOKENHUB_SEEDREAM_MODELS else "/images/generations"
                return path, self._image_upstream_payload(candidate, payload)
            def validate_image(candidate: ModelRoute, _response: httpx.Response, data: dict[str, Any]) -> None:
                if candidate.alias in {seedream.V55, seedream.FLASH} or payload.get("layer_decomposition"):
                    items = data.get("data")
                    if (not isinstance(items, list) or not 1 <= len(items) <= seedream.max_outputs(payload)
                            or any(not isinstance(item, dict) or item.get("error") or not (item.get("url") or item.get("b64_json")) for item in items)):
                        raise ApiError("图片生成结果不完整", 502, "provider_response_invalid", details={"outcomeUnknown": True})
                if candidate.provider in {"byteplus_modelark", "modeltop"} or candidate.alias in TOKENHUB_SEEDREAM_MODELS and candidate.provider == "vega":
                    images = data.get("data") if isinstance(data.get("data"), list) else []
                    if not any(isinstance(item, dict) and (item.get("url") or item.get("b64_json")) and not item.get("error") for item in images):
                        raise ApiError("模型供应商未返回成功生成的图片", 502, "provider_response_invalid", details={"outcomeUnknown": False})
            route, response, data = await self._submit_resilient_task(
                principal, route, task, "image", prepare,
                compatible=lambda candidate: self._image_upstream_payload(candidate, payload) is not None,
                validate_response=validate_image,
            )
            provider_id: str | None = None
            if route.provider == "maxmodel":
                data, provider_id = self._maxmodel_image_response(response, data, secret=route.secret)
        except (ApiError, asyncio.CancelledError) as error:
            route = task.get("_selected_route", route)
            if isinstance(error, asyncio.CancelledError):
                failure = ApiError("服务中断，生图结果未确认，请勿重复提交", 503, "provider_outcome_unknown",
                                   details={"outcomeUnknown": True})
            else:
                failure = error
            uncertain = failure.details.get("outcomeUnknown", failure.code == "provider_response_invalid")
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE inference_tasks SET status='failed',error_code=?,error_message=?,"
                    "metadata_json=?,completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (failure.code, failure.message, _json({"outcomeUnknown": uncertain}), task["id"]),
                )
                self.credit.failed(connection, task["id"], unknown=credit_uncertain(failure))
            if uncertain:
                self._record_usage(request_id=task["id"], task_id=task["id"], principal=principal,
                                   route=route, status="unknown")
            raise
        data["model"] = route.alias
        provider_id = provider_id or _provider_request_id(response.headers, data)
        images = data.get("data") if isinstance(data.get("data"), list) else []
        if route.provider in {"byteplus_modelark", "modeltop"} or route.alias in TOKENHUB_SEEDREAM_MODELS and route.provider == "vega":
            # A partial batch can contain error entries. Only actual outputs
            # count as successful images; an empty/malformed response is not free usage.
            images = [item for item in images if isinstance(item, dict) and (item.get("url") or item.get("b64_json")) and not item.get("error")]
            if not images:
                with self.database.connect() as connection:
                    connection.execute(
                        "UPDATE inference_tasks SET status='failed',error_code='provider_response_invalid',"
                        "completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?", (task["id"],),
                    )
                    self.credit.failed(connection, task["id"], unknown=True)
                raise ApiError("模型供应商未返回成功生成的图片", 502, "provider_response_invalid")
        data["data"] = images
        usage = _image_tokens(route.provider, route.alias, data)
        try:
            output_image_count = count_output_images(data)
        except Exception:
            output_image_count = None
        media_unavailable = False
        for position, raw_item in enumerate(images):
            if not isinstance(raw_item, dict):
                continue
            source_url = raw_item.get("url")
            if not isinstance(source_url, str) or source_url.startswith("/v1/media/"):
                continue
            public_url = self._issue_public_media(
                owner_id=task["id"], media_kind="image", position=position,
                api_key_id=principal.id, project_name=principal.project_name,
                model_alias=route.alias, provider=route.provider, source_url=source_url,
            )
            if public_url:
                raw_item["url"] = public_url
            else:
                raw_item.pop("url", None)
                media_unavailable = True
        if media_unavailable:
            data["platform_media_status"] = "unavailable"
        try:
            input_tokens = await asyncio.to_thread(count_segmented_tokens, str(payload.get("prompt") or ""))
            shadow = {"metrics": {"input_tokens": input_tokens, "image:input": count_input_images(payload),
                                   **({"image:output": output_image_count} if output_image_count is not None else {})},
                      "meter_version": "image-v1", "tokenizer_version": TOKENIZER_VERSION,
                      "measurement_method": "shadow_media",
                      **({} if output_image_count is not None else {"pending_reason": "image_measurement_unknown"})}
            if route.alias == seedream.V55 or (route.alias == seedream.PRO and payload.get("layer_decomposition")):
                tiers = seedream.buckets(route.alias, bool(payload.get("layer_decomposition")), images, output_image_count)
                shadow["metrics"].pop("image:output", None)
                if tiers:
                    shadow["metrics"].update({"image:" + name: qty for name, qty in tiers.items()})
                else:
                    shadow["pending_reason"] = "image_size_unknown"
        except Exception:
            logger.warning("图片影子计量失败")
            shadow = {"metrics": {}, "meter_version": "image-v1", "tokenizer_version": TOKENIZER_VERSION,
                      "measurement_method": "shadow_media", "pending_reason": "image_measurement_unknown"}
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE inference_tasks SET status='succeeded',progress=100,provider_request_id=?,"
                "metadata_json=?,completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (provider_id, _json({"response": data}), task["id"]),
            )
            self._record_usage(
                request_id=task["id"], task_id=task["id"], principal=principal, route=route,
                status="succeeded", provider_request_id=provider_id, usage=usage,
                generated_images=output_image_count, shadow_measurement=shadow, operation="image",
                meter_policy_started_at=task.get("created_at"), transaction=connection,
            )
        return data

    def _video_public(self, task: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {
            "id": task["id"],
            "object": "video",
            "model": task["model_alias"],
            "status": task["status"],
            "progress": int(task.get("progress") or 0),
            "created_at": int(task["created_at"]),
        }
        if task.get("completed_at"):
            result["completed_at"] = task["completed_at"]
        media_changed = False
        result_url_changed = False
        media_unavailable = False
        if task.get("result_url") and task.get("status") == "succeeded":
            result_url = task["result_url"]
            provider = self._provider_for_task(task)
            if provider != "maxmodel" and not (isinstance(result_url, str) and result_url.startswith("/v1/media/")):
                result_url = self._issue_public_media(
                    owner_id=task["id"], media_kind="video", position=0,
                    api_key_id=task["api_key_id"], project_name=task["project_name"],
                    model_alias=task["model_alias"], provider=provider, source_url=str(result_url),
                )
                if result_url:
                    result_url_changed = True
                else:
                    result_url = None
                    result_url_changed = True
                    media_unavailable = True
            if result_url:
                result["url"] = result_url
        if task.get("result_format"):
            result["format"] = task["result_format"]
        metadata = _loaded(task.get("metadata_json"), {})
        if task.get("error_code") or task.get("error_message"):
            unknown = task.get("error_code") == "provider_outcome_unknown" or (
                isinstance(metadata, dict) and metadata.get("outcomeUnknown") is True
            )
            result["error"] = {
                "code": "video_generation_failed",
                "message": "视频提交结果未确认，请联系管理员核对，勿重复提交" if unknown else "视频生成失败",
            }
        metadata = seedance_draft.public_metadata(task, metadata if isinstance(metadata, dict) else {})
        if task.get("status") == "succeeded" and isinstance(metadata.get("last_frame_url"), str):
            frame_url = metadata["last_frame_url"]
            if not frame_url.startswith("/v1/media/"):
                frame_url = self._issue_public_media(
                    owner_id=task["id"], media_kind="image", position=0,
                    api_key_id=task["api_key_id"], project_name=task["project_name"],
                    model_alias=task["model_alias"], provider=self._provider_for_task(task), source_url=frame_url,
                )
                if frame_url:
                    metadata["last_frame_url"] = frame_url
                    media_changed = True
                else:
                    metadata.pop("last_frame_url", None)
                    media_unavailable = True
                    media_changed = True
            else:
                metadata["last_frame_url"] = frame_url
        if media_changed or result_url_changed:
            # Lazily migrate previously completed tasks without retaining source URLs in public metadata.
            stored = _loaded(task.get("metadata_json"), {})
            if isinstance(stored, dict) and isinstance(stored.get("last_frame_url"), str):
                frame_url = metadata.get("last_frame_url")
                if isinstance(frame_url, str):
                    stored["last_frame_url"] = frame_url
                else:
                    stored.pop("last_frame_url", None)
            if isinstance(stored, dict):
                if media_unavailable:
                    stored["platformMediaStatus"] = "unavailable"
                else:
                    stored.pop("platformMediaStatus", None)
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE inference_tasks SET result_url=?,metadata_json=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (result_url if result_url_changed else task.get("result_url"),
                     _json(stored) if isinstance(stored, dict) else "{}", task["id"]),
                )
        if metadata.get("platformOutputDuration") is not None:
            try:
                metadata["duration"] = float(metadata["platformOutputDuration"])
            except (TypeError, ValueError):
                pass
        if task.get("status") == "succeeded":
            usage = reported_tokens(metadata.get("usage"))
            if metadata.get("platformUsageStatus") == "pending":
                result["platform_usage_status"] = "pending"
            else:
                usage.update(media_usage(metadata.get("platformUsage")))
            if usage:
                result["usage"] = usage
        public_metadata = {
            key: metadata[key] for key in (
                "resolution", "ratio", "duration", "frames", "framespersecond", "generate_audio",
                "output_format", "draft", "draft_task_id", "draft_expires_at", "last_frame_url",
            ) if metadata.get(key) is not None
        }
        if public_metadata:
            result["metadata"] = public_metadata
        media_unavailable = media_unavailable or metadata.get("platformMediaStatus") == "unavailable"
        if media_unavailable:
            result["platform_media_status"] = "unavailable"
        return result

    def _video_submit_payload(
        self, route: ModelRoute, payload: dict[str, Any], principal: ApiPrincipal,
        *, request_state: dict[str, Any] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        if route.provider != "volcengine_ark" and "safety_identifier" in metadata:
            payload = {**payload, "metadata": {k: v for k, v in metadata.items() if k != "safety_identifier"}}
        if route.provider == "vega":
            if not vega.is_tokenhub_secret(route.secret):
                raise ApiError("腾讯云点播渠道已退役；请为新请求配置 TokenHub API Key",
                               410, "legacy_vod_retired")
            return "/v1/wand/vega-videos/tasks", vega.tokenhub_video_payload(route, payload)
        if route.provider in ARK_PROVIDERS:
            path, body = self._volcengine_video_submit_payload(route, payload)
            if route.provider == "volcengine_ark":
                # Keep generated identifiers out of the client's idempotency hash.
                source = resolve_source(principal, metadata)
                body["safety_identifier"] = source.identifier
                if request_state is not None:
                    request_state["ark_video_source"] = source.log_metadata()
            return path, body
        if route.provider == "aliyun_bailian":
            return self._aliyun_video_submit_payload(route, payload)
        if route.provider == "maxmodel":
            return self._maxmodel_video_submit_payload(route, payload)
        if route.provider == "minimax":
            return self._minimax_video_submit_payload(route, payload)
        raise ApiError("该渠道不支持异步视频", 422, "video_provider_unsupported")

    def _maxmodel_video_submit_payload(
        self, route: ModelRoute, payload: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        unsupported = sorted((set(payload) - {"model", "prompt", "metadata"}) | (set(metadata) - {"content"}))
        if unsupported:
            raise ApiError(
                "MaxModel 视频接口当前仅文档化文本提示词",
                422,
                "video_parameter_unsupported",
                details={"fields": unsupported},
            )
        prompt = payload.get("prompt")
        content = metadata.get("content")
        if content is not None:
            content_prompt, images = self._external_video_content(content, "MaxModel")
            if images:
                raise ApiError("MaxModel 视频接口当前仅支持文生视频", 422, "video_content_unsupported")
            if prompt and content_prompt and prompt.strip() != content_prompt:
                raise ApiError("视频请求中的 prompt 与 content 不一致", 422, "video_content_invalid")
            prompt = prompt or content_prompt
        if not isinstance(prompt, str) or not prompt.strip():
            raise ApiError("视频请求必须提供 prompt", 422, "video_input_required")
        return "/video/generations", {"model": route.upstream_model, "prompt": prompt.strip()}

    def _ark_asset_measurement_url(
        self, route: ModelRoute, project_name: str, kind: str, source: str,
    ) -> str:
        # Resolve only for local measurement. Send the original asset ID to Ark.
        record = self.database.find_asset_by_asset_id(project_name, source.removeprefix("asset://"))
        if (not record or record["status"] != "active" or record["asset_type"].lower() != kind
                or record["source_type"] not in {"tos", "external_url"}
                or not record["source_url"].startswith("https://")):
            raise ValueError("素材不可用于时长校验")
        # Route selection checked the caller. A different Key may have registered
        # this asset using a dedicated account under the same project.
        self.settings.check_asset_channel(record["api_key_id"], project_name, route.channel_id)
        return record["source_url"]

    def _measure_video_input_metrics(
        self, route: ModelRoute, payload: dict[str, Any], project_name: str, inherited_video_input: bool = False,
    ) -> tuple[dict[str, Any], bool]:
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        texts = [str(payload.get("prompt") or "").strip()]
        content = metadata.get("content") if isinstance(metadata.get("content"), list) else payload.get("content")
        if isinstance(content, list):
            texts.extend(item["text"].strip() for item in content
                         if isinstance(item, dict) and item.get("type") == "text"
                         and isinstance(item.get("text"), str))
        metrics: dict[str, Any] = {"input_tokens": count_segmented_tokens("\n".join(text for text in texts if text))}
        capabilities = route.capabilities
        if capabilities.get("image"):
            metrics["image:input"] = count_input_images(payload)
        has_video_input = inherited_video_input
        for kind, enabled, metric in (
            ("audio", capabilities.get("audio"), "audio_second:input"),
            ("video", capabilities.get("video"), "video_second:input"),
        ):
            if not enabled:
                continue
            try:
                sources = input_media_sources(payload, kind)
                durations: list[Decimal] = []
                for source in sources:
                    if route.provider == "volcengine_ark" and source.startswith("asset://"):
                        source = self._ark_asset_measurement_url(route, project_name, kind, source)
                    if source.startswith("data:"):
                        duration = measure_base64_duration(
                            source, kind, ffprobe_path=self.settings.ffprobe_path,
                        )
                    else:
                        duration = measure_remote_duration(
                            source, kind, ffprobe_path=self.settings.ffprobe_path,
                        )
                    durations.append(duration)
                metrics[metric] = sum(durations, Decimal(0))
                if kind == "video" and sources:
                    has_video_input = True
            except Exception as error:
                logger.info("输入%s媒体无法通过平台时长校验", "音频" if kind == "audio" else "视频")
                raise ApiError("输入媒体无法安全读取或测量，请检查素材后重试", 422,
                               "video_input_measurement_failed") from error
            if durations and "referenceTotalMaxSeconds" in capabilities:
                minimum = capabilities["referenceClipMinSeconds"]
                maximum = capabilities["referenceTotalMaxSeconds"]
                if min(durations) < minimum or metrics[metric] > maximum:
                    media = "音频" if kind == "audio" else "视频"
                    raise ApiError(f"参考{media}每段至少{minimum}秒，合计最多{maximum}秒", 422,
                                   "video_duration_invalid")
                # The model selects the edit target. Shorter clips can still serve as references.
                if kind == "video" and metadata.get("omni_reference_task_type") == "edit":
                    edit_minimum = capabilities["editSourceMinSeconds"]
                    if max(durations) < edit_minimum:
                        raise ApiError(f"编辑模式至少需要一段{edit_minimum}秒或更长的视频", 422,
                                       "video_duration_invalid")
        return metrics, has_video_input

    def _volcengine_video_submit_payload(
        self, route: ModelRoute, payload: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        seedance_draft.validate(route, payload)
        allowed_metadata = {
            "resolution", "ratio", "generate_audio", "watermark", "camera_fixed",
            "return_last_frame", "service_tier", "content", "draft", "frames",
            "execution_expires_after", "task_type",
            "output_format",
        }
        omni_task_types = route.capabilities.get("omniReferenceTaskTypes")
        if route.provider == "volcengine_ark":
            allowed_metadata.add("safety_identifier")
            if omni_task_types:
                allowed_metadata.remove("task_type")
                allowed_metadata.add("omni_reference_task_type")
        forbidden = sorted(set(metadata) - allowed_metadata)
        if forbidden:
            raise ApiError(
                "metadata包含当前版本不允许的字段",
                422,
                "video_metadata_forbidden",
                details={"fields": forbidden},
            )
        prompt = str(payload.get("prompt") or "").strip()
        image = str(payload.get("image") or "").strip()
        if not prompt and not image and not metadata.get("content"):
            raise ApiError("视频请求至少需要prompt或参考素材", 422, "video_input_required")
        duration = payload.get("duration")
        unsupported = [name for name in ("width", "height", "fps") if payload.get(name) is not None]
        if unsupported:
            raise ApiError(
                "当前视频模型不支持部分兼容字段",
                422,
                "video_parameter_unsupported",
                details={"fields": unsupported},
            )
        content = metadata.get("content")
        if content is None:
            content = []
            if prompt:
                content.append({"type": "text", "text": prompt})
            if image:
                content.append(
                    {"type": "image_url", "image_url": {"url": image}, "role": "first_frame"}
                )
        safe_content = self._ark_video_content(route, content)
        frames = metadata.get("frames")
        if duration is not None and frames is not None:
            raise ApiError("duration和frames不能同时设置", 422, "video_duration_conflict")
        body: dict[str, Any] = {"model": route.upstream_model, "content": safe_content}
        if duration is not None:
            try:
                seconds = float(duration)
            except (TypeError, ValueError, OverflowError) as error:
                raise ApiError("火山视频时长必须为整数秒", 422, "video_duration_invalid") from error
            if isinstance(duration, bool) or not seconds.is_integer():
                raise ApiError("火山视频时长必须为整数秒", 422, "video_duration_invalid")
            normalized_duration = int(seconds)
            minimum = int(route.capabilities.get("durationMin", 2))
            maximum = int(route.capabilities.get("durationMax", 12))
            smart = bool(route.capabilities.get("smartDuration"))
            if normalized_duration != -1 and not minimum <= normalized_duration <= maximum:
                raise ApiError(
                    f"当前模型视频时长范围为{minimum}到{maximum}秒",
                    422,
                    "video_duration_invalid",
                )
            if normalized_duration == -1 and not smart:
                raise ApiError("当前模型不支持智能时长", 422, "video_duration_invalid")
            body["duration"] = normalized_duration
        if frames is not None:
            if (
                not route.capabilities.get("frames")
                or isinstance(frames, bool)
                or not isinstance(frames, int)
                or not 29 <= frames <= 289
                or (frames - 25) % 4 != 0
            ):
                raise ApiError("当前模型的frames参数无效", 422, "video_frames_invalid")
            body["frames"] = frames
        resolution = metadata.get("resolution")
        if resolution is not None:
            supported = route.capabilities.get("resolutions", [])
            if resolution not in supported:
                raise ApiError("当前模型不支持该分辨率", 422, "video_resolution_invalid")
            body["resolution"] = resolution
        ratio = metadata.get("ratio")
        if ratio is not None:
            if not isinstance(ratio, str) or ratio not in {"16:9", "4:3", "1:1", "3:4", "9:16", "21:9", "adaptive"}:
                raise ApiError("视频比例无效", 422, "video_ratio_invalid")
            body["ratio"] = ratio
        if omni_task_types:
            roles = {item.get("role") for item in safe_content}
            task = metadata.get("omni_reference_task_type", "auto")
            if task not in omni_task_types:
                raise ApiError("omni_reference_task_type无效", 422, "video_task_type_invalid")
            if task == "reference" and not roles.intersection({"reference_image", "reference_video", "reference_audio"}):
                raise ApiError("参考生成需要参考素材", 422, "video_content_invalid")
            if task in {"edit", "extend"} and "reference_video" not in roles:
                raise ApiError("编辑或延长视频必须提供参考视频", 422, "video_content_invalid")
            if (task in {"edit", "extend"} or "first_frame" in roles) and body.get("ratio", "adaptive") != "adaptive":
                raise ApiError("首末帧、视频编辑或延长仅支持自适应比例", 422, "video_ratio_invalid")
            if task == "edit" and body.get("duration", -1) != -1:
                raise ApiError("视频编辑仅支持智能时长", 422, "video_duration_invalid")
            if "omni_reference_task_type" in metadata:
                body["omni_reference_task_type"] = task
        generate_audio = metadata.get("generate_audio")
        if generate_audio is not None:
            if not isinstance(generate_audio, bool) or not route.capabilities.get("generateAudio"):
                raise ApiError("当前模型不支持生成音频", 422, "video_audio_unsupported")
            body["generate_audio"] = generate_audio
        draft = metadata.get("draft")
        if draft is not None:
            if not isinstance(draft, bool) or not route.capabilities.get("draft"):
                raise ApiError("当前模型不支持样片模式", 422, "video_draft_unsupported")
            body["draft"] = draft
        for name in ("watermark", "return_last_frame"):
            if name in metadata:
                if not isinstance(metadata[name], bool):
                    raise ApiError(f"{name}必须是布尔值", 422, "video_parameter_invalid")
                if name == "return_last_frame" and metadata[name] and route.capabilities.get("returnLastFrame") is False:
                    raise ApiError("当前模型不支持返回末帧", 422, "video_last_frame_unsupported")
                body[name] = metadata[name]
        output_format = metadata.get("output_format")
        if output_format is not None:
            if output_format not in route.capabilities.get("outputFormats", []):
                raise ApiError("当前模型不支持该输出格式", 422, "video_output_format_invalid")
            body["output_format"] = output_format
        camera_fixed = metadata.get("camera_fixed")
        if camera_fixed is not None:
            if not isinstance(camera_fixed, bool) or route.alias.startswith("doubao-seedance-2.0") or route.capabilities.get("cameraFixed") is False:
                raise ApiError("当前模型不支持固定摄像头", 422, "video_camera_unsupported")
            if any(item["type"] != "text" for item in safe_content):
                raise ApiError("参考素材场景不支持固定摄像头", 422, "video_camera_unsupported")
            body["camera_fixed"] = camera_fixed
        service_tier = metadata.get("service_tier")
        if service_tier is not None:
            if not isinstance(service_tier, str) or service_tier not in {"default", "flex"}:
                raise ApiError("service_tier无效", 422, "video_service_tier_invalid")
            if service_tier == "flex" and route.alias.startswith("doubao-seedance-2.0"):
                raise ApiError("Seedance 2.0不支持离线推理", 422, "video_service_tier_invalid")
            if "serviceTiers" in route.capabilities and service_tier not in route.capabilities["serviceTiers"]:
                raise ApiError("当前模型不支持该服务层级", 422, "video_service_tier_invalid")
            body["service_tier"] = service_tier
        expires_after = metadata.get("execution_expires_after")
        if expires_after is not None:
            if isinstance(expires_after, bool) or not isinstance(expires_after, int) or not 3600 <= expires_after <= 259200:
                raise ApiError("execution_expires_after无效", 422, "video_expiration_invalid")
            body["execution_expires_after"] = expires_after
        task_type = metadata.get("task_type")
        if task_type is not None:
            if task_type not in {"t2v", "i2v"}:
                raise ApiError("task_type无效", 422, "video_task_type_invalid")
            body["task_type"] = task_type
        if payload.get("seed") is not None:
            if route.capabilities.get("seed") is False:
                raise ApiError("当前模型不支持seed", 422, "video_seed_unsupported")
            body["seed"] = payload["seed"]
        return "/contents/generations/tasks", body

    @staticmethod
    def _external_video_content(content: Any, provider_name: str) -> tuple[str, list[dict[str, str]]]:
        if not isinstance(content, list) or not content or len(content) > 20:
            raise ApiError(
                f"{provider_name} content必须是1到20项的数组",
                422,
                "video_content_invalid",
            )
        text_parts: list[str] = []
        images: list[dict[str, str]] = []
        for item in content:
            if not isinstance(item, dict):
                raise ApiError(f"{provider_name} content包含无效条目", 422, "video_content_invalid")
            if item.get("type") == "text":
                if (
                    set(item) - {"type", "text"}
                    or not isinstance(item.get("text"), str)
                    or not item["text"].strip()
                ):
                    raise ApiError(f"{provider_name}文本条目格式无效", 422, "video_content_invalid")
                text_parts.append(item["text"].strip())
                continue
            if item.get("type") != "image_url":
                raise ApiError(f"{provider_name} content包含不支持的条目", 422, "video_content_unsupported")
            image_value = item.get("image_url")
            role = item.get("role", "first_frame")
            url = image_value.get("url") if isinstance(image_value, dict) else None
            if (
                set(item) - {"type", "image_url", "role"}
                or not isinstance(image_value, dict)
                or set(image_value) - {"url"}
                or not isinstance(url, str)
                or not url.startswith(("https://", "http://"))
                or role not in {"first_frame", "last_frame", "reference_image"}
            ):
                raise ApiError(f"{provider_name}图片条目格式无效", 422, "video_content_invalid")
            images.append({"url": url, "role": role})
        return "\n".join(text_parts)[:40000], images

    def _aliyun_video_submit_payload(
        self, route: ModelRoute, payload: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        allowed_metadata = {"content", "resolution", "ratio", "generate_audio", "watermark"}
        forbidden = sorted(set(metadata) - allowed_metadata)
        if forbidden:
            raise ApiError(
                "当前阿里视频模型不支持部分火山兼容字段",
                422,
                "video_parameter_unsupported",
                details={"fields": forbidden},
            )
        if payload.get("seed") is not None:
            raise ApiError(
                "当前阿里视频模型不支持seed",
                422,
                "video_parameter_unsupported",
                details={"fields": ["seed"]},
            )
        prompt, images = self._external_video_content(metadata.get("content"), "阿里百炼")
        if len(images) > 1:
            raise ApiError("当前阿里视频模型最多支持一张参考图片", 422, "video_content_unsupported")
        if images and images[0]["role"] != "first_frame":
            raise ApiError("当前阿里视频模型仅支持首帧图片", 422, "video_content_unsupported")
        input_data: dict[str, Any] = {}
        if prompt:
            input_data["prompt"] = prompt
        if images:
            input_data["media"] = [{"type": "first_frame", "url": images[0]["url"]}]
        parameters: dict[str, Any] = {
            "resolution": metadata.get("resolution", "1080P"),
            "ratio": metadata.get("ratio", "adaptive"),
            "prompt_extend": True,
            "audio": metadata.get("generate_audio", True),
        }
        for name in ("generate_audio", "watermark"):
            if name in metadata and not isinstance(metadata[name], bool):
                raise ApiError(f"{name}必须是布尔值", 422, "video_parameter_invalid")
        if "watermark" in metadata:
            parameters["aigc_watermark"] = metadata["watermark"]
        if payload.get("duration") is not None:
            parameters["duration"] = payload["duration"]
        return "/services/aigc/video-generation/video-synthesis", {
            "model": route.upstream_model,
            "input": input_data,
            "parameters": parameters,
        }

    def _minimax_video_submit_payload(
        self, route: ModelRoute, payload: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        allowed_metadata = {"content", "resolution", "ratio", "watermark"}
        forbidden = sorted(set(metadata) - allowed_metadata)
        if forbidden:
            raise ApiError(
                "当前MiniMax视频模型不支持部分火山兼容字段",
                422,
                "video_parameter_unsupported",
                details={"fields": forbidden},
            )
        prompt, images = self._external_video_content(metadata.get("content"), "MiniMax")
        safe_content: list[dict[str, Any]] = []
        if prompt:
            safe_content.append({"type": "text", "text": prompt})
        safe_content.extend(
            {
                "type": "image_url",
                "image_url": {"url": image["url"]},
                "role": image["role"],
            }
            for image in images
        )
        body: dict[str, Any] = {
            "model": route.upstream_model,
            "content": safe_content,
            "resolution": metadata.get("resolution", "768P"),
            "ratio": metadata.get("ratio", "adaptive"),
        }
        if payload.get("duration") is not None:
            body["duration"] = payload["duration"]
        if payload.get("seed") is not None:
            body["seed"] = payload["seed"]
        if "watermark" in metadata:
            if not isinstance(metadata["watermark"], bool):
                raise ApiError("watermark必须是布尔值", 422, "video_parameter_invalid")
            body["aigc_watermark"] = metadata["watermark"]
        return "/v2/video_generation", body

    @staticmethod
    def _ark_video_content(route: ModelRoute, content: Any) -> list[dict[str, Any]]:
        maximum = int(route.capabilities.get("maxContent", 20))
        if not isinstance(content, list) or not content or len(content) > maximum:
            raise ApiError(
                f"火山content必须是1到{maximum}项的数组",
                422,
                "video_content_invalid",
            )
        media_fields = {
            "image_url": ("image_url", "image", {"first_frame", "last_frame", "reference_image"}),
            "video_url": ("video_url", "video", {"reference_video"}),
            "audio_url": ("audio_url", "audio", {"reference_audio"}),
        }
        safe_content: list[dict[str, Any]] = []
        for item in content:
            if not isinstance(item, dict):
                raise ApiError("火山content包含无效条目", 422, "video_content_invalid")
            content_type = item.get("type")
            if content_type == "text":
                if set(item) - {"type", "text"} or not isinstance(item.get("text"), str) or not item["text"].strip():
                    raise ApiError("火山文本条目格式无效", 422, "video_content_invalid")
                safe_content.append({"type": "text", "text": item["text"][:40000]})
                continue
            if content_type == "draft_task":
                parent = seedance_draft.reference_id(route, content)
                safe_content.append({"type": "draft_task", "draft_task": {"id": parent}})
                continue
            spec = media_fields.get(str(content_type))
            if spec is None:
                raise ApiError("火山content包含不支持的条目", 422, "video_content_invalid")
            value_field, capability, roles = spec
            if not route.capabilities.get(capability):
                raise ApiError("当前模型不支持该参考素材类型", 422, "video_content_unsupported")
            value = item.get(value_field)
            role = item.get("role")
            url = value.get("url") if isinstance(value, dict) else None
            allowed_prefixes = ("https://", "http://", "asset://")
            if content_type == "image_url":
                allowed_prefixes += ("data:image/",)
            elif content_type == "audio_url":
                allowed_prefixes += ("data:audio/",)
            if (
                set(item) - {"type", value_field, "role"}
                or not isinstance(value, dict)
                or set(value) - {"url"}
                or not isinstance(url, str)
                or not url.startswith(allowed_prefixes)
                or not isinstance(role, str) or role not in roles
            ):
                raise ApiError("火山参考素材条目格式无效", 422, "video_content_invalid")
            safe_content.append({"type": content_type, value_field: {"url": url}, "role": role})
        if route.capabilities.get("imageRequired") and not any(item["type"] == "image_url" for item in safe_content):
            raise ApiError("当前模型必须提供参考图片", 422, "video_image_required")
        if all(key in route.capabilities for key in ("maxImages", "maxVideos", "maxAudios")):
            counts = {kind: sum(item["type"] == kind for item in safe_content) for kind in media_fields}
            for kind, limit_name in (("image_url", "maxImages"), ("video_url", "maxVideos"), ("audio_url", "maxAudios")):
                if counts[kind] > route.capabilities[limit_name]:
                    raise ApiError("参考素材数量超过当前模型上限", 422, "video_content_limit")
            roles = [item.get("role") for item in safe_content]
            if "last_frame" in roles and "first_frame" not in roles:
                raise ApiError("指定末帧时必须同时提供首帧", 422, "video_content_invalid")
            if roles.count("first_frame") > 1 or roles.count("last_frame") > 1:
                raise ApiError("首帧和末帧各最多一张图片", 422, "video_content_invalid")
            if any(role in {"first_frame", "last_frame"} for role in roles) and any(
                role in {"reference_image", "reference_video", "reference_audio"} for role in roles
            ):
                raise ApiError("首末帧不能与全能参考素材混用", 422, "video_content_invalid")
            if counts["audio_url"] and not counts["image_url"] and not counts["video_url"] and not route.capabilities.get("audioOnly"):
                raise ApiError("当前模型的参考音频必须搭配参考图片或视频", 422, "video_content_invalid")
        return safe_content

    async def create_video(
        self,
        principal: ApiPrincipal,
        alias: str,
        payload: dict[str, Any],
        idempotency_key: str | None,
        *, acquire_quota=None, request_state=None,
    ) -> dict[str, Any]:
        if idempotency_key:
            existing = self._find_idempotent_task(principal, "video", idempotency_key, payload)
            if existing:
                if existing['project_name'] != principal.project_name:
                    raise ApiError('视频任务不存在', 404, 'video_task_not_found')
                # A replay can be rate limited before it reaches the task response.
                # It must not be recorded as a second logical generation.
                if request_state is not None:
                    request_state["video_task_replayed"] = True
                self.model_rate.check(principal, existing["model_alias"], 'inference', existing_task=True, request_state=request_state)
                if acquire_quota is not None:
                    await acquire_quota()
                if existing["status"] not in TERMINAL_TASK_STATUSES:
                    old_route = self._task_route(existing)
                    if old_route.provider == "vega" and not self._is_tokenhub_route(old_route):
                        raise ApiError("腾讯云点播渠道已退役；历史未完成任务不再查询",
                                       410, "legacy_vod_retired", details={"taskId": existing["id"]})
                return self._video_public(existing)
        self.require_enabled()
        alias = self.model_rate.check(principal, alias, 'inference', request_state=request_state)
        if acquire_quota is not None:
            await acquire_quota()
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        content = metadata.get("content")
        has_draft_ref = isinstance(content, list) and any(isinstance(item, dict) and item.get("type") == "draft_task" for item in content)
        reference_id = None
        if has_draft_ref and alias == seedance_draft.MODEL:
            validation_route = SimpleNamespace(alias=alias, provider="volcengine_ark", capabilities={"draft": True})
            reference_id = seedance_draft.validate(validation_route, payload)
        parent = None
        if isinstance(reference_id, str) and reference_id.startswith("vid_") and 5 <= len(reference_id) <= 128:
            try:
                parent = self.get_local_task(principal, reference_id)
            except ApiError as error:
                if error.code != "video_task_not_found":
                    raise
                raise ApiError("样片任务不存在或不属于当前业务Key", 404, "video_draft_not_found") from error
        def video_compatible(candidate: ModelRoute) -> bool:
            if parent is not None and candidate.channel_id != parent["channel_id"]:
                return False
            self._video_submit_payload(candidate, payload, principal)
            return True
        try:
            route = self.resolve(
                principal, alias, operation="video", compatible=video_compatible,
                resource_bound=_contains_asset_reference(payload), resilient=True,
            )
        except ApiError as error:
            if parent is not None and error.code == "model_operation_unsupported":
                raise ApiError("样片原渠道不可用于当前模型，请恢复原渠道绑定或重新生成样片", 409, "video_draft_route_changed") from error
            raise
        try:
            if route.provider == "volcengine_ark":
                source = resolve_source(principal, metadata).log_metadata()
                with self.database.connect() as db:
                    check_account_risk(db, principal, request_state, video_source=source)
            if route.modality != "video":
                raise ApiError("该模型不支持视频接口", 422, "model_modality_mismatch")
            if self._is_tokenhub_route(route) and not idempotency_key:
                raise ApiError("TokenHub视频任务必须提供Idempotency-Key", 422, "idempotency_key_required")
            parent_id = seedance_draft.validate(route, payload)
            billing_context = None
            if parent_id:
                if parent is None:
                    raise ApiError("样片任务不存在或不属于当前业务Key", 404, "video_draft_not_found")
                billing_context = seedance_draft.source_context(parent, route, _now_epoch())
                # The validated draft uses the same channel. Carry its pending
                # capacity slot over to the original credential version.
                route = replace(self._task_route(parent), capacity_lease=route.capacity_lease)
            elif seedance_draft.supported(route):
                billing_context = {"draft": metadata.get("draft", False)}
            inherited_video_input = bool((billing_context or {}).get("containsVideoInput"))
            platform_input_metrics, has_video_input = await asyncio.to_thread(
                self._measure_video_input_metrics, route, payload, principal.project_name, inherited_video_input,
            )
        except BaseException:
            self._release_capacity_reservation(route)
            raise
        billing_context = {**(billing_context or {}), "containsVideoInput": has_video_input}
        task, created = self._create_task(
            principal, route, "video", payload, idempotency_key,
            billing_context=billing_context, request_state=request_state,
        )
        if request_state is not None:
            request_state["video_task_id"] = task["id"]
        if not created:
            return self._video_public(task)
        stored_input_metrics = {
            key: str(value) if isinstance(value, Decimal) else value
            for key, value in platform_input_metrics.items()
        }
        with self.database.connect() as connection:
            connection.execute(
                "UPDATE inference_tasks SET metadata_json=? WHERE id=?",
                (_json({"platformInputMetrics": stored_input_metrics, "meterVersion": "video-v1"}), task["id"]),
            )
        try:
            def prepare_video(candidate: ModelRoute) -> tuple[str, dict[str, Any]]:
                candidate_path, candidate_payload = self._video_submit_payload(
                    candidate, payload, principal, request_state=request_state,
                )
                if parent is not None:
                    candidate_payload["content"][0]["draft_task"]["id"] = parent["upstream_task_id"]
                return candidate_path, candidate_payload
            def validate_video(candidate: ModelRoute, _response: httpx.Response, data: dict[str, Any]) -> None:
                if candidate.provider == "aliyun_bailian":
                    output = data.get("output") if isinstance(data.get("output"), dict) else {}
                    upstream_id = output.get("task_id")
                elif candidate.provider in ARK_PROVIDERS or candidate.provider == "vega":
                    upstream_id = data.get("id")
                elif candidate.provider == "maxmodel":
                    upstream_id = data.get("task_id")
                    if not isinstance(upstream_id, (str, int)) or not str(upstream_id):
                        raise ApiError("MaxModel未返回任务ID", 502, "provider_task_id_missing", details={"outcomeUnknown": True})
                    if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", str(upstream_id)):
                        raise ApiError("MaxModel返回了无效任务ID", 502, "provider_task_id_invalid", details={"outcomeUnknown": True})
                else:
                    upstream_id = data.get("task_id")
                    if not upstream_id and isinstance(data.get("task"), dict):
                        upstream_id = data["task"].get("id")
                if not isinstance(upstream_id, (str, int)) or not str(upstream_id):
                    raise ApiError("供应商未返回任务ID", 502, "provider_task_id_missing", details={"outcomeUnknown": True})
                if candidate.provider == "vega" and self._is_tokenhub_route(candidate) and not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", str(upstream_id)):
                    raise ApiError("TokenHub返回了无效任务ID，请勿更换幂等键重试", 502, "provider_task_id_invalid", details={"outcomeUnknown": True})
            route, response, data = await self._submit_resilient_task(
                principal, route, task, "video", prepare_video,
                compatible=lambda candidate: (not self._is_tokenhub_route(candidate) or bool(idempotency_key)) and video_compatible(candidate),
                resource_bound=_contains_asset_reference(payload), original_payload=payload, validate_response=validate_video,
            )
            if route.provider == "aliyun_bailian":
                output = data.get("output") if isinstance(data.get("output"), dict) else {}
                upstream_task_id = output.get("task_id")
            elif route.provider == "vega":
                upstream_task_id = data.get("id")
            elif route.provider in ARK_PROVIDERS:
                upstream_task_id = data.get("id")
            else:
                upstream_task_id = data.get("task_id")
                if not upstream_task_id and isinstance(data.get("task"), dict):
                    upstream_task_id = data["task"].get("id")
            if not isinstance(upstream_task_id, (str, int)) or not str(upstream_task_id):
                raise ApiError("供应商未返回任务ID", 502, "provider_task_id_missing",
                               details={"outcomeUnknown": self._is_tokenhub_route(route)})
            if route.provider == "vega" and self._is_tokenhub_route(route) and not re.fullmatch(
                r"[A-Za-z0-9_-]{1,512}", str(upstream_task_id)
            ):
                raise ApiError("TokenHub返回了无效任务ID，请勿更换幂等键重试", 502,
                               "provider_task_id_invalid", details={"outcomeUnknown": True})
            provider_id = data.get("request_id") if route.provider == "vega" else _provider_request_id(response.headers, data)
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE inference_tasks SET upstream_task_id=?,status='queued',provider_request_id=?,"
                    "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (str(upstream_task_id), provider_id, task["id"]),
                )
        except (ApiError, asyncio.CancelledError) as error:
            route = task.get("_selected_route", route)
            failure = error if isinstance(error, ApiError) else ApiError(
                "视频提交中断，结果未确认，请联系管理员核对", 503, "provider_outcome_unknown",
                details={"outcomeUnknown": True},
            )
            outcome_unknown = failure.details.get("outcomeUnknown", failure.code in {
                "provider_response_invalid", "provider_response_timeout", "provider_unreachable",
            } or (failure.code == "provider_request_failed" and failure.status_code >= 500))
            with self.database.connect() as connection:
                connection.execute(
                    "UPDATE inference_tasks SET status='failed',error_code=?,error_message=?,"
                    "metadata_json=?,"
                    "completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (failure.code, failure.message, _json({
                        "platformInputMetrics": stored_input_metrics, "meterVersion": "video-v1",
                        "outcomeUnknown": outcome_unknown,
                    }), task["id"]),
                )
                self.credit.failed(connection, task["id"], unknown=credit_uncertain(failure))
            if self._is_tokenhub_route(route) and outcome_unknown:
                self._record_usage(request_id=task["id"], task_id=task["id"], principal=principal,
                                   route=route, status="unknown")
            raise
        except Exception:
            with self.database.connect() as connection:
                self.credit.interrupted(connection, task["id"])
            raise
        return self._video_public(self.get_local_task(principal, task["id"]))

    async def create_ark_video(
        self,
        principal: ApiPrincipal,
        alias: str,
        payload: dict[str, Any],
        idempotency_key: str | None,
        *, acquire_quota=None, request_state=None,
    ) -> dict[str, Any]:
        metadata = {
            key: value
            for key, value in payload.items()
            if key not in {"model", "duration", "seed"}
        }
        normalized: dict[str, Any] = {"model": alias, "metadata": metadata}
        if "duration" in payload:
            normalized["duration"] = payload["duration"]
        if "seed" in payload:
            normalized["seed"] = payload["seed"]
        return await self.create_video(principal, alias, normalized, idempotency_key, acquire_quota=acquire_quota, request_state=request_state)

    @staticmethod
    def _ark_video_public(task: dict[str, Any]) -> dict[str, Any]:
        status = "cancelled" if task.get("status") == "canceled" else task.get("status", "queued")
        result: dict[str, Any] = {
            "id": task["id"],
            "model": task.get("model") or task.get("model_alias"),
            "status": status,
            "created_at": task.get("created_at"),
        }
        if isinstance(task.get("usage"), dict):
            result["usage"] = task["usage"]
        if task.get("platform_usage_status") == "pending":
            result["platform_usage_status"] = "pending"
        metadata = task.get("metadata") if isinstance(task.get("metadata"), dict) else {}
        if task.get("platform_media_status") == "unavailable" or metadata.get("platformMediaStatus") == "unavailable":
            result["platform_media_status"] = "unavailable"
        for key in ("resolution", "ratio", "duration", "frames", "framespersecond", "generate_audio", "output_format", "draft", "draft_task_id", "draft_expires_at"):
            if metadata.get(key) is not None:
                result[key] = metadata[key]
        content: dict[str, Any] = {}
        video_url = task.get("url")
        if video_url:
            content["video_url"] = video_url
        if metadata.get("last_frame_url"):
            content["last_frame_url"] = metadata["last_frame_url"]
        if content:
            result["content"] = content
        if isinstance(task.get("error"), dict):
            result["error"] = task["error"]
        return result

    async def refresh_ark_video(
        self, principal: ApiPrincipal, task_id: str
    ) -> dict[str, Any]:
        return self._ark_video_public(await self.refresh_video(principal, task_id))

    async def cancel_ark_video(self, principal: ApiPrincipal, task_id: str) -> None:
        # Concurrent and sequential retries share the committed cancellation.
        async with self._video_cancel_locks.setdefault(task_id, asyncio.Lock()):
            await self._cancel_ark_video_once(principal, task_id)

    async def _cancel_ark_video_once(self, principal: ApiPrincipal, task_id: str) -> None:
        task = self.get_local_task(principal, task_id)
        if task["status"] == "canceled":
            return
        if task["status"] in ACTIVE_TASK_STATUSES and not task.get("upstream_task_id"):
            raise ApiError("视频仍在提交，请稍后再取消", 409, "idempotency_request_in_progress",
                           details={"automaticRetry": False, "outcomeUnknown": True})
        route = self._task_route(task)
        if route.capabilities.get("cancelSupported") is False:
            raise ApiError("该供应商未开放任务取消接口", 422, "video_cancel_unsupported")
        if route.provider not in ARK_PROVIDERS:
            raise ApiError(
                "当前视频供应商不支持通过中转站取消任务",
                422,
                "video_cancel_unsupported",
            )
        upstream_id = task.get("upstream_task_id")
        if upstream_id:
            await self._request(route, "DELETE", f"/contents/generations/tasks/{upstream_id}")
        with self.database.connect() as connection:
            changed = connection.execute(
                "UPDATE inference_tasks SET status='canceled',progress=100,"
                "completed_at=COALESCE(completed_at,CURRENT_TIMESTAMP),updated_at=CURRENT_TIMESTAMP "
                "WHERE id=? AND api_key_id=? AND project_name=? AND status IN ('queued','running')",
                (task_id, principal.id, principal.project_name),
            )
            if changed.rowcount:
                self.credit.failed(connection, task_id)

    def get_local_task(self, principal: ApiPrincipal, task_id: str) -> dict[str, Any]:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM inference_tasks WHERE id=? AND api_key_id=? AND project_name=?",
                (task_id, principal.id, principal.project_name),
            ).fetchone()
        if row is None:
            raise ApiError("视频任务不存在", 404, "video_task_not_found")
        return dict(row)

    def _task_route(self, task: dict[str, Any]) -> ModelRoute:
        with self.database.connect() as connection:
            row = connection.execute(
                """
                SELECT m.display_name,c.provider,m.modality,m.protocol,m.capabilities_json,
                       c.name AS channel_name,c.config_json,pc.secret_ciphertext,
                       c.max_qps,c.max_concurrency
                FROM model_catalog m
                JOIN provider_channels c ON c.id=?
                JOIN provider_credentials pc ON pc.id=?
                WHERE m.alias=?
                """,
                (task["channel_id"], task["credential_id"], task["model_alias"]),
            ).fetchone()
        if row is None:
            raise ApiError("任务绑定的供应商配置不存在", 503, "task_channel_missing")
        return ModelRoute(
            alias=task["model_alias"],
            display_name=row["display_name"],
            provider=row["provider"],
            modality=row["modality"],
            protocol=row["protocol"],
            capabilities=_channel_model(task["model_alias"],row["provider"],task["upstream_model"],row["capabilities_json"])[1],
            upstream_model=task["upstream_model"],
            channel_id=task["channel_id"],
            channel_name=row["channel_name"],
            channel_config=_loaded(row["config_json"], {}),
            credential_id=task["credential_id"],
            secret=self.vault.decrypt(row["secret_ciphertext"]),
            max_qps=row["max_qps"],
            max_concurrency=row["max_concurrency"],
        )

    async def refresh_pending_videos(self) -> None:
        """Only poll accepted enterprise tasks. Personal reservations have their own worker."""
        with self.database.connect() as connection:
            rows = connection.execute("""
                SELECT t.id,t.api_key_id,t.project_name,t.updated_at
                FROM inference_tasks t JOIN api_keys k ON k.id=t.api_key_id
                WHERE t.operation='video' AND t.status IN ('queued','running')
                  AND k.toc_account_id IS NULL AND t.upstream_task_id IS NOT NULL
                  AND t.updated_at <= datetime('now','-60 seconds')
                ORDER BY t.updated_at,t.id LIMIT 20
            """).fetchall()
        for row in rows:
            principal = ApiPrincipal(row["api_key_id"], row["project_name"])
            try:
                await self.refresh_video(principal, row["id"])
            except Exception as error:
                # Rotate unavailable tasks behind other work, without changing their outcome.
                with self.database.connect() as connection:
                    connection.execute(
                        "UPDATE inference_tasks SET updated_at=CURRENT_TIMESTAMP WHERE id=? "
                        "AND updated_at=? AND status IN ('queued','running')",
                        (row["id"], row["updated_at"]),
                    )
                logger.warning("视频任务状态回查失败（%s）", type(error).__name__)

    async def video_maintenance_loop(self, gate) -> None:
        while True:
            await asyncio.sleep(60)
            try:
                async with gate.background_activity():
                    await self.refresh_pending_videos()
            except Exception as error:
                logger.warning("视频任务回查暂不可用（%s）", type(error).__name__)

    async def refresh_video(self, principal: ApiPrincipal, task_id: str) -> dict[str, Any]:
        task = self.get_local_task(principal, task_id)
        if task.get("operation") != "video":
            raise ApiError("视频任务不存在", 404, "video_task_not_found")
        if task["status"] in TERMINAL_TASK_STATUSES:
            return self._video_public(task)
        route = self._task_route(task)
        if route.provider == "vega" and not self._is_tokenhub_route(route):
            raise ApiError("腾讯云点播渠道已退役；历史未完成任务不再查询",
                           410, "legacy_vod_retired", details={"taskId": task_id})
        if not task.get("upstream_task_id"):
            return self._video_public(task)
        upstream_id = task["upstream_task_id"]
        error_code_value: str | None = None
        if route.provider == "vega":
            response, data = await self._request(route, "GET", f"/v1/wand/vega-videos/tasks/{upstream_id}")
            result = vega.tokenhub_video_result(data)
            status, result_url, usage = result["status"], result["url"], result["usage"]
            seconds_value = result["seconds"]
            error, error_code_value = result["error"], result["error_code"]
            metadata = result["metadata"]
        elif route.provider == "maxmodel":
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", upstream_id):
                raise ApiError("MaxModel任务ID无效", 502, "provider_task_id_invalid")
            response, data = await self._request(route, "GET", f"/video/generations/{upstream_id}")
            raw_status = str(data.get("status") or "queued").strip().lower()
            status_map = {
                "queued": "queued", "pending": "queued", "created": "queued",
                "running": "running", "processing": "running", "in_progress": "running",
                "succeeded": "succeeded", "success": "succeeded", "completed": "succeeded", "complete": "succeeded",
                "failed": "failed", "error": "failed",
                "canceled": "canceled", "cancelled": "canceled",
            }
            status = status_map.get(raw_status, "running")
            content = data.get("content") if isinstance(data.get("content"), dict) else {}
            result_url = data.get("video_url") or data.get("url") or content.get("video_url") or content.get("url")
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
            seconds_value = data.get("seconds") or data.get("duration") or usage.get("video_seconds")
            error_data = data.get("error") if isinstance(data.get("error"), dict) else {}
            error = error_data.get("message") or data.get("message")
            error_code_value = str(error_data.get("code") or data.get("error_code") or "provider_task_failed")
            metadata = {}
            if data.get("duration") is not None:
                metadata["duration"] = data["duration"]
            if usage:
                metadata["usage"] = usage
        elif route.provider == "aliyun_bailian":
            response, data = await self._request(route, "GET", f"/tasks/{upstream_id}")
            output = data.get("output") if isinstance(data.get("output"), dict) else {}
            raw_status = str(output.get("task_status") or "PENDING").upper()
            status_map = {
                "PENDING": "queued", "RUNNING": "running", "SUCCEEDED": "succeeded",
                "FAILED": "failed", "CANCELED": "canceled", "CANCELLED": "canceled",
            }
            status = status_map.get(raw_status, "running")
            result_url = output.get("video_url") or output.get("url")
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
            seconds_value = (
                output.get("video_duration")
                or usage.get("output_video_duration")
                or usage.get("duration")
                or usage.get("video_duration")
            )
            error = output.get("message") or data.get("message")
            error_code_value = str(output.get("code") or data.get("code") or "provider_task_failed")
            metadata = {
                "duration": seconds_value,
                **({"usage": usage} if usage else {}),
            }
        elif route.provider in ARK_PROVIDERS:
            response, data = await self._request(
                route, "GET", f"/contents/generations/tasks/{upstream_id}"
            )
            raw_status = str(data.get("status") or "queued").lower()
            status_map = {
                "queued": "queued", "running": "running", "succeeded": "succeeded",
                "failed": "failed", "cancelled": "canceled", "canceled": "canceled",
                "expired": "failed",
            }
            status = status_map.get(raw_status, "running")
            content = data.get("content") if isinstance(data.get("content"), dict) else {}
            result_url = content.get("video_url") or content.get("url")
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
            seconds_value = data.get("duration")
            error_data = data.get("error") if isinstance(data.get("error"), dict) else {}
            error = error_data.get("message")
            error_code_value = str(error_data.get("code") or "provider_task_failed")
            if route.provider == "volcengine_ark":
                if echoes_identifier(error) or ark_endpoints.echoes_endpoint(error):
                    error = "视频生成失败"
                if echoes_identifier(error_code_value) or ark_endpoints.echoes_endpoint(error_code_value):
                    error_code_value = "provider_task_failed"
                if "safety_identifier" in usage:
                    usage = {key: value for key, value in usage.items() if key != "safety_identifier"}
            if raw_status == "expired" and not error:
                error = "火山视频任务已过期"
            metadata = {
                key: data[key]
                for key in ("resolution", "ratio", "duration", "frames", "framespersecond", "generate_audio", "output_format", "draft")
                if data.get(key) is not None
            }
            if content.get("last_frame_url"):
                metadata["last_frame_url"] = content["last_frame_url"]
            if usage:
                metadata["usage"] = usage
        elif route.provider == "minimax":
            response, data = await self._request(
                route, "GET", f"/v2/query/video_generation/{upstream_id}"
            )
            upstream_task = data.get("task") if isinstance(data.get("task"), dict) else {}
            raw_status = str(upstream_task.get("status") or "queued").lower()
            status = "canceled" if raw_status in {"cancelled", "canceled"} else raw_status
            if status not in TERMINAL_TASK_STATUSES | ACTIVE_TASK_STATUSES:
                status = "running"
            content = upstream_task.get("content") if isinstance(upstream_task.get("content"), dict) else {}
            result_url = content.get("url") or content.get("video_url")
            usage = upstream_task.get("usage") if isinstance(upstream_task.get("usage"), dict) else {}
            seconds_value = usage.get("output_seconds") or upstream_task.get("duration")
            error_data = upstream_task.get("error") if isinstance(upstream_task.get("error"), dict) else {}
            error = error_data.get("message")
            error_code_value = str(error_data.get("code") or "provider_task_failed")
            metadata = {
                key: upstream_task[key]
                for key in ("resolution", "duration", "ratio")
                if upstream_task.get(key) is not None
            }
            if usage:
                metadata["usage"] = usage
        else:
            raise ApiError("该渠道不支持异步视频", 422, "video_provider_unsupported")
        if route.provider == "maxmodel" and isinstance(error, str):
            error = error.replace(route.secret, "[REDACTED]")
        try:
            seconds = float(seconds_value) if seconds_value is not None else None
        except (TypeError, ValueError):
            seconds = None
        provider_id = data.get("request_id") if route.provider == "vega" else _provider_request_id(response.headers, data)
        provider_id = provider_id or task.get("provider_request_id")
        progress = 100 if status in TERMINAL_TASK_STATUSES else (50 if status == "running" else 0)
        error_code = error_code_value if status == "failed" else None
        stored_metadata = _loaded(task.get("metadata_json"), {})
        platform_input_metrics = (stored_metadata.get("platformInputMetrics")
                                  if isinstance(stored_metadata, dict) else None)
        # A running response does not repeat the input measurement made at submission.
        if platform_input_metrics is not None:
            metadata["platformInputMetrics"] = platform_input_metrics
            metadata["meterVersion"] = "video-v1"
        platform_measurement: dict[str, Any] | None = None
        if status == "succeeded":
            metrics = dict(platform_input_metrics) if isinstance(platform_input_metrics, dict) else {}
            pending_reason = None
            output_seconds: Decimal | None = None
            if not metrics:
                pending_reason = "video_input_measurement_unknown"
            elif result_url and route.provider in VIDEO_OUTPUT_HOSTS:
                try:
                    output_seconds = await asyncio.to_thread(
                        measure_remote_duration, result_url, "video",
                        ffprobe_path=self.settings.ffprobe_path,
                        allowed_hosts=VIDEO_OUTPUT_HOSTS[route.provider],
                    )
                except Exception:
                    logger.info("成功视频暂时无法通过平台时长测量")
                    pending_reason = "video_output_measurement_unknown"
            else:
                pending_reason = "video_output_measurement_unknown"
            if output_seconds is not None:
                billing_metadata = _loaded(task.get("billing_metadata_json"), {})
                if not isinstance(billing_metadata, dict):
                    billing_metadata = {}
                requested_resolution = billing_metadata.get("resolution") if isinstance(billing_metadata, dict) else None
                resolution_value = metadata.get("resolution") or requested_resolution
                resolution = str(resolution_value).lower() if resolution_value is not None else None
                if route.capabilities.get("resolutions"):
                    supported_resolutions = {str(value).lower() for value in route.capabilities["resolutions"]}
                    if resolution not in supported_resolutions:
                        pending_reason = "video_output_resolution_unknown"
                    else:
                        variant = "video" if bool((billing_metadata or {}).get("containsVideoInput")) else "no_video"
                        metrics[f"video_second:output:{resolution}:{variant}"] = output_seconds
                else:
                    metrics["video_second:output"] = output_seconds
                metadata["platformOutputDuration"] = str(output_seconds)
            if pending_reason is None:
                metadata["platformUsage"] = _public_media_usage(metrics)
                metadata["platformUsageStatus"] = "complete"
            else:
                metadata.pop("platformUsage", None)
                metadata["platformUsageStatus"] = "pending"
            platform_measurement = {
                "metrics": metrics,
                "meter_version": "video-v1", "tokenizer_version": TOKENIZER_VERSION,
                "measurement_method": "shadow_media",
                **({} if pending_reason is None else {"pending_reason": pending_reason}),
            }
            if isinstance(result_url, str) and result_url and route.provider == "maxmodel":
                # MaxModel URLs are passed through; their output host is not
                # documented for platform-side reads or duration measurement.
                pass
            elif isinstance(result_url, str) and result_url and not result_url.startswith("/v1/media/"):
                public_url = self._issue_public_media(
                    owner_id=task_id, media_kind="video", position=0,
                    api_key_id=task["api_key_id"], project_name=task["project_name"],
                    model_alias=task["model_alias"], provider=route.provider, source_url=result_url,
                )
                if public_url:
                    result_url = public_url
                else:
                    result_url = None
                    metadata["platformMediaStatus"] = "unavailable"
            elif not result_url:
                metadata["platformMediaStatus"] = "unavailable"
            last_frame_url = metadata.get("last_frame_url")
            if isinstance(last_frame_url, str) and last_frame_url and not last_frame_url.startswith("/v1/media/"):
                public_frame_url = self._issue_public_media(
                    owner_id=task_id, media_kind="image", position=0,
                    api_key_id=task["api_key_id"], project_name=task["project_name"],
                    model_alias=task["model_alias"], provider=route.provider, source_url=last_frame_url,
                )
                if public_frame_url:
                    metadata["last_frame_url"] = public_frame_url
                else:
                    metadata.pop("last_frame_url", None)
                    metadata["platformMediaStatus"] = "unavailable"
        with self.database.connect() as connection:
            updated = connection.execute(
                """
                UPDATE inference_tasks SET status=?,progress=?,result_url=?,result_format=?,
                    error_code=?,error_message=?,provider_request_id=?,metadata_json=?,
                    completed_at=CASE WHEN ? IN ('succeeded','failed','canceled')
                        THEN COALESCE(completed_at,CURRENT_TIMESTAMP) ELSE completed_at END,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND status IN ('queued','running')
                """,
                (
                    status, progress, result_url, (metadata.get("output_format") or "mp4") if result_url else None,
                    error_code, str(error)[:500] if error else None, provider_id,
                    _json(metadata), status, task_id,
                ),
            )
            if updated.rowcount and status in {"canceled", "failed"}:
                self.credit.failed(connection, task_id)
            if updated.rowcount and status == "succeeded":
                # Commit the terminal status and its single usage row together.
                self._record_usage(
                    request_id=task_id, task_id=task_id, principal=principal, route=route,
                    status="succeeded", provider_request_id=provider_id, usage=usage,
                    video_seconds=seconds, shadow_measurement=platform_measurement,
                    operation="video", meter_policy_started_at=task.get("created_at"),
                    transaction=connection,
                )
        return self._video_public(self.get_local_task(principal, task_id))

    def usage(
        self,
        *,
        project_name: str | None,
        key_id: str | None,
        model: str | None,
        provider: str | None,
        start: str | None,
        end: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_name:
            clauses.append("u.project_name=?")
            params.append(project_name)
        if key_id:
            clauses.append("u.api_key_id=?")
            params.append(key_id)
        if model:
            clauses.append("u.model_alias=?")
            params.append(model)
        if provider:
            clauses.append("c.provider=?")
            params.append(provider)
        if start:
            clauses.append("u.created_at>=?")
            params.append(start)
        if end:
            clauses.append("u.created_at<?")
            params.append(end)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT u.*,c.provider,c.name AS channel_name,p.status AS platform_status,"
                "p.metrics_json AS platform_metrics_json,p.meter_version AS platform_meter_version,"
                "p.tokenizer_version AS platform_tokenizer_version,p.measurement_method AS platform_method,"
                "p.pending_reason AS platform_pending_reason FROM inference_usage u "
                "JOIN provider_channels c ON c.id=u.channel_id "
                "LEFT JOIN platform_usage_measurements p ON p.usage_id=u.id" + where +
                " ORDER BY u.created_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [
            {
                "id": row["id"], "requestId": row["request_id"], "taskId": row["task_id"],
                "projectName": row["project_name"], "apiKeyId": row["api_key_id"],
                "model": row["model_alias"], "provider": row["provider"],
                "channelName": row["channel_name"], "status": row["status"],
                "inputTokens": row["input_tokens"], "outputTokens": row["output_tokens"],
                "totalTokens": row["total_tokens"], "generatedImages": row["generated_images"],
                "knownTokens": token_summary(row["input_tokens"], row["output_tokens"], row["total_tokens"])[0],
                "tokenUsageComplete": token_summary(row["input_tokens"], row["output_tokens"], row["total_tokens"])[1],
                "videoSeconds": row["video_seconds"], "inputCharacters": row["input_characters"],
                "audioSeconds": row["audio_seconds"], "createdAt": row["created_at"],
                "platformMeasurement": ({
                    "status": row["platform_status"], "metrics": _loaded(row["platform_metrics_json"], {}),
                    "meterVersion": row["platform_meter_version"], "tokenizerVersion": row["platform_tokenizer_version"],
                    "method": row["platform_method"], "pendingReason": row["platform_pending_reason"],
                } if row["platform_status"] is not None else None),
            }
            for row in rows
        ]

    def tasks(self, *, project_name: str | None, key_id: str | None, model: str | None, limit: int) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_name:
            clauses.append("project_name=?")
            params.append(project_name)
        if key_id:
            clauses.append("api_key_id=?")
            params.append(key_id)
        if model:
            clauses.append("model_alias=?")
            params.append(model)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM inference_tasks" + where + " ORDER BY created_at DESC LIMIT ?", params
            ).fetchall()
        return [self._video_public(dict(row)) if row["operation"] == "video" else self._transcription_public(dict(row)) if row["operation"] == "transcription" else {
            "id": row["id"], "object": "image", "model": row["model_alias"],
            "status": row["status"], "created_at": row["created_at"],
        } if not row["operation"].startswith("vega_") else {
            "id": row["id"], "object": "vega_resource", "model": row["model_alias"],
            "operation": row["operation"], "status": row["status"], "created_at": row["created_at"],
        } for row in rows]
