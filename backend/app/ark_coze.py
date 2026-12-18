"""Fixed Ark mapping shared by the isolated Coze acceptance run and relay."""

from typing import Any

from .errors import ApiError


ALIAS = "coze-2.2-turbo"
MODEL = (
    ALIAS, "Coze-2.2-Turbo", "volcengine_ark", "text", "openai_text", "coze-2-2-turbo-261215",
    {"chat": True, "responses": True, "stream": True, "imageInput": True, "vision": True},
)


def validate_input(value: Any) -> None:
    """Ark also takes audio/video, which the text and image meter cannot cover."""
    if isinstance(value, list):
        for item in value:
            validate_input(item)
    elif isinstance(value, dict):
        if value.get("type") in (
            "input_audio", "audio_url", "audio", "input_video", "video_url", "video",
        ):
            raise ApiError("该模型当前仅开放文本与图片输入", 422, "model_operation_unsupported")
        for key in ("content", "output"):
            if key in value:
                validate_input(value[key])
