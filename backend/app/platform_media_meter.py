"""Local media measurement primitives for the platform's sales meter."""

import json
import os
import base64
import binascii
import subprocess
import tempfile
import wave
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Literal

from .platform_media_fetch import fetch_media


class MediaMeasurementError(ValueError):
    """Media cannot be measured reliably under the platform rules."""


def count_input_images(payload: dict[str, Any]) -> int:
    """Count image items in an already-validated public request."""
    if not isinstance(payload, dict):
        raise MediaMeasurementError("图片请求格式无效")

    def visit(value: Any) -> int:
        if isinstance(value, list):
            return sum(visit(item) for item in value)
        if isinstance(value, dict):
            kind = value.get("type")
            if isinstance(kind, str) and kind in {"image", "image_url", "input_image"}:
                return 1
            return sum(visit(item) for item in value.values())
        return 0

    top_level = payload.get("image")
    if isinstance(top_level, list):
        count = len(top_level)
    else:
        count = int(top_level is not None and top_level != "")
    count += sum(int(isinstance(payload.get(key), str) and bool(payload[key])) for key in ("image_url", "image_data"))
    count += sum(visit(payload[key]) for key in ("messages", "input", "content") if key in payload)
    metadata = payload.get("metadata")
    if isinstance(metadata, dict) and "content" in metadata:
        count += visit(metadata["content"])
    return count


def count_output_images(response: dict[str, Any]) -> int:
    """Count delivered image items, not requested quantity or failed items."""
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        raise MediaMeasurementError("图片响应格式无效")
    count = sum(
        1 for item in response["data"]
        if isinstance(item, dict) and not item.get("error")
        and any(isinstance(item.get(key), str) and item[key] for key in ("url", "b64_json"))
    )
    if count == 0:
        raise MediaMeasurementError("图片响应不包含成功结果")
    return count


def input_media_sources(payload: dict[str, Any], kind: Literal["audio", "video"]) -> list[str]:
    """Extract explicit media URLs from validated model request content."""
    if not isinstance(payload, dict):
        raise MediaMeasurementError("媒体请求格式无效")
    types = {"audio": {"audio_url", "input_audio", "audio"},
             "video": {"video_url", "input_video", "video"}}[kind]
    fields = {"audio_url", "input_audio", "audio"} if kind == "audio" else {"video_url", "input_video", "video"}
    sources: list[str] = []

    def add(value: Any) -> None:
        url = value.get("url") if isinstance(value, dict) else value
        if not isinstance(url, str) or not url.strip():
            raise MediaMeasurementError("媒体输入地址无效")
        source = url.strip()
        # Preserve repeated references: billing counts each media item the
        # request supplied, even when two items reuse the same URL.
        sources.append(source)

    def visit(value: Any) -> None:
        if isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, dict):
            item_type = value.get("type")
            if isinstance(item_type, str) and item_type in types:
                matching = [key for key in fields if key in value]
                if len(matching) != 1:
                    raise MediaMeasurementError("媒体输入字段无效")
                add(value[matching[0]])
            else:
                for key in fields:
                    if key in value:
                        add(value[key])

    for key in fields:
        if key in payload:
            add(payload[key])
    if "input" in payload:
        visit(payload["input"])
    metadata = payload.get("metadata")
    if isinstance(metadata, dict) and "content" in metadata:
        visit(metadata["content"])
    if "content" in payload:
        visit(payload["content"])
    return sources


def _positive_seconds(value: object) -> Decimal | None:
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result <= 0:
            return None
        rounded = result.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        return rounded if rounded > 0 else None
    except (InvalidOperation, ValueError):
        return None


def measure_local_duration(
    path: Path,
    kind: Literal["audio", "video"],
    *,
    ffprobe_path: str = "ffprobe",
    max_bytes: int = 100 * 1024 * 1024,
    timeout_seconds: int = 30,
) -> Decimal:
    """Measure a local audio/video stream in seconds, rounded to milliseconds.

    ffprobe receives only an already-open file as stdin and is restricted to
    the pipe protocol. It cannot follow a media file's external URL or path.
    WAV is handled directly because pipe input does not expose its duration to
    ffprobe. The caller owns obtaining and safely deleting the local file.
    """
    if kind not in {"audio", "video"} or max_bytes <= 0 or timeout_seconds <= 0:
        raise MediaMeasurementError("媒体计量参数无效")
    try:
        # An unbuffered descriptor keeps the kernel offset in sync when it is
        # passed to ffprobe after reading the header and seeking back to zero.
        with path.open("rb", buffering=0) as source:
            size = os.fstat(source.fileno()).st_size
            if size <= 0 or size > max_bytes:
                raise MediaMeasurementError("媒体大小超出计量限制")
            header = source.read(12)
            source.seek(0)
            if kind == "audio" and header[:4] == b"RIFF" and header[8:12] == b"WAVE":
                try:
                    with wave.open(source, "rb") as wav:
                        rate, frames = wav.getframerate(), wav.getnframes()
                        if rate <= 0 or frames <= 0:
                            raise MediaMeasurementError("音频时长无效")
                        frame_size = wav.getnchannels() * wav.getsampwidth()
                        actual_bytes = 0
                        while chunk := wav.readframes(8192):
                            actual_bytes += len(chunk)
                        if frame_size <= 0 or actual_bytes != frames * frame_size:
                            raise MediaMeasurementError("音频文件不完整")
                        duration = _positive_seconds(Decimal(frames) / Decimal(rate))
                        if duration is None:
                            raise MediaMeasurementError("音频时长无效")
                        return duration
                except (wave.Error, EOFError) as error:
                    raise MediaMeasurementError("无法解析音频") from error
            result = subprocess.run(
                [ffprobe_path, "-v", "error", "-protocol_whitelist", "pipe", "-show_entries",
                 "format=duration:stream=codec_type,duration", "-of", "json", "-i", "pipe:0"],
                stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=timeout_seconds, check=False,
            )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise MediaMeasurementError("无法读取或探测媒体") from error
    if result.returncode != 0:
        raise MediaMeasurementError("无法解析媒体")
    try:
        probe = json.loads(result.stdout)
        streams = probe.get("streams", [])
        if not isinstance(streams, list):
            raise MediaMeasurementError("媒体流格式无效")
        matching = [item for item in streams if isinstance(item, dict) and item.get("codec_type") == kind]
        if not matching:
            raise MediaMeasurementError("媒体不包含所需类型的流")
        fmt = probe.get("format") if isinstance(probe.get("format"), dict) else {}
        # Container duration may include a longer stream of the other type.
        other_media = any(isinstance(item, dict) and item.get("codec_type") in {"audio", "video"}
                          and item.get("codec_type") != kind for item in streams)
        candidates = [item.get("duration") for item in matching]
        if not other_media:
            candidates.append(fmt.get("duration"))
        for value in candidates:
            duration = _positive_seconds(value)
            if duration is not None:
                return duration
    except (ValueError, TypeError, AttributeError) as error:
        if isinstance(error, MediaMeasurementError):
            raise
        raise MediaMeasurementError("媒体探测结果无效") from error
    raise MediaMeasurementError("无法确定媒体时长")


def measure_remote_duration(
    url: str,
    kind: Literal["audio", "video"],
    *,
    ffprobe_path: str = "ffprobe",
    allowed_hosts: frozenset[str] | None = None,
    max_bytes: int = 100 * 1024 * 1024,
    timeout_seconds: int = 30,
) -> Decimal:
    """Safely download a bounded public media URL and measure it locally."""
    # Close the writer before probing. Windows does not allow reopening a
    # delete-on-close file, and the private directory still guarantees cleanup.
    with tempfile.TemporaryDirectory(prefix="platform-meter-") as directory:
        path = Path(directory) / "input.media"
        try:
            with path.open("xb") as local:
                fetch_media(url, local, max_bytes=max_bytes, timeout_seconds=timeout_seconds,
                            allowed_hosts=allowed_hosts)
            return measure_local_duration(path, kind, ffprobe_path=ffprobe_path,
                                          max_bytes=max_bytes, timeout_seconds=timeout_seconds)
        except Exception as error:
            if isinstance(error, MediaMeasurementError):
                raise
            raise MediaMeasurementError("无法安全读取媒体") from error


def measure_base64_duration(
    value: str,
    kind: Literal["audio", "video"],
    *,
    ffprobe_path: str = "ffprobe",
    max_bytes: int = 100 * 1024 * 1024,
    timeout_seconds: int = 30,
) -> Decimal:
    """Decode bounded base64 media to a temporary file and measure its stream."""
    if not isinstance(value, str) or len(value) > ((max_bytes + 2) // 3) * 4 + 256:
        raise MediaMeasurementError("媒体编码超出计量限制")
    encoded = value
    if value.startswith("data:"):
        header, separator, encoded = value.partition(",")
        if not separator or ";base64" not in header.lower():
            raise MediaMeasurementError("媒体编码格式无效")
    try:
        content = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise MediaMeasurementError("媒体编码格式无效") from error
    if not content or len(content) > max_bytes:
        raise MediaMeasurementError("媒体大小超出计量限制")
    with tempfile.TemporaryDirectory(prefix="platform-meter-") as directory:
        path = Path(directory) / "input.media"
        path.write_bytes(content)
        return measure_local_duration(path, kind, ffprobe_path=ffprobe_path,
                                      max_bytes=max_bytes, timeout_seconds=timeout_seconds)
