import hashlib
import hmac
import json
import logging
import re
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx
from fastapi.responses import JSONResponse, Response

from .config import Settings
from .database import Database
from .errors import ApiError
from .onboarding_archive import TXT_PREFIX, txt_account
from .project_secrets import ProjectKeys, unavailable, unseal
from .provider_relay import CredentialVault
from .security import ApiPrincipal


REGION = "cn-beijing"
SERVICE = "ark"
VERSION = "2024-01-01"
HOST = "ark.cn-beijing.volcengineapi.com"
IAM_SERVICE = "iam"
IAM_VERSION = "2021-08-01"
IAM_HOST = "iam.volcengineapi.com"
logger = logging.getLogger(__name__)


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _hmac(key: bytes, value: str) -> bytes:
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).digest()


def sign_volcengine_post(
    action: str, request_payload: dict[str, Any], *,
    access_key: str, secret_key: str, host: str, region: str, service: str, version: str,
    content_type: str = "application/json",
) -> tuple[str, bytes, dict[str, str]]:
    body = json.dumps(request_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    payload_hash = _sha256(body)
    x_date = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    short_date = x_date[:8]
    query = f"Action={quote(action, safe='')}&Version={quote(version, safe='')}"
    canonical_headers = (
        f"content-type:{content_type}\nhost:{host}\n"
        f"x-content-sha256:{payload_hash}\nx-date:{x_date}\n"
    )
    signed_headers = "content-type;host;x-content-sha256;x-date"
    canonical_request = f"POST\n/\n{query}\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
    scope = f"{short_date}/{region}/{service}/request"
    string_to_sign = f"HMAC-SHA256\n{x_date}\n{scope}\n{_sha256(canonical_request.encode('utf-8'))}"
    k_date = _hmac(secret_key.encode("utf-8"), short_date)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, service)
    k_signing = _hmac(k_service, "request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    authorization = (
        f"HMAC-SHA256 Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    headers = {
        "content-type": content_type,
        "host": host,
        "x-content-sha256": payload_hash,
        "x-date": x_date,
        "authorization": authorization,
    }
    return f"https://{host}/?{query}", body, headers


class RejectedAssetResponse(ApiError):
    """Retain the upstream outcome for local accounting without exposing the body."""

    def __init__(self, accepted: bool) -> None:
        super().__init__("素材服务返回了不可转发的响应", 502, "volc_response_rejected")
        self.accepted = accepted


class VolcengineClient:
    def __init__(
        self,
        settings: Settings,
        database: Database,
        transport: httpx.AsyncBaseTransport | None = None,
        *, vault: CredentialVault | None = None,
    ) -> None:
        self.settings = settings
        self.database = database
        self.vault = vault or CredentialVault(settings, database.path)
        self.transport = transport
        self._client: httpx.AsyncClient | None = None

    def _http_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self.settings.upstream_timeout_seconds,
                transport=self.transport,
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _legacy_keys(self) -> ProjectKeys:
        access_key = self.settings.volcengine_access_key
        secret_key = self.settings.volcengine_secret_key
        if not access_key or not secret_key:
            raise ApiError("服务端尚未配置火山引擎 AK/SK", 503, "upstream_credentials_missing")
        return ProjectKeys(access_key, secret_key)

    def onboarding_identity(self, ref: str, name: str) -> dict[str, str]:
        if ref.startswith(TXT_PREFIX):
            with self.database.connect() as db:
                return txt_account(db, self.vault, ref, name)
        return self.settings.onboarding_account(ref, name, require_ark=False)

    def asset_binding(self, name: str, key_id: str | None = None) -> tuple[str, ProjectKeys, str | None]:
        with self.database.connect() as db:
            row = db.execute(
                "SELECT p.volc_credential_id,v.*,ob.credential_ref AS onboarding_ref "
                "FROM projects p LEFT JOIN volcengine_credentials v ON v.id=p.volc_credential_id "
                "LEFT JOIN customer_onboardings ob ON ob.linked_project=p.name WHERE p.name=?", (name,)
            ).fetchone()
        if row is None:
            raise unavailable()
        account = self.settings.asset_account_for(key_id, name) if key_id else None
        if account:
            if row["volc_credential_id"] is not None:
                raise unavailable()
            return name, ProjectKeys(account["access_key_id"].strip(), account["secret_access_key"].strip()), None
        if row["volc_credential_id"] is None:
            if row["onboarding_ref"]:
                account = self.onboarding_identity(row["onboarding_ref"], name)
                if "credential_id" in account:
                    raise unavailable()
                return name, ProjectKeys(account["access_key_id"], account["secret_access_key"]), None
            return name, self._legacy_keys(), None
        if not row["enabled"]:
            raise unavailable()
        return row["upstream_name"], unseal(self.settings, row, row["active_ref"]), row["active_ref"]

    @staticmethod
    def _signed_request(action: str, payload: dict[str, Any], project_name: str, keys: ProjectKeys):
        request_payload = {k: v for k, v in payload.items() if k.lower() != "projectname"}
        request_payload["ProjectName"] = project_name
        return sign_volcengine_post(
            action, request_payload, access_key=keys.access, secret_key=keys.secret,
            host=HOST, region=REGION, service=SERVICE, version=VERSION,
        )

    def _signed_get_request(
        self,
        action: str,
        params: dict[str, str],
        *,
        service: str,
        version: str,
        host: str,
        keys: ProjectKeys,
    ) -> tuple[str, dict[str, str]]:
        access_key, secret_key = keys.access, keys.secret
        query_params = {"Action": action, "Version": version, **params}
        query = "&".join(
            f"{quote(key, safe='-_.~')}={quote(str(value), safe='-_.~')}"
            for key, value in sorted(query_params.items())
        )
        payload_hash = _sha256(b"")
        x_date = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        short_date = x_date[:8]
        canonical_headers = f"host:{host}\nx-date:{x_date}\n"
        signed_headers = "host;x-date"
        canonical_request = f"GET\n/\n{query}\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
        scope = f"{short_date}/{REGION}/{service}/request"
        string_to_sign = f"HMAC-SHA256\n{x_date}\n{scope}\n{_sha256(canonical_request.encode('utf-8'))}"
        k_date = _hmac(secret_key.encode("utf-8"), short_date)
        k_region = _hmac(k_date, REGION)
        k_service = _hmac(k_region, service)
        k_signing = _hmac(k_service, "request")
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        authorization = (
            f"HMAC-SHA256 Credential={access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        return f"https://{host}/?{query}", {
            "host": host,
            "x-date": x_date,
            "authorization": authorization,
        }

    async def get_project(
        self, project_name: str, *, credentials: tuple[str, str] | None = None,
    ) -> dict[str, Any] | None:
        """Use the designated onboarding identity for pre-registration checks."""
        keys = ProjectKeys(*credentials) if credentials is not None else self._legacy_keys()
        return await self._get_project(project_name, keys)

    async def _get_project(self, project_name: str, keys: ProjectKeys) -> dict[str, Any] | None:
        url, headers = self._signed_get_request(
            "GetProject",
            {"ProjectName": project_name},
            service=IAM_SERVICE,
            version=IAM_VERSION,
            host=IAM_HOST,
            keys=keys,
        )
        try:
            upstream = await self._http_client().get(url, headers=headers)
        except httpx.RequestError as error:
            logger.warning("Volcengine project validation failed: %s", type(error).__name__)
            raise ApiError(
                "无法连接火山项目校验服务，请稍后重试",
                502,
                "volcengine_project_validation_unreachable",
            ) from None

        try:
            content = upstream.json()
        except ValueError:
            raise ApiError(
                "火山项目校验服务返回了无法识别的响应",
                502,
                "volcengine_project_validation_invalid_response",
            ) from None

        metadata = content.get("ResponseMetadata") if isinstance(content, dict) else None
        upstream_error = metadata.get("Error") if isinstance(metadata, dict) else None
        upstream_code = upstream_error.get("Code") if isinstance(upstream_error, dict) else None
        if upstream.status_code == 404 or upstream_code == "EntityNotFound":
            return None
        if upstream.status_code in {401, 403}:
            raise ApiError(
                "当前火山 AK/SK 无权读取资源项目，请授予 iam:GetProject 权限",
                502,
                "volcengine_project_validation_forbidden",
            )
        if not upstream.is_success or upstream_error or (isinstance(content, dict) and content.get("Error")):
            raise ApiError(
                "火山项目校验失败，请检查 AK/SK、项目读取权限和火山服务状态",
                502,
                "volcengine_project_validation_failed",
            )

        result = content.get("Result", content) if isinstance(content, dict) else {}
        if not isinstance(result, dict) or not isinstance(result.get("ProjectName"), str):
            raise ApiError(
                "火山项目校验响应缺少 ProjectName",
                502,
                "volcengine_project_validation_invalid_response",
            )
        return result

    async def _probe(self, method: str, url: str, headers: dict, error: ApiError,
                     body: bytes | None = None) -> dict:
        try:
            resp = await self._http_client().request(method, url, headers=headers, content=body)
            data = resp.json() if resp.is_success else {}
        except (httpx.RequestError, ValueError):
            raise error from None
        if not isinstance(data, dict) or not isinstance(data.get("Result"), dict):
            raise error
        meta = data.get("ResponseMetadata", {})
        if not isinstance(meta, dict) or meta.get("Error") or data.get("Error"):
            raise error
        return data["Result"]

    async def verify_binding(self, name: str, keys: ProjectKeys) -> dict[str, str]:
        """Probe the exact identity, named resource and read-only asset scope, in order."""
        url, headers = self._signed_get_request(
            "GetCallerIdentity", {}, service="sts", version="2018-01-01", host="sts.volcengineapi.com", keys=keys,
        )
        identity = await self._probe("GET", url, headers, ApiError(
            "无法核验火山用户，请检查凭证和 STS 服务", 502, "volc_identity_failed"))
        account = str(identity.get("AccountId", ""))
        user = str(identity.get("IdentityId", ""))
        trn = identity.get("Trn")
        match = re.fullmatch(r"trn:iam::([0-9]{1,32}):user/([a-zA-Z0-9_.@-]{1,64})", trn) if isinstance(trn, str) else None
        if (identity.get("IdentityType") != "User" or not match or match[1] != account
                or not re.fullmatch("[0-9]{1,32}", user)):
            raise ApiError("请使用项目对应的 IAM 子用户凭证", 422, "volc_user_required")
        if any(value in field for value in (keys.access, keys.secret) for field in (account, user, match[2], name)):
            raise ApiError("火山身份信息不可用", 502, "volc_identity_failed")
        project = await self._get_project(name, keys)
        if not project or project["ProjectName"] != name or str(project.get("AccountID")) != account:
            raise ApiError("火山主账号或项目名不匹配，请核对项目名称及大小写", 422, "volc_project_mismatch")
        url, body, headers = self._signed_request(
            "ListAssetGroups", {"PageNumber": 1, "PageSize": 1, "Filter": {"GroupType": "AIGC"}}, name, keys,
        )
        denied = ApiError("无法读取项目的素材组列表，请核对权限和服务状态", 502, "volc_asset_probe_failed")
        result = await self._probe("POST", url, headers, denied, body)
        if not isinstance(result.get("Items"), list) or any(
            not isinstance(item, dict) or item.get("ProjectName", name) != name for item in result["Items"]
        ):
            raise denied
        return {"account_id": account, "user_id": user, "user_name": match[2], "upstream_name": name}

    async def call(self, action: str, payload: dict[str, Any], principal: ApiPrincipal) -> Response:
        started = time.monotonic()
        name, keys, ref = self.asset_binding(principal.project_name, principal.id)
        url, body, headers = self._signed_request(action, payload, name, keys)
        try:
            upstream = await self._http_client().post(url, content=body, headers=headers)
        except httpx.RequestError as error:
            duration_ms = round((time.monotonic() - started) * 1000)
            self.database.log_request(
                principal.id,
                principal.project_name,
                action,
                502,
                duration_ms,
            )
            logger.warning(
                "Volcengine request failed: action=%s project=%s error=%s duration_ms=%s",
                action,
                principal.project_name,
                type(error).__name__,
                duration_ms,
            )
            raise ApiError("无法连接火山引擎服务", 502, "upstream_unreachable") from None

        self.database.log_request(
            principal.id,
            principal.project_name,
            action,
            upstream.status_code,
            round((time.monotonic() - started) * 1000),
        )
        if ref and upstream.status_code in (401, 403):
            # Never let a late response from an old key overwrite a newer version's health.
            with self.database.connect() as db:
                db.execute(
                    "UPDATE volcengine_credentials SET checked_at=CURRENT_TIMESTAMP,check_error=? "
                    "WHERE id=(SELECT volc_credential_id FROM projects WHERE name=?) AND active_ref=?",
                    ("火山拒绝了素材请求，请核对该用户的凭证及读写权限", principal.project_name, ref),
                )
        try:
            content = upstream.json()
            response = JSONResponse(
                status_code=upstream.status_code,
                content=content,
                headers={"x-upstream-service": "volcengine-ark"},
            )
        except ValueError:
            response = Response(
                status_code=upstream.status_code,
                content=upstream.content,
                media_type=upstream.headers.get("content-type", "text/plain"),
                headers={"x-upstream-service": "volcengine-ark"},
            )
        # Check the bytes going to the customer, including decoded JSON escape sequences.
        for value in (keys.access, keys.secret):
            if value.encode() in response.body or value in response.headers.get("content-type", ""):
                raise RejectedAssetResponse(upstream.is_success)
        return response
