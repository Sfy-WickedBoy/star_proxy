"""Seed Audio 1.5 on domestic Ark. Only public project aliases and HTTPS references."""
import re
from decimal import Decimal

from .errors import ApiError
from .platform_media_fetch import MediaFetchError, _target

ALIAS = "doubao-seed-audio-1.5"
MODEL = "doubao-seed-audio-1-5-261128"
VERSION = "2026-12-25"
SOURCE = "https://docs.volcengine.com/docs/doubao-voice/billing-instructions?lang=zh"
PRICES = {"output:standard": Decimal("1"), "output:video": Decimal("6"),
          "output:separation": Decimal("0.35"), "output:dubbing": Decimal("4")}
FORMATS = ("wav", "mp3", "ogg_opus")
LANGUAGES = frozenset("zh en ja ko de fr pt-BR th id vi ms fil it ru nl pl tr sv es-ES es-MX ar pt-PT fi da no cs hu el ro hi".split())
FIELDS = {"model", "prompt", "format", "audio_url", "image_url", "video_url", "speaker",
          "mode", "target_language", "include"}
CAPABILITIES = {"audioGenerations": True, "maxDuration": 360, "billingMetric": "audio_second",
                "billingUnit": 60, "formats": list(FORMATS), "maxReferenceAudios": 6}


def require(ok, message):
    if not ok:
        raise ApiError(message, 422, "audio_parameter_unsupported")


def input_url(value):
    try:
        _target(value)
    except MediaFetchError:
        raise ApiError("参考素材须使用有效的 HTTPS 地址", 422, "audio_url_invalid") from None
    return value


def request_body(payload):
    require(not set(payload) - FIELDS, "该型号不支持此字段，请在 prompt 中描述期望时长")
    mode = payload.get("mode", "generate")
    require(mode in ("generate", "separate", "dub"), "mode 仅支持 generate、separate 或 dub")
    fmt = payload.get("format", "wav")
    require(fmt in FORMATS, "不支持的音频输出格式")
    prompt = payload.get("prompt")
    content = []
    body = {"model": MODEL, "content": content, "output_format": fmt, "watermark": True}
    if mode != "dub":
        require(isinstance(prompt, str) and prompt.strip() and len(prompt) <= 10000, "prompt 须为 1 至 10000 个字符")
        require("target_language" not in payload, "仅翻配可指定目标语言")
    else:
        require(not {"audio_url", "image_url", "speaker", "prompt"}.intersection(payload)
                and "video_url" in payload, "翻配仅接受视频素材和目标语言")
        language = payload.get("target_language")
        require(isinstance(language, str) and language in LANGUAGES, "请填写支持的翻配目标语言")
        body["dubbing_config"] = {"target_language": language}
    audios = payload.get("audio_url", [])
    if isinstance(audios, str):
        audios = [audios]
    require(isinstance(audios, list) and ("audio_url" not in payload or audios)
            and len(audios) + int("speaker" in payload) <= 6, "参考音频和音色合计最多 6 个")
    if mode == "separate":
        require(len(audios) == 1 and not {"image_url", "video_url", "speaker"}.intersection(payload),
                "分轨须提供一段独立音频")
    if "image_url" in payload:
        require(not audios and not {"video_url", "speaker"}.intersection(payload), "图片不能和其他素材混用")
        content.append({"type": "image_url", "image_url": {"url": input_url(payload["image_url"])},
                        "role": "reference_image"})
    for url in audios:
        content.append({"type": "audio_url", "audio_url": {"url": input_url(url)},
                        "role": "separate_audio" if mode == "separate" else "reference_audio"})
    if "speaker" in payload:
        speaker = payload["speaker"]
        require(isinstance(speaker, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", speaker), "请使用预置音色 ID")
        content.append({"type": "audio_url", "audio_url": {"url": "speaker://" + speaker}, "role": "reference_audio"})
    if "video_url" in payload:
        content.append({"type": "video_url", "video_url": {"url": input_url(payload["video_url"])},
                        "role": "dubbing_video" if mode == "dub" else "reference_video"})
    if mode != "dub":
        content.append({"type": "text", "text": prompt})
    allowed = {"subtitles.srt", "subtitles.jsonl"} if mode != "separate" else set()
    if "video_url" in payload:
        allowed.add("video_url")
    if mode == "dub":
        allowed.update({"subtitles_source.srt", "subtitles_source.jsonl"})
    if "include" in payload:
        include = payload["include"]
        require(isinstance(include, list) and all(isinstance(k, str) and k in allowed for k in include)
                and len(set(include)) == len(include), "附加产物与任务不匹配")
        body["include"] = include
    dimension = {"dub": "output:dubbing", "separate": "output:separation"}.get(
        mode, "output:video" if "video_url" in payload else "output:standard")
    return body, dimension


def parse_result(data, body, dimension):
    content = data.get("content")
    tracks = content.get("audios") if isinstance(content, dict) else None
    if (data.get("error") or not isinstance(tracks, list) or not tracks
            or len(tracks) > (6 if dimension == "output:separation" else 1)):
        raise ApiError("音频生成结果无效", 502, "provider_response_invalid")

    def result_url(value):
        try:
            _target(value)
        except MediaFetchError:
            return None
        return value

    items = []
    for track in tracks:
        if not isinstance(track, dict) or not result_url(track.get("url")):
            raise ApiError("音轨地址无效", 502, "provider_response_invalid")
        item = {"url": track["url"]}
        if track.get("type") in ("speaker", "sfx", "bgm", "composite"):
            item["type"] = track["type"]
        items.append(item)
    result = {"data": items, "format": body["output_format"]}
    include = body.get("include", [])
    if "video_url" in include and result_url(content.get("video_url")):
        result["video_url"] = content["video_url"]
    for kind in ("subtitles", "subtitles_source"):
        if any(k.startswith(kind + ".") for k in include) and isinstance(content.get(kind), list):
            result[kind] = [{"format": sub["format"], "url": sub["url"]} for sub in content[kind]
                            if isinstance(sub, dict) and sub.get("format") in ("srt", "jsonl")
                            and f"{kind}.{sub['format']}" in include and result_url(sub.get("url"))]
    usage = data.get("usage")
    ms = usage.get("duration_ms") if isinstance(usage, dict) else None
    maximum = 2160000 if dimension == "output:separation" else 360000
    seconds = Decimal(ms) / 1000 if type(ms) is int and 0 < ms <= maximum else None
    return result, seconds
