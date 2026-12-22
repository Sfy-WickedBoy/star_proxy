"""Server-side selection of a domestic Seedance endpoint for one Ark channel."""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from .ark_video_safety import ARK_VIDEO_MODELS
from .errors import ApiError


SEEDANCE_MODELS = frozenset(alias for alias in ARK_VIDEO_MODELS if alias.startswith("doubao-seedance-"))
_ENDPOINT = re.compile(r"ep-[0-9]{14}-[a-z0-9]{5}")
_LABEL = re.compile(r"(?:doubao[-_ ]*)?seedance[-_ ]*(\d+\.\d+)(?:[-_ ]*(mini|fast|flash))?", re.ASCII | re.I)


def seedance_label(label: str) -> str | None:
    """Resolve a labelled TXT row. An opaque ep-… alone never implies a model."""
    match = _LABEL.fullmatch(label.strip())
    if not match:
        return None
    version, variant = match.groups()
    return f"doubao-seedance-{version}" + (f"-{variant.lower()}" if variant else "")


def echoes_endpoint(value: Any) -> bool:
    return isinstance(value, str) and _ENDPOINT.search(value) is not None


def validate_endpoints(value: Any, allowed: set[str] | frozenset[str] = SEEDANCE_MODELS) -> dict[str, str]:
    if not isinstance(value, dict) or any(alias not in SEEDANCE_MODELS or alias not in allowed for alias in value):
        raise ApiError("接入点只能绑定已启用的国内方舟 Seedance 模型", 422, "ark_endpoint_model_invalid")
    if any(not isinstance(item, str) or not _ENDPOINT.fullmatch(item) for item in value.values()):
        raise ApiError("接入点 ID 格式无效，应为 ep- 加 14 位数字、连字符和 5 位小写字母或数字",
                       422, "ark_endpoint_invalid")
    if len(set(value.values())) != len(value):
        raise ApiError("同一渠道的不同模型不能共用一个接入点", 422, "ark_endpoint_duplicate")
    return dict(value)


def enabled_models(connection: sqlite3.Connection) -> set[str]:
    return {r[0] for r in connection.execute(
        "SELECT alias FROM model_catalog WHERE provider='volcengine_ark' AND modality='video' AND enabled=1"
    ) if r[0] in SEEDANCE_MODELS}


def _channel(connection: sqlite3.Connection, channel_id: str) -> tuple[str, dict]:
    row = connection.execute(
        "SELECT project_name,provider,config_json FROM provider_channels WHERE id=? AND deleted_at IS NULL",
        (channel_id,),
    ).fetchone()
    if row is None:
        raise ApiError("供应商渠道不存在", 404, "provider_channel_not_found")
    if row["provider"] != "volcengine_ark":
        raise ApiError("仅国内方舟渠道支持 Seedance 接入点", 422, "ark_endpoint_provider_invalid")
    return row["project_name"], json.loads(row["config_json"])


def channel_endpoints(connection: sqlite3.Connection, channel_id: str) -> dict:
    project, config = _channel(connection, channel_id)
    rows = connection.execute(
        """SELECT m.alias,m.display_name,m.upstream_model,b.enabled AS bound
           FROM model_catalog m
           LEFT JOIN project_model_channels g ON g.model_alias=m.alias AND g.project_name=? AND g.channel_id=?
           LEFT JOIN project_model_bindings b ON b.project_name=g.project_name AND b.model_alias=g.model_alias
           WHERE m.provider='volcengine_ark' AND m.modality='video' AND m.enabled=1
           ORDER BY b.enabled DESC,m.alias""",
        (project, channel_id),
    )
    return {
        "projectName": project, "version": config.get("arkEndpointVersion", 0),
        "endpoints": config.get("arkEndpoints", {}),
        "models": [
            {"model": r["alias"], "displayName": r["display_name"], "upstreamModel": r["upstream_model"],
             "bound": bool(r["bound"])} for r in rows if r["alias"] in SEEDANCE_MODELS
        ],
    }


def replace_endpoints(
    connection: sqlite3.Connection, channel_id: str, project: str, version: int, endpoints: dict[str, str],
) -> list[str]:
    """The caller holds an immediate transaction and audits the same commit."""
    actual, config = _channel(connection, channel_id)
    if actual != project:
        raise ApiError("接入点所属项目与渠道不一致", 403, "cross_project_channel_forbidden")
    if version != config.get("arkEndpointVersion", 0):
        raise ApiError("接入点配置已更新，请重新打开后核对", 409, "ark_endpoint_conflict")
    previous = config.get("arkEndpoints", {})
    active = enabled_models(connection)
    # A temporarily disabled model may keep its existing mapping or be cleared.
    kept = {k for k, v in previous.items() if endpoints.get(k) == v}
    updated = validate_endpoints(endpoints, active | kept)
    changed = sorted((previous.keys() | updated.keys()) - kept)
    if not changed:
        return []
    config.update(arkEndpoints=updated, arkEndpointVersion=version + 1)
    connection.execute(
        "UPDATE provider_channels SET config_json=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (json.dumps(config, separators=(",", ":"), ensure_ascii=False), channel_id),
    )
    # The old endpoint's health and outstanding probe tickets cannot describe the replacement.
    for table in ("channel_health", "asset_channel_health"):
        connection.executemany(
            f"DELETE FROM {table} WHERE project_name=? AND channel_id=? AND model_alias=?",
            [(project, channel_id, alias) for alias in changed],
        )
    return changed
