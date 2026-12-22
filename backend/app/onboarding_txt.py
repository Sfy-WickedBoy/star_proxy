"""Read a single customer TXT in memory. Only the draft, missing names and warnings are public."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field

from pydantic import SecretStr, ValidationError

from .ark_endpoints import SEEDANCE_MODELS, seedance_label, validate_endpoints
from .errors import ApiError
from .onboarding import OnboardingSpec

MAX_TXT_BYTES = 64 * 1024
_CREDENTIALS = {"ak": "access_key_id", "sk": "secret_access_key", "apiKey": "ark_api_key"}
# Embedded keys can lack a delimiter, but words like "spark-film" and "task-service" are common.
_KEY_PATTERN = re.compile(r"aklt|vap_live_|(?<![a-z0-9])(?:ark|sk)-|(?:ark|sk)-[a-z0-9_-]{16}", re.I | re.ASCII)
_LABELS = {
    name: field_name
    for field_name, names in {
        "projectName": ("项目", "项目名", "项目名称", "火山项目名", "火山项目名称", "火山引擎项目名",
                        "火山引擎项目名称", "方舟项目名", "方舟项目名称", "project", "projectname"),
        "customerName": ("客户", "客户名", "客户名称", "customername"),
        "customerRef": ("客户编号", "customerref"),
        "keyName": ("key名称", "业务key名称", "keyname"),
        "volcengineUsername": ("用户名", "火山用户名", "火山引擎用户名", "登录名", "登录账号", "登录用户名",
                               "username", "volcengineusername"),
        "ak": ("ak", "accesskey", "accesskeyid", "访问密钥id"),
        "sk": ("sk", "secretkey", "secretaccesskey", "accesskeysecret", "秘密访问密钥"),
        "apiKey": ("apikey", "arkkey", "arkapikey", "方舟密钥", "方舟apikey", "方舟api密钥", "火山方舟apikey"),
        "password": ("密码", "登录密码", "账号密码", "用户密码", "火山密码", "password", "passwd", "pwd"),
        "loginUrl": ("登录地址", "登录网址", "登录链接", "登录url", "loginurl", "loginaddress", "url"),
        "models": ("模型", "模型名", "模型名称", "模型列表", "model", "models"),
    }.items()
    for name in names
}


def _decode(raw: bytes) -> str:
    if len(raw) > MAX_TXT_BYTES:
        raise ApiError("TXT 文件不能超过 64 KiB", 413, "onboarding_txt_too_large")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("gbk")
        except UnicodeDecodeError:
            raise ApiError("请使用 UTF-8 或 GBK 编码的 TXT 文件", 422, "onboarding_txt_invalid") from None
    if any(not char.isprintable() and char not in "\t\r\n\u3000" for char in text):
        raise ApiError("TXT 含有二进制数据或无效字符", 422, "onboarding_txt_invalid")
    return text


def _credential(name: str, value: str) -> SecretStr:
    minimum = 8 if name == "apiKey" else 1
    if not isinstance(value, str) or not minimum <= len(value) <= 4096 or not re.fullmatch(r"[!-~]+", value):
        raise ApiError("请核对 TXT 或补录的火山凭证格式", 422, "onboarding_txt_credential_invalid")
    return SecretStr(value)


def _check_public(spec: dict, private: tuple[SecretStr, ...]) -> None:
    # Check values separately, never a serialized draft with JSON escaping or field names.
    labels = (
        spec["customerName"], spec["customerRef"], spec["projectName"], spec["keyName"],
        spec["volcengineUsername"] or "", *spec["models"], *spec["access"]["allowedIps"],
        *spec.get("arkEndpoints", {}).values(),
    )
    if (
        any(_KEY_PATTERN.search(label) for label in labels)
        or any(re.search("[:：]", spec[key]) for key in ("keyName", "customerName"))
        or any(secret.get_secret_value() in label for secret in private for label in labels)
    ):
        raise ApiError("开通单公开字段中不能包含凭证或登录信息", 422, "onboarding_txt_sensitive_field")


@dataclass(frozen=True, slots=True)
class ParsedTxt:
    spec: dict = field(repr=False)
    missing: list[str]
    warnings: list[str]
    credentials: dict[str, SecretStr] = field(repr=False)
    _original_project: str = field(repr=False)
    _login: tuple[SecretStr, ...] = field(repr=False)
    _admin_password: SecretStr | None = field(repr=False)

    def complete_credentials(self, overrides: dict[str, str], spec: OnboardingSpec) -> dict[str, str]:
        """Bind a confirmed draft to the original TXT. Use the result only on the server."""
        if self._original_project and self._original_project != spec.projectName:
            raise ApiError("项目名须与 TXT 一致，请核对大小写", 422, "onboarding_txt_project_mismatch")
        expected = {k: v for k, v in self.spec.get("arkEndpoints", {}).items() if k in spec.models}
        if spec.arkEndpoints != expected:
            raise ApiError("所选模型的接入点与 TXT 不一致，请重新导入并核对", 422, "onboarding_txt_endpoint_mismatch")
        if overrides.keys() != _CREDENTIALS.keys() - self.credentials.keys():
            raise ApiError("请仅补齐 TXT 缺失的火山凭证", 422, "onboarding_txt_credentials_incomplete")
        credentials = {**self.credentials, **{k: _credential(k, v) for k, v in overrides.items()}}
        private = [*self._login, *credentials.values()]
        if self._admin_password:
            if any(self._admin_password.get_secret_value() in v for v in overrides.values()):
                raise ApiError("请勿将管理员密码填入火山凭证", 422, "onboarding_txt_sensitive_field")
            private.append(self._admin_password)
        _check_public(spec.model_dump(mode="json"), tuple(private))
        return {target: credentials[key].get_secret_value() for key, target in _CREDENTIALS.items()}


def parse_txt(raw: bytes, aliases: set[str], *, admin_password: str | None = None) -> ParsedTxt:
    values: dict[str, str] = {}
    endpoints: dict[str, str] = {}
    warnings = []
    ignored = False
    text = _decode(raw)
    if admin_password and admin_password in text:
        raise ApiError("请勿在 TXT 中填写管理员密码", 422, "onboarding_txt_sensitive_field")
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip().removesuffix("\\").strip()
        if not line:
            continue
        parts = re.split("[:：]", line, maxsplit=1)
        alias = seedance_label(parts[0])
        if alias and len(parts) == 2:
            if alias not in aliases or alias not in SEEDANCE_MODELS:
                warnings.append(f"第 {number} 行的 Seedance 型号不在当前可用目录，已跳过。")
                continue
            if alias in endpoints:
                raise ApiError(f"第 {number} 行重复指定了同一模型的接入点", 422, "onboarding_txt_duplicate")
            value = parts[1].strip()
            try:
                validate_endpoints({alias: value})
            except ApiError as error:
                raise ApiError(f"第 {number} 行的{error.message}", 422, error.code) from None
            endpoints[alias] = value
            continue
        name = _LABELS.get(re.sub(r"[\s_-]+", "", parts[0]).casefold())
        if not name or len(parts) != 2:
            ignored = True
            continue
        if name in values:
            raise ApiError("TXT 中有重复字段，每项只能填写一次", 422, "onboarding_txt_duplicate")
        values[name] = parts[1].strip()
    login = tuple(SecretStr(values.pop(key)) for key in ("password", "loginUrl") if values.get(key))
    if not any(values.values()) and not endpoints:
        raise ApiError("TXT 中未找到可用的开通信息", 422, "onboarding_txt_invalid")
    if ignored:
        warnings.append("已忽略未识别的行。单独的接入点 ID 和其他型号的接入点不会自动授权。")

    validate_endpoints(endpoints)
    requested = re.findall(r"[^\s,，、;；]+", values.get("models", ""))
    models = [alias for alias in requested if alias in aliases and not alias.lower().startswith("ep-")]
    if len(requested) != len(models):
        warnings.append("部分模型未匹配当前方舟目录，已跳过。")
    if not requested:
        models = list(endpoints)
    elif endpoints.keys() - set(models):
        warnings.append("文件指定了模型列表，未列入其中的接入点已跳过。")
        endpoints = {k: v for k, v in endpoints.items() if k in models}
    if not models:
        warnings.append("请在开通中心选择已获授权的方舟模型。")

    credentials = {key: _credential(key, values[key]) for key in _CREDENTIALS if values.get(key)}
    project = values.get("projectName", "")
    ref = values.get("customerRef") or "C-" + secrets.token_hex(5).upper()
    # Reuse the order validators for supplied fields. The UI may still need to fill project or models.
    labels = {
        "customerName": values.get("customerName") or project,
        "keyName": values.get("keyName") or project,
        "projectName": project,
    }
    try:
        draft = OnboardingSpec.model_validate({
            **{k: v or "-" for k, v in labels.items()}, "customerRef": ref,
            "volcengineUsername": values.get("volcengineUsername") or None,
            "models": models or ["-"], "access": {"mode": "pending"},
        })
    except ValidationError:
        raise ApiError("请核对 TXT 中的客户、项目、用户名和模型格式", 422, "onboarding_txt_invalid") from None
    spec = {**draft.model_dump(mode="json", exclude={"arkEndpoints"}), **labels, "models": models, "quotas": {}}
    if endpoints:
        spec["arkEndpoints"] = endpoints
    _check_public(spec, (*login, *credentials.values()))
    missing = [key for key in _CREDENTIALS if key not in credentials]
    return ParsedTxt(spec, missing, warnings, credentials, project, login,
                     SecretStr(admin_password) if admin_password else None)
