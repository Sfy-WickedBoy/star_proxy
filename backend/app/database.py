import hashlib
import threading
import time
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager, nullcontext
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterator

from . import ark_coze, deepseek_flash
from .relay_metrics import RelayMetrics
from .token_usage import COMPLETE_TOKENS_SQL, KNOWN_TOKENS_SQL

from . import linkcredit
from .modeltop import MODELTOP_MODEL_CATALOG, MODELTOP_RATES, MODELTOP_RATE_VERSION, MODELTOP_RATE_EFFECTIVE_MONTH, MODELTOP_RETIRED_VIDEO_ALIASES
from .vega import VEGA_MODEL_CATALOG, VEGA_RATES, VEGA_VERSION
from .vega_image import MODEL_CATALOG as VEGA_IMAGE_CATALOG, RATES as VEGA_IMAGE_RATES
from .vega_vl import MODEL_CATALOG as VEGA_VL_CATALOG, RATES as VEGA_VL_RATES
from .errors import ApiError
from . import ark_audio, seedream
from .maxmodel_catalog import MAXMODEL_MODEL_CATALOG

from .official_rates import (
    SEEDREAM_DECEMBER_RATES,
    BYTEPLUS_RATE_EFFECTIVE_MONTH,
    BYTEPLUS_RATE_VERSION,
    COZE_RATE_VERSION,
    COZE_RATES,
    OFFICIAL_BYTEPLUS_RATES,
    SEEDANCE_DECEMBER_RATES,
    seedance_rate_version,
    VOLCENGINE_RATE_EFFECTIVE_MONTH,
    VOLCENGINE_RATE_VERSION,
    VOLCENGINE_SEPTEMBER_RATES,
)


SEEDREAM_MAX_INPUT_IMAGE_BYTES = 10 * 1024 * 1024

ARK_SEEDANCE_VIDEO_CAPABILITIES = {
    "text": True, "image": True, "video": True, "audio": True, "generateAudio": True,
    "durationMin": 4, "durationMax": 30, "smartDuration": True, "maxN": 1,
    "cameraFixed": False, "seed": False, "serviceTiers": ["default"],
    "audioOnly": True, "returnLastFrame": True, "outputFormats": ["mp4", "mov"],
    "omniReferenceTaskTypes": ["auto", "reference", "edit", "extend"],
    "referenceClipMinSeconds": 2, "referenceTotalMaxSeconds": 30, "editSourceMinSeconds": 4,
    "billingMetric": "output_tokens", "billingUnit": 1_000_000,
}

BYTEPLUS_SEEDANCE_CAPABILITIES = {
    "text": True, "image": True, "video": True, "audio": True,
    "generateAudio": True, "durationMin": 4, "durationMax": 15,
    "smartDuration": True, "resolutions": ["480p", "720p"],
    "maxContent": 20, "maxN": 1, "cameraFixed": False, "seed": False,
    "serviceTiers": ["default"], "maxImages": 9, "maxVideos": 3,
    "maxAudios": 3, "audioOnly": False, "returnLastFrame": True,
    "outputFormats": ["mp4"],
    "billingMetric": "output_tokens", "billingUnit": 1000000,
}
BYTEPLUS_SEEDREAM_CAPABILITIES = {
    "generations": True, "imageInput": True, "maxInputImages": 10,
    "maxInputImageBytes": 30 * 1024 * 1024, "maxN": 1, "outputFormat": True,
    "sizes": ["1K", "1.5K", "2K"], "defaultSize": "2K",
    "minPixels": 921600, "maxPixels": 4624220,
}


BUILTIN_MODEL_CATALOG = (
    *deepseek_flash.MODELS,
    ("deepseek-v4-pro", "DeepSeek V4 Pro", "volcengine_ark", "text", "openai_text", "deepseek-v4-pro-ga-260813", {"chat": True, "responses": True, "stream": True}),
    ("glm-5.2", "GLM 5.2", "volcengine_ark", "text", "openai_text", "glm-5-2-260617", {"chat": True, "responses": True, "stream": True}),
    (seedream.V55, "Doubao Seedream 5.5", "volcengine_ark", "image", "openai_image", "doubao-seedream-5-5-261028",
     {**BYTEPLUS_SEEDREAM_CAPABILITIES, "maxInputImageBytes": SEEDREAM_MAX_INPUT_IMAGE_BYTES,
      "maxPixels": 8294400, "optimizePromptModes": ["standard"], "maxLayerImages": 100, "textRecognition": True}),
    (seedream.FLASH, "Doubao Seedream 5.0 Flash", "volcengine_ark", "image", "openai_image", "doubao-seedream-5-0-flash-260915",
     {**BYTEPLUS_SEEDREAM_CAPABILITIES, "maxInputImageBytes": SEEDREAM_MAX_INPUT_IMAGE_BYTES,
      "optimizePromptModes": ["standard"], "maxLayerImages": 17}),
    ("doubao-seedream-5.0-pro", "Doubao Seedream 5.0 Pro", "volcengine_ark", "image", "openai_image", "doubao-seedream-5-0-pro-260628", {"outputFormat": True, "maxLayerImages": 17, "generations": True, "imageInput": True, "maxInputImages": 10, "maxInputImageBytes": SEEDREAM_MAX_INPUT_IMAGE_BYTES, "maxN": 1}),
    ("doubao-seedream-4.0", "Doubao Seedream 4.0", "volcengine_ark", "image", "openai_image", "doubao-seedream-4-0-260415", {"generations": True, "imageInput": True, "maxInputImages": 14, "maxTotalImages": 15, "sizes": ["1K", "2K", "4K"], "maxInputImageBytes": SEEDREAM_MAX_INPUT_IMAGE_BYTES, "sequentialImages": True, "maxN": 15}),
    ark_coze.MODEL,
    ("doubao-seed-2.1-pro", "Doubao Seed 2.1 Pro", "volcengine_ark", "text", "openai_text", "doubao-seed-2-1-pro-260628", {"chat": True, "responses": True, "stream": True, "imageInput": True, "vision": True}),
    ("doubao-seed-2.1-turbo", "Doubao Seed 2.1 Turbo", "volcengine_ark", "text", "openai_text", "doubao-seed-2-1-turbo-260628", {"chat": True, "responses": True, "stream": True, "imageInput": True, "vision": True}),
    ("doubao-seed-2.0-pro", "Doubao Seed 2.0 Pro", "volcengine_ark", "text", "openai_text", "doubao-seed-2-0-pro-260215", {"chat": True, "responses": True, "stream": True, "imageInput": True, "vision": True}),
    ("doubao-seed-2.0-lite", "Doubao Seed 2.0 Lite", "volcengine_ark", "text", "openai_text", "doubao-seed-2-0-lite-260428", {"chat": True, "responses": True, "stream": True, "imageInput": True, "vision": True}),
    ("doubao-seed-2.0-mini", "Doubao Seed 2.0 Mini", "volcengine_ark", "text", "openai_text", "doubao-seed-2-0-mini-260428", {"chat": True, "responses": True, "stream": True, "imageInput": True, "vision": True}),
    ("doubao-seed-evolving", "Doubao Seed Evolving", "volcengine_ark", "text", "openai_text", "doubao-seed-evolving", {"chat": True, "responses": True, "stream": True, "imageInput": True, "vision": True}),
    ("doubao-seed-character", "Doubao Seed Character", "volcengine_ark", "text", "openai_text", "doubao-seed-character-260628", {"chat": True, "responses": True, "stream": True}),
    ("doubao-seed-translation", "Doubao Seed Translation", "volcengine_ark", "text", "openai_text", "doubao-seed-translation-250915", {"chat": False, "responses": True, "stream": False, "translation": True}),
    ("doubao-seedance-2.6", "Doubao Seedance 2.6", "volcengine_ark", "video", "async_video",
     "doubao-seedance-2-6-261215", {**ARK_SEEDANCE_VIDEO_CAPABILITIES, "resolutions": ["720p", "1080p", "4k"],
                                   "maxImages": 30, "maxVideos": 10, "maxAudios": 10, "maxContent": 51}),
    ("doubao-seedance-2.6-flash", "Doubao Seedance 2.6 Flash", "volcengine_ark", "video", "async_video",
     "doubao-seedance-2-6-flash-261215", {**ARK_SEEDANCE_VIDEO_CAPABILITIES, "resolutions": ["480p", "720p", "1080p"],
                                         "maxImages": 10, "maxVideos": 5, "maxAudios": 5, "maxContent": 21}),
    ("doubao-seedance-2.5-flash", "Doubao Seedance 2.5 Flash", "volcengine_ark", "video", "async_video",
     "doubao-seedance-2-5-flash-261115", {**ARK_SEEDANCE_VIDEO_CAPABILITIES, "resolutions": ["480p", "720p"],
                                         "maxImages": 10, "maxVideos": 5, "maxAudios": 5, "maxContent": 21}),
    ("doubao-seedance-2.5", "Doubao Seedance 2.5", "volcengine_ark", "video", "async_video", "doubao-seedance-2-5-260628", {"text": True, "image": True, "video": True, "audio": True, "generateAudio": True, "durationMin": 4, "durationMax": 30, "smartDuration": True, "resolutions": ["480p", "720p", "1080p"], "maxContent": 50, "maxN": 1, "draft": True, "draftToFinal": True, "draftResolution": "480p", "draftFinalResolution": "1080p", "draftTaskTtlSeconds": 604800, "outputFormats": ["mp4", "mov"]}),
    ("doubao-seedance-2.0", "Doubao Seedance 2.0", "volcengine_ark", "video", "async_video", "doubao-seedance-2-0-260128", {"text": True, "image": True, "video": True, "audio": True, "generateAudio": True, "durationMin": 4, "durationMax": 15, "smartDuration": True, "resolutions": ["480p", "720p", "1080p"], "maxContent": 20, "maxN": 1}),
    ("doubao-seedance-2.0-fast", "Doubao Seedance 2.0 Fast", "volcengine_ark", "video", "async_video", "doubao-seedance-2-0-fast-260128", {"text": True, "image": True, "video": True, "audio": True, "generateAudio": True, "durationMin": 4, "durationMax": 15, "smartDuration": True, "resolutions": ["480p", "720p"], "maxContent": 20, "maxN": 1}),
    ("doubao-seedance-2.0-mini", "Doubao Seedance 2.0 Mini", "volcengine_ark", "video", "async_video", "doubao-seedance-2-0-mini-260615", {"text": True, "image": True, "video": True, "audio": True, "generateAudio": True, "durationMin": 4, "durationMax": 15, "smartDuration": True, "resolutions": ["480p", "720p"], "maxContent": 20, "maxN": 1}),
    ("dreamina-seedance-2.5", "Dreamina Seedance 2.5", "byteplus_modelark", "video", "async_video", "dreamina-seedance-2-5-260628", {**BYTEPLUS_SEEDANCE_CAPABILITIES, "durationMax": 30, "resolutions": ["480p", "720p", "1080p", "4k"], "maxContent": 50, "maxImages": 30, "maxVideos": 10, "maxAudios": 10, "audioOnly": True, "returnLastFrame": True, "outputFormats": ["mp4", "mov"]}),
    ("dreamina-seedance-2.0", "Dreamina Seedance 2.0", "byteplus_modelark", "video", "async_video", "dreamina-seedance-2-0-260128", {**BYTEPLUS_SEEDANCE_CAPABILITIES, "resolutions": ["480p", "720p", "1080p", "4k"]}),
    ("dreamina-seedance-2.0-fast", "Dreamina Seedance 2.0 Fast", "byteplus_modelark", "video", "async_video", "dreamina-seedance-2-0-fast-260128", {**BYTEPLUS_SEEDANCE_CAPABILITIES}),
    ("dreamina-seedance-2.0-mini", "Dreamina Seedance 2.0 Mini", "byteplus_modelark", "video", "async_video", "dreamina-seedance-2-0-mini-260615", {**BYTEPLUS_SEEDANCE_CAPABILITIES}),
    ("dola-seedream-5.0-pro", "Dola Seedream 5.0 Pro", "byteplus_modelark", "image", "openai_image", "dola-seedream-5-0-pro-260628", {**BYTEPLUS_SEEDREAM_CAPABILITIES, "optimizePromptModes": ["standard", "fast"], "billingPixelThreshold": 2610000}),
    ("dola-seedream-5.0-flash", "Dola Seedream 5.0 Flash", "byteplus_modelark", "image", "openai_image", "dola-seedream-5-0-flash-260915", {**BYTEPLUS_SEEDREAM_CAPABILITIES, "optimizePromptModes": ["standard"]}),
    ("dola-seedream-5.0-lite", "Dola Seedream 5.0 Lite", "byteplus_modelark", "image", "openai_image", "seedream-5-0-lite-260128", {**BYTEPLUS_SEEDREAM_CAPABILITIES, "maxInputImages": 14, "sequentialImages": True, "maxN": 15, "sizes": ["2K", "3K", "4K"], "defaultSize": "2K", "minPixels": 3686400, "maxPixels": 16777216, "optimizePromptModes": ["standard"]}),
    ("wan3.0-video", "Wan 3.0 Video", "aliyun_bailian", "video", "async_video", "wan3.0-video", {"image": True, "maxN": 1}),
    ("minimax-h3", "MiniMax H3", "minimax", "video", "async_video", "MiniMax-H3", {"image": True, "maxN": 1}),
    ("doubao-embedding-vision", "Doubao Embedding Vision", "volcengine_ark", "embedding", "ark_embedding", "doubao-embedding-vision-251215", {"embeddings": True, "multimodal": True, "inputTypes": ["text", "image", "video"], "dimensions": [1024, 2048], "billingMetric": "input_tokens", "billingUnit": 1000000}),
    ("doubao-seed-tts-2.0", "Doubao Seed TTS 2.0", "volcengine_speech", "audio", "speech_tts", "seed-tts-2.0", {"speech": True, "formats": ["mp3", "pcm", "ogg_opus"], "billingMetric": "characters", "billingUnit": 10000}),
    ("doubao-seedasr-2.0", "Doubao Seed ASR 2.0", "volcengine_speech", "audio", "speech_asr", "volc.seedasr.auc", {"transcriptions": True, "async": True, "billingMetric": "audio_second", "billingUnit": 3600}),
    (ark_audio.ALIAS, "Doubao Seed Audio 1.5", "volcengine_ark", "audio", "speech_audio_generation",
     ark_audio.MODEL, ark_audio.CAPABILITIES),
    ("doubao-seed-audio-1.0", "Doubao Seed Audio 1.0", "volcengine_speech", "audio", "speech_audio_generation", "seed-audio-1.0", {"audioGenerations": True, "maxDuration": 120, "billingMetric": "audio_second", "billingUnit": 60}),
)


BUILTIN_MODEL_CATALOG += tuple(row for row in MODELTOP_MODEL_CATALOG if row[0] not in {item[0] for item in BUILTIN_MODEL_CATALOG})
BUILTIN_MODEL_CATALOG += VEGA_MODEL_CATALOG
BUILTIN_MODEL_CATALOG += VEGA_IMAGE_CATALOG + VEGA_VL_CATALOG
_existing_model_aliases = {item[0] for item in BUILTIN_MODEL_CATALOG}
_MAXMODEL_ONLY_MODEL_ALIASES = {
    row[0] for row in MAXMODEL_MODEL_CATALOG if row[0] not in _existing_model_aliases
}
BUILTIN_MODEL_CATALOG += tuple(
    row for row in MAXMODEL_MODEL_CATALOG if row[0] not in _existing_model_aliases
)
BUILTIN_MODEL_CATALOG += tuple(
    (alias, alias, "linkcredit", "text", "openai_text", engine, linkcredit.CAPABILITIES)
    for alias, engine in linkcredit.ENGINES.items()
    if alias not in {row[0] for row in BUILTIN_MODEL_CATALOG}
)


# Ark batch 10. No equivalent version exists for these public models.
# Keep any pre-prefix history under the actual alias that was billed.
ARK_RETIRED_ALIASES = frozenset({
    "doubao-seedream-5.0-lite", "doubao-seedream-5.0", "doubao-seedream-4.5",
    "doubao-seedance-1.0-pro", "doubao-seedance-1.0-pro-fast", "doubao-seed-2.0-code",
    "seedream-5.0-lite", "seedream-5.0", "seedream-4.5",
    "seedance-1.0-pro", "seedance-1.0-pro-fast",
})


BUILTIN_MODEL_ALIAS_MIGRATIONS = (
    ("seedream-5.0-pro", "doubao-seedream-5.0-pro"),
    ("seedream-4.0", "doubao-seedream-4.0"),
    ("seedance-2.5", "doubao-seedance-2.5"),
    ("seedance-2.0", "doubao-seedance-2.0"),
    ("seedance-2.0-fast", "doubao-seedance-2.0-fast"),
    ("seedance-2.0-mini", "doubao-seedance-2.0-mini"),
    ("glm-5.3", "glm-5.2"),
    ("wan3.0", "wan3.0-video"),
    ("seed-audio-1.0", "doubao-seed-audio-1.0"),
    ("image2.0", "gpt-image-2"),
)


# These entries are retained so existing bindings and usage remain readable, but
# they are not advertised until a directly callable Ark serverless ID is available.
BUILTIN_DISABLED_MODEL_ALIASES = frozenset({
    "seedance-1.0-lite-t2v",
    "seedance-1.0-lite-i2v",
    "seedance-1.5-pro",
    "seedream-3.0-t2i",
    "seededit-3.0-i2i",
    "doubao-seed-1.8",
    "doubao-seed-1.6-vision",
    "vega-1.0-pro",
    "vega-1.0-pro-fast",
    "vega-1.0-pro-mini",
    "vega-1.5-pro",
    "wand-vega-vl-1.0-lite",
    "wand-vega-vl-1.0-flash",
    "wand-vega-vl-1.0-pro",
    # Legacy ModelTop video-only filter-off aliases are retained for history,
    # but are no longer advertised or routable.
    "dreamina-seedance-2.5-filter-off",
    "dreamina-seedance-2.0-filter-off",
    "dreamina-seedance-2.0-fast-filter-off",
    "dreamina-seedance-2.0-mini-filter-off",
})


# These aliases were briefly added during local discovery, but Ark cannot serve
# them through the supported inference endpoints. Remove them rather than leaving
# unusable placeholders in upgraded databases.
BUILTIN_REMOVED_MODEL_ALIASES = frozenset({
    "doubao-seed-code",
    "qwen3-32b",
    "qwen3-14b",
    "qwen3-8b",
    "qwen3-0.6b",
})


SCHEMA = """
CREATE TABLE IF NOT EXISTS toc_accounts (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    email_normalized TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_email'
        CHECK(status IN ('pending_email','active','disabled')),
    email_verified_at TEXT,
    disabled_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS toc_phone_key_check (
    id INTEGER PRIMARY KEY CHECK(id=1),
    fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS toc_phone_identities (
    account_id TEXT PRIMARY KEY REFERENCES toc_accounts(id) ON DELETE CASCADE,
    phone_hash TEXT NOT NULL UNIQUE,
    masked_number TEXT NOT NULL,
    verified_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS toc_username_identities (
    account_id TEXT PRIMARY KEY REFERENCES toc_accounts(id) ON DELETE CASCADE,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS toc_username_recovery (
    account_id TEXT PRIMARY KEY REFERENCES toc_username_identities(account_id) ON DELETE CASCADE,
    code_digest TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS toc_wechat_identities (
    account_id TEXT PRIMARY KEY REFERENCES toc_accounts(id) ON DELETE CASCADE,
    unionid_digest TEXT UNIQUE,
    key_fingerprint TEXT NOT NULL,
    verified_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS toc_wechat_openids (
    openid_digest TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES toc_wechat_identities(account_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS toc_login_settings (
    method TEXT PRIMARY KEY CHECK(method IN ('username','email','phone','wechat')),
    version INTEGER NOT NULL,
    config_ciphertext TEXT NOT NULL
);
-- A username grants a login identity, never a verified email or phone.
CREATE VIEW IF NOT EXISTS toc_account_profiles AS
    SELECT a.id,a.email,a.status,a.created_at,a.disabled_at,a.email_verified_at,
           p.masked_number,u.username,w.verified_at AS wechat_verified_at,
           COALESCE(a.email_verified_at,p.verified_at,u.created_at,w.verified_at) AS identity_at
      FROM toc_accounts a
      LEFT JOIN toc_phone_identities p ON p.account_id=a.id
      LEFT JOIN toc_username_identities u ON u.account_id=a.id
      LEFT JOIN toc_wechat_identities w ON w.account_id=a.id;
CREATE TABLE IF NOT EXISTS toc_auth_requests (
    bucket TEXT NOT NULL,
    issued_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_toc_auth_bucket ON toc_auth_requests(bucket,issued_at);
CREATE INDEX IF NOT EXISTS idx_toc_auth_time ON toc_auth_requests(issued_at);
CREATE TABLE IF NOT EXISTS toc_sms_challenges (
    id TEXT PRIMARY KEY,
    phone_hash TEXT NOT NULL,
    client_hash TEXT NOT NULL,
    account_id TEXT REFERENCES toc_accounts(id) ON DELETE CASCADE,
    code_digest TEXT,
    issued_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts >= 0),
    sent INTEGER NOT NULL DEFAULT 0 CHECK(sent IN (0,1))
);
CREATE INDEX IF NOT EXISTS idx_sms_phone_time ON toc_sms_challenges(phone_hash,issued_at DESC);
CREATE INDEX IF NOT EXISTS idx_sms_client_time ON toc_sms_challenges(client_hash,issued_at DESC);
CREATE INDEX IF NOT EXISTS idx_sms_time ON toc_sms_challenges(issued_at);
CREATE TABLE IF NOT EXISTS toc_security_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL REFERENCES toc_accounts(id) ON DELETE CASCADE,
    action TEXT NOT NULL,
    key_id TEXT,
    source_ip TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_toc_security_account ON toc_security_events(account_id,id DESC);
CREATE TABLE IF NOT EXISTS toc_sessions (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    csrf_token_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    idle_expires_at TEXT NOT NULL,
    absolute_expires_at TEXT NOT NULL,
    revoked_at TEXT,
    FOREIGN KEY(account_id) REFERENCES toc_accounts(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_toc_sessions_account_expiry
    ON toc_sessions(account_id, revoked_at, idle_expires_at, absolute_expires_at);
CREATE TABLE IF NOT EXISTS toc_wechat_states (
    state_hash TEXT PRIMARY KEY,
    browser_hash TEXT NOT NULL,
    ticket_hash TEXT UNIQUE,
    binding_session TEXT REFERENCES toc_sessions(id) ON DELETE CASCADE,
    issued_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_toc_wechat_issued ON toc_wechat_states(issued_at);
CREATE TABLE IF NOT EXISTS toc_email_tokens (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('verify_email','reset_password')),
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    consumed_at TEXT,
    issued_at INTEGER NOT NULL DEFAULT 0,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count >= 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(account_id) REFERENCES toc_accounts(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_toc_email_tokens_account_purpose
    ON toc_email_tokens(account_id, purpose, created_at DESC);
CREATE TABLE IF NOT EXISTS toc_auth_login_limits (
    identifier_hash TEXT PRIMARY KEY,
    failed_attempts INTEGER NOT NULL DEFAULT 0 CHECK(failed_attempts >= 0),
    window_started_at INTEGER NOT NULL,
    locked_until INTEGER,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS volcengine_credentials (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    user_name TEXT NOT NULL,
    upstream_name TEXT NOT NULL,
    active_ref TEXT,
    pending_ref TEXT,
    revision INTEGER NOT NULL DEFAULT 1,
    version INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
    checked_at TEXT,
    check_error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(account_id, user_id),
    UNIQUE(account_id, upstream_name COLLATE NOCASE),
    CHECK(enabled=0 OR active_ref IS NOT NULL),
    CHECK(active_ref IS NOT NULL OR pending_ref IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS projects (
    name TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    ark_video_safety_required INTEGER NOT NULL DEFAULT 0 CHECK(ark_video_safety_required IN (0,1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS customer_onboardings (
    id TEXT PRIMARY KEY,
    project_name TEXT NOT NULL COLLATE NOCASE,
    credential_ref TEXT NOT NULL,
    iam_credential_id TEXT,
    spec_json TEXT NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('project','channel','issue','complete','cancelled')),
    linked_project TEXT UNIQUE REFERENCES projects(name) ON DELETE SET NULL,
    channel_id TEXT,
    issued_key_id TEXT UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_onboarding_open_project ON customer_onboardings(project_name)
    WHERE stage!='cancelled' AND (stage='project' OR linked_project IS NOT NULL);
CREATE TABLE IF NOT EXISTS customer_onboarding_txt (
    order_id TEXT PRIMARY KEY REFERENCES customer_onboardings(id) ON DELETE CASCADE,
    source_ciphertext TEXT NOT NULL,
    iam_ciphertext TEXT,
    ark_ciphertext TEXT
);
CREATE TABLE IF NOT EXISTS api_keys (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    key_prefix TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    bound_ip TEXT,
    project_name TEXT NOT NULL,
    toc_account_id TEXT,
    customer_ref TEXT,
    generation INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_used_at TEXT,
    deleted_at TEXT,
    FOREIGN KEY(project_name) REFERENCES projects(name),
    FOREIGN KEY(toc_account_id) REFERENCES toc_accounts(id) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS api_key_access (
    key_id TEXT PRIMARY KEY REFERENCES api_keys(id) ON DELETE CASCADE,
    operator_networks TEXT NOT NULL DEFAULT '',
    operator_expiry INTEGER,
    owner_networks TEXT NOT NULL DEFAULT '',
    owner_expiry INTEGER,
    revision INTEGER NOT NULL DEFAULT 0 CHECK(revision >= 0)
);
CREATE TABLE IF NOT EXISTS ark_video_ip_labels (
    key_id TEXT NOT NULL REFERENCES api_keys(id) ON DELETE CASCADE,
    source_ip TEXT NOT NULL,
    label TEXT NOT NULL,
    PRIMARY KEY(key_id,source_ip)
);
-- Email is an invitation. Access also requires a verified customer session.
-- Never derive a grant from a customer reference or a matching project name.
CREATE TABLE IF NOT EXISTS enterprise_workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email_normalized TEXT NOT NULL UNIQUE,
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    revision INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS enterprise_video_requests (
    id TEXT PRIMARY KEY,
    enterprise_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    company TEXT NOT NULL,
    registration TEXT NOT NULL,
    contact TEXT NOT NULL,
    phone TEXT NOT NULL,
    purpose TEXT NOT NULL,
    applicant TEXT NOT NULL,
    commitment TEXT NOT NULL,
    signed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','revoked')),
    reviewer TEXT,
    reviewed_at TEXT,
    permission_ref TEXT,
    expires INTEGER
);
CREATE INDEX IF NOT EXISTS enterprise_video_scope
    ON enterprise_video_requests(enterprise_id,project_name,status);
CREATE UNIQUE INDEX IF NOT EXISTS enterprise_video_pending
    ON enterprise_video_requests(enterprise_id,project_name) WHERE status='pending';

CREATE TABLE IF NOT EXISTS enterprise_projects (
    enterprise_id TEXT NOT NULL REFERENCES enterprise_workspaces(id) ON DELETE CASCADE,
    project_name TEXT NOT NULL REFERENCES projects(name) ON DELETE CASCADE,
    full_project INTEGER NOT NULL CHECK(full_project IN (0,1)),
    PRIMARY KEY(enterprise_id,project_name)
);
CREATE TABLE IF NOT EXISTS enterprise_member_accounts (
    account_id TEXT PRIMARY KEY REFERENCES toc_accounts(id) ON DELETE CASCADE,
    enterprise_id TEXT NOT NULL REFERENCES enterprise_workspaces(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS enterprise_member_projects (
    email_normalized TEXT NOT NULL,
    enterprise_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    PRIMARY KEY(email_normalized,project_name),
    FOREIGN KEY(enterprise_id,project_name)
        REFERENCES enterprise_projects(enterprise_id,project_name) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_enterprise_member_projects_scope ON enterprise_member_projects(enterprise_id,project_name);
CREATE TABLE IF NOT EXISTS enterprise_key_grants (
    key_id TEXT PRIMARY KEY REFERENCES api_keys(id) ON DELETE CASCADE,
    enterprise_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    FOREIGN KEY(enterprise_id,project_name)
        REFERENCES enterprise_projects(enterprise_id,project_name) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_enterprise_grants_project ON enterprise_key_grants(enterprise_id,project_name);
-- A connection delegates a particular generation of a Key. It never owns
-- inference, quota or billing rows. Deleting the Key removes its delegation.
CREATE TABLE IF NOT EXISTS mcp_clients (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, redirects TEXT NOT NULL,
    scopes TEXT NOT NULL, allow_refresh INTEGER NOT NULL, created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS mcp_client_registration ON mcp_clients(created);
CREATE TABLE IF NOT EXISTS mcp_consents (
    id TEXT PRIMARY KEY, browser_hash TEXT NOT NULL, client_id TEXT NOT NULL REFERENCES mcp_clients(id),
    redirect TEXT NOT NULL, challenge TEXT NOT NULL, resource TEXT NOT NULL,
    scopes TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS mcp_pending_expiry ON mcp_consents(expires);
CREATE TABLE IF NOT EXISTS mcp_connections (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES toc_accounts(id) ON DELETE CASCADE,
    key_id TEXT NOT NULL REFERENCES api_keys(id) ON DELETE CASCADE,
    generation INTEGER NOT NULL, project TEXT NOT NULL, customer_ref TEXT,
    enterprise_id TEXT, enterprise_revision INTEGER,
    scopes TEXT NOT NULL, resource TEXT NOT NULL,
    created INTEGER NOT NULL, expires INTEGER NOT NULL, revoked INTEGER,
    secret_hash TEXT UNIQUE, client_id TEXT REFERENCES mcp_clients(id),
    code_hash TEXT UNIQUE, redirect TEXT, challenge TEXT, code_used INTEGER,
    CHECK ((secret_hash IS NOT NULL) != (client_id IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS mcp_owner ON mcp_connections(account_id, created);
CREATE INDEX IF NOT EXISTS mcp_key ON mcp_connections(key_id);
CREATE TRIGGER IF NOT EXISTS mcp_disable_key AFTER UPDATE OF status ON api_keys
WHEN NEW.status!='active'
BEGIN
    UPDATE mcp_connections SET revoked=unixepoch() WHERE key_id=NEW.id AND revoked IS NULL;
END;
CREATE TRIGGER IF NOT EXISTS mcp_disable_account AFTER UPDATE OF status ON toc_accounts
WHEN NEW.status!='active'
BEGIN
    UPDATE mcp_connections SET revoked=unixepoch() WHERE account_id=NEW.id AND revoked IS NULL;
END;
CREATE TRIGGER IF NOT EXISTS mcp_remove_grant AFTER DELETE ON enterprise_key_grants
BEGIN
    UPDATE mcp_connections SET revoked=unixepoch()
        WHERE key_id=OLD.key_id AND enterprise_id=OLD.enterprise_id AND revoked IS NULL;
END;
CREATE TABLE IF NOT EXISTS mcp_tokens (
    access_hash TEXT PRIMARY KEY, refresh_hash TEXT UNIQUE,
    connection_id TEXT NOT NULL REFERENCES mcp_connections(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL, rotated INTEGER
);
CREATE INDEX IF NOT EXISTS mcp_family ON mcp_tokens(connection_id);
CREATE TABLE IF NOT EXISTS mcp_exports (
    token_hash TEXT PRIMARY KEY, connection_id TEXT NOT NULL REFERENCES mcp_connections(id) ON DELETE CASCADE,
    month TEXT NOT NULL, expires INTEGER NOT NULL, downloaded INTEGER
);
CREATE INDEX IF NOT EXISTS mcp_export_expiry ON mcp_exports(expires);
CREATE INDEX IF NOT EXISTS mcp_export_owner ON mcp_exports(connection_id);
CREATE TABLE IF NOT EXISTS mcp_quotes (
    id TEXT PRIMARY KEY, connection_id TEXT NOT NULL REFERENCES mcp_connections(id) ON DELETE CASCADE,
    operation TEXT NOT NULL, payload_hash TEXT NOT NULL, price_hash TEXT NOT NULL,
    expires INTEGER NOT NULL, submitted INTEGER
);
CREATE INDEX IF NOT EXISTS mcp_quote_expiry ON mcp_quotes(expires);
CREATE INDEX IF NOT EXISTS mcp_quote_owner ON mcp_quotes(connection_id);
CREATE TABLE IF NOT EXISTS mcp_assistant_memory (
    connection_id TEXT PRIMARY KEY REFERENCES mcp_connections(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL DEFAULT 0,
    history TEXT NOT NULL DEFAULT '[]', summary TEXT NOT NULL DEFAULT '{}',
    preference TEXT NOT NULL DEFAULT '', handoff TEXT, handoff_expires INTEGER,
    pass_hash TEXT, pass_remaining INTEGER NOT NULL DEFAULT 0, pass_expires INTEGER,
    active_request TEXT, active_until INTEGER,
    updated INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE TRIGGER IF NOT EXISTS mcp_forget_assistant AFTER UPDATE OF revoked,scopes ON mcp_connections
WHEN NEW.revoked IS NOT NULL OR instr(' ' || NEW.scopes || ' ', ' generate ')=0
BEGIN
    DELETE FROM mcp_assistant_memory WHERE connection_id=NEW.id;
END;
-- Independent from connection cleanup, so a new connection cannot reset today's allowance.
CREATE TABLE IF NOT EXISTS mcp_assistant_turns (
    request_id TEXT PRIMARY KEY, owner_hash TEXT NOT NULL, day INTEGER NOT NULL,
    turn_hash TEXT NOT NULL UNIQUE, sponsored INTEGER NOT NULL CHECK(sponsored IN (0,1)),
    created INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS mcp_assistant_owner_day ON mcp_assistant_turns(owner_hash,day);
CREATE INDEX IF NOT EXISTS mcp_assistant_day ON mcp_assistant_turns(day);
-- Application sign-ins are scoped even when the mailbox has other permissions.
CREATE TABLE IF NOT EXISTS toc_application_sessions (
    session_id TEXT PRIMARY KEY REFERENCES toc_sessions(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS key_requests (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES toc_accounts(id) ON DELETE RESTRICT,
    nonce TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('personal_key','enterprise_first','enterprise_key','credit')),
    scope TEXT NOT NULL DEFAULT '',
    enterprise_id TEXT,
    company TEXT,
    project_name TEXT,
    name TEXT NOT NULL,
    purpose TEXT NOT NULL,
    networks TEXT NOT NULL DEFAULT '',
    days INTEGER CHECK(days BETWEEN 1 AND 365),
    amount_micros INTEGER CHECK(amount_micros>0),
    status TEXT NOT NULL CHECK(status IN ('pending','preparing','needs_info','approved','issued',
        'granted','withdrawn','rejected','expired','invalidated')),
    revision INTEGER NOT NULL DEFAULT 1,
    message TEXT,
    reviewer_id TEXT,
    reviewed_at INTEGER,
    claim_deadline INTEGER,
    approved_days INTEGER CHECK(approved_days BETWEEN 1 AND 365),
    approved_qps INTEGER CHECK(approved_qps>0),
    approved_micros INTEGER CHECK(approved_micros>0),
    approved_scope TEXT,
    issued_key_id TEXT UNIQUE,
    unread INTEGER NOT NULL DEFAULT 0 CHECK(unread IN (0,1)),
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE(account_id,nonce,kind)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_key_requests_active ON key_requests(account_id,kind,scope)
    WHERE status IN ('pending','needs_info','preparing','approved');
CREATE UNIQUE INDEX IF NOT EXISTS idx_key_requests_first_project ON key_requests(project_name)
    WHERE kind='enterprise_first' AND status='approved';
CREATE INDEX IF NOT EXISTS idx_key_requests_queue ON key_requests(status,updated_at);
CREATE INDEX IF NOT EXISTS idx_key_requests_owner ON key_requests(account_id,updated_at);
CREATE TABLE IF NOT EXISTS key_request_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL REFERENCES key_requests(id),
    revision INTEGER NOT NULL,
    actor_type TEXT NOT NULL CHECK(actor_type IN ('customer','admin','system')),
    actor_id TEXT,
    status TEXT NOT NULL,
    message TEXT,
    created_at INTEGER NOT NULL,
    UNIQUE(request_id,revision)
);
CREATE TRIGGER IF NOT EXISTS record_request_closure
AFTER UPDATE OF status ON key_requests WHEN NEW.status IN ('invalidated','expired') AND NEW.status!=OLD.status
BEGIN
    INSERT INTO key_request_events(request_id,revision,actor_type,status,created_at)
        VALUES(NEW.id,NEW.revision,'system',NEW.status,NEW.updated_at);
END;
CREATE TRIGGER IF NOT EXISTS invalidate_changed_enterprise_requests
AFTER UPDATE OF enabled,email_normalized ON enterprise_workspaces
WHEN NEW.enabled=0 OR NEW.email_normalized!=OLD.email_normalized
BEGIN
    UPDATE key_requests SET status='invalidated',revision=revision+1,updated_at=unixepoch(),unread=1
      WHERE enterprise_id=OLD.id AND status IN ('pending','preparing','needs_info','approved');
    UPDATE key_requests SET status='invalidated',revision=revision+1,updated_at=unixepoch(),unread=1
      WHERE kind='enterprise_first' AND status IN ('pending','preparing','needs_info','approved')
        AND account_id IN (SELECT id FROM toc_accounts WHERE email_normalized=NEW.email_normalized);
END;
CREATE TRIGGER IF NOT EXISTS invalidate_invited_first_requests
AFTER INSERT ON enterprise_workspaces
BEGIN
    UPDATE key_requests SET status='invalidated',revision=revision+1,updated_at=unixepoch(),unread=1
      WHERE kind='enterprise_first' AND status IN ('pending','preparing','needs_info','approved')
        AND account_id IN (SELECT id FROM toc_accounts WHERE email_normalized=NEW.email_normalized);
END;
CREATE TRIGGER IF NOT EXISTS invalidate_disabled_account_requests
AFTER UPDATE OF status ON toc_accounts WHEN NEW.status='disabled'
BEGIN
    UPDATE key_requests SET status='invalidated',revision=revision+1,updated_at=unixepoch(),unread=1
      WHERE account_id=OLD.id AND status IN ('pending','preparing','needs_info','approved');
END;
CREATE TRIGGER IF NOT EXISTS invalidate_deleted_project_requests
AFTER DELETE ON projects
BEGIN
    UPDATE key_requests SET status='invalidated',revision=revision+1,updated_at=unixepoch(),unread=1
      WHERE project_name=OLD.name AND status IN ('pending','preparing','needs_info','approved');
END;
CREATE TABLE IF NOT EXISTS toc_wallet_accounts (
    account_id TEXT PRIMARY KEY,
    available_micro INTEGER NOT NULL DEFAULT 0 CHECK(available_micro >= 0),
    reserved_micro INTEGER NOT NULL DEFAULT 0 CHECK(reserved_micro >= 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(account_id) REFERENCES toc_accounts(id) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS toc_wallet_ledger (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    entry_type TEXT NOT NULL CHECK(entry_type IN ('grant','adjustment','reserve','release','charge')),
    amount_micro INTEGER NOT NULL CHECK(amount_micro >= 0),
    available_delta_micro INTEGER NOT NULL,
    reserved_delta_micro INTEGER NOT NULL,
    source_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    actor_admin_id TEXT,
    usage_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(account_id, source_type, source_id, entry_type),
    FOREIGN KEY(account_id) REFERENCES toc_accounts(id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_toc_wallet_ledger_account_created
    ON toc_wallet_ledger(account_id, created_at DESC, id);
CREATE TRIGGER IF NOT EXISTS toc_wallet_ledger_no_update
BEFORE UPDATE ON toc_wallet_ledger
BEGIN
    SELECT RAISE(ABORT, 'ToC wallet ledger is immutable');
END;
CREATE TRIGGER IF NOT EXISTS toc_wallet_ledger_no_delete
BEFORE DELETE ON toc_wallet_ledger
BEGIN
    SELECT RAISE(ABORT, 'ToC wallet ledger is immutable');
END;
CREATE TABLE IF NOT EXISTS toc_usage_reservations (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    api_key_id TEXT NOT NULL,
    source_request_id TEXT NOT NULL UNIQUE,
    idempotency_key TEXT,
    review_reason TEXT,
    model_alias TEXT NOT NULL,
    operation TEXT NOT NULL,
    pricing_snapshot_json TEXT NOT NULL,
    reserved_micro INTEGER NOT NULL CHECK(reserved_micro >= 0),
    actual_micro INTEGER CHECK(actual_micro IS NULL OR actual_micro >= 0),
    status TEXT NOT NULL DEFAULT 'reserved'
        CHECK(status IN ('reserved','settled','released','pending_review')),
    usage_id TEXT,
    provider_task_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    settled_at TEXT,
    FOREIGN KEY(account_id) REFERENCES toc_accounts(id) ON DELETE RESTRICT,
    FOREIGN KEY(api_key_id) REFERENCES api_keys(id) ON DELETE RESTRICT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_toc_reservations_key_idempotency
    ON toc_usage_reservations(account_id, api_key_id, operation, idempotency_key)
    WHERE idempotency_key IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_toc_reservations_usage
    ON toc_usage_reservations(usage_id) WHERE usage_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_toc_reservations_account_status
    ON toc_usage_reservations(account_id, status, created_at);
CREATE TABLE IF NOT EXISTS toc_wallet_freezes (
    account_id TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(account_id) REFERENCES toc_accounts(id) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS request_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    action TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    log_type TEXT NOT NULL DEFAULT 'upstream',
    request_id TEXT,
    method TEXT,
    path TEXT,
    route_template TEXT,
    model_alias TEXT,
    request_params_json TEXT NOT NULL DEFAULT '{}',
    response_summary_json TEXT NOT NULL DEFAULT '{}',
    success INTEGER,
    error_code TEXT,
    error_message TEXT,
    response_bytes INTEGER NOT NULL DEFAULT 0,
    source_ip TEXT,
    user_agent TEXT,
    is_model_call INTEGER NOT NULL DEFAULT 0,
    key_generation INTEGER,
    key_prefix TEXT,
    subject TEXT,
    single_turn INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- A durable consumer of request_logs. No credential, customer content or
-- individual IP is duplicated here. Buckets expire after the longest window.
CREATE TABLE IF NOT EXISTS key_risk_state (
    id INTEGER PRIMARY KEY CHECK (id=1),
    cursor INTEGER NOT NULL DEFAULT 0,
    last_event_at INTEGER,
    last_scan_at INTEGER,
    scanned_keys INTEGER NOT NULL DEFAULT 0,
    scanned_subjects INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO key_risk_state(id) VALUES(1);
CREATE TABLE IF NOT EXISTS key_risk_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    checked_at INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('scheduled','manual','live')),
    success INTEGER NOT NULL,
    scanned_keys INTEGER,
    scanned_subjects INTEGER,
    opened INTEGER,
    log_gaps INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_key_risk_checks_time ON key_risk_checks(checked_at);
-- Time-limited linkage for attempts with a superseded credential. Never used
-- for authentication. The marker is distinct from the live verifier.
CREATE TABLE IF NOT EXISTS key_risk_retired (
    marker BLOB PRIMARY KEY,
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    key_prefix TEXT NOT NULL,
    generation INTEGER NOT NULL,
    customer_ref TEXT,
    toc_account_id TEXT,
    expires_at TEXT NOT NULL
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_key_risk_retired_expiry ON key_risk_retired(expires_at);
CREATE TABLE IF NOT EXISTS key_risk_minutes (
    api_key_id TEXT NOT NULL,
    generation INTEGER NOT NULL,
    minute INTEGER NOT NULL,
    project_name TEXT NOT NULL,
    subject TEXT NOT NULL,
    key_prefix TEXT NOT NULL,
    accepted INTEGER NOT NULL,
    refused INTEGER NOT NULL,
    text_calls INTEGER NOT NULL,
    measured INTEGER NOT NULL,
    samples INTEGER NOT NULL,
    sample_tokens INTEGER NOT NULL,
    last_accepted INTEGER NOT NULL,
    last_refused INTEGER NOT NULL,
    last_text INTEGER NOT NULL,
    last_sample INTEGER NOT NULL,
    PRIMARY KEY (api_key_id, generation, minute)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_key_risk_minute ON key_risk_minutes(minute);
CREATE INDEX IF NOT EXISTS idx_key_risk_subject ON key_risk_minutes(project_name,subject,minute);
CREATE TABLE IF NOT EXISTS key_risk_networks (
    api_key_id TEXT NOT NULL,
    generation INTEGER NOT NULL,
    network TEXT NOT NULL,
    minute INTEGER NOT NULL,
    log_id INTEGER NOT NULL,
    PRIMARY KEY (api_key_id, generation, network)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_key_risk_network_minute ON key_risk_networks(minute);
CREATE TABLE IF NOT EXISTS key_risk_incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule TEXT NOT NULL,
    severity TEXT NOT NULL,
    scope TEXT NOT NULL,
    project_name TEXT NOT NULL,
    subject TEXT NOT NULL,
    api_key_id TEXT NOT NULL,
    generation INTEGER NOT NULL,
    key_prefix TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    last_log_id INTEGER NOT NULL,
    opened_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','resolved','dismissed','suspended')),
    closed_at INTEGER,
    closed_by TEXT,
    closed_reason TEXT,
    closed_through INTEGER,
    warned_through INTEGER,
    limited_at INTEGER,
    delivery TEXT NOT NULL DEFAULT 'off' CHECK(delivery IN ('off','pending','sent','failed','cancelled')),
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt INTEGER
);
CREATE INDEX IF NOT EXISTS idx_risk_account ON key_risk_incidents(project_name,subject) WHERE status='open';
CREATE UNIQUE INDEX IF NOT EXISTS idx_key_risk_open ON key_risk_incidents(rule,project_name,scope) WHERE status='open';
CREATE INDEX IF NOT EXISTS idx_key_risk_prior ON key_risk_incidents(rule,project_name,scope,id DESC);
CREATE INDEX IF NOT EXISTS idx_key_risk_scope ON key_risk_incidents(scope,rule,id DESC);
CREATE INDEX IF NOT EXISTS idx_key_risk_inbox ON key_risk_incidents(status,updated_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS idx_key_risk_delivery ON key_risk_incidents(next_attempt) WHERE delivery='pending';
CREATE TABLE IF NOT EXISTS api_call_totals (
    id INTEGER PRIMARY KEY CHECK(id=1),
    requests_total INTEGER NOT NULL DEFAULT 0,
    errors_total INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS model_rate_settings (
    id INTEGER PRIMARY KEY CHECK(id=1),
    enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))
);
INSERT OR IGNORE INTO model_rate_settings(id,enabled) VALUES (1,1);
CREATE TABLE IF NOT EXISTS model_rate_overrides (
    api_key_id TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    operation TEXT NOT NULL CHECK(operation IN ('inference','query','cancel')),
    qps INTEGER NOT NULL CHECK(qps > 0),
    PRIMARY KEY(api_key_id, model_alias, operation),
    FOREIGN KEY(api_key_id) REFERENCES api_keys(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS model_minute_limits (
    project_name TEXT NOT NULL REFERENCES projects(name) ON DELETE CASCADE,
    api_key_id TEXT REFERENCES api_keys(id) ON DELETE CASCADE,
    model_alias TEXT NOT NULL,
    rpm INTEGER CHECK(rpm > 0),
    tpm INTEGER CHECK(tpm > 0),
    CHECK(rpm IS NOT NULL OR tpm IS NOT NULL)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_model_minute_limits
    ON model_minute_limits(project_name, model_alias, COALESCE(api_key_id, ''));
CREATE TABLE IF NOT EXISTS model_rate_metrics (
    minute TEXT NOT NULL,
    project_name TEXT NOT NULL,
    api_key_id TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    operation TEXT NOT NULL,
    allowed INTEGER NOT NULL DEFAULT 0,
    local_rejected INTEGER NOT NULL DEFAULT 0,
    upstream_rejected INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(minute,project_name,api_key_id,model_alias,operation)
);
CREATE INDEX IF NOT EXISTS idx_model_rate_metrics_minute ON model_rate_metrics(minute);
CREATE TABLE IF NOT EXISTS video_usage (
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    task_id TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '',
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(api_key_id, task_id)
);
CREATE TABLE IF NOT EXISTS video_tasks (
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    task_id TEXT NOT NULL,
    record_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    created_at INTEGER NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    hidden INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(api_key_id, task_id)
);
CREATE INDEX IF NOT EXISTS idx_api_keys_project_status ON api_keys(project_name, status);
CREATE UNIQUE INDEX IF NOT EXISTS idx_projects_name_nocase ON projects(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_request_logs_created_at ON request_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_video_usage_api_key_created_at ON video_usage(api_key_id, created_at);
CREATE INDEX IF NOT EXISTS idx_video_tasks_api_key_created_at ON video_tasks(api_key_id, created_at DESC);
CREATE TABLE IF NOT EXISTS project_quotas (
    project_name TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 0,
    read_qpm INTEGER,
    write_qpm INTEGER,
    tpm INTEGER CHECK(tpm > 0),
    max_concurrency INTEGER,
    daily_asset_creates INTEGER,
    daily_upload_files INTEGER,
    daily_upload_bytes INTEGER,
    total_assets INTEGER,
    total_storage_bytes INTEGER,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS api_key_quotas (
    api_key_id TEXT PRIMARY KEY,
    read_qpm INTEGER,
    write_qpm INTEGER,
    tpm INTEGER CHECK(tpm > 0),
    max_concurrency INTEGER,
    daily_asset_creates INTEGER,
    daily_upload_files INTEGER,
    daily_upload_bytes INTEGER,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(api_key_id) REFERENCES api_keys(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS quota_usage_windows (
    scope_type TEXT NOT NULL,
    scope_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    window_start TEXT NOT NULL,
    value INTEGER NOT NULL DEFAULT 0,
    reserved INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(scope_type, scope_id, metric, window_start)
);
CREATE INDEX IF NOT EXISTS idx_minute_window_expiry ON quota_usage_windows(window_start)
    WHERE metric IN ('rpm','tpm') AND reserved=0;
CREATE TABLE IF NOT EXISTS quota_reservations (
    reservation_id TEXT NOT NULL,
    scope_type TEXT NOT NULL,
    scope_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    window_start TEXT NOT NULL,
    amount INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(reservation_id, scope_type, scope_id, metric)
);
CREATE TABLE IF NOT EXISTS asset_records (
    record_id TEXT PRIMARY KEY,
    project_name TEXT NOT NULL,
    api_key_id TEXT NOT NULL,
    group_id TEXT,
    asset_id TEXT,
    source_type TEXT NOT NULL,
    source_url TEXT NOT NULL,
    bucket TEXT,
    object_key TEXT,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    asset_type TEXT NOT NULL DEFAULT 'Image',
    content_type TEXT,
    media_metadata_json TEXT,
    status TEXT NOT NULL,
    cleanup_attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS quota_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL,
    api_key_id TEXT,
    scope_type TEXT NOT NULL,
    scope_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    threshold INTEGER NOT NULL,
    limit_value INTEGER NOT NULL,
    used_value INTEGER NOT NULL,
    window_start TEXT NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    acknowledged_at TEXT,
    UNIQUE(scope_type, scope_id, metric, threshold, window_start)
);
CREATE TABLE IF NOT EXISTS admin_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    source_ip TEXT,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_admin_audit_target ON admin_audit_logs(target_type,id DESC);
CREATE TABLE IF NOT EXISTS admin_users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    username_normalized TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin' CHECK(role IN ('super_admin','admin')),
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','disabled')),
    must_change_password INTEGER NOT NULL DEFAULT 1,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    failure_window_started_at INTEGER,
    locked_until INTEGER,
    last_login_at TEXT,
    last_login_ip TEXT,
    password_changed_at TEXT,
    totp_secret_encrypted TEXT,
    totp_pending_secret_encrypted TEXT,
    totp_pending_session_id TEXT,
    totp_pending_expires_at INTEGER,
    totp_enabled_at TEXT,
    totp_last_timecode INTEGER,
    login_totp_bypass INTEGER NOT NULL DEFAULT 0 CHECK(login_totp_bypass IN (0,1)),
    created_by_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(created_by_id) REFERENCES admin_users(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS admin_sessions (
    id TEXT PRIMARY KEY,
    admin_user_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    csrf_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    last_seen_at INTEGER NOT NULL,
    absolute_expires_at INTEGER NOT NULL,
    source_ip TEXT,
    user_agent TEXT,
    mfa_verified INTEGER NOT NULL DEFAULT 0,
    revoked_at INTEGER,
    revoke_reason TEXT,
    FOREIGN KEY(admin_user_id) REFERENCES admin_users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS admin_recovery_codes (
    id TEXT PRIMARY KEY,
    admin_user_id TEXT NOT NULL,
    code_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    used_at TEXT,
    FOREIGN KEY(admin_user_id) REFERENCES admin_users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS admin_security_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('info','warning','critical')),
    message TEXT NOT NULL,
    actor_id TEXT,
    actor TEXT NOT NULL,
    source_ip TEXT,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    details_json TEXT,
    acknowledged_at TEXT,
    acknowledged_by TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS admin_backup_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    status TEXT NOT NULL CHECK(status IN ('running','success','failed')),
    database_file TEXT,
    audit_file TEXT,
    database_bytes INTEGER,
    audit_bytes INTEGER,
    error TEXT,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS admin_restore_runs (
    id TEXT PRIMARY KEY,
    backup_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('success','failed')),
    actor TEXT NOT NULL,
    source_ip TEXT,
    rollback_backup_id TEXT,
    summary_json TEXT,
    error TEXT,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS system_monitor_settings (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    enabled INTEGER NOT NULL DEFAULT 1,
    warning_percent REAL NOT NULL DEFAULT 80,
    critical_percent REAL NOT NULL DEFAULT 90,
    emergency_percent REAL NOT NULL DEFAULT 95,
    recovery_percent REAL NOT NULL DEFAULT 75,
    updated_by TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS system_monitor_email_settings (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    config_ciphertext TEXT NOT NULL,
    source TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS disk_usage_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    total_bytes INTEGER NOT NULL,
    used_bytes INTEGER NOT NULL,
    available_bytes INTEGER NOT NULL,
    reserved_bytes INTEGER NOT NULL DEFAULT 0,
    used_percent REAL NOT NULL,
    level TEXT NOT NULL CHECK(level IN ('normal','warning','critical','emergency')),
    sampled_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS system_monitor_state (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    active_disk_incident_id TEXT,
    disk_alerted_levels_json TEXT NOT NULL DEFAULT '[]',
    recovery_streak INTEGER NOT NULL DEFAULT 0,
    probe_failure_streak INTEGER NOT NULL DEFAULT 0,
    probe_alert_active INTEGER NOT NULL DEFAULT 0,
    last_sampled_at INTEGER,
    last_persisted_at INTEGER,
    last_error TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS system_monitor_email_deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','sent','failed')),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    next_attempt_at INTEGER NOT NULL,
    last_error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at TEXT,
    FOREIGN KEY(alert_id) REFERENCES admin_security_alerts(id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS provider_channels (
    id TEXT PRIMARY KEY,
    project_name TEXT NOT NULL,
    name TEXT NOT NULL,
    provider TEXT NOT NULL CHECK(provider IN ('openai','linkcredit','linkcredit_us','deepseek','maxmodel','modeltop','volcengine_ark','byteplus_modelark','volcengine_speech','aliyun_bailian','minimax','vega')),
    config_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','disabled')),
    last_test_status TEXT CHECK(last_test_status IN ('success','failed','manual')),
    last_test_at TEXT,
    last_test_latency_ms INTEGER,
    last_test_error TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT,
    legacy_retired_at TEXT,
    max_qps INTEGER CHECK(max_qps IS NULL OR max_qps > 0),
    max_concurrency INTEGER CHECK(max_concurrency IS NULL OR max_concurrency > 0),
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE RESTRICT,
    UNIQUE(project_name, name)
);
CREATE TABLE IF NOT EXISTS provider_credentials (
    id TEXT PRIMARY KEY,
    channel_id TEXT NOT NULL,
    secret_ciphertext TEXT NOT NULL,
    secret_hint TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','retired')),
    created_by TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    retired_at TEXT,
    FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS model_catalog (
    alias TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    provider TEXT NOT NULL,
    modality TEXT NOT NULL CHECK(modality IN ('text','image','video','embedding','audio')),
    protocol TEXT NOT NULL,
    upstream_model TEXT NOT NULL,
    capabilities_json TEXT NOT NULL DEFAULT '{}',
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS project_model_bindings (
    project_name TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    routing_mode TEXT NOT NULL DEFAULT 'manual' CHECK(routing_mode IN ('manual','automatic')),
    updated_by TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    version INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY(project_name, model_alias),
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE CASCADE,
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS api_key_model_permissions (
    api_key_id TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    updated_by TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(api_key_id, model_alias),
    FOREIGN KEY(api_key_id) REFERENCES api_keys(id) ON DELETE CASCADE,
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS project_model_channels (
    project_name TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    channel_id TEXT NOT NULL,
    weight INTEGER NOT NULL DEFAULT 1 CHECK(weight BETWEEN 1 AND 10000),
    PRIMARY KEY(project_name,model_alias,channel_id),
    FOREIGN KEY(project_name,model_alias) REFERENCES project_model_bindings(project_name,model_alias) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS idx_project_model_channels_channel_id
    ON project_model_channels(channel_id);
CREATE TABLE IF NOT EXISTS inference_tasks (
    id TEXT PRIMARY KEY,
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    channel_id TEXT NOT NULL,
    credential_id TEXT NOT NULL,
    upstream_model TEXT NOT NULL,
    upstream_task_id TEXT,
    operation TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed','canceled')),
    progress INTEGER NOT NULL DEFAULT 0,
    request_hash TEXT NOT NULL,
    idempotency_key TEXT,
    result_url TEXT,
    result_format TEXT,
    error_code TEXT,
    error_message TEXT,
    provider_request_id TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    billing_metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT,
    FOREIGN KEY(api_key_id) REFERENCES api_keys(id) ON DELETE RESTRICT,
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE RESTRICT,
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT,
    FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT,
    FOREIGN KEY(credential_id) REFERENCES provider_credentials(id) ON DELETE RESTRICT,
    UNIQUE(api_key_id, operation, idempotency_key)
);
-- Creation-time evidence must survive IP list edits, retries and log retention.
-- Only the digest of the wire identifier is indexed.
CREATE TABLE IF NOT EXISTS ark_video_task_sources (
    task_id TEXT PRIMARY KEY REFERENCES inference_tasks(id) ON DELETE CASCADE,
    source_kind TEXT NOT NULL CHECK(source_kind IN ('ip','end_user','account','customer','key')),
    source_hash TEXT NOT NULL CHECK(length(source_hash)=64),
    customer_ref TEXT,
    source_ip TEXT,
    ip_label TEXT,
    CHECK((source_kind='ip')=(source_ip IS NOT NULL)),
    CHECK(ip_label IS NULL OR source_ip IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_ark_video_task_source ON ark_video_task_sources(source_hash);
CREATE TABLE IF NOT EXISTS vega_resources (
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    channel_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    resource_hash TEXT NOT NULL,
    group_hash TEXT,
    source_task_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(api_key_id,channel_id,kind,resource_hash),
    FOREIGN KEY(api_key_id) REFERENCES api_keys(id) ON DELETE RESTRICT,
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE RESTRICT,
    FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT,
    FOREIGN KEY(source_task_id) REFERENCES inference_tasks(id) ON DELETE RESTRICT
);
-- Keep failed request identities after short-lived HTTP logs expire. These
-- rows have no metrics and are never used as a source for settlement.
CREATE TABLE IF NOT EXISTS failed_model_requests (
    request_id TEXT PRIMARY KEY NOT NULL,
    task_id TEXT,
    api_key_id TEXT NOT NULL REFERENCES api_keys(id) ON DELETE CASCADE,
    project_name TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_failed_model_requests_task ON failed_model_requests(task_id) WHERE task_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_failed_model_requests_key_created
    ON failed_model_requests(api_key_id, created_at DESC);
CREATE TABLE IF NOT EXISTS inference_usage (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL UNIQUE,
    task_id TEXT,
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    channel_id TEXT NOT NULL,
    provider_request_id TEXT,
    status TEXT NOT NULL,
    input_tokens INTEGER,
    cached_input_tokens INTEGER,
    output_tokens INTEGER,
    total_tokens INTEGER,
    usage_dimension TEXT,
    generated_images INTEGER,
    video_seconds REAL,
    video_width INTEGER,
    video_height INTEGER,
    input_characters INTEGER,
    audio_seconds REAL,
    meter_policy_started_at INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    settled_at TEXT,
    FOREIGN KEY(task_id) REFERENCES inference_tasks(id) ON DELETE SET NULL,
    FOREIGN KEY(api_key_id) REFERENCES api_keys(id) ON DELETE RESTRICT,
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE RESTRICT,
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT,
    FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_inference_usage_identity
    ON inference_usage(id, model_alias, channel_id);
CREATE TABLE IF NOT EXISTS platform_usage_measurements (
    usage_id TEXT PRIMARY KEY,
    model_alias TEXT NOT NULL,
    channel_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('complete','pending')),
    metrics_json TEXT NOT NULL,
    meter_version TEXT NOT NULL,
    tokenizer_version TEXT,
    measurement_method TEXT NOT NULL,
    pending_reason TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK((status='complete' AND pending_reason IS NULL) OR (status='pending' AND pending_reason IS NOT NULL)),
    FOREIGN KEY(usage_id, model_alias, channel_id)
        REFERENCES inference_usage(id, model_alias, channel_id) ON UPDATE CASCADE ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS platform_media_resources (
    owner_id TEXT NOT NULL,
    media_kind TEXT NOT NULL CHECK(media_kind IN ('image','video','audio')),
    position INTEGER NOT NULL CHECK(position >= 0),
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    provider TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    source_url_ciphertext TEXT NOT NULL,
    public_token_hash TEXT NOT NULL UNIQUE,
    public_token_ciphertext TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(owner_id,media_kind,position)
);
CREATE INDEX IF NOT EXISTS idx_platform_media_resources_expiry
    ON platform_media_resources(expires_at);
CREATE TABLE IF NOT EXISTS platform_meter_cutovers (
    id INTEGER PRIMARY KEY DEFAULT 1 CHECK(id=1),
    effective_month TEXT NOT NULL CHECK(length(effective_month)=7 AND effective_month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]' AND substr(effective_month,1,4) >= '1970' AND substr(effective_month,6,2) BETWEEN '01' AND '12'),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TRIGGER IF NOT EXISTS platform_meter_cutover_no_update BEFORE UPDATE ON platform_meter_cutovers
BEGIN SELECT RAISE(ABORT, 'platform meter cutover is immutable'); END;
CREATE TRIGGER IF NOT EXISTS platform_meter_cutover_no_delete BEFORE DELETE ON platform_meter_cutovers
BEGIN SELECT RAISE(ABORT, 'platform meter cutover is immutable'); END;
CREATE TABLE IF NOT EXISTS platform_meter_operation_controls (
    model_alias TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','paused')),
    reason TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(model_alias,operation),
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS platform_sales_rate_drafts (
    model_alias TEXT NOT NULL,
    effective_month TEXT NOT NULL,
    metric TEXT NOT NULL,
    dimension TEXT NOT NULL DEFAULT '',
    unit_size INTEGER NOT NULL CHECK(unit_size > 0),
    unit_price_micros INTEGER NOT NULL CHECK(unit_price_micros >= 0),
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(model_alias,effective_month,metric,dimension),
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS provider_request_metrics (
    id TEXT PRIMARY KEY,
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    channel_id TEXT NOT NULL,
    channel_name TEXT NOT NULL,
    provider TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('succeeded','failed','unknown')),
    duration_ms INTEGER NOT NULL CHECK(duration_ms >= 0),
    response_mode TEXT,
    score_operation TEXT,
    score_duration_ms INTEGER CHECK(score_duration_ms IS NULL OR score_duration_ms >= 0),
    score_status TEXT CHECK(score_status IS NULL OR score_status IN ('succeeded','failed','unknown')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_provider_request_metrics_project_created
    ON provider_request_metrics(project_name, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_provider_request_metrics_model_channel_created
    ON provider_request_metrics(model_alias, channel_id, created_at DESC);
CREATE TABLE IF NOT EXISTS billing_model_rates (
    id TEXT PRIMARY KEY,
    model_alias TEXT NOT NULL,
    metric TEXT NOT NULL CHECK(metric IN ('input_tokens','cached_input_tokens','output_tokens','image','video_second','characters','audio_second')),
    resolution TEXT NOT NULL DEFAULT '',
    effective_month TEXT NOT NULL,
    unit_size INTEGER NOT NULL CHECK(unit_size > 0),
    unit_price_micros INTEGER NOT NULL CHECK(unit_price_micros >= 0),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT,
    UNIQUE(model_alias,metric,resolution,effective_month)
);
CREATE TABLE IF NOT EXISTS app_migrations (
    id TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS billing_sales_rates (
    id TEXT PRIMARY KEY,
    model_alias TEXT NOT NULL,
    metric TEXT NOT NULL CHECK(metric IN ('input_tokens','cached_input_tokens','output_tokens','image','video_second','characters','audio_second')),
    dimension TEXT NOT NULL DEFAULT '',
    effective_month TEXT NOT NULL,
    unit_size INTEGER NOT NULL CHECK(unit_size > 0),
    unit_price_micros INTEGER NOT NULL CHECK(unit_price_micros >= 0),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision > 0),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT,
    UNIQUE(model_alias,metric,dimension,effective_month,revision)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_billing_sales_active
    ON billing_sales_rates(model_alias,metric,dimension,effective_month) WHERE active=1;
CREATE TABLE IF NOT EXISTS billing_sales_card_resets (
    model_alias TEXT NOT NULL,
    effective_month TEXT NOT NULL,
    PRIMARY KEY(model_alias,effective_month),
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS ark_bill_config (
    id INTEGER PRIMARY KEY CHECK(id=1),
    revision TEXT NOT NULL,
    ciphertext TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ark_bill_sync (
    expense_date TEXT PRIMARY KEY,
    state TEXT NOT NULL CHECK(state IN ('queued','running','failed','done')),
    attempted_at INTEGER,
    synced_at INTEGER,
    error_code TEXT,
    unmapped_lines INTEGER,
    mapping_hash TEXT
);
CREATE TABLE IF NOT EXISTS ark_bill_comparison (
    expense_date TEXT NOT NULL REFERENCES ark_bill_sync(expense_date) ON DELETE CASCADE,
    channel_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    channel_name TEXT NOT NULL,
    line_count INTEGER NOT NULL,
    original_micros INTEGER,
    discounted_micros INTEGER,
    payable_micros INTEGER,
    local_count INTEGER NOT NULL,
    missing_count INTEGER NOT NULL,
    reference_micros INTEGER,
    sales_micros INTEGER,
    status TEXT NOT NULL,
    PRIMARY KEY(expense_date, channel_id)
);
-- Official Ark resources have no dependency on a relay channel or a business Key.
-- A binding's identity and start date cannot be reassigned to another customer.
CREATE TABLE IF NOT EXISTS ark_official_keys (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    resource_hash TEXT NOT NULL,
    resource_hint TEXT NOT NULL,
    cloud_project TEXT NOT NULL,
    label TEXT NOT NULL,
    enterprise_id TEXT NOT NULL REFERENCES enterprise_workspaces(id) ON DELETE RESTRICT,
    project_name TEXT REFERENCES projects(name) ON DELETE RESTRICT,
    start_day TEXT NOT NULL,
    end_day TEXT,
    shared INTEGER NOT NULL DEFAULT 0 CHECK(shared IN (0,1)),
    first_billed_at INTEGER,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(owner_id,resource_hash),
    UNIQUE(enterprise_id,label COLLATE NOCASE),
    CHECK(end_day IS NULL OR end_day>=start_day)
);
CREATE INDEX IF NOT EXISTS idx_ark_keys_enterprise ON ark_official_keys(enterprise_id,shared);
CREATE TABLE IF NOT EXISTS ark_key_days (
    key_id TEXT NOT NULL REFERENCES ark_official_keys(id) ON DELETE RESTRICT,
    expense_date TEXT NOT NULL,
    synced_at INTEGER,
    error_code TEXT,
    line_count INTEGER,
    original_micros INTEGER,
    discounted_micros INTEGER,
    payable_micros INTEGER,
    details_json TEXT,
    PRIMARY KEY(key_id,expense_date)
);
CREATE TABLE IF NOT EXISTS ark_key_reviews (
    key_id TEXT NOT NULL REFERENCES ark_official_keys(id) ON DELETE RESTRICT,
    month TEXT NOT NULL,
    snapshot TEXT NOT NULL,
    expected_micros INTEGER NOT NULL,
    reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(key_id,month)
);
CREATE TABLE IF NOT EXISTS ark_cloud_jobs (
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    project TEXT NOT NULL COLLATE NOCASE,
    username TEXT NOT NULL COLLATE NOCASE,
    user_id TEXT,
    spec_json TEXT NOT NULL,
    operation TEXT NOT NULL CHECK(operation IN ('create','suspend','resume')),
    inspect_only INTEGER NOT NULL DEFAULT 0 CHECK(inspect_only IN (0,1)),
    state TEXT NOT NULL CHECK(state IN ('queued','running','failed','review','active','suspended','cancelled')),
    step TEXT NOT NULL,
    error_code TEXT,
    actor_id TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_ark_job_project ON ark_cloud_jobs(owner_id,project) WHERE state!='cancelled';
CREATE UNIQUE INDEX IF NOT EXISTS idx_ark_job_username ON ark_cloud_jobs(owner_id,username) WHERE state!='cancelled';
CREATE INDEX IF NOT EXISTS idx_ark_job_batch ON ark_cloud_jobs(batch_id);
CREATE INDEX IF NOT EXISTS idx_ark_job_queue ON ark_cloud_jobs(state,created_at);
CREATE TABLE IF NOT EXISTS billing_reference_rates (
    legacy_rate_id TEXT PRIMARY KEY,
    model_alias TEXT NOT NULL,
    metric TEXT NOT NULL,
    dimension TEXT NOT NULL DEFAULT '',
    effective_month TEXT NOT NULL,
    unit_size INTEGER NOT NULL,
    unit_price_micros INTEGER NOT NULL,
    source TEXT NOT NULL,
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS billing_sales_migration_conflicts (
    model_alias TEXT PRIMARY KEY,
    candidates_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','resolved')),
    resolved_by TEXT,
    resolved_at TEXT,
    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS project_billing_terms (
    id TEXT PRIMARY KEY,
    project_name TEXT NOT NULL,
    effective_month TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    discount_bps INTEGER NOT NULL DEFAULT 10000 CHECK(discount_bps BETWEEN 0 AND 10000),
    updated_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE RESTRICT,
    UNIQUE(project_name,effective_month)
);
CREATE TABLE IF NOT EXISTS billing_statements (
    id TEXT PRIMARY KEY,
    statement_number TEXT NOT NULL UNIQUE,
    project_name TEXT NOT NULL,
    billing_month TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','confirmed','paid')),
    currency TEXT NOT NULL DEFAULT 'CNY' CHECK(currency='CNY'),
    subtotal_micros INTEGER NOT NULL DEFAULT 0,
    discount_micros INTEGER NOT NULL DEFAULT 0,
    adjustment_micros INTEGER NOT NULL DEFAULT 0,
    total_micros INTEGER NOT NULL DEFAULT 0,
    pending_count INTEGER NOT NULL DEFAULT 0,
    generated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    confirmed_at TEXT,
    confirmed_by TEXT,
    paid_at TEXT,
    paid_by TEXT,
    payment_reference TEXT,
    payment_note TEXT,
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE RESTRICT,
    UNIQUE(project_name,billing_month)
);
CREATE TABLE IF NOT EXISTS billing_usage_items (
    id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL CHECK(source_type IN ('relay','legacy_video')),
    source_id TEXT NOT NULL,
    api_key_id TEXT NOT NULL,
    project_name TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    usage_month TEXT NOT NULL,
    rate_policy_month TEXT,
    billing_month TEXT NOT NULL,
    late_from_month TEXT,
    occurred_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('rated','pending','excluded')),
    pending_reason TEXT,
    discount_bps INTEGER NOT NULL DEFAULT 10000,
    list_amount_micros INTEGER,
    net_amount_micros INTEGER,
    statement_id TEXT,
    rated_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(api_key_id) REFERENCES api_keys(id) ON DELETE RESTRICT,
    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE RESTRICT,
    FOREIGN KEY(statement_id) REFERENCES billing_statements(id) ON DELETE RESTRICT,
    UNIQUE(source_type,source_id)
);
CREATE TABLE IF NOT EXISTS billing_usage_components (
    item_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    resolution TEXT NOT NULL DEFAULT '',
    quantity TEXT NOT NULL,
    unit_size INTEGER NOT NULL,
    rate_id TEXT,
    sales_rate_id TEXT,
    reference_rate_id TEXT REFERENCES billing_reference_rates(legacy_rate_id) ON DELETE RESTRICT,
    unit_price_micros INTEGER,
    list_amount_micros INTEGER,
    net_amount_micros INTEGER,
    PRIMARY KEY(item_id,metric,resolution),
    FOREIGN KEY(item_id) REFERENCES billing_usage_items(id) ON DELETE CASCADE,
    FOREIGN KEY(rate_id) REFERENCES billing_model_rates(id) ON DELETE RESTRICT
    ,FOREIGN KEY(sales_rate_id) REFERENCES billing_sales_rates(id) ON DELETE RESTRICT
);
CREATE TABLE IF NOT EXISTS billing_usage_resolutions (
    id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    measurements_json TEXT NOT NULL,
    evidence TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(item_id) REFERENCES billing_usage_items(id) ON DELETE RESTRICT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_billing_usage_resolution_active
    ON billing_usage_resolutions(item_id) WHERE active=1;
CREATE TABLE IF NOT EXISTS billing_statement_lines (
    id TEXT PRIMARY KEY,
    statement_id TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    metric TEXT NOT NULL,
    resolution TEXT NOT NULL DEFAULT '',
    quantity TEXT NOT NULL,
    unit_size INTEGER NOT NULL,
    unit_price_micros INTEGER NOT NULL,
    price_source TEXT,
    list_amount_micros INTEGER NOT NULL,
    net_amount_micros INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(statement_id) REFERENCES billing_statements(id) ON DELETE CASCADE,
    UNIQUE(statement_id,model_alias,metric,resolution,unit_price_micros)
);
CREATE TABLE IF NOT EXISTS billing_adjustments (
    id TEXT PRIMARY KEY,
    statement_id TEXT NOT NULL,
    amount_micros INTEGER NOT NULL CHECK(amount_micros != 0),
    reason TEXT NOT NULL,
    adjustment_type TEXT NOT NULL DEFAULT 'manual' CHECK(adjustment_type IN ('manual','late_usage')),
    source_item_id TEXT,
    source_statement_id TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(statement_id) REFERENCES billing_statements(id) ON DELETE CASCADE,
    FOREIGN KEY(source_statement_id) REFERENCES billing_statements(id) ON DELETE RESTRICT,
    FOREIGN KEY(source_item_id) REFERENCES billing_usage_items(id) ON DELETE RESTRICT,
    UNIQUE(source_item_id)
);
-- Credit is a procurement risk ledger. It does not write customer prices or usage.
CREATE TABLE IF NOT EXISTS enterprise_credit_accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    limit_micros INTEGER NOT NULL CHECK(limit_micros >= 0),
    opening_micros INTEGER NOT NULL CHECK(opening_micros >= 0),
    daily_micros INTEGER NOT NULL CHECK(daily_micros > 0),
    peak_micros INTEGER NOT NULL CHECK(peak_micros > 0),
    throttle INTEGER NOT NULL CHECK(throttle IN (0,1)),
    cost_bps INTEGER NOT NULL CHECK(cost_bps BETWEEN 1 AND 10000),
    rules_json TEXT NOT NULL,
    reserved_micros INTEGER NOT NULL DEFAULT 0 CHECK(reserved_micros >= 0),
    unpaid_micros INTEGER NOT NULL DEFAULT 0 CHECK(unpaid_micros >= 0),
    revision INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS enterprise_credit_scopes (
    account_id TEXT NOT NULL REFERENCES enterprise_credit_accounts(id) ON DELETE RESTRICT,
    project_name TEXT NOT NULL REFERENCES projects(name) ON DELETE CASCADE,
    customer_ref TEXT NOT NULL DEFAULT '',
    PRIMARY KEY(project_name,customer_ref)
);
CREATE INDEX IF NOT EXISTS idx_credit_account_scopes ON enterprise_credit_scopes(account_id);
CREATE TABLE IF NOT EXISTS enterprise_credit_entries (
    request_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES enterprise_credit_accounts(id) ON DELETE RESTRICT,
    project_name TEXT NOT NULL REFERENCES projects(name) ON DELETE RESTRICT,
    api_key_id TEXT NOT NULL REFERENCES api_keys(id) ON DELETE RESTRICT,
    generation INTEGER NOT NULL,
    key_prefix TEXT NOT NULL,
    model_alias TEXT NOT NULL,
    operation TEXT NOT NULL,
    quote_json TEXT NOT NULL,
    reserved_micros INTEGER NOT NULL CHECK(reserved_micros > 0),
    cost_micros INTEGER CHECK(cost_micros >= 0),
    state TEXT NOT NULL CHECK(state IN ('reserved','review','unpaid','paid','released')),
    reason TEXT,
    usage_id TEXT UNIQUE REFERENCES inference_usage(id) ON DELETE RESTRICT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    CHECK((state IN ('unpaid','paid')) = (cost_micros IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_credit_window ON enterprise_credit_entries(account_id,created_at DESC);
CREATE INDEX IF NOT EXISTS idx_credit_state ON enterprise_credit_entries(account_id,state,created_at DESC);
CREATE INDEX IF NOT EXISTS idx_credit_key ON enterprise_credit_entries(api_key_id);
CREATE INDEX IF NOT EXISTS idx_credit_recovery ON enterprise_credit_entries(state) WHERE state='reserved';
-- The conditional counter increment and insertion share the submission transaction.
-- Every terminal transition (including payment) adjusts the same counters exactly once.
CREATE TRIGGER IF NOT EXISTS enterprise_credit_transition
AFTER UPDATE OF state ON enterprise_credit_entries WHEN NEW.state != OLD.state
BEGIN
    UPDATE enterprise_credit_accounts
    SET reserved_micros=reserved_micros
        - CASE WHEN OLD.state IN ('reserved','review') THEN OLD.reserved_micros ELSE 0 END
        + CASE WHEN NEW.state IN ('reserved','review') THEN NEW.reserved_micros ELSE 0 END,
        unpaid_micros=unpaid_micros
        - CASE WHEN OLD.state='unpaid' THEN OLD.cost_micros ELSE 0 END
        + CASE WHEN NEW.state='unpaid' THEN NEW.cost_micros ELSE 0 END
    WHERE id=OLD.account_id;
END;
CREATE INDEX IF NOT EXISTS idx_quota_events_open ON quota_events(acknowledged, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_asset_records_project_status ON asset_records(project_name, status);
CREATE INDEX IF NOT EXISTS idx_asset_records_asset_id ON asset_records(project_name, asset_id);
CREATE INDEX IF NOT EXISTS idx_asset_records_cleanup ON asset_records(status, updated_at);
CREATE INDEX IF NOT EXISTS idx_admin_users_status ON admin_users(status, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_admin_users_single_super
    ON admin_users(role) WHERE role='super_admin';
CREATE INDEX IF NOT EXISTS idx_admin_sessions_user_active
    ON admin_sessions(admin_user_id, revoked_at, absolute_expires_at);
CREATE INDEX IF NOT EXISTS idx_admin_recovery_codes_user
    ON admin_recovery_codes(admin_user_id, used_at);
CREATE INDEX IF NOT EXISTS idx_admin_security_alerts_open
    ON admin_security_alerts(acknowledged_at, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_admin_backup_runs_started
    ON admin_backup_runs(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_admin_restore_runs_started
    ON admin_restore_runs(started_at DESC);
CREATE INDEX IF NOT EXISTS idx_disk_usage_samples_sampled
    ON disk_usage_samples(sampled_at DESC);
CREATE INDEX IF NOT EXISTS idx_system_monitor_email_deliveries_pending
    ON system_monitor_email_deliveries(status, next_attempt_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_system_monitor_email_deliveries_alert
    ON system_monitor_email_deliveries(alert_id) WHERE alert_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_provider_channels_project_status
    ON provider_channels(project_name, status);
CREATE UNIQUE INDEX IF NOT EXISTS idx_provider_credentials_active
    ON provider_credentials(channel_id) WHERE status='active';
CREATE INDEX IF NOT EXISTS idx_api_key_model_permissions_key
    ON api_key_model_permissions(api_key_id, enabled);
CREATE INDEX IF NOT EXISTS idx_inference_tasks_lookup
    ON inference_tasks(api_key_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inference_tasks_channel_status
    ON inference_tasks(channel_id, status);
CREATE INDEX IF NOT EXISTS idx_inference_video_poll
    ON inference_tasks(updated_at,id) WHERE operation='video' AND status IN ('queued','running');
CREATE INDEX IF NOT EXISTS idx_inference_tasks_project_created
    ON inference_tasks(project_name, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inference_usage_created
    ON inference_usage(created_at);
CREATE INDEX IF NOT EXISTS idx_inference_usage_project_created
    ON inference_usage(project_name, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inference_usage_key_created
    ON inference_usage(api_key_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inference_usage_task
    ON inference_usage(task_id) WHERE task_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_billing_rates_lookup
    ON billing_model_rates(model_alias,metric,resolution,effective_month DESC);
CREATE INDEX IF NOT EXISTS idx_billing_terms_lookup
    ON project_billing_terms(project_name,effective_month DESC);
CREATE INDEX IF NOT EXISTS idx_billing_items_month
    ON billing_usage_items(project_name,billing_month,status);
CREATE INDEX IF NOT EXISTS idx_billing_items_project_key
    ON billing_usage_items(project_name,api_key_id);
CREATE INDEX IF NOT EXISTS idx_billing_statements_month
    ON billing_statements(billing_month,status);
"""


def _seed_official_rates(
    connection: sqlite3.Connection,
    *,
    actor: str,
    effective_month: str,
    card: dict[str, tuple[tuple[str, str, int, Decimal], ...]],
) -> None:
    """Upsert one official price list into the global rate card.

    Only the rows already migrated for that month are rewritten, so a rate the
    super administrator edited at a later month keeps winning the lookup.
    """
    for alias, rules in card.items():
        if not connection.execute(
            "SELECT 1 FROM model_catalog WHERE alias=?", (alias,)
        ).fetchone():
            continue
        for metric, dimension, unit_size, price in rules:
            amount_micros = int(price * 1_000_000)
            existing = connection.execute(
                "SELECT id FROM billing_model_rates WHERE model_alias=? AND metric=? "
                "AND resolution=? AND effective_month=?",
                (alias, metric, dimension, effective_month),
            ).fetchone()
            if existing:
                connection.execute(
                    "UPDATE billing_model_rates SET unit_size=?,unit_price_micros=?,created_by=? "
                    "WHERE id=?",
                    (unit_size, amount_micros, actor, existing["id"]),
                )
            else:
                connection.execute(
                    "INSERT INTO billing_model_rates"
                    "(id,model_alias,metric,resolution,effective_month,unit_size,"
                    "unit_price_micros,created_by) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        f"brate_{uuid.uuid4().hex}", alias, metric, dimension,
                        effective_month, unit_size, amount_micros, actor,
                    ),
                )


def _legacy_price_origin(dimension: str) -> tuple[str, str]:
    for source in ("modeltop", "domestic", "international"):
        if dimension == source:
            return source, ""
        if dimension.startswith(source + ":"):
            return source, dimension[len(source) + 1:]
    return "original", dimension


# The middleware classifies model creation routes. Preserve only the identity
# needed to link a rejected submission to its task, or report a pre-task failure.
_CAPTURE_MODEL_FAILURES = """
    INSERT OR IGNORE INTO failed_model_requests
        (request_id,task_id,api_key_id,project_name,model_alias,created_at)
    SELECT request_id,
           CASE WHEN json_valid(response_summary_json)
                THEN json_extract(response_summary_json,'$.taskId') END,
           api_key_id,project_name,model_alias,created_at
      FROM request_logs l
     WHERE log_type='http' AND is_model_call=1 AND method='POST' AND success=0
       AND request_id IS NOT NULL AND model_alias IS NOT NULL
       AND EXISTS (SELECT 1 FROM api_keys k WHERE k.id=l.api_key_id AND k.project_name=l.project_name)
       AND COALESCE(error_code,'') NOT IN ('idempotency_key_conflict','idempotency_request_in_progress',
                                           'idempotency_request_failed','idempotency_outcome_unknown')
       AND (CASE WHEN json_valid(request_params_json)
                 THEN COALESCE(json_extract(request_params_json,'$.videoTaskReplay'),
                               json_extract(request_params_json,'$.taskReplay')) END) IS NOT 1
"""


def _migrate_sales_rate_snapshots(connection: sqlite3.Connection) -> None:
    """Preserve manual sales prices and stage ambiguous candidates for review."""
    migration = "model-sales-rate-snapshots-v1"
    if connection.execute("SELECT 1 FROM app_migrations WHERE id=?", (migration,)).fetchone():
        return
    rows = [dict(row) for row in connection.execute(
        "SELECT * FROM billing_model_rates ORDER BY model_alias,effective_month,metric,resolution"
    )]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row["created_by"].startswith("system:"):
            connection.execute(
                "INSERT INTO billing_reference_rates(legacy_rate_id,model_alias,metric,dimension,effective_month,unit_size,unit_price_micros,source) VALUES (?,?,?,?,?,?,?,?)",
                (row["id"], row["model_alias"], row["metric"], row["resolution"], row["effective_month"], row["unit_size"], row["unit_price_micros"], row["created_by"]),
            )
            continue
        grouped.setdefault(row["model_alias"], []).append(row)
    for alias, rates in grouped.items():
        origins = {_legacy_price_origin(row["resolution"])[0] for row in rates}
        if len(origins) > 1:
            connection.execute(
                "INSERT INTO billing_sales_migration_conflicts(model_alias,candidates_json) VALUES (?,?)",
                (alias, json.dumps(rates, ensure_ascii=False, separators=(",", ":"))),
            )
            continue
        for row in rates:
            connection.execute(
                "INSERT INTO billing_sales_rates(id,model_alias,metric,dimension,effective_month,unit_size,unit_price_micros,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (f"bsale_{uuid.uuid4().hex}", alias, row["metric"], _legacy_price_origin(row["resolution"])[1], row["effective_month"], row["unit_size"], row["unit_price_micros"], row["created_by"], row["created_at"]),
            )
    connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (migration,))


def _separate_system_reference_rates_from_sales(connection: sqlite3.Connection) -> None:
    """Stop charging from legacy system-seeded reference rates without deleting history."""
    migration = "system-reference-rates-not-sales-v1"
    if connection.execute("SELECT 1 FROM app_migrations WHERE id=?", (migration,)).fetchone():
        return

    # Older versions copied system price-list rows into the active sales card.
    # Deactivate those snapshots in place so prior usage and statement references
    # remain valid while future usage requires an explicitly configured sale price.
    connection.execute(
        "UPDATE billing_sales_rates SET active=0 WHERE active=1 AND created_by LIKE 'system:%'"
    )

    # Old migrations could also have turned several system reference lists into
    # a pending sales-price conflict. Keep its candidate history but remove the
    # false blocker when every candidate was system-seeded.
    conflicts = connection.execute(
        "SELECT model_alias,candidates_json FROM billing_sales_migration_conflicts WHERE status='pending'"
    ).fetchall()
    for conflict in conflicts:
        try:
            candidates = json.loads(conflict["candidates_json"])
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(candidates, list) and candidates and all(
            isinstance(row, dict) and str(row.get("created_by", "")).startswith("system:")
            for row in candidates
        ):
            connection.execute(
                "UPDATE billing_sales_migration_conflicts SET status='resolved',resolved_by=?,resolved_at=CURRENT_TIMESTAMP "
                "WHERE model_alias=? AND status='pending'",
                ("system:reference-rates-not-sales", conflict["model_alias"]),
            )
    connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (migration,))


def _retire_model(connection: sqlite3.Connection, alias: str) -> None:
    """Stop new calls without rewriting the model, channel or rates of old calls."""
    connection.execute("DELETE FROM project_model_bindings WHERE model_alias=?", (alias,))
    connection.execute("DELETE FROM api_key_model_permissions WHERE model_alias=?", (alias,))
    historical = any(connection.execute(sql, (alias,)).fetchone() for sql in (
        "SELECT 1 FROM inference_tasks WHERE model_alias=? LIMIT 1",
        "SELECT 1 FROM inference_usage WHERE model_alias=? LIMIT 1",
        "SELECT 1 FROM billing_usage_items WHERE model_alias=? LIMIT 1",
        "SELECT 1 FROM billing_statement_lines WHERE model_alias=? LIMIT 1",
        "SELECT 1 FROM request_logs WHERE model_alias=? LIMIT 1",
        # Legacy video records may identify a model by its upstream ID.
        "SELECT 1 FROM model_catalog m JOIN video_usage u ON u.model IN (m.alias,m.upstream_model) "
        "WHERE m.alias=? AND m.modality='video' LIMIT 1",
        "SELECT 1 FROM model_catalog m JOIN video_tasks t "
        "ON CASE WHEN json_valid(t.record_json) THEN json_extract(t.record_json,'$.model') END "
        "IN (m.alias,m.upstream_model) WHERE m.alias=? AND m.modality='video' LIMIT 1",
        "SELECT 1 FROM billing_usage_components c JOIN billing_model_rates r ON r.id=c.rate_id WHERE r.model_alias=? LIMIT 1",
        "SELECT 1 FROM billing_usage_components c JOIN billing_sales_rates r ON r.id=c.sales_rate_id WHERE r.model_alias=? LIMIT 1",
    ))
    if historical:
        connection.execute(
            "UPDATE model_catalog SET enabled=0,updated_at=CURRENT_TIMESTAMP WHERE alias=? AND enabled<>0",
            (alias,),
        )
    else:
        for table in (
            "model_rate_overrides", "model_minute_limits", "platform_meter_operation_controls", "platform_sales_rate_drafts",
            "billing_sales_migration_conflicts", "billing_sales_card_resets", "billing_reference_rates",
            "billing_sales_rates", "billing_model_rates",
        ):
            connection.execute(f"DELETE FROM {table} WHERE model_alias=?", (alias,))
        connection.execute("DELETE FROM model_catalog WHERE alias=?", (alias,))


def _migrate_deepseek_flash(connection: sqlite3.Connection) -> None:
    """Replace old project bindings while retaining immutable historical references."""
    migration = "deepseek-v4-1-flash-replacement-v1"
    old, new = "deepseek-v4-flash", "deepseek-v4.1-flash"
    if connection.execute("SELECT 1 FROM app_migrations WHERE id=?", (migration,)).fetchone():
        return
    if not connection.execute("SELECT 1 FROM model_catalog WHERE alias=?", (old,)).fetchone():
        connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (migration,))
        return
    binding_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(project_model_bindings)")
    }
    if "channel_id" in binding_columns:
        bindings = connection.execute(
            "SELECT b.*,c.provider FROM project_model_bindings b "
            "LEFT JOIN provider_channels c ON c.id=b.channel_id WHERE b.model_alias=?", (old,)
        ).fetchall()
    else:
        bindings = connection.execute(
            "SELECT b.*,NULL AS provider FROM project_model_bindings b WHERE b.model_alias=?", (old,)
        ).fetchall()
    for binding in bindings:
        project = binding["project_name"]
        connection.execute(
            "INSERT OR IGNORE INTO project_model_bindings(project_name,model_alias,enabled,updated_by,updated_at,version) "
            "VALUES (?,?,?,?,?,?)",
            (project, new, binding["enabled"], binding["updated_by"], binding["updated_at"], binding["version"]),
        )
        members = connection.execute(
            "SELECT g.channel_id,g.weight,c.provider FROM project_model_channels g "
            "JOIN provider_channels c ON c.id=g.channel_id "
            "WHERE g.project_name=? AND g.model_alias=? AND c.provider IN ('volcengine_ark','deepseek')",
            (project, old),
        ).fetchall()
        if (
            not members and "channel_id" in binding_columns
            and binding["provider"] in {"volcengine_ark", "deepseek"}
        ):
            members = [{"channel_id": binding["channel_id"], "weight": 1, "provider": binding["provider"]}]
        connection.executemany(
            "INSERT OR IGNORE INTO project_model_channels(project_name,model_alias,channel_id,weight) "
            "VALUES (?,?,?,?)",
            [(project, new, member["channel_id"], member["weight"]) for member in members],
        )
    connection.execute(
        "INSERT OR IGNORE INTO api_key_model_permissions(api_key_id,model_alias,enabled,updated_by) SELECT api_key_id,?,enabled,updated_by FROM api_key_model_permissions WHERE model_alias=?", (new, old)
    )
    _retire_model(connection, old)
    connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (migration,))


def _upgrade_relay_table_constraints(path: Path) -> None:
    """Rebuild the three relay tables whose legacy SQLite CHECKs cannot be altered."""
    if not path.exists():
        return
    connection = sqlite3.connect(path, timeout=10)
    try:
        connection.execute("PRAGMA foreign_keys=OFF")
        definitions = {
            row[0]: row[1] or ""
            for row in connection.execute(
                "SELECT name,sql FROM sqlite_master WHERE type='table' AND name IN "
                "('provider_channels','model_catalog','billing_model_rates')"
            ).fetchall()
        }
        rebuild_provider = definitions.get("provider_channels") and any(
            value not in definitions["provider_channels"]
            for value in ("volcengine_speech", "maxmodel", "byteplus_modelark", "modeltop", "manual", "'vega'", "'deepseek'", "'linkcredit_us'")
        )
        rebuild_catalog = definitions.get("model_catalog") and "'embedding'" not in definitions["model_catalog"]
        rebuild_rates = definitions.get("billing_model_rates") and any(
            value not in definitions["billing_model_rates"]
            for value in ("'characters'", "'cached_input_tokens'")
        )
        if not any((rebuild_provider, rebuild_catalog, rebuild_rates)):
            return
        connection.execute("BEGIN IMMEDIATE")
        if rebuild_provider:
            provider_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(provider_channels)").fetchall()
            }
            deleted_at_expression = "deleted_at" if "deleted_at" in provider_columns else "NULL"
            legacy_retired_expression = "legacy_retired_at" if "legacy_retired_at" in provider_columns else "NULL"
            max_qps_expression = "max_qps" if "max_qps" in provider_columns else "NULL"
            max_concurrency_expression = "max_concurrency" if "max_concurrency" in provider_columns else "NULL"
            connection.execute(
                """
                CREATE TABLE provider_channels_new (
                    id TEXT PRIMARY KEY, project_name TEXT NOT NULL, name TEXT NOT NULL,
                    provider TEXT NOT NULL CHECK(provider IN ('openai','linkcredit','linkcredit_us','deepseek','maxmodel','modeltop','volcengine_ark','byteplus_modelark','volcengine_speech','aliyun_bailian','minimax','vega')),
                    config_json TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','disabled')),
                    last_test_status TEXT CHECK(last_test_status IN ('success','failed','manual')),
                    last_test_at TEXT, last_test_latency_ms INTEGER, last_test_error TEXT,
                    created_by TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, deleted_at TEXT,
                    legacy_retired_at TEXT,
                    max_qps INTEGER CHECK(max_qps IS NULL OR max_qps > 0),
                    max_concurrency INTEGER CHECK(max_concurrency IS NULL OR max_concurrency > 0),
                    FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE RESTRICT,
                    UNIQUE(project_name,name)
                )
                """
            )
            connection.execute(
                "INSERT INTO provider_channels_new "
                "(id,project_name,name,provider,config_json,status,last_test_status,last_test_at,"
                "last_test_latency_ms,last_test_error,created_by,created_at,updated_at,deleted_at,"
                "legacy_retired_at,max_qps,max_concurrency) "
                "SELECT id,project_name,name,provider,config_json,status,last_test_status,last_test_at,"
                "last_test_latency_ms,last_test_error,created_by,created_at,updated_at,"
                f"{deleted_at_expression},{legacy_retired_expression},{max_qps_expression},"
                f"{max_concurrency_expression} FROM provider_channels"
            )
            connection.execute("DROP TABLE provider_channels")
            connection.execute("ALTER TABLE provider_channels_new RENAME TO provider_channels")
        if rebuild_catalog:
            connection.executescript(
                """
                CREATE TABLE model_catalog_new (
                    alias TEXT PRIMARY KEY, display_name TEXT NOT NULL, provider TEXT NOT NULL,
                    modality TEXT NOT NULL CHECK(modality IN ('text','image','video','embedding','audio')),
                    protocol TEXT NOT NULL, upstream_model TEXT NOT NULL,
                    capabilities_json TEXT NOT NULL DEFAULT '{}', enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO model_catalog_new SELECT alias,display_name,provider,modality,protocol,
                    upstream_model,capabilities_json,enabled,created_at,updated_at FROM model_catalog;
                DROP TABLE model_catalog;
                ALTER TABLE model_catalog_new RENAME TO model_catalog;
                """
            )
        if rebuild_rates:
            connection.executescript(
                """
                CREATE TABLE billing_model_rates_new (
                    id TEXT PRIMARY KEY, model_alias TEXT NOT NULL,
                    metric TEXT NOT NULL CHECK(metric IN ('input_tokens','cached_input_tokens','output_tokens','image','video_second','characters','audio_second')),
                    resolution TEXT NOT NULL DEFAULT '', effective_month TEXT NOT NULL,
                    unit_size INTEGER NOT NULL CHECK(unit_size > 0),
                    unit_price_micros INTEGER NOT NULL CHECK(unit_price_micros >= 0),
                    created_by TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT,
                    UNIQUE(model_alias,metric,resolution,effective_month)
                );
                INSERT INTO billing_model_rates_new SELECT id,model_alias,metric,resolution,effective_month,
                    unit_size,unit_price_micros,created_by,created_at FROM billing_model_rates;
                DROP TABLE billing_model_rates;
                ALTER TABLE billing_model_rates_new RENAME TO billing_model_rates;
                """
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


class Database:
    REQUEST_LOG_RETENTION_DAYS = 30

    def __init__(self, path: Path, *, toc_shared_project_name: str = "") -> None:
        self.path = path
        self._personal_project = toc_shared_project_name.strip().casefold()
        self.metrics = RelayMetrics()
        self._owner_thread = None
        self._idle = None
        self._request_logs_pruned_on: str | None = None

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        _upgrade_relay_table_constraints(self.path)
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            for table in ("project_quotas", "api_key_quotas"):
                if "tpm" not in {r["name"] for r in connection.execute(f"PRAGMA table_info({table})")}:
                    connection.execute(f"ALTER TABLE {table} ADD COLUMN tpm INTEGER CHECK(tpm > 0)")
            if "iam_credential_id" not in {r["name"] for r in connection.execute("PRAGMA table_info(customer_onboardings)")}:
                connection.execute("ALTER TABLE customer_onboardings ADD COLUMN iam_credential_id TEXT")
            if "volc_credential_id" not in {r["name"] for r in connection.execute("PRAGMA table_info(projects)")}:
                connection.execute(
                    "ALTER TABLE projects ADD COLUMN volc_credential_id TEXT "
                    "REFERENCES volcengine_credentials(id) ON DELETE RESTRICT"
                )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_project_volc_credential ON projects(volc_credential_id)"
            )
            email_token_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(toc_email_tokens)")
            }
            if "issued_at" not in email_token_columns:
                connection.execute(
                    "ALTER TABLE toc_email_tokens ADD COLUMN issued_at INTEGER NOT NULL DEFAULT 0"
                )
            if "attempt_count" not in email_token_columns:
                connection.execute(
                    "ALTER TABLE toc_email_tokens ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0 "
                    "CHECK(attempt_count >= 0)"
                )
            connection.execute(
                "UPDATE toc_email_tokens SET issued_at=CAST(strftime('%s',created_at) AS INTEGER) "
                "WHERE issued_at=0"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_toc_email_tokens_verification_issue "
                "ON toc_email_tokens(account_id,purpose,issued_at DESC)"
            )
            metric_columns = {row["name"] for row in connection.execute("PRAGMA table_info(provider_request_metrics)")}
            if "response_mode" not in metric_columns:
                connection.execute("ALTER TABLE provider_request_metrics ADD COLUMN response_mode TEXT")
            if "score_operation" not in metric_columns:
                connection.execute("ALTER TABLE provider_request_metrics ADD COLUMN score_operation TEXT")
            if "score_duration_ms" not in metric_columns:
                connection.execute("ALTER TABLE provider_request_metrics ADD COLUMN score_duration_ms INTEGER CHECK(score_duration_ms IS NULL OR score_duration_ms >= 0)")
            if "score_status" not in metric_columns:
                connection.execute("ALTER TABLE provider_request_metrics ADD COLUMN score_status TEXT CHECK(score_status IS NULL OR score_status IN ('succeeded','failed','unknown'))")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_provider_metrics_score_profile "
                "ON provider_request_metrics(project_name, model_alias, operation, response_mode, channel_id, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_provider_metrics_score_profile_v2 "
                "ON provider_request_metrics(project_name, model_alias, COALESCE(score_operation,operation), response_mode, channel_id, created_at DESC)"
            )
            asset_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(asset_records)").fetchall()
            }
            if "asset_type" not in asset_columns:
                connection.execute(
                    "ALTER TABLE asset_records ADD COLUMN asset_type TEXT NOT NULL DEFAULT 'Image'"
                )
            if "content_type" not in asset_columns:
                connection.execute("ALTER TABLE asset_records ADD COLUMN content_type TEXT")
            if "media_metadata_json" not in asset_columns:
                connection.execute("ALTER TABLE asset_records ADD COLUMN media_metadata_json TEXT")
            columns = {row[1] for row in connection.execute("PRAGMA table_info(key_risk_incidents)")}
            for column in ("warned_through", "limited_at"):
                if column not in columns:
                    connection.execute(f"ALTER TABLE key_risk_incidents ADD COLUMN {column} INTEGER")
            if "closed_reason" not in columns:
                connection.execute("ALTER TABLE key_risk_incidents ADD COLUMN closed_reason TEXT")
            if "ark_video_safety_required" not in {row["name"] for row in connection.execute("PRAGMA table_info(projects)")}:
                connection.execute(
                    "ALTER TABLE projects ADD COLUMN ark_video_safety_required INTEGER NOT NULL DEFAULT 0 "
                    "CHECK(ark_video_safety_required IN (0,1))"
                )
            api_key_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(api_keys)").fetchall()
            }
            if "toc_account_id" not in api_key_columns:
                connection.execute(
                    "ALTER TABLE api_keys ADD COLUMN toc_account_id TEXT "
                    "REFERENCES toc_accounts(id) ON DELETE RESTRICT"
                )
            if "deleted_at" not in api_key_columns:
                connection.execute("ALTER TABLE api_keys ADD COLUMN deleted_at TEXT")
            if "customer_ref" not in api_key_columns:
                connection.execute("ALTER TABLE api_keys ADD COLUMN customer_ref TEXT")
            if "generation" not in api_key_columns:
                connection.execute("ALTER TABLE api_keys ADD COLUMN generation INTEGER NOT NULL DEFAULT 1")
            if "bound_ip" not in api_key_columns:
                connection.execute("ALTER TABLE api_keys ADD COLUMN bound_ip TEXT")
            # Invalidate both the grant and any open editor when the Key's
            # ownership changes. Rotating the secret does not change ownership.
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS revoke_reassigned_enterprise_key
                AFTER UPDATE OF project_name,customer_ref,toc_account_id ON api_keys
                WHEN OLD.project_name IS NOT NEW.project_name OR OLD.customer_ref IS NOT NEW.customer_ref
                  OR OLD.toc_account_id IS NOT NEW.toc_account_id
                BEGIN
                    UPDATE enterprise_workspaces SET revision=revision+1, updated_at=CURRENT_TIMESTAMP
                        WHERE id=(SELECT enterprise_id FROM enterprise_key_grants WHERE key_id=OLD.id);
                    UPDATE enterprise_projects SET full_project=0 WHERE project_name=OLD.project_name AND
                        enterprise_id=(SELECT enterprise_id FROM enterprise_key_grants WHERE key_id=OLD.id);
                    DELETE FROM enterprise_key_grants WHERE key_id=OLD.id;
                END
            """)
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS clear_reassigned_video_ip_labels
                AFTER UPDATE OF project_name,customer_ref,toc_account_id,status ON api_keys
                WHEN OLD.project_name IS NOT NEW.project_name OR OLD.customer_ref IS NOT NEW.customer_ref
                  OR OLD.toc_account_id IS NOT NEW.toc_account_id OR NEW.status='deleted'
                BEGIN
                    DELETE FROM ark_video_ip_labels WHERE key_id=OLD.id;
                    UPDATE api_key_access SET revision=revision+1
                        WHERE key_id=OLD.id AND OLD.project_name IS NOT NEW.project_name;
                END
            """)
            # A request may finish after a rotation, transfer or reactivation.
            # Never apply evidence for the old identity to a replacement.
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS api_key_generation
                AFTER UPDATE OF key_hash,project_name,customer_ref,toc_account_id,status ON api_keys
                WHEN OLD.key_hash IS NOT NEW.key_hash OR OLD.project_name IS NOT NEW.project_name
                  OR OLD.customer_ref IS NOT NEW.customer_ref OR OLD.toc_account_id IS NOT NEW.toc_account_id
                  OR (OLD.status!='active' AND NEW.status='active')
                BEGIN
                    UPDATE api_keys SET generation=OLD.generation+1 WHERE id=NEW.id;
                END
            """)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_api_keys_toc_account_status "
                "ON api_keys(toc_account_id,status,created_at DESC)"
            )
            toc_reservation_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(toc_usage_reservations)").fetchall()
            }
            if toc_reservation_columns and "review_reason" not in toc_reservation_columns:
                connection.execute("ALTER TABLE toc_usage_reservations ADD COLUMN review_reason TEXT")
            connection.execute("DROP INDEX IF EXISTS idx_toc_reservations_key_idempotency")
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_toc_reservations_key_idempotency "
                "ON toc_usage_reservations(account_id,api_key_id,operation,idempotency_key) "
                "WHERE idempotency_key IS NOT NULL"
            )
            request_log_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(request_logs)").fetchall()
            }
            request_log_definitions = {
                "request_id": "TEXT",
                "method": "TEXT",
                "path": "TEXT",
                "route_template": "TEXT",
                "model_alias": "TEXT",
                "request_params_json": "TEXT NOT NULL DEFAULT '{}'",
                "response_summary_json": "TEXT NOT NULL DEFAULT '{}'",
                "success": "INTEGER",
                "error_code": "TEXT",
                "error_message": "TEXT",
                "response_bytes": "INTEGER NOT NULL DEFAULT 0",
                "source_ip": "TEXT",
                "user_agent": "TEXT",
                "is_model_call": "INTEGER NOT NULL DEFAULT 0",
                "key_generation": "INTEGER",
                "key_prefix": "TEXT",
                "subject": "TEXT",
                "single_turn": "INTEGER",
            }
            if "log_type" not in request_log_columns:
                connection.execute(
                    "ALTER TABLE request_logs ADD COLUMN log_type TEXT NOT NULL DEFAULT 'http_legacy'"
                )
            for column, definition in request_log_definitions.items():
                if column not in request_log_columns:
                    connection.execute(f"ALTER TABLE request_logs ADD COLUMN {column} {definition}")
            connection.execute(
                "UPDATE request_logs SET success=CASE WHEN status_code < 400 THEN 1 ELSE 0 END "
                "WHERE success IS NULL"
            )
            connection.execute(
                "INSERT OR IGNORE INTO api_call_totals(id,requests_total,errors_total) "
                "SELECT 1,COUNT(*),COALESCE(SUM(CASE WHEN success=0 THEN 1 ELSE 0 END),0) "
                "FROM request_logs WHERE log_type IN ('http','http_legacy')"
            )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_request_logs_request_id "
                "ON request_logs(request_id) WHERE request_id IS NOT NULL"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_request_logs_key_created "
                "ON request_logs(api_key_id, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_request_logs_risk_queue ON request_logs(id) "
                "WHERE log_type='http' AND key_generation IS NOT NULL"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_request_logs_project_created "
                "ON request_logs(project_name, created_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_request_logs_http_filters "
                "ON request_logs(log_type, success, is_model_call, created_at DESC)"
            )
            # Before pruning, recover failures still present in pre-upgrade logs.
            if connection.execute(
                "INSERT OR IGNORE INTO app_migrations(id) VALUES ('failed-model-requests-v1')"
            ).rowcount:
                # Old image and ASR logs lack task IDs. Their failed tasks
                # already appear in history, so do not count the HTTP rows too.
                connection.execute(_CAPTURE_MODEL_FAILURES + """
                    AND route_template NOT IN ('/v1/images/generations','/v1/images/tasks',
                                               '/v1/audio/transcriptions')
                """)
            connection.execute(
                "DELETE FROM request_logs WHERE created_at < datetime('now', ?)",
                (f"-{self.REQUEST_LOG_RETENTION_DAYS} days",),
            )
            audit_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(admin_audit_logs)").fetchall()
            }
            if "actor_id" not in audit_columns:
                connection.execute("ALTER TABLE admin_audit_logs ADD COLUMN actor_id TEXT")
            if "outcome" not in audit_columns:
                connection.execute(
                    "ALTER TABLE admin_audit_logs ADD COLUMN outcome TEXT NOT NULL DEFAULT 'success'"
                )
            if "user_agent" not in audit_columns:
                connection.execute("ALTER TABLE admin_audit_logs ADD COLUMN user_agent TEXT")
            user_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(admin_users)").fetchall()
            }
            for column, definition in {
                "totp_secret_encrypted": "TEXT",
                "totp_pending_secret_encrypted": "TEXT",
                "totp_pending_session_id": "TEXT",
                "totp_pending_expires_at": "INTEGER",
                "totp_enabled_at": "TEXT",
                "totp_last_timecode": "INTEGER",
                "login_totp_bypass": "INTEGER NOT NULL DEFAULT 0 CHECK(login_totp_bypass IN (0,1))",
            }.items():
                if column not in user_columns:
                    connection.execute(f"ALTER TABLE admin_users ADD COLUMN {column} {definition}")
            session_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(admin_sessions)").fetchall()
            }
            if "mfa_verified" not in session_columns:
                connection.execute(
                    "ALTER TABLE admin_sessions ADD COLUMN mfa_verified INTEGER NOT NULL DEFAULT 0"
                )
            inference_task_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(inference_tasks)").fetchall()
            }
            if inference_task_columns and "upstream_model" not in inference_task_columns:
                connection.execute(
                    "ALTER TABLE inference_tasks ADD COLUMN upstream_model TEXT NOT NULL DEFAULT ''"
                )
            if inference_task_columns and "upstream_task_id" not in inference_task_columns:
                connection.execute("ALTER TABLE inference_tasks ADD COLUMN upstream_task_id TEXT")
            provider_channel_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(provider_channels)").fetchall()
            }
            if provider_channel_columns and "deleted_at" not in provider_channel_columns:
                connection.execute("ALTER TABLE provider_channels ADD COLUMN deleted_at TEXT")
            if provider_channel_columns and "legacy_retired_at" not in provider_channel_columns:
                connection.execute("ALTER TABLE provider_channels ADD COLUMN legacy_retired_at TEXT")
            if provider_channel_columns and "max_qps" not in provider_channel_columns:
                connection.execute(
                    "ALTER TABLE provider_channels ADD COLUMN max_qps INTEGER CHECK(max_qps IS NULL OR max_qps > 0)"
                )
            if provider_channel_columns and "max_concurrency" not in provider_channel_columns:
                connection.execute(
                    "ALTER TABLE provider_channels ADD COLUMN max_concurrency INTEGER "
                    "CHECK(max_concurrency IS NULL OR max_concurrency > 0)"
                )
            model_catalog_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(model_catalog)").fetchall()
            }
            binding_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(project_model_bindings)").fetchall()
            }
            if "version" not in binding_columns:
                connection.execute("ALTER TABLE project_model_bindings ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
            if model_catalog_columns and "upstream_model" not in model_catalog_columns:
                connection.execute(
                    "ALTER TABLE model_catalog ADD COLUMN upstream_model TEXT NOT NULL DEFAULT ''"
                )
            if inference_task_columns and "billing_metadata_json" not in inference_task_columns:
                connection.execute(
                    "ALTER TABLE inference_tasks ADD COLUMN billing_metadata_json TEXT NOT NULL DEFAULT '{}'"
                )
            inference_usage_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(inference_usage)").fetchall()
            }
            if inference_usage_columns and "input_characters" not in inference_usage_columns:
                connection.execute("ALTER TABLE inference_usage ADD COLUMN input_characters INTEGER")
            if inference_usage_columns and "audio_seconds" not in inference_usage_columns:
                connection.execute("ALTER TABLE inference_usage ADD COLUMN audio_seconds REAL")
            if inference_usage_columns and "cached_input_tokens" not in inference_usage_columns:
                connection.execute("ALTER TABLE inference_usage ADD COLUMN cached_input_tokens INTEGER")
            if inference_usage_columns and "usage_dimension" not in inference_usage_columns:
                connection.execute("ALTER TABLE inference_usage ADD COLUMN usage_dimension TEXT")
            if inference_usage_columns and "meter_policy_started_at" not in inference_usage_columns:
                connection.execute("ALTER TABLE inference_usage ADD COLUMN meter_policy_started_at INTEGER")
            billing_item_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(billing_usage_items)").fetchall()
            }
            if billing_item_columns and "late_from_month" not in billing_item_columns:
                connection.execute("ALTER TABLE billing_usage_items ADD COLUMN late_from_month TEXT")
            if billing_item_columns and "rate_policy_month" not in billing_item_columns:
                connection.execute("ALTER TABLE billing_usage_items ADD COLUMN rate_policy_month TEXT")
            component_columns = {row["name"] for row in connection.execute("PRAGMA table_info(billing_usage_components)")}
            if component_columns and "sales_rate_id" not in component_columns:
                connection.execute("ALTER TABLE billing_usage_components ADD COLUMN sales_rate_id TEXT REFERENCES billing_sales_rates(id) ON DELETE RESTRICT")
            if "reference_rate_id" not in component_columns:
                connection.execute("ALTER TABLE billing_usage_components ADD COLUMN reference_rate_id TEXT REFERENCES billing_reference_rates(legacy_rate_id) ON DELETE RESTRICT")
            line_columns = {row["name"] for row in connection.execute("PRAGMA table_info(billing_statement_lines)")}
            if "price_source" not in line_columns:
                connection.execute("ALTER TABLE billing_statement_lines ADD COLUMN price_source TEXT")
            billing_adjustment_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(billing_adjustments)").fetchall()
            }
            if billing_adjustment_columns and "adjustment_type" not in billing_adjustment_columns:
                connection.execute(
                    "ALTER TABLE billing_adjustments ADD COLUMN adjustment_type TEXT NOT NULL DEFAULT 'manual'"
                )
            if billing_adjustment_columns and "source_item_id" not in billing_adjustment_columns:
                connection.execute("ALTER TABLE billing_adjustments ADD COLUMN source_item_id TEXT")
                connection.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_billing_adjustments_source_item "
                    "ON billing_adjustments(source_item_id) WHERE source_item_id IS NOT NULL"
                )
            connection.execute(
                "INSERT OR IGNORE INTO system_monitor_settings(id) VALUES (1)"
            )
            connection.execute(
                "INSERT OR IGNORE INTO system_monitor_state(id) VALUES (1)"
            )
            # Mark only channels that existed before this migration. Future
            # MaxModel channels keep a NULL marker across every later startup.
            maxmodel_channel_migration = "maxmodel-existing-channels-history-v1"
            if not connection.execute(
                "SELECT 1 FROM app_migrations WHERE id=?", (maxmodel_channel_migration,)
            ).fetchone():
                connection.execute(
                    "UPDATE provider_channels SET status='disabled',legacy_retired_at=CURRENT_TIMESTAMP,"
                    "updated_at=CURRENT_TIMESTAMP WHERE provider='maxmodel' AND legacy_retired_at IS NULL"
                )
                connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (maxmodel_channel_migration,))
            # The legacy image2.0 alias originally used direct OpenAI access.
            # Clear those bindings before the alias migration so an existing
            # OpenAI key can never be sent to MaxModel by mistake. Bindings that
            # already use MaxModel are migrated to gpt-image-2 below.
            legacy_image_row = connection.execute(
                "SELECT provider FROM model_catalog WHERE alias='image2.0'"
            ).fetchone()
            if legacy_image_row is not None and legacy_image_row["provider"] != "maxmodel":
                connection.execute(
                    "DELETE FROM project_model_bindings WHERE model_alias='image2.0'"
                )
            for alias, display_name, provider, modality, protocol, upstream_model, capabilities in BUILTIN_MODEL_CATALOG:
                # Some official snapshot IDs were formerly retired aliases. Let
                # the one-time history-preserving alias migrations run first;
                # the current MaxModel IDs are reintroduced below afterward.
                if alias in _MAXMODEL_ONLY_MODEL_ALIASES:
                    continue
                connection.execute(
                    "INSERT INTO model_catalog "
                    "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json) "
                    "VALUES (?,?,?,?,?,?,?) ON CONFLICT(alias) DO UPDATE SET "
                    "display_name=excluded.display_name,provider=excluded.provider,"
                    "modality=excluded.modality,protocol=excluded.protocol,"
                    "upstream_model=excluded.upstream_model,"
                    "capabilities_json=excluded.capabilities_json,updated_at=CURRENT_TIMESTAMP",
                    (
                        alias,
                        display_name,
                        provider,
                        modality,
                        protocol,
                        upstream_model,
                        json.dumps(capabilities, separators=(",", ":")),
                    ),
                )
            # Retired or unavailable models remain in historical task/usage rows,
            # but are hidden from catalogs and cannot receive new traffic.
            disabled_placeholders = ",".join("?" for _ in BUILTIN_DISABLED_MODEL_ALIASES)
            connection.execute(
                "UPDATE model_catalog SET enabled=0,updated_at=CURRENT_TIMESTAMP "
                f"WHERE alias IN ({disabled_placeholders})",
                tuple(sorted(BUILTIN_DISABLED_MODEL_ALIASES)),
            )
            # Convert the legacy NOT NULL channel_id/upstream_model columns first.
            # Alias replacements insert group-only bindings, and retirement needs
            # to see members even on the very first single-channel upgrade.
            group_migration = "project-model-channel-groups-v1"
            if not connection.execute("SELECT 1 FROM app_migrations WHERE id=?", (group_migration,)).fetchone():
                if "channel_id" in binding_columns:
                    connection.execute(
                        "INSERT INTO project_model_channels(project_name,model_alias,channel_id,weight) "
                        "SELECT b.project_name,b.model_alias,b.channel_id,1 FROM project_model_bindings b "
                        "WHERE NOT EXISTS (SELECT 1 FROM project_model_channels g "
                        "WHERE g.project_name=b.project_name AND g.model_alias=b.model_alias)"
                    )
                connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (group_migration,))
            routing_migration = "weighted-model-routing-remove-primary-v2"
            if not connection.execute("SELECT 1 FROM app_migrations WHERE id=?", (routing_migration,)).fetchone():
                connection.execute("DROP INDEX IF EXISTS idx_project_model_bindings_channel")
                channel_members = connection.execute(
                    "SELECT project_name,model_alias,channel_id,weight FROM project_model_channels"
                ).fetchall()
                connection.execute("DROP TABLE project_model_channels")
                legacy_binding_columns = {
                    row["name"] for row in connection.execute("PRAGMA table_info(project_model_bindings)")
                }
                if {"channel_id", "upstream_model", "group_managed"} & legacy_binding_columns:
                    connection.execute(
                        "CREATE TABLE project_model_bindings_new ("
                        "project_name TEXT NOT NULL,model_alias TEXT NOT NULL,"
                        "enabled INTEGER NOT NULL DEFAULT 1,updated_by TEXT,"
                        "updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,version INTEGER NOT NULL DEFAULT 1,"
                        "PRIMARY KEY(project_name,model_alias),"
                        "FOREIGN KEY(project_name) REFERENCES projects(name) ON DELETE CASCADE,"
                        "FOREIGN KEY(model_alias) REFERENCES model_catalog(alias) ON DELETE RESTRICT)"
                    )
                    connection.execute(
                        "INSERT INTO project_model_bindings_new "
                        "(project_name,model_alias,enabled,updated_by,updated_at,version) "
                        "SELECT project_name,model_alias,enabled,updated_by,updated_at,version "
                        "FROM project_model_bindings"
                    )
                    connection.execute("DROP TABLE project_model_bindings")
                    connection.execute(
                        "ALTER TABLE project_model_bindings_new RENAME TO project_model_bindings"
                    )
                connection.execute(
                    "CREATE TABLE project_model_channels ("
                    "project_name TEXT NOT NULL,model_alias TEXT NOT NULL,channel_id TEXT NOT NULL,"
                    "weight INTEGER NOT NULL DEFAULT 1 CHECK(weight BETWEEN 1 AND 10000),"
                    "PRIMARY KEY(project_name,model_alias,channel_id),"
                    "FOREIGN KEY(project_name,model_alias) REFERENCES project_model_bindings(project_name,model_alias) ON UPDATE CASCADE ON DELETE CASCADE,"
                    "FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE RESTRICT)"
                )
                connection.executemany(
                    "INSERT INTO project_model_channels(project_name,model_alias,channel_id,weight) "
                    "VALUES (?,?,?,?)",
                    [tuple(member) for member in channel_members],
                )
                connection.execute(
                    "CREATE INDEX idx_project_model_channels_channel_id "
                    "ON project_model_channels(channel_id)"
                )
                connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (routing_migration,))
            binding_columns = {row["name"] for row in connection.execute("PRAGMA table_info(project_model_bindings)")}
            if "routing_mode" not in binding_columns:
                connection.execute("ALTER TABLE project_model_bindings ADD COLUMN routing_mode TEXT NOT NULL DEFAULT 'manual' CHECK(routing_mode IN ('manual','automatic'))")
            # ModelTop now serves only its three GPT Image models. Remove its
            # retired video channels from persisted project groups, while keeping
            # the shared Dreamina aliases available through BytePlus. Historical
            # inference tasks and usage rows keep their pinned channel unchanged.
            retired_video_placeholders = ",".join("?" for _ in MODELTOP_RETIRED_VIDEO_ALIASES)
            retired_groups = connection.execute(
                "SELECT DISTINCT g.project_name,g.model_alias FROM project_model_channels g "
                "JOIN provider_channels c ON c.id=g.channel_id "
                f"WHERE g.model_alias IN ({retired_video_placeholders}) AND c.provider='modeltop'",
                MODELTOP_RETIRED_VIDEO_ALIASES,
            ).fetchall()
            if retired_groups:
                connection.execute(
                    "DELETE FROM project_model_channels WHERE model_alias IN ("
                    f"{retired_video_placeholders}) AND channel_id IN ("
                    "SELECT id FROM provider_channels WHERE provider='modeltop')",
                    MODELTOP_RETIRED_VIDEO_ALIASES,
                )
                for group in retired_groups:
                    connection.execute(
                        "UPDATE project_model_bindings SET enabled=CASE WHEN EXISTS ("
                        "SELECT 1 FROM project_model_channels WHERE project_name=? AND model_alias=?"
                        ") THEN enabled ELSE 0 END,version=version+1,updated_at=CURRENT_TIMESTAMP "
                        "WHERE project_name=? AND model_alias=?",
                        (group["project_name"], group["model_alias"], group["project_name"], group["model_alias"]),
                    )
            _migrate_deepseek_flash(connection)
            # Run after channel-group conversion so member/health rows cascade.
            # A rollback may have restored old catalog rows, even after an earlier upgrade.
            retirement = "ark-models-2026-11-24"
            first_upgrade = not connection.execute(
                "SELECT 1 FROM app_migrations WHERE id=?", (retirement,)
            ).fetchone()
            for alias in sorted(ARK_RETIRED_ALIASES):
                if connection.execute(
                    "SELECT 1 FROM model_catalog WHERE alias=? AND provider='volcengine_ark' AND (enabled=1 OR ?)",
                    (alias, first_upgrade),
                ).fetchone():
                    _retire_model(connection, alias)
            if first_upgrade:
                connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (retirement,))
            removed_placeholders = ",".join("?" for _ in BUILTIN_REMOVED_MODEL_ALIASES)
            removed_aliases = tuple(sorted(BUILTIN_REMOVED_MODEL_ALIASES))
            for table in (
                "api_key_model_permissions",
                "project_model_bindings",
                "billing_model_rates",
            ):
                connection.execute(
                    f"DELETE FROM {table} WHERE model_alias IN ({removed_placeholders})",
                    removed_aliases,
                )
            connection.execute(
                "DELETE FROM model_catalog "
                f"WHERE alias IN ({removed_placeholders}) "
                "AND NOT EXISTS (SELECT 1 FROM inference_tasks t WHERE t.model_alias=model_catalog.alias) "
                "AND NOT EXISTS (SELECT 1 FROM inference_usage u WHERE u.model_alias=model_catalog.alias) "
                "AND NOT EXISTS (SELECT 1 FROM billing_usage_items b WHERE b.model_alias=model_catalog.alias)",
                removed_aliases,
            )
            # Public aliases are canonical identifiers, not loose compatibility names.
            # Migrate stored references atomically before deleting a superseded alias;
            # requests using the old value are rejected after startup.
            for legacy_alias, canonical_alias in BUILTIN_MODEL_ALIAS_MIGRATIONS:
                if not connection.execute(
                    "SELECT 1 FROM model_catalog WHERE alias=?", (legacy_alias,)
                ).fetchone():
                    continue
                connection.execute(
                    "DELETE FROM project_model_bindings WHERE model_alias=? AND EXISTS ("
                    "SELECT 1 FROM project_model_bindings current WHERE current.project_name="
                    "project_model_bindings.project_name AND current.model_alias=?)",
                    (legacy_alias, canonical_alias),
                )
                connection.execute(
                    "DELETE FROM api_key_model_permissions WHERE model_alias=? AND EXISTS ("
                    "SELECT 1 FROM api_key_model_permissions current WHERE current.api_key_id="
                    "api_key_model_permissions.api_key_id AND current.model_alias=?)",
                    (legacy_alias, canonical_alias),
                )
                duplicate_rates = connection.execute(
                    "SELECT legacy.id,canonical.id FROM billing_model_rates legacy "
                    "JOIN billing_model_rates canonical ON canonical.model_alias=? "
                    "AND canonical.metric=legacy.metric AND canonical.resolution=legacy.resolution "
                    "AND canonical.effective_month=legacy.effective_month "
                    "WHERE legacy.model_alias=?",
                    (canonical_alias, legacy_alias),
                ).fetchall()
                for legacy_rate_id, canonical_rate_id in duplicate_rates:
                    connection.execute(
                        "UPDATE billing_usage_components SET rate_id=? WHERE rate_id=?",
                        (canonical_rate_id, legacy_rate_id),
                    )
                    connection.execute(
                        "DELETE FROM billing_model_rates WHERE id=?", (legacy_rate_id,)
                    )
                for table in (
                    "project_model_bindings",
                    "api_key_model_permissions",
                    "inference_tasks",
                    "inference_usage",
                    "billing_model_rates",
                    "billing_usage_items",
                    "billing_statement_lines",
                ):
                    connection.execute(
                        f"UPDATE {table} SET model_alias=? WHERE model_alias=?",
                        (canonical_alias, legacy_alias),
                    )
                connection.execute("DELETE FROM model_catalog WHERE alias=?", (legacy_alias,))
            for alias, display_name, provider, modality, protocol, upstream_model, capabilities in MAXMODEL_MODEL_CATALOG:
                if alias not in _MAXMODEL_ONLY_MODEL_ALIASES:
                    continue
                connection.execute(
                    "INSERT INTO model_catalog "
                    "(alias,display_name,provider,modality,protocol,upstream_model,capabilities_json,enabled) "
                    "VALUES (?,?,?,?,?,?,?,1) ON CONFLICT(alias) DO UPDATE SET "
                    "display_name=excluded.display_name,provider=excluded.provider,"
                    "modality=excluded.modality,protocol=excluded.protocol,"
                    "upstream_model=excluded.upstream_model,capabilities_json=excluded.capabilities_json,"
                    "enabled=1,updated_at=CURRENT_TIMESTAMP",
                    (alias, display_name, provider, modality, protocol, upstream_model,
                     json.dumps(capabilities, separators=(",", ":"))),
                )
            official_rate_migration = f"official-volcengine-rates-{VOLCENGINE_RATE_VERSION}"
            if not connection.execute(
                "SELECT 1 FROM app_migrations WHERE id=?", (official_rate_migration,)
            ).fetchone():
                _seed_official_rates(
                    connection,
                    actor=f"system:volcengine:{VOLCENGINE_RATE_VERSION}",
                    effective_month=VOLCENGINE_RATE_EFFECTIVE_MONTH,
                    card=VOLCENGINE_SEPTEMBER_RATES,
                )
                connection.execute(
                    "INSERT INTO app_migrations(id) VALUES (?)", (official_rate_migration,)
                )
            byteplus_rate_migration = f"official-byteplus-rates-{BYTEPLUS_RATE_VERSION}"
            if not connection.execute(
                "SELECT 1 FROM app_migrations WHERE id=?", (byteplus_rate_migration,)
            ).fetchone():
                _seed_official_rates(
                    connection,
                    actor=f"system:byteplus:{BYTEPLUS_RATE_VERSION}",
                    effective_month=BYTEPLUS_RATE_EFFECTIVE_MONTH,
                    card=OFFICIAL_BYTEPLUS_RATES,
                )
                connection.execute(
                    "INSERT INTO app_migrations(id) VALUES (?)", (byteplus_rate_migration,)
                )
            modeltop_migration = f"official-modeltop-rates-{MODELTOP_RATE_VERSION}"
            if not connection.execute("SELECT 1 FROM app_migrations WHERE id=?", (modeltop_migration,)).fetchone():
                _seed_official_rates(connection, actor=f"system:modeltop:{MODELTOP_RATE_VERSION}",
                                     effective_month=MODELTOP_RATE_EFFECTIVE_MONTH, card=MODELTOP_RATES)
                connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (modeltop_migration,))
            vega_migration = f"vega-catalog-rates-{VEGA_VERSION}"
            if not connection.execute("SELECT 1 FROM app_migrations WHERE id=?", (vega_migration,)).fetchone():
                _seed_official_rates(connection, actor=f"system:vega:{VEGA_VERSION}",
                                     effective_month="2026-10", card=VEGA_RATES)
                connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (vega_migration,))
            image_vl_migration = "vega-image-vl-rates-2026-10-22"
            if not connection.execute("SELECT 1 FROM app_migrations WHERE id=?", (image_vl_migration,)).fetchone():
                _seed_official_rates(connection, actor="system:vega-image-vl:2026-10-22", effective_month="2026-10",
                                     card={**VEGA_IMAGE_RATES, **VEGA_VL_RATES})
                connection.execute("INSERT INTO app_migrations(id) VALUES (?)", (image_vl_migration,))
            _migrate_sales_rate_snapshots(connection)
            _separate_system_reference_rates_from_sales(connection)
            connection.executemany("""
                INSERT INTO billing_reference_rates
                    (legacy_rate_id,model_alias,metric,dimension,effective_month,unit_size,unit_price_micros,source)
                VALUES (?,?,'audio_second',?,?,60,?,?) ON CONFLICT(legacy_rate_id) DO NOTHING
            """, [(f"ark:{ark_audio.VERSION}:{ark_audio.ALIAS}:{dim}", ark_audio.ALIAS, dim,
                   ark_audio.VERSION[:7], int(price * 1_000_000), f"system:volcengine:{ark_audio.VERSION}")
                  for dim, price in ark_audio.PRICES.items()])
            for alias, rules in {**SEEDANCE_DECEMBER_RATES, **SEEDREAM_DECEMBER_RATES}.items():
                version = seedream.VERSION if alias in SEEDREAM_DECEMBER_RATES else seedance_rate_version(alias)
                for metric, dimension, unit, price in rules:
                    connection.execute("""
                        INSERT INTO billing_reference_rates
                            (legacy_rate_id,model_alias,metric,dimension,effective_month,unit_size,unit_price_micros,source)
                        SELECT ?,?,?,?,?,?,?,? WHERE EXISTS (SELECT 1 FROM model_catalog WHERE alias=?)
                        ON CONFLICT(legacy_rate_id) DO NOTHING
                    """, (f"ark:{version}:{alias}:{dimension}", alias, metric, dimension,
                          version[:7], unit, int(price * 1_000_000), f"system:volcengine:{version}", alias))
            # New list prices are references only. Do not replay the legacy sales migration.
            connection.executemany(
                "INSERT INTO billing_reference_rates(legacy_rate_id,model_alias,metric,dimension,"
                "effective_month,unit_size,unit_price_micros,source) VALUES(?,?,?,?,?,?,?,?) "
                "ON CONFLICT(legacy_rate_id) DO NOTHING",
                [
                    (f"ark:{ark_coze.ALIAS}:{COZE_RATE_VERSION}:{metric}", ark_coze.ALIAS,
                     metric, dimension, COZE_RATE_VERSION[:7], unit, int(price * 1_000_000),
                     f"system:volcengine:{COZE_RATE_VERSION}")
                    for metric, dimension, unit, price in COZE_RATES
                ],
            )
            connection.execute("UPDATE api_keys SET status = 'disabled' WHERE status = 'revoked'")
            # A process can stop after reserving quota but before committing or rolling it
            # back. No requests are in flight during startup, so all persisted reservations
            # are orphaned and can be released safely.
            from .minute_limits import settle_tokens
            for row in connection.execute(
                "SELECT DISTINCT reservation_id FROM quota_reservations WHERE metric='tpm'"
            ).fetchall():
                settle_tokens(connection, row[0])
            reservations = connection.execute(
                "SELECT scope_type, scope_id, metric, window_start, amount FROM quota_reservations"
            ).fetchall()
            for reservation in reservations:
                connection.execute(
                    "UPDATE quota_usage_windows SET reserved=MAX(0,reserved-?) "
                    "WHERE scope_type=? AND scope_id=? AND metric=? AND window_start=?",
                    (
                        reservation["amount"], reservation["scope_type"], reservation["scope_id"],
                        reservation["metric"], reservation["window_start"],
                    ),
                )
            connection.execute("DELETE FROM quota_reservations")
            # Create after legacy channel-group rebuilds, which replace their parent table.
            # Dedicated Ark accounts are selected by server policy, never added
            # to the shared member list. Keep their circuit breakers independent.
            for table, constraints in (
                ("channel_health", """FOREIGN KEY(project_name,model_alias,channel_id)
                    REFERENCES project_model_channels(project_name,model_alias,channel_id)
                    ON UPDATE CASCADE ON DELETE CASCADE"""),
                ("asset_channel_health", """FOREIGN KEY(project_name,model_alias)
                    REFERENCES project_model_bindings(project_name,model_alias)
                    ON UPDATE CASCADE ON DELETE CASCADE,
                    FOREIGN KEY(channel_id) REFERENCES provider_channels(id) ON DELETE CASCADE"""),
            ):
                connection.execute(f"""
                    CREATE TABLE IF NOT EXISTS {table} (
                        project_name TEXT NOT NULL,
                        model_alias TEXT NOT NULL,
                        channel_id TEXT NOT NULL,
                        state TEXT NOT NULL DEFAULT 'healthy' CHECK(state IN ('healthy','open','half_open')),
                        failure_count INTEGER NOT NULL DEFAULT 0 CHECK(failure_count >= 0),
                        last_error_class TEXT,
                        last_failure_at REAL,
                        cooldown_until REAL,
                        probe_token TEXT,
                        probe_expires_at REAL,
                        generation INTEGER NOT NULL DEFAULT 0,
                        PRIMARY KEY(project_name,model_alias,channel_id),
                        {constraints}
                    )
                """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_channel_health_cooldown ON channel_health(state,cooldown_until)")

    def start_reuse(self) -> None:
        # Only the lifespan thread borrows this handle. Nested transactions
        # and worker threads always get their own SQLite connection.
        self._owner_thread = threading.get_ident()

    def stop_reuse(self) -> None:
        self._owner_thread = None
        if self._idle is not None:
            self._idle.close()
            self._idle = None

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        started = time.monotonic()
        owner = self._owner_thread == threading.get_ident()
        connection = None
        if owner:
            connection, self._idle = self._idle, None
        try:
            if connection is None:
                connection = sqlite3.connect(self.path, timeout=10)
                connection.row_factory = sqlite3.Row
                connection.execute("PRAGMA foreign_keys = ON")
                connection.execute("PRAGMA journal_mode = WAL")
            yield connection
            connection.commit()
            if owner and self._idle is None and self._owner_thread is not None:
                self._idle, connection = connection, None
        finally:
            # Closing discards any uncommitted work, including on cancellation.
            if connection is not None:
                connection.close()
            self.metrics.database(time.monotonic() - started)

    def write_admin_audit(
        self,
        *,
        actor: str,
        actor_id: str | None,
        source_ip: str | None,
        user_agent: str | None,
        action: str,
        target_type: str,
        target_id: str,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        outcome: str = "success",
        connection: sqlite3.Connection | None = None,
    ) -> None:
        parameters = (
            actor,
            actor_id,
            source_ip,
            (user_agent or "")[:512] or None,
            action,
            target_type,
            target_id,
            json.dumps(before, ensure_ascii=False, separators=(",", ":")) if before is not None else None,
            json.dumps(after, ensure_ascii=False, separators=(",", ":")) if after is not None else None,
            outcome,
        )
        sql = (
            "INSERT INTO admin_audit_logs "
            "(actor,actor_id,source_ip,user_agent,action,target_type,target_id,before_json,after_json,outcome) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)"
        )
        if connection is not None:
            connection.execute(sql, parameters)
            return
        with self.connect() as owned_connection:
            owned_connection.execute(sql, parameters)

    @staticmethod
    def _dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row else None

    def list_projects(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT p.name, p.display_name AS displayName, p.description, p.created_at AS createdAt,
                    v.upstream_name AS volcProjectName, substr(v.account_id,-4) AS volcAccountSuffix,
                    v.user_name AS volcUserName, v.enabled AS volcEnabled,
                    p.ark_video_safety_required AS arkVideoSafetyRequired,
                    COUNT(k.id) AS keyCount,
                    SUM(CASE WHEN k.status = 'active' THEN 1 ELSE 0 END) AS activeKeyCount,
                    (SELECT COUNT(*) FROM asset_records a
                     WHERE a.project_name = p.name AND a.status != 'deleted') AS activeAssetCount
                FROM projects p LEFT JOIN volcengine_credentials v ON p.volc_credential_id=v.id
                LEFT JOIN api_keys k
                    ON k.project_name = p.name AND k.status != 'deleted'
                GROUP BY p.name ORDER BY p.created_at DESC
            """).fetchall()
        projects = [{k: row[k] for k in row.keys() if not k.startswith("volc") or row[k] is not None} for row in rows]
        for project in projects:
            project["arkVideoSafetyRequired"] = bool(project["arkVideoSafetyRequired"])
        return projects

    def upstream_project_name(self, name: str) -> str:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT v.upstream_name FROM projects p JOIN volcengine_credentials v "
                "ON p.volc_credential_id=v.id WHERE p.name=?", (name,)
            ).fetchone()
        return row[0] if row else name

    def create_project(self, name: str, display_name: str, description: str) -> dict[str, Any]:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM projects WHERE name=? COLLATE NOCASE", (name,)).fetchone():
                raise ApiError("项目标识已存在", 409, "project_exists")
            if connection.execute(
                "SELECT 1 FROM customer_onboardings WHERE project_name=? AND stage='project'", (name,)
            ).fetchone():
                raise ApiError("此项目有待处理的开通单，请在客户开通中心确认", 409, "onboarding_pending")
            self.insert_project(connection, name, display_name, description)
        return {"name": name, "displayName": display_name, "description": description}

    def insert_project(
        self, connection: sqlite3.Connection, name: str, display_name: str, description: str,
        *, volc_credential_id: str | None = None,
    ) -> None:
        # Only new enterprise projects opt in. Keep the schema default compatible
        # with legacy databases and preserve all existing administrator choices.
        require_video_id = name.casefold() != self._personal_project
        connection.execute(
            "INSERT INTO projects (name, display_name, description, volc_credential_id, ark_video_safety_required) "
            "VALUES (?, ?, ?, ?, ?)",
            (name, display_name, description, volc_credential_id, require_video_id),
        )

    def resolve_project_name(self, name: str) -> str | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT name FROM projects WHERE name = ? COLLATE NOCASE",
                (name,),
            ).fetchone()
        return row["name"] if row else None

    def delete_project(self, name: str, *, actor: dict | None = None) -> dict[str, Any] | None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT p.name,p.volc_credential_id,v.version FROM projects p "
                "LEFT JOIN volcengine_credentials v ON v.id=p.volc_credential_id WHERE p.name=? COLLATE NOCASE",
                (name,),
            ).fetchone()
            if row is None:
                return None
            canonical_name = row["name"]
            self.check_project_ready(connection, canonical_name)
            key_count = connection.execute(
                "SELECT COUNT(*) FROM api_keys WHERE project_name = ? AND status != 'deleted'",
                (canonical_name,),
            ).fetchone()[0]
            asset_count = connection.execute(
                "SELECT COUNT(*) FROM asset_records WHERE project_name = ? AND status != 'deleted'",
                (canonical_name,),
            ).fetchone()[0]
            channel_count = connection.execute(
                "SELECT COUNT(*) FROM provider_channels WHERE project_name = ? AND deleted_at IS NULL",
                (canonical_name,),
            ).fetchone()[0]
            billing_count = connection.execute(
                "SELECT COUNT(*) FROM billing_statements WHERE project_name=?",
                (canonical_name,),
            ).fetchone()[0]
            history_count = connection.execute(
                "SELECT (SELECT COUNT(*) FROM request_logs WHERE project_name=?) + "
                "(SELECT COUNT(*) FROM api_keys WHERE project_name=? AND status='deleted') + "
                "(SELECT COUNT(*) FROM enterprise_credit_scopes WHERE project_name=?) + "
                "(SELECT COUNT(*) FROM ark_official_keys WHERE project_name=?)",
                (canonical_name, canonical_name, canonical_name, canonical_name),
            ).fetchone()[0]
            if key_count or asset_count or channel_count or billing_count or history_count:
                return {
                    "deleted": False,
                    "projectName": canonical_name,
                    "keyCount": key_count,
                    "assetCount": asset_count,
                    "channelCount": channel_count,
                    "billingCount": billing_count,
                    "historyCount": history_count,
                }
            connection.execute(
                "DELETE FROM quota_reservations WHERE scope_type='project' AND scope_id=?",
                (canonical_name,),
            )
            connection.execute(
                "DELETE FROM quota_usage_windows WHERE scope_type='project' AND scope_id=?",
                (canonical_name,),
            )
            # Billing terms are mutable configuration, not invoice history. They
            # must not leave a foreign-key tombstone when a never-billed project
            # is intentionally removed.
            connection.execute(
                "DELETE FROM project_billing_terms WHERE project_name=?", (canonical_name,)
            )
            if row["volc_credential_id"]:
                connection.execute(
                    "UPDATE volcengine_credentials SET revision=revision+1 WHERE id=?",
                    (row["volc_credential_id"],),
                )
                if actor:
                    self.write_admin_audit(
                        **actor, connection=connection, action="volc.unbind", target_type="volc_credential",
                        target_id=row["volc_credential_id"], after={"localName": canonical_name, "version": row["version"]},
                    )
            connection.execute("DELETE FROM projects WHERE name = ?", (canonical_name,))
        return {
            "deleted": True,
            "projectName": canonical_name,
            "keyCount": 0,
            "assetCount": 0,
            "channelCount": 0,
            "billingCount": 0,
            "historyCount": 0,
        }

    def project_exists(self, name: str) -> bool:
        with self.connect() as connection:
            return connection.execute(
                "SELECT 1 FROM projects WHERE name = ? COLLATE NOCASE",
                (name,),
            ).fetchone() is not None

    _KEY_LIST = """
        SELECT k.id,k.name,k.key_prefix AS keyPrefix,k.status,k.created_at AS createdAt,k.last_used_at AS lastUsedAt,
            k.project_name AS projectName,k.toc_account_id IS NOT NULL AS isPersonal,
            k.customer_ref AS customerRef,k.toc_account_id AS accountId,
            EXISTS(SELECT 1 FROM customer_onboardings ob WHERE ob.issued_key_id=k.id) AS projectFixed,
            strftime('%Y-%m-%dT%H:%M:%SZ',COALESCE(MIN(p.operator_expiry,p.owner_expiry),
                p.operator_expiry,p.owner_expiry),'unixepoch') AS effectiveExpiresAt,
            (COALESCE(p.operator_networks,'')!='' OR COALESCE(p.owner_networks,'')!='') AS hasIpLimits
        FROM api_keys k LEFT JOIN api_key_access p ON p.key_id=k.id WHERE k.status!='deleted'
    """

    def list_api_keys(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(self._KEY_LIST + " ORDER BY k.created_at DESC,k.id").fetchall()
        return [dict(row, isPersonal=bool(row["isPersonal"]), hasIpLimits=bool(row["hasIpLimits"]),
                     projectFixed=bool(row["projectFixed"])) for row in rows]

    def list_toc_accounts_for_admin(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT a.id, a.email, a.masked_number AS phoneMasked, a.status, a.email_verified_at AS emailVerifiedAt,
                    a.username, a.wechat_verified_at AS wechatVerifiedAt,
                    a.disabled_at AS disabledAt, a.created_at AS createdAt,
                    COUNT(k.id) AS totalKeyCount,
                    SUM(CASE WHEN k.status='active' THEN 1 ELSE 0 END) AS activeKeyCount
                FROM toc_account_profiles a
                LEFT JOIN api_keys k ON k.toc_account_id=a.id AND k.status!='deleted'
                GROUP BY a.id
                ORDER BY a.created_at DESC, a.id
            """).fetchall()
        return [dict(row) for row in rows]

    def list_toc_api_keys(self, account_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                self._KEY_LIST + " AND k.toc_account_id=? ORDER BY k.created_at DESC,k.id", (account_id,)
            ).fetchall()
        public = ("id", "name", "keyPrefix", "status", "createdAt", "lastUsedAt", "effectiveExpiresAt")
        return [{**{key: row[key] for key in public}, "hasIpLimits": bool(row["hasIpLimits"])} for row in rows]

    @staticmethod
    def record_customer_event(connection: sqlite3.Connection, account_id: str, action: str,
                              source_ip: str | None, key_id: str | None = None) -> None:
        connection.execute(
            "INSERT INTO toc_security_events(account_id,action,key_id,source_ip) VALUES (?,?,?,?)",
            (account_id, action, key_id, source_ip),
        )

    def create_toc_api_key(
        self,
        *,
        account_id: str,
        key_id: str,
        name: str,
        prefix: str,
        key_hash: str,
        configured_project_name: str,
        source_ip: str | None = None,
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute(
                "SELECT status,identity_at AS verified FROM toc_account_profiles WHERE id=?", (account_id,)
            ).fetchone()
            project = connection.execute(
                "SELECT name FROM projects WHERE name=? COLLATE NOCASE", (configured_project_name,)
            ).fetchone()
            if account is None or account["status"] != "active" or account["verified"] is None:
                return None
            if project is None or connection.execute(
                "SELECT 1 FROM api_keys WHERE project_name=? AND toc_account_id IS NULL LIMIT 1",
                (project["name"],),
            ).fetchone() is not None:
                return None
            connection.execute(
                "INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id,status) "
                "VALUES (?,?,?,?,?,?, 'active')",
                (key_id, name, prefix, key_hash, project["name"], account_id),
            )
            self.record_customer_event(connection, account_id, "key.created", source_ip, key_id)
            row = connection.execute("""
                SELECT id, name, key_prefix AS keyPrefix, status,
                    created_at AS createdAt, last_used_at AS lastUsedAt
                FROM api_keys WHERE id=? AND toc_account_id=?
            """, (key_id, account_id)).fetchone()
            return dict(row)

    def disable_toc_api_key(self, account_id: str, key_id: str, source_ip: str | None = None) -> bool:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status FROM api_keys WHERE id=? AND toc_account_id=?", (key_id, account_id)
            ).fetchone()
            if row is None or row["status"] == "deleted":
                return False
            if row["status"] == "active":
                connection.execute(
                    "UPDATE api_keys SET status='disabled' WHERE id=? AND toc_account_id=? AND status='active'",
                    (key_id, account_id),
                )
                self.record_customer_event(connection, account_id, "key.disabled", source_ip, key_id)
        return True

    def disable_toc_account_by_admin(
        self,
        account_id: str,
        *,
        actor: str,
        actor_id: str,
        source_ip: str | None,
        user_agent: str | None,
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            account = connection.execute(
                "SELECT id,status FROM toc_accounts WHERE id=?", (account_id,)
            ).fetchone()
            if account is None:
                return None

            previous_status = str(account["status"])
            connection.execute("DELETE FROM toc_username_recovery WHERE account_id=?", (account_id,))
            connection.execute(
                "UPDATE toc_accounts SET status='disabled',disabled_at=COALESCE(disabled_at,CURRENT_TIMESTAMP),"
                "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (account_id,),
            )
            revoked_sessions = connection.execute(
                "UPDATE toc_sessions SET revoked_at=CURRENT_TIMESTAMP "
                "WHERE account_id=? AND revoked_at IS NULL",
                (account_id,),
            ).rowcount
            disabled_keys = connection.execute(
                "UPDATE api_keys SET status='disabled' "
                "WHERE toc_account_id=? AND status='active'",
                (account_id,),
            ).rowcount
            self.write_admin_audit(
                actor=actor,
                actor_id=actor_id,
                source_ip=source_ip,
                user_agent=user_agent,
                action="admin.toc_account.disable",
                target_type="toc_account",
                target_id=account_id,
                before={"status": previous_status},
                after={
                    "status": "disabled",
                    "revokedSessions": revoked_sessions,
                    "disabledKeys": disabled_keys,
                    "historyPreserved": True,
                },
                connection=connection,
            )
            row = connection.execute("""
                SELECT a.id, a.email, a.masked_number AS phoneMasked, a.status, a.email_verified_at AS emailVerifiedAt,
                    a.username, a.wechat_verified_at AS wechatVerifiedAt,
                    a.disabled_at AS disabledAt, a.created_at AS createdAt,
                    COUNT(k.id) AS totalKeyCount,
                    SUM(CASE WHEN k.status='active' THEN 1 ELSE 0 END) AS activeKeyCount
                FROM toc_account_profiles a
                LEFT JOIN api_keys k ON k.toc_account_id=a.id AND k.status!='deleted'
                WHERE a.id=?
                GROUP BY a.id
            """, (account_id,)).fetchone()
            return dict(row)

    @staticmethod
    def check_project_ready(connection: sqlite3.Connection, project_name: str) -> None:
        if connection.execute(
            "SELECT 1 FROM key_requests WHERE project_name=? AND kind='enterprise_first' "
            "AND status='approved' AND claim_deadline>unixepoch()", (project_name,),
        ).fetchone():
            raise ApiError("该项目已有待领取的首把 Key，请先处理开通申请", 409, "key_request_reserved")
        if connection.execute(
            "SELECT 1 FROM customer_onboardings WHERE linked_project=? AND stage IN ('channel','issue')",
            (project_name,),
        ).fetchone():
            raise ApiError("请先在客户开通中心完成该项目的首次签发", 409, "onboarding_pending")

    def create_api_key(self, key_id: str, name: str, prefix: str, key_hash: str, project_name: str,
                       customer_ref: str | None = None) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.check_project_ready(connection, project_name)
            self.insert_api_key(connection, key_id, name, prefix, key_hash, project_name, customer_ref)

    @staticmethod
    def insert_api_key(connection: sqlite3.Connection, key_id: str, name: str, prefix: str, key_hash: str,
                       project_name: str, customer_ref: str | None) -> None:
        connection.execute(
            "INSERT INTO api_keys (id, name, key_prefix, key_hash, project_name,customer_ref) VALUES (?,?,?,?,?,?)",
            (key_id, name, prefix, key_hash, project_name, customer_ref),
        )

    def disable_api_key(self, key_id: str) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                "UPDATE api_keys SET status = 'disabled' WHERE id = ? AND status = 'active'", (key_id,)
            )
            if cursor.rowcount:
                owner = connection.execute("SELECT toc_account_id FROM api_keys WHERE id=?", (key_id,)).fetchone()
                if owner[0]:
                    self.record_customer_event(connection, owner[0], "key.operator_disabled", None, key_id)
        return cursor.rowcount > 0

    def enable_api_key(self, key_id: str) -> str | None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status FROM api_keys WHERE id = ? AND status != 'deleted' AND toc_account_id IS NULL",
                (key_id,),
            ).fetchone()
            if row is None:
                return None
            if row["status"] != "disabled":
                return "active"
            connection.execute(
                "UPDATE api_keys SET status = 'active' WHERE id = ?",
                (key_id,),
            )
        return "enabled"

    @staticmethod
    def _retired_marker(key_hash: str) -> bytes:
        return hashlib.sha256(b"star-proxy:key-risk:retired:v1\0" + key_hash.encode()).digest()

    def remember_retirement(self, connection: sqlite3.Connection, key_id: str) -> None:
        """Called inside a validated rotation or deletion transaction, before overwriting the verifier."""
        row = connection.execute("""
            SELECT key_hash,id,project_name,key_prefix,generation,customer_ref,toc_account_id
            FROM api_keys WHERE id=?
        """, (key_id,)).fetchone()
        connection.execute("""
            INSERT INTO key_risk_retired(
                marker,api_key_id,project_name,key_prefix,generation,customer_ref,toc_account_id,expires_at)
            VALUES (?,?,?,?,?,?,?,datetime('now',?))
        """, (self._retired_marker(row["key_hash"]), row["id"], row["project_name"], row["key_prefix"],
              row["generation"], row["customer_ref"], row["toc_account_id"], f"+{self.REQUEST_LOG_RETENTION_DAYS} days"))

    def retired_identity_for_log(self, key_hash: str) -> dict[str, Any] | None:
        """Lookup for audit metadata only, after returning an invalid-credential response."""
        with self.connect() as connection:
            row = connection.execute("""
                SELECT api_key_id AS id,project_name AS projectName,key_prefix,generation,customer_ref,toc_account_id
                FROM key_risk_retired WHERE marker=? AND expires_at>CURRENT_TIMESTAMP
            """, (self._retired_marker(key_hash),)).fetchone()
        return self._dict(row)

    def delete_api_key(self, key_id: str) -> str | None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status FROM api_keys WHERE id = ? AND status != 'deleted' AND toc_account_id IS NULL",
                (key_id,),
            ).fetchone()
            if row is None:
                return None
            if row["status"] != "disabled":
                return "active"
            self.remember_retirement(connection, key_id)
            has_inference_history = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM enterprise_credit_entries WHERE api_key_id=?) OR "
                "EXISTS(SELECT 1 FROM inference_tasks WHERE api_key_id=?) OR "
                "EXISTS(SELECT 1 FROM inference_usage WHERE api_key_id=?) OR "
                "EXISTS(SELECT 1 FROM video_tasks WHERE api_key_id=?) OR "
                "EXISTS(SELECT 1 FROM video_usage WHERE api_key_id=?) OR "
                "EXISTS(SELECT 1 FROM billing_usage_items WHERE api_key_id=?) OR "
                "EXISTS(SELECT 1 FROM request_logs WHERE api_key_id=?)",
                (key_id,) * 7,
            ).fetchone()[0]
            connection.execute(
                "DELETE FROM quota_reservations WHERE scope_type='key' AND scope_id=?", (key_id,)
            )
            connection.execute(
                "DELETE FROM quota_usage_windows WHERE scope_type='key' AND scope_id=?", (key_id,)
            )
            connection.execute("DELETE FROM model_minute_limits WHERE api_key_id=?", (key_id,))
            if has_inference_history:
                # Inference tasks and usage intentionally retain their API Key identity
                # for audit and billing, so their foreign keys use ON DELETE RESTRICT.
                # Revoke the credential irreversibly and hide the tombstone instead of
                # deleting history or violating those constraints.
                connection.execute(
                    "UPDATE api_keys SET status='deleted', deleted_at=CURRENT_TIMESTAMP, key_hash=? "
                    "WHERE id=?",
                    (f"deleted:{key_id}", key_id),
                )
                connection.execute(
                    "DELETE FROM api_key_model_permissions WHERE api_key_id = ?", (key_id,)
                )
                connection.execute("DELETE FROM api_key_quotas WHERE api_key_id = ?", (key_id,))
            else:
                connection.execute("DELETE FROM request_logs WHERE api_key_id = ?", (key_id,))
                connection.execute("DELETE FROM video_usage WHERE api_key_id = ?", (key_id,))
                connection.execute("DELETE FROM video_tasks WHERE api_key_id = ?", (key_id,))
                connection.execute("DELETE FROM api_keys WHERE id = ?", (key_id,))
        return "deleted"

    def bind_api_key_project(self, key_id: str, project_name: str) -> bool:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.check_project_ready(connection, project_name)
            if connection.execute(
                "SELECT 1 FROM customer_onboardings WHERE issued_key_id=? AND project_name!=?",
                (key_id, project_name),
            ).fetchone():
                raise ApiError("此 Key 使用专用火山账号，不能转移到其他项目", 409, "onboarding_key_project_fixed")
            cursor = connection.execute(
                "UPDATE api_keys SET project_name = ? WHERE id = ? AND status != 'deleted' AND toc_account_id IS NULL",
                (project_name, key_id),
            )
        return cursor.rowcount > 0

    def find_api_key(self, key_hash: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT k.id,k.project_name AS projectName,k.key_prefix,k.generation,k.customer_ref,k.toc_account_id,"
                "k.bound_ip,COALESCE(policy.revision,0) AS access_revision,"
                "project.ark_video_safety_required,ob.credential_ref AS onboarding_ref,"
                "policy.operator_networks,policy.operator_expiry,"
                "policy.owner_networks,policy.owner_expiry FROM api_keys k "
                "LEFT JOIN projects project ON project.name=k.project_name COLLATE NOCASE "
                "LEFT JOIN api_key_access policy ON policy.key_id=k.id "
                "LEFT JOIN customer_onboardings ob ON ob.linked_project=k.project_name "
                "LEFT JOIN toc_account_profiles a ON a.id=k.toc_account_id "
                "WHERE k.key_hash=? AND k.status='active' AND "
                "(k.toc_account_id IS NULL OR (a.status='active' AND a.identity_at IS NOT NULL)) "
                "LIMIT 1",
                (key_hash,),
            ).fetchone()
        return self._dict(row)

    def bind_api_key_ip(self, key_id: str, generation: int, access_revision: int, ip: str) -> bool:
        # Only first use takes a write lock. A concurrent request may already
        # have bound the same address, but never claim a rotated Key or stale policy.
        with self.connect() as connection:
            return connection.execute(
                """UPDATE api_keys SET bound_ip=?
                   WHERE id=? AND status='active' AND generation=?
                     AND (bound_ip IS NULL OR bound_ip=?)
                     AND COALESCE((SELECT revision FROM api_key_access WHERE key_id=api_keys.id),0)=?""",
                (ip, key_id, generation, ip, access_revision),
            ).rowcount == 1

    def find_api_key_any_status(self, key_hash: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id, project_name AS projectName, status,key_prefix,generation,customer_ref,toc_account_id FROM api_keys "
                "WHERE key_hash = ? LIMIT 1",
                (key_hash,),
            ).fetchone()
        return self._dict(row)

    def touch_api_key(self, key_id: str) -> None:
        with self.connect() as connection:
            connection.execute("UPDATE api_keys SET last_used_at = CURRENT_TIMESTAMP WHERE id = ?", (key_id,))

    def log_request(self, key_id: str, project_name: str, action: str, status_code: int, duration_ms: int) -> None:
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO request_logs "
                "(api_key_id,project_name,action,status_code,duration_ms,log_type,success) "
                "VALUES (?,?,?,?,?,'upstream',?)",
                (key_id, project_name, action, status_code, duration_ms, int(status_code < 400)),
            )

    def log_api_batch(self, rows: list[dict]) -> list[bool | None]:
        results = []
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            for row in rows:
                connection.execute("SAVEPOINT call_log")
                try:
                    logged = self.log_api_call(batch_connection=connection, **row)
                except Exception:
                    connection.execute("ROLLBACK TO call_log")
                    logged = None
                connection.execute("RELEASE call_log")
                results.append(logged)
        return results

    def log_api_call(
        self,
        *,
        request_id: str,
        api_key_id: str,
        project_name: str,
        method: str,
        path: str,
        route_template: str,
        action: str,
        model_alias: str | None,
        request_params_json: str,
        status_code: int,
        success: bool,
        response_summary_json: str,
        error_code: str | None,
        error_message: str | None,
        duration_ms: int,
        response_bytes: int,
        source_ip: str | None,
        user_agent: str | None,
        is_model_call: bool,
        identity: dict[str, Any] | None = None,
        single_turn: bool | None = None,
        batch_connection: sqlite3.Connection | None = None,
        on_logged: Callable[[sqlite3.Connection, int], None] | None = None,
    ) -> bool:
        subject = None
        if identity:
            if identity["toc_account_id"]:
                subject = f"account:{identity['toc_account_id']}"
            elif identity["customer_ref"]:
                subject = f"customer:{identity['customer_ref']}"
            else:
                subject = f"key:{api_key_id}"
        with (nullcontext(batch_connection) if batch_connection is not None else self.connect()) as connection:
            if model_alias and not connection.execute(
                "SELECT 1 FROM model_catalog WHERE alias=?", (model_alias,)
            ).fetchone():
                model_alias = None
            if model_alias and is_model_call:
                params = json.loads(request_params_json)
                params["body"] = {"model": model_alias}
                request_params_json = json.dumps(params, separators=(",", ":"))
            cursor = connection.execute(
                "INSERT OR IGNORE INTO request_logs "
                "(api_key_id,project_name,action,status_code,duration_ms,log_type,request_id,"
                "method,path,route_template,model_alias,request_params_json,response_summary_json,"
                "success,error_code,error_message,response_bytes,source_ip,user_agent,is_model_call,"
                "key_generation,key_prefix,subject,single_turn) "
                "VALUES (?,?,?,?,?,'http',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    api_key_id,
                    project_name,
                    action,
                    status_code,
                    duration_ms,
                    request_id or None,
                    method[:16],
                    path[:512],
                    route_template[:512],
                    model_alias,
                    request_params_json,
                    response_summary_json,
                    int(success),
                    error_code,
                    (error_message or "")[:1024] or None,
                    max(0, response_bytes),
                    (source_ip or "")[:128] or None,
                    (user_agent or "")[:512] or None,
                    int(is_model_call),
                    identity["generation"] if identity else None,
                    identity["key_prefix"] if identity else None,
                    subject,
                    single_turn,
                ),
            )
            if cursor.rowcount:
                if on_logged:
                    on_logged(connection, cursor.lastrowid)
                if is_model_call and not success and model_alias:
                    connection.execute(_CAPTURE_MODEL_FAILURES + " AND l.id=?", (cursor.lastrowid,))
                connection.execute(
                    "UPDATE api_call_totals SET requests_total=requests_total+1,"
                    "errors_total=errors_total+? WHERE id=1",
                    (int(not success),),
                )
            prune_day = connection.execute("SELECT date('now')").fetchone()[0]
            if self._request_logs_pruned_on != prune_day:
                connection.execute(
                    "DELETE FROM request_logs WHERE created_at < datetime('now', ?)",
                    (f"-{self.REQUEST_LOG_RETENTION_DAYS} days",),
                )
                self._request_logs_pruned_on = str(prune_day)
        return bool(cursor.rowcount)

    def create_asset_record(
        self,
        record_id: str,
        project_name: str,
        key_id: str,
        source_type: str,
        source_url: str,
        *,
        bucket: str | None = None,
        object_key: str | None = None,
        size_bytes: int = 0,
        asset_type: str = "Image",
        content_type: str | None = None,
        media_metadata: dict[str, Any] | None = None,
        status: str = "uploaded_pending",
        group_id: str | None = None,
    ) -> dict[str, Any]:
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO asset_records "
                "(record_id, project_name, api_key_id, group_id, source_type, source_url, bucket, object_key, "
                "size_bytes, asset_type, content_type, media_metadata_json, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record_id, project_name, key_id, group_id, source_type, source_url, bucket,
                    object_key, size_bytes, asset_type, content_type,
                    json.dumps(media_metadata, ensure_ascii=False, separators=(",", ":")) if media_metadata else None,
                    status,
                ),
            )
        return self.get_asset_record(record_id) or {}

    def get_asset_record(self, record_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM asset_records WHERE record_id = ?", (record_id,)
            ).fetchone()
        return self._dict(row)

    def find_upload_record(
        self, project_name: str, key_id: str, *, upload_id: str | None = None, source_url: str | None = None,
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            if upload_id:
                row = connection.execute(
                    "SELECT * FROM asset_records WHERE record_id=? AND project_name=? AND api_key_id=? "
                    "AND source_type='tos' AND status IN ('uploaded_pending','registration_failed')",
                    (upload_id, project_name, key_id),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM asset_records WHERE project_name=? AND api_key_id=? AND source_url=? "
                    "AND source_type='tos' AND status IN ('uploaded_pending','registration_failed') "
                    "ORDER BY created_at DESC LIMIT 1",
                    (project_name, key_id, source_url),
                ).fetchone()
        return self._dict(row)

    def update_asset_record(
        self,
        record_id: str,
        status: str,
        *,
        group_id: str | None = None,
        asset_id: str | None = None,
        last_error: str | None = None,
        deleted: bool = False,
        increment_cleanup: bool = False,
    ) -> None:
        assignments = ["status=?", "updated_at=CURRENT_TIMESTAMP", "last_error=?"]
        values: list[Any] = [status, last_error]
        if group_id is not None:
            assignments.append("group_id=?")
            values.append(group_id)
        if asset_id is not None:
            assignments.append("asset_id=?")
            values.append(asset_id)
        if deleted:
            assignments.append("deleted_at=CURRENT_TIMESTAMP")
        if increment_cleanup:
            assignments.append("cleanup_attempts=cleanup_attempts+1")
        values.append(record_id)
        with self.connect() as connection:
            connection.execute(
                f"UPDATE asset_records SET {', '.join(assignments)} WHERE record_id=?", values
            )

    def find_asset_by_asset_id(self, project_name: str, asset_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM asset_records WHERE project_name=? AND asset_id=? AND status!='deleted' LIMIT 1",
                (project_name, asset_id),
            ).fetchone()
        return self._dict(row)

    def cleanup_candidates(self, hours: int = 48, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM asset_records WHERE source_type='tos' AND ("
                "status='cleanup_pending' OR (status IN ('uploaded_pending','registration_failed') "
                "AND created_at <= datetime('now', ?))) ORDER BY updated_at LIMIT ?",
                (f"-{hours} hours", limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def pending_cleanup_objects(self, project_name: str, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT record_id AS recordId, object_key AS objectKey, size_bytes AS sizeBytes, "
                "status, cleanup_attempts AS cleanupAttempts, last_error AS lastError, "
                "created_at AS createdAt, updated_at AS updatedAt "
                "FROM asset_records WHERE project_name=? AND source_type='tos' "
                "AND status IN ('uploaded_pending','registration_failed','cleanup_pending') "
                "ORDER BY updated_at LIMIT ?",
                (project_name, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    # Legacy records may contain full request/response bodies, dynamic paths,
    # user agents and upstream error strings. Suppress those columns in SQL
    # for both the list and export while the original retention window runs out.
    _CALL_LOG_COLUMNS = """
        SELECT r.id,r.request_id AS requestId,r.api_key_id AS apiKeyId,
            COALESCE(k.name,'已删除 Key') AS apiKeyName,
            COALESCE(r.key_prefix,'') AS apiKeyPrefix,r.project_name AS projectName,
            r.subject,r.key_generation AS keyGeneration,r.method,
            u.input_tokens AS inputTokens,u.output_tokens AS outputTokens,u.total_tokens AS totalTokens,
            u.video_seconds AS videoSeconds,
            CASE WHEN r.key_generation IS NULL THEN '[legacy]' ELSE r.path END AS path,
            CASE WHEN r.key_generation IS NULL THEN '[legacy]' ELSE r.route_template END AS routeTemplate,
            CASE WHEN r.key_generation IS NOT NULL THEN r.action END AS action,
            CASE WHEN r.key_generation IS NOT NULL THEN r.model_alias END AS modelAlias,
            CASE WHEN r.key_generation IS NOT NULL THEN r.request_params_json ELSE '{}' END AS requestParamsJson,
            r.status_code AS statusCode,r.success,
            CASE WHEN r.key_generation IS NOT NULL THEN r.response_summary_json ELSE '{}' END AS responseSummaryJson,
            CASE WHEN r.key_generation IS NOT NULL THEN r.error_code END AS errorCode,
            CASE WHEN r.key_generation IS NOT NULL THEN r.error_message END AS errorMessage,
            r.duration_ms AS durationMs,r.response_bytes AS responseBytes,r.source_ip AS sourceIp,
            CASE WHEN r.key_generation IS NOT NULL THEN r.user_agent END AS userAgent,
            r.is_model_call AS isModelCall,r.created_at AS createdAt
        FROM request_logs r LEFT JOIN api_keys k ON k.id=r.api_key_id
        LEFT JOIN inference_usage u ON u.request_id=CASE
            WHEN r.route_template='/api/v3/contents/generations/tasks' AND r.method='POST'
                AND r.key_generation IS NOT NULL AND json_valid(r.response_summary_json)
                THEN json_extract(r.response_summary_json,'$.taskId')
            WHEN r.route_template IN ('/v1/chat/completions','/v1/responses') THEN r.request_id
            END AND u.api_key_id=r.api_key_id
            AND u.project_name=r.project_name AND u.status='succeeded' AND r.success=1
            AND r.key_generation IS NOT NULL
    """

    def list_api_call_logs(
        self,
        *,
        project_name: str | None = None,
        api_key_id: str | None = None,
        search: str | None = None,
        model_alias: str | None = None,
        success: bool | None = None,
        created_from: str | None = None,
        created_to: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        clauses = ["r.log_type='http'", "r.created_at>=datetime('now','-30 days')"]
        parameters: list[Any] = []
        if project_name:
            clauses.append("r.project_name=?")
            parameters.append(project_name)
        if api_key_id:
            clauses.append("r.api_key_id=?")
            parameters.append(api_key_id)
        if search and re.fullmatch(r"req_[0-9a-f]{32}", search):
            # Alert drill-downs use the unique server request ID index. Avoid
            # scanning every log for a high-volume key to match a substring.
            clauses.append("r.request_id=?")
            parameters.append(search)
        elif search and re.fullmatch(r"av_[0-9a-f]{16}", search):
            clauses.append("r.key_generation IS NOT NULL AND r.action='create_video_task' "
                           "AND instr(r.request_params_json, ?) > 0")
            parameters.append('"fingerprint":"' + search + '"')
        elif search and re.fullmatch(r"vid_[0-9a-f]{32}", search):
            clauses.append("r.key_generation IS NOT NULL AND r.action='create_video_task' "
                           "AND instr(r.request_params_json, ?) > 0")
            parameters.append('"videoTaskId":"' + search + '"')
        elif search:
            clauses.append("(r.route_template LIKE ? OR r.action LIKE ? OR r.request_id=? OR r.source_ip=?)")
            pattern = f"%{search}%"
            parameters.extend((pattern, pattern, search, search))
        if model_alias:
            clauses.append("r.model_alias LIKE ?")
            parameters.append(f"%{model_alias}%")
        if success is not None:
            clauses.append("r.success=?")
            parameters.append(int(success))
        if created_from:
            clauses.append("r.created_at>=?")
            parameters.append(created_from)
        if created_to:
            clauses.append("r.created_at<=?")
            parameters.append(created_to)
        where = " AND ".join(clauses)
        with self.connect() as connection:
            total = int(
                connection.execute(
                    f"SELECT COUNT(*) FROM request_logs r WHERE {where}", parameters
                ).fetchone()[0]
            )
            rows = connection.execute(
                self._CALL_LOG_COLUMNS +
                f"WHERE {where} ORDER BY r.id DESC LIMIT ? OFFSET ?",
                (*parameters, limit, offset),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            for source, target in (
                ("requestParamsJson", "requestParams"),
                ("responseSummaryJson", "responseSummary"),
            ):
                raw = item.pop(source, "{}")
                try:
                    item[target] = json.loads(raw or "{}")
                except (TypeError, json.JSONDecodeError):
                    item[target] = {"unreadable": True}
            item["success"] = bool(item["success"])
            item["isModelCall"] = bool(item["isModelCall"])
            items.append(item)
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    def get_api_key_log_identity(self, api_key_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT id,name,key_prefix AS keyPrefix,project_name AS projectName "
                "FROM api_keys WHERE id=? LIMIT 1",
                (api_key_id,),
            ).fetchone()
            if row is None:
                # A previously unused key can be physically removed before its
                # first denied request. Keep that incident's export available.
                row = connection.execute("""
                    SELECT api_key_id AS id,'已删除 Key' AS name,key_prefix AS keyPrefix,project_name AS projectName
                    FROM request_logs WHERE api_key_id=? AND log_type='http' AND key_generation IS NOT NULL
                    AND created_at>=datetime('now','-30 days') ORDER BY id DESC LIMIT 1
                """, (api_key_id,)).fetchone()
        return self._dict(row)

    def iter_api_call_logs_export(
        self, api_key_id: str, *, batch_size: int = 500
    ) -> Iterator[dict[str, Any]]:
        """Yield a stable, recent log snapshot without holding a long SQLite read lock."""
        with self.connect() as connection:
            max_id = int(
                connection.execute(
                    "SELECT COALESCE(MAX(id),0) FROM request_logs "
                    "WHERE log_type='http' AND api_key_id=? "
                    "AND created_at>=datetime('now','-30 days')",
                    (api_key_id,),
                ).fetchone()[0]
            )
        last_id = 0
        while last_id < max_id:
            with self.connect() as connection:
                rows = connection.execute(
                    self._CALL_LOG_COLUMNS +
                    "WHERE r.log_type='http' AND r.api_key_id=? AND r.id>? AND r.id<=? "
                    "AND r.created_at>=datetime('now','-30 days') ORDER BY r.id LIMIT ?",
                    (api_key_id, last_id, max_id, batch_size),
                ).fetchall()
            if not rows:
                break
            for row in rows:
                yield dict(row)
            last_id = int(rows[-1]["id"])

    def overview(self) -> dict[str, Any]:
        with self.connect() as connection:
            stats = connection.execute(f"""
                WITH inference_totals AS (
                    SELECT COUNT(*) AS calls,
                        COALESCE(SUM({KNOWN_TOKENS_SQL}),0) AS tokens,
                        COALESCE(SUM(CASE WHEN {COMPLETE_TOKENS_SQL} THEN 0 ELSE 1 END),0) AS incomplete
                    FROM inference_usage WHERE status='succeeded'
                ), legacy_totals AS (
                    SELECT COUNT(*) AS calls,COALESCE(SUM(total_tokens),0) AS tokens
                    FROM video_usage
                )
                SELECT
                    (SELECT COUNT(*) FROM projects) AS projects,
                    (SELECT COUNT(*) FROM api_keys WHERE status = 'active') AS activeKeys,
                    (SELECT requests_total FROM api_call_totals WHERE id=1) AS requestsTotal,
                    (SELECT errors_total FROM api_call_totals WHERE id=1) AS errorsTotal,
                    (SELECT COUNT(*) FROM asset_records WHERE status IN ('registering','active')) AS assetsTotal,
                    (SELECT COUNT(*) FROM asset_records WHERE source_type='tos') AS uploadsTotal,
                    (SELECT COALESCE(SUM(size_bytes),0) FROM asset_records WHERE source_type='tos') AS uploadBytesTotal,
                    (inference_totals.calls + legacy_totals.calls) AS modelCalls,
                    (inference_totals.tokens + legacy_totals.tokens) AS tokenUsage,
                    inference_totals.incomplete AS tokenUsageIncompleteCalls
                FROM inference_totals CROSS JOIN legacy_totals
            """).fetchone()
            # Read the newest rowids directly. The log_type-leading filter index
            # sorts every matching row (including large payload pages) before
            # LIMIT, which can stall the whole console on a large log database.
            recent = connection.execute("""
                SELECT CASE WHEN r.key_generation IS NOT NULL
                        OR (length(r.action)<=128 AND r.action NOT GLOB '*[^a-zA-Z0-9_]*'
                            AND instr(lower(r.action),'vap_live_')=0)
                    THEN r.action ELSE 'legacy' END AS action,
                    r.method,CASE WHEN r.key_generation IS NOT NULL THEN r.path END AS path,
                    CASE WHEN r.key_generation IS NOT NULL THEN r.route_template END AS routeTemplate,
                    r.project_name AS projectName,r.api_key_id AS apiKeyId,
                    COALESCE(k.name,'已删除 Key') AS apiKeyName,
                    COALESCE(r.key_prefix,'') AS apiKeyPrefix,
                    r.status_code AS statusCode,r.duration_ms AS durationMs,
                    r.created_at AS createdAt
                FROM request_logs r NOT INDEXED LEFT JOIN api_keys k ON k.id=r.api_key_id
                WHERE r.log_type IN ('http','http_legacy') ORDER BY r.id DESC LIMIT 8
            """).fetchall()
        return {"stats": dict(stats), "recent": [dict(row) for row in recent]}
