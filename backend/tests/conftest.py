import smtplib
from collections.abc import Callable, Iterator
from functools import partialmethod
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from hypothesis import settings as hypothesis_settings
from PIL import Image
from pillow_heif import register_heif_opener

from app.ark_bills import ArkBills
from app.ark_cloud import ArkCloud
from app.config import Settings
from app.errors import ApiError
from app.main import create_app
from app.toc_phone import VolcSmsSender
from app.toc_wechat import WechatLogin
from app.volcengine import VolcengineClient


UNRESTRICTED_KEY = {"allowedIps": [], "confirmUnrestricted": True, "currentPassword": "Test-admin-password!2026"}
ADMIN_HEADERS = {"x-admin-token": "test-admin", "content-type": "application/json"}


def image_bytes(image_format: str) -> bytes:
    register_heif_opener()
    output = BytesIO()
    Image.new("RGB", (512, 512), "#526d82").save(output, format=image_format)
    return output.getvalue()


JPEG = image_bytes("JPEG")
PNG = image_bytes("PNG")
WEBP = image_bytes("WEBP")
BMP = image_bytes("BMP")
TIFF = image_bytes("TIFF")
GIF = image_bytes("GIF")
HEIF = image_bytes("HEIF")


class FakeVolcengine:
    async def call(self, action, payload, principal):
        return JSONResponse({"action": action, "payload": payload, "projectName": principal.project_name})


@pytest.fixture(autouse=True)
def numeric_test_peer(monkeypatch: pytest.MonkeyPatch) -> None:
    # Starlette's default peer is the hostname "testclient". Use a real
    # address in ASGI scopes while preserving explicit client= overrides.
    monkeypatch.setattr(TestClient, "__init__", partialmethod(TestClient.__init__, client=("127.0.0.1", 50000)))


@pytest.fixture(autouse=True)
def stub_volcengine_project_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    async def get_project(_: VolcengineClient, project_name: str) -> dict[str, str]:
        return {"ProjectName": project_name, "Status": "active"}

    monkeypatch.setattr(VolcengineClient, "get_project", get_project)


@pytest.fixture(autouse=True)
def block_real_ark_cloud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VOLCENGINE_PROVISION_ACCOUNTS_JSON", raising=False)
    execute = ArkCloud.execute

    async def mock_only(worker, job):
        if not isinstance(worker.transport, httpx.MockTransport):
            raise AssertionError("Ark IAM tests require a mock transport")
        await execute(worker, job)

    monkeypatch.setattr(ArkCloud, "execute", mock_only)


@pytest.fixture(autouse=True)
def block_real_ark_bills(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VOLCENGINE_BILL_ACCOUNTS_JSON", raising=False)
    sync = ArkBills.sync

    async def mock_only(service, day):
        if not isinstance(service.transport, httpx.MockTransport):
            raise AssertionError("Ark billing tests require a mock transport")
        await sync(service, day)

    monkeypatch.setattr(ArkBills, "sync", mock_only)
    probe = ArkBills.probe

    async def mock_probe(service, source):
        if not isinstance(service.transport, httpx.MockTransport):
            raise AssertionError("Ark billing tests require a mock transport")
        return await probe(service, source)

    monkeypatch.setattr(ArkBills, "probe", mock_probe)


@pytest.fixture(autouse=True)
def block_real_wechat(monkeypatch: pytest.MonkeyPatch) -> None:
    verify = WechatLogin._verify_ticket

    def mock_only(service, ticket):
        if service.transport is None:
            raise AssertionError("WeChat tests require a mock transport")
        return verify(service, ticket)

    monkeypatch.setattr(WechatLogin, "_verify_ticket", mock_only)


@pytest.fixture(autouse=True)
def block_real_sms(monkeypatch: pytest.MonkeyPatch) -> None:
    send = VolcSmsSender.send

    def mock_only(sender: VolcSmsSender, phone: str, code: str) -> None:
        if sender.transport is None:
            raise AssertionError("SMS tests require a mock transport")
        send(sender, phone, code)

    monkeypatch.setattr(VolcSmsSender, "send", mock_only)


@pytest.fixture(autouse=True)
def block_real_smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail fast if a test tries to connect to a real SMTP server."""

    def reject_real_smtp(*args: object, **kwargs: object) -> None:
        raise AssertionError("tests must not open a real SMTP connection")

    monkeypatch.setattr(smtplib, "SMTP", reject_real_smtp)
    monkeypatch.setattr(smtplib, "SMTP_SSL", reject_real_smtp)


def build_settings(database_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "volcengine_access_key": "test-ak",
        "volcengine_secret_key": "test-sk",
        "tos_bucket": "test-bucket",
        "tos_public_base_url": "https://cdn.example.com",
        "admin_cookie_secure": False,
        "admin_argon2_time_cost": 1,
        "admin_argon2_memory_cost": 8192,
        "admin_argon2_parallelism": 1,
        "admin_backup_enabled": False,
        "multi_provider_enabled": False,
        "system_monitor_enabled": False,
        "smtp_host": "",
        "smtp_username": "",
        "smtp_password": None,
        "smtp_from_email": "",
        "alert_email_recipients": "",
        "database_path": database_path,
        "cors_origins": "http://localhost:3000",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture(autouse=True)
def migrate_legacy_admin_test_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run existing internal-route tests through the real session/CSRF flow.

    The old test suite uses a sentinel X-Admin-Token header in many places. It is
    converted only in tests; production no longer accepts that header.
    """
    original_request = TestClient.request

    def request_with_admin_session(self: TestClient, method: str, url: str, **kwargs: object):
        headers = dict(kwargs.get("headers") or {})
        legacy = headers.pop("x-admin-token", None) or headers.pop("X-Admin-Token", None)
        if legacy == "test-admin":
            csrf_token = getattr(self, "_test_admin_csrf", None)
            if csrf_token is None:
                try:
                    _, initial_password = self.app.state.admin_auth.create_initial_super_admin(
                        "test-admin", "Test Admin"
                    )
                    # Legacy internal-route tests represent a daily business operator,
                    # not the security-only super administrator.
                    with self.app.state.database.connect() as connection:
                        connection.execute(
                            "UPDATE admin_users SET role='admin' WHERE username_normalized='test-admin'"
                        )
                    login_password = initial_password
                except ApiError as error:
                    if error.code != "initial_admin_exists":
                        raise
                    login_password = "Test-admin-password!2026"
                login = original_request(
                    self,
                    "POST",
                    "/api/internal/auth/login",
                    json={"username": "test-admin", "password": login_password},
                )
                if login.status_code != 200:
                    raise AssertionError(login.text)
                csrf_token = login.json()["csrfToken"]
                if login.json()["user"]["mustChangePassword"]:
                    changed = original_request(
                        self,
                        "POST",
                        "/api/internal/auth/change-password",
                        headers={"X-CSRF-Token": csrf_token},
                        json={
                            "currentPassword": login_password,
                            "newPassword": "Test-admin-password!2026",
                        },
                    )
                    if changed.status_code != 200:
                        raise AssertionError(changed.text)
                    login = original_request(
                        self,
                        "POST",
                        "/api/internal/auth/login",
                        json={"username": "test-admin", "password": "Test-admin-password!2026"},
                    )
                    if login.status_code != 200:
                        raise AssertionError(login.text)
                    csrf_token = login.json()["csrfToken"]
                setattr(self, "_test_admin_csrf", csrf_token)
            headers["X-CSRF-Token"] = csrf_token
            kwargs["headers"] = headers
        return original_request(self, method, url, **kwargs)

    monkeypatch.setattr(TestClient, "request", request_with_admin_session)


def create_project(client: TestClient, name: str = "drama_prod") -> None:
    response = client.post(
        "/api/internal/project/create",
        headers=ADMIN_HEADERS,
        json={"name": name, "displayName": "短剧生产", "description": "production"},
    )
    assert response.status_code == 201, response.text


def create_key(client: TestClient, project_name: str = "drama_prod", name: str = "production") -> tuple[str, str]:
    response = client.post(
        "/api/internal/apikey/create",
        headers=ADMIN_HEADERS,
        json={**UNRESTRICTED_KEY, "name": name, "projectName": project_name},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return body["apiKey"]["id"], body["secret"]


@pytest.fixture
def settings_factory() -> Callable[..., Settings]:
    return build_settings


@pytest.fixture
def client_factory(settings_factory: Callable[..., Settings]) -> Callable[..., Iterator[TestClient]]:
    def factory(database_path: Path, **overrides: object) -> TestClient:
        return TestClient(create_app(settings_factory(database_path, **overrides)))

    return factory


hypothesis_settings.register_profile(
    "ci",
    max_examples=50,
    deadline=None,
    derandomize=True,
)
hypothesis_settings.load_profile("ci")


@pytest.fixture
def mock_video_grant(monkeypatch):
    """Isolate downstream adapter, metering and replay tests from enterprise onboarding."""
    monkeypatch.setattr("app.video_access.allowed", lambda *args, **kwargs: True)


@pytest.fixture
def historical_video_wallet(mock_video_grant, monkeypatch):
    """Reproduce the old personal catalog only for historical wallet regression cases."""
    monkeypatch.setattr("app.toc_model_catalog._public_catalog", lambda models: models)
