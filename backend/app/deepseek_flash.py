"""Dated Ark releases and the existing, multi-provider compatibility ID."""

COMPAT_ALIAS = "deepseek-v4.1-flash"
FLASH_1017 = "deepseek-v4.1-flash-1017"
FLASH_1214 = "deepseek-v4.1-flash-1214"
RELEASE_DATES = {FLASH_1017: "2026-10-17", FLASH_1214: "2026-12-14"}

_CAPABILITIES = {"chat": True, "responses": True, "stream": True, "imageInput": True, "vision": True}
_ARK_1017 = "deepseek-v4-1-flash-261017"
MODELS = (
    # Only the undated ID can use the rolling DeepSeek and TokenHub routes.
    (COMPAT_ALIAS, "DeepSeek V4.1 Flash（兼容 ID）", "volcengine_ark", "text", "openai_text",
     _ARK_1017, _CAPABILITIES),
    (FLASH_1017, "DeepSeek V4.1 Flash 1017", "volcengine_ark", "text", "openai_text",
     _ARK_1017, _CAPABILITIES),
    (FLASH_1214, "DeepSeek V4.1 Flash 1214", "volcengine_ark", "text", "openai_text",
     "deepseek-v4-1-flash-261214", _CAPABILITIES),
)


def release_info(alias: str) -> dict[str, str | bool]:
    """Expose only public release information, never a provider model ID."""
    if alias == COMPAT_ALIAS:
        return {"compatibilityOnly": True}
    if alias in RELEASE_DATES:
        return {"releaseDate": RELEASE_DATES[alias]}
    return {}
