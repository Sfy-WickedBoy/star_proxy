import secrets

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Database
from app.main import create_app


@pytest.mark.parametrize("flag,username,project,enabled", [
    (False, True, "", False),
    (True, False, "", False),
    (True, True, "missing", False),
    (True, True, "enterprise", False),
    (True, True, "isolated", True),
    (True, True, "", True),
])
def test_personal_login(tmp_path, flag, username, project, enabled):
    database = Database(tmp_path / "trial.db")
    database.initialize()
    database.create_project("isolated", "Personal", "")
    database.create_project("enterprise", "Enterprise", "")
    database.create_api_key("test", "test", "test", "fixture", "enterprise")
    origin = "https://api.example.test"
    settings = Settings(
        _env_file=None, database_path=database.path, toc_shared_project_name=project,
        toc_username_enabled=username, toc_account_only_enabled=flag,
        toc_public_base_url=origin, toc_cookie_secure=True,
        system_monitor_enabled=False, admin_backup_enabled=False,
    )
    with TestClient(create_app(settings), base_url=origin, headers={"Origin": origin}) as c:
        base = "/api/customer/auth/"
        assert c.get(base + "methods").json() == {
            "username": enabled, "email": False, "phone": False, "wechat": False,
        }
        body = {"username": "trialname", "password": secrets.token_urlsafe(26)}
        registration = c.post(base + "username/register", json=body)
        assert registration.status_code == (201 if enabled else 503)
        if not enabled:
            assert c.post(base + "username/login", json=body).status_code == 503
            return
        assert c.get(base + "session").status_code == 200
        assert c.post(base + "logout").status_code == 403
        assert c.post(base + "logout", headers={"x-csrf-token": registration.json()["csrfToken"]}).is_success
        login = c.post(base + "username/login", json=body)
        assert login.status_code == 200
        assert c.get("/v1/models").status_code == 401
        assert c.get("/api/internal/auth/me").status_code == 401
        if not project:
            models = c.get("/api/customer/models").json()
            assert models == {**c.get("/api/public/models").json(), "accountOnly": True}
            assert "accountOnly" not in c.get("/api/public/models").json()
            assert c.get("/api/customer/models/missing").status_code == 404
            headers = {"x-csrf-token": login.json()["csrfToken"]}
            assert c.post("/api/customer/keys", headers=headers, json={"name": "test"}).status_code == 503
            assert c.get("/api/customer/keys").json()["apiKeys"] == []
