"""Provider-independent serializers for synchronous model responses."""

from __future__ import annotations

import uuid
from typing import Any

from . import seedream
from .token_usage import reported_tokens, token_count


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def media_usage(value: Any) -> dict[str, int | float]:
    """Historical platformUsage snapshots may also contain locally estimated tokens."""
    if not isinstance(value, dict):
        return {}
    result: dict[str, int | float] = {}
    for name in ("input_images", "output_images", "characters"):
        count = token_count(value.get(name))
        if count is not None:
            result[name] = count
    for name in ("input_video_seconds", "output_video_seconds", "input_audio_seconds", "output_audio_seconds"):
        metric = value.get(name)
        if type(metric) in (int, float) and 0 <= metric <= 2**63 - 1:
            result[name] = metric
    return result


def _usage(value: Any) -> dict[str, Any] | None:
    return {**reported_tokens(value), **media_usage(value)} or None


def _chat_content(value: Any) -> Any:
    if not isinstance(value, list):
        return value if isinstance(value, (str, int, float, bool)) or value is None else None
    normalized = []
    for part in value:
        if not isinstance(part, dict):
            continue
        item: dict[str, Any] = {}
        for key in ("type", "text", "refusal", "transcript"):
            if key in part and isinstance(part[key], (str, int, float, bool)):
                item[key] = part[key]
        for key in ("image_url", "audio", "input_audio"):
            nested = part.get(key)
            if isinstance(nested, dict):
                item[key] = {k: nested[k] for k in ("url", "data", "format", "detail")
                             if isinstance(nested.get(k), str)}
        if item:
            normalized.append(item)
    return normalized


def _chat_message(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    result = {key: value[key] for key in ("role", "refusal") if isinstance(value.get(key), str)}
    if "content" in value:
        result["content"] = _chat_content(value["content"])
    tool_calls = value.get("tool_calls")
    if isinstance(tool_calls, list):
        normalized_calls = []
        for item in tool_calls:
            if not isinstance(item, dict):
                continue
            function = item.get("function")
            if not isinstance(function, dict):
                continue
            normalized_calls.append({
                "id": _new_id("call"),
                "type": "function",
                "function": {key: function[key] for key in ("name", "arguments")
                             if isinstance(function.get(key), str)},
            })
        if normalized_calls:
            result["tool_calls"] = normalized_calls
    function_call = value.get("function_call")
    if isinstance(function_call, dict):
        result["function_call"] = {key: function_call[key] for key in ("name", "arguments")
                                   if isinstance(function_call.get(key), str)}
    return result


def serialize_chat_completion(
    provider: dict[str, Any], *, alias: str, response_id: str, usage: dict[str, Any] | None,
    usage_pending: bool = False,
) -> dict[str, Any]:
    choices = provider.get("choices")
    if not isinstance(choices, list):
        raise ValueError("模型响应的 choices 格式无效")
    normalized_choices = []
    for position, value in enumerate(choices):
        if not isinstance(value, dict):
            continue
        index = value.get("index", position)
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            index = position
        choice: dict[str, Any] = {"index": index}
        if "message" in value:
            choice["message"] = _chat_message(value["message"])
        if isinstance(value.get("text"), str):
            choice["text"] = value["text"]
        finish_reason = value.get("finish_reason")
        if isinstance(finish_reason, str) or finish_reason is None:
            choice["finish_reason"] = finish_reason
        normalized_choices.append(choice)
    result: dict[str, Any] = {
        "id": response_id,
        "object": "chat.completion",
        "model": alias,
        "choices": normalized_choices,
    }
    created = provider.get("created")
    if isinstance(created, int) and not isinstance(created, bool) and created >= 0:
        result["created"] = created
    if usage is not None:
        result["usage"] = _usage(usage) or {}
    if usage_pending:
        result["platform_usage_status"] = "pending"
    return result


def _response_content(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    result = []
    for part in value:
        if not isinstance(part, dict):
            continue
        item = {key: part[key] for key in ("type", "text", "refusal") if isinstance(part.get(key), str)}
        annotations = part.get("annotations")
        if isinstance(annotations, list):
            item["annotations"] = [
                {key: annotation[key] for key in ("type", "start_index", "end_index", "url", "title", "quote")
                 if key in annotation and isinstance(annotation[key], (str, int)) and not isinstance(annotation[key], bool)}
                for annotation in annotations if isinstance(annotation, dict)
            ]
        if item:
            result.append(item)
    return result


_RESPONSE_ITEM_TYPES = {
    "message", "function_call", "custom_tool_call", "reasoning", "web_search_call",
    "code_interpreter_call", "computer_call", "file_search_call", "mcp_call",
    "mcp_list_tools", "mcp_approval_request", "image_generation_call", "local_shell_call",
    "shell_call", "patch_apply_call", "computer_call_output", "web_search_call_output",
}


def _response_item(
    value: Any, *, item_ids: dict[str, str] | None = None, call_ids: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    kind = value.get("type")
    status = value.get("status")
    if not isinstance(kind, str) or kind not in _RESPONSE_ITEM_TYPES:
        return None
    result: dict[str, Any] = {"type": kind}
    if isinstance(status, str) and status in {"in_progress", "completed", "incomplete", "failed"}:
        result["status"] = status
    if kind == "message":
        original_id = value.get("id")
        result["id"] = (item_ids.setdefault(original_id, _new_id("msg"))
                        if item_ids is not None and isinstance(original_id, str) else _new_id("msg"))
        if isinstance(value.get("role"), str):
            result["role"] = value["role"]
        result["content"] = _response_content(value.get("content"))
    elif kind in {"function_call", "custom_tool_call"}:
        original_id = value.get("id")
        result["id"] = (item_ids.setdefault(original_id, _new_id("fc"))
                        if item_ids is not None and isinstance(original_id, str) else _new_id("fc"))
        original_call = value.get("call_id")
        result["call_id"] = (call_ids.setdefault(original_call, _new_id("call"))
                              if call_ids is not None and isinstance(original_call, str) else _new_id("call"))
        for key in ("name", "arguments", "input"):
            if isinstance(value.get(key), str):
                result[key] = value[key]
    elif kind == "reasoning":
        original_id = value.get("id")
        result["id"] = (item_ids.setdefault(original_id, _new_id("rs"))
                        if item_ids is not None and isinstance(original_id, str) else _new_id("rs"))
        summary = value.get("summary")
        if isinstance(summary, list):
            result["summary"] = [{key: part[key] for key in ("type", "text") if isinstance(part.get(key), str)}
                                  for part in summary if isinstance(part, dict)]
    else:
        # Tool outputs are retained only as their public type and completion
        # state until an operation-specific serializer is registered.
        original_id = value.get("id")
        result["id"] = (item_ids.setdefault(original_id, _new_id("item"))
                        if item_ids is not None and isinstance(original_id, str) else _new_id("item"))
    return result


def serialize_response(
    provider: dict[str, Any], *, alias: str, response_id: str, usage: dict[str, Any] | None,
    usage_pending: bool = False, item_ids: dict[str, str] | None = None, call_ids: dict[str, str] | None = None,
) -> dict[str, Any]:
    output = provider.get("output")
    if not isinstance(output, list):
        raise ValueError("模型响应的 output 格式无效")
    result: dict[str, Any] = {
        "id": response_id,
        "object": "response",
        "model": alias,
        "output": [item for value in output
                   if (item := _response_item(value, item_ids=item_ids, call_ids=call_ids)) is not None],
    }
    created = provider.get("created_at")
    if isinstance(created, int) and not isinstance(created, bool) and created >= 0:
        result["created_at"] = created
    status = provider.get("status")
    if isinstance(status, str) and status in {"completed", "failed", "in_progress", "cancelled", "canceled", "queued", "incomplete"}:
        result["status"] = status
    details = provider.get("incomplete_details")
    if isinstance(details, dict) and details.get("reason") in {"max_output_tokens", "max_tool_calls"}:
        result["incomplete_details"] = {"reason": details["reason"]}
    if usage is not None:
        result["usage"] = _usage(usage) or {}
    if usage_pending:
        result["platform_usage_status"] = "pending"
    return result


def serialize_image_generation(
    provider: dict[str, Any], *, alias: str, response_id: str, usage: dict[str, Any] | None,
    usage_pending: bool = False, created_fallback: int | None = None,
) -> dict[str, Any]:
    """Keep only the stable image-generation response fields exposed by the platform."""
    rows = provider.get("data")
    if not isinstance(rows, list):
        raise ValueError("模型响应的 data 格式无效")
    images: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        image: dict[str, Any] = seedream.layer_fields(row) if alias in seedream.MODELS else {}
        for key in ("url", "b64_json", "revised_prompt"):
            value = row.get(key)
            if isinstance(value, str) and value:
                image[key] = value
        if "url" in image or "b64_json" in image:
            images.append(image)
    result: dict[str, Any] = {
        "id": response_id,
        "object": "list",
        "model": alias,
        "data": images,
    }
    created = provider.get("created")
    if not isinstance(created, int) or isinstance(created, bool) or created < 0:
        created = created_fallback
    if isinstance(created, int) and not isinstance(created, bool) and created >= 0:
        result["created"] = created
    if usage is not None:
        result["usage"] = _usage(usage) or {}
    if usage_pending:
        result["platform_usage_status"] = "pending"
    return result


def serialize_chat_chunk(
    provider: dict[str, Any], *, alias: str, response_id: str, usage: dict[str, Any] | None,
    tool_call_ids: dict[tuple[int, int], str], usage_pending: bool = False,
) -> dict[str, Any]:
    choices = provider.get("choices")
    if not isinstance(choices, list):
        choices = []
    normalized = []
    for position, value in enumerate(choices):
        if not isinstance(value, dict):
            continue
        index = value.get("index", position)
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            index = position
        raw_delta = value.get("delta") if isinstance(value.get("delta"), dict) else {}
        delta = {key: raw_delta[key] for key in ("role", "content", "refusal", "reasoning_content")
                 if key in raw_delta and (isinstance(raw_delta[key], str) or raw_delta[key] is None)}
        raw_calls = raw_delta.get("tool_calls")
        if isinstance(raw_calls, list):
            calls = []
            for offset, item in enumerate(raw_calls):
                if not isinstance(item, dict):
                    continue
                call_index = item.get("index", offset)
                if isinstance(call_index, bool) or not isinstance(call_index, int) or call_index < 0:
                    call_index = offset
                function = item.get("function") if isinstance(item.get("function"), dict) else {}
                call_id = tool_call_ids.setdefault((index, call_index), _new_id("call"))
                call = {"index": call_index, "id": call_id, "type": "function"}
                if function:
                    call["function"] = {key: function[key] for key in ("name", "arguments")
                                        if isinstance(function.get(key), str)}
                calls.append(call)
            if calls:
                delta["tool_calls"] = calls
        if isinstance(raw_delta.get("function_call"), dict):
            delta["function_call"] = {key: raw_delta["function_call"][key]
                                      for key in ("name", "arguments")
                                      if isinstance(raw_delta["function_call"].get(key), str)}
        choice: dict[str, Any] = {"index": index, "delta": delta}
        finish_reason = value.get("finish_reason")
        if isinstance(finish_reason, str) or finish_reason is None:
            choice["finish_reason"] = finish_reason
        normalized.append(choice)
    result: dict[str, Any] = {"id": response_id, "object": "chat.completion.chunk", "model": alias,
                              "choices": normalized}
    created = provider.get("created")
    if isinstance(created, int) and not isinstance(created, bool) and created >= 0:
        result["created"] = created
    if usage is not None:
        result["usage"] = _usage(usage) or {}
    if usage_pending:
        result["platform_usage_status"] = "pending"
    if isinstance(provider.get("error"), dict):
        result["error"] = {"code": "model_service_unavailable", "message": "模型服务暂时不可用"}
    return result


def serialize_response_event(
    provider: dict[str, Any], *, alias: str, response_id: str, usage: dict[str, Any] | None,
    item_ids: dict[str, str], call_ids: dict[str, str], usage_pending: bool = False,
) -> dict[str, Any]:
    event_type = provider.get("type")
    if not isinstance(event_type, str) or not event_type.startswith("response."):
        event_type = "response.in_progress"
    result: dict[str, Any] = {"type": event_type}
    for name in ("sequence_number", "output_index", "content_index"):
        value = provider.get(name)
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            result[name] = value
    if isinstance(provider.get("delta"), str):
        result["delta"] = provider["delta"]
    if isinstance(provider.get("item_id"), str):
        result["item_id"] = item_ids.setdefault(provider["item_id"], _new_id("item"))
    if isinstance(provider.get("item"), dict):
        item = _response_item(provider["item"], item_ids=item_ids, call_ids=call_ids)
        if item is not None:
            result["item"] = item
    if isinstance(provider.get("part"), dict):
        parts = _response_content([provider["part"]])
        if parts:
            result["part"] = parts[0]
    if isinstance(provider.get("error"), dict):
        result["error"] = {"code": "model_service_unavailable", "message": "模型服务暂时不可用"}
    response = provider.get("response")
    if isinstance(response, dict):
        body = dict(response)
        if not isinstance(body.get("output"), list):
            body["output"] = []
        normalized = serialize_response(body, alias=alias, response_id=response_id, usage=usage,
                                        usage_pending=usage_pending, item_ids=item_ids, call_ids=call_ids)
        result["response"] = normalized
    return result
