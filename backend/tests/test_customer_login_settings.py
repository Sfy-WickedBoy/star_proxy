import json
import secrets

import httpx
import pytest

from app.errors import ApiError
from app.toc_login_settings import KEY_FILENAME
from scripts.platform_setup import prepare
from conftest import ADMIN_HEADERS
from test_phone_login import Delivery
from test_toc_admin import setup_super_admin, CURRENT_PASSWORD, next_totp
from test_toc_auth import ready_client
from test_workspace_login import AUTH, HEADERS, USER, Gateway, SITE, SECRET, credentials

ADMIN = "/api/internal/admin/customer-login"


def save(client, admin, method, *, version=0, enabled=True, **values):
    data = {"method": method, "version": version, "enabled": enabled, "currentPassword": CURRENT_PASSWORD,
            "totpCode": next_totp(client, admin["secret"]), **values}
    return client.put(ADMIN, headers={"X-CSRF-Token": admin["csrfToken"]}, json=data)


def test_operator_cannot_configure_login(tmp_path, client_factory):
    with client_factory(tmp_path / "access.db") as client:
        assert client.get(ADMIN).status_code == 401
        assert client.get(ADMIN, headers=ADMIN_HEADERS).status_code == 403
        assert client.put(ADMIN, headers=ADMIN_HEADERS, json={
            "method": "username", "currentPassword": "unit", "totpCode": "123456", "version": 0, "enabled": True,
        }).status_code == 403


def test_reauth_csrf_version_and_no_project(tmp_path, client_factory):
    with client_factory(tmp_path / "access.db", toc_public_base_url=HEADERS["Origin"]) as client:
        admin = setup_super_admin(client)
        data = {"method": "username", "enabled": True, "version": 0, "currentPassword": CURRENT_PASSWORD,
                "totpCode": next_totp(client, admin["secret"])}
        assert client.put(ADMIN, json=data).status_code == 403
        assert save(client, admin, "username", currentPassword="wrong").status_code == 401
        assert save(client, admin, "username", totpCode="------").status_code == 401
        result = save(client, admin, "username")
        assert result.status_code == 200
        assert not result.json()["workspaceReady"]
        assert result.json()["issue"] == "shared_project_not_configured"
        assert not any(client.get(AUTH + "/methods").json().values())
        assert client.post(USER + "/register", headers=HEADERS, json=credentials()).status_code == 503
        assert save(client, admin, "username", enabled=False).status_code == 409


def test_secrets_rotation_encryption_disabling_and_reload(tmp_path, client_factory, monkeypatch, caplog):
    path = tmp_path / "live.db"
    access, secret, mail, new_mail = [secrets.token_urlsafe(28) for _ in range(4)]
    with ready_client(path, client_factory, toc_email_smtp_host="") as client:
        client.base_url = httpx.URL(HEADERS["Origin"])
        state = client.app.state
        admin = setup_super_admin(client)
        assert not any(client.get(AUTH + "/methods").json().values())
        assert save(client, admin, "username").json()["workspaceReady"]
        assert client.post(USER + "/register", headers=HEADERS, json=credentials()).status_code == 201
        sender = "unit@qq.com"
        assert save(client, admin, "email", provider="163", sender=sender, authorizationCode=mail).status_code == 422
        assert save(client, admin, "email", provider="qq", sender=sender).status_code == 422
        assert save(client, admin, "email", provider="qq", sender=sender, authorizationCode=mail,
                    host="outside.invalid").status_code == 422
        sent = []
        class FakeSSL:
            def __init__(self, host, port, **kwargs):
                sent.append((host, port))
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def login(self, user, password):
                assert user == sender and password in {mail, new_mail}
            def send_message(self, message, **kwargs):
                assert message["From"] == sender
                return {}
        monkeypatch.setattr("app.toc_auth.smtplib.SMTP_SSL", FakeSSL)
        result = save(client, admin, "email", provider="qq", sender=sender, authorizationCode=mail)
        assert result.json()["methods"]["email"]["hasCredentials"] and not sent
        assert client.post(AUTH + "/register", json={"email": "test@163.com", "password": secrets.token_urlsafe(26)}).status_code == 202
        assert sent == [("smtp.qq.com", 465)]
        assert save(client, admin, "email", provider="qq", sender=sender, version=1).status_code == 200
        sender = "unit@163.com"
        assert save(client, admin, "email", version=2, provider="163", sender=sender).status_code == 422
        assert save(client, admin, "email", version=2, provider="163", sender=sender, authorizationCode=new_mail).status_code == 200
        assert client.post(AUTH + "/register", json={"email": "test@qq.com", "password": secrets.token_urlsafe(26)}).status_code == 202
        assert sent[-1] == ("smtp.163.com", 465)
        assert save(client, admin, "email", enabled=False, version=3).json()["methods"]["email"]["provider"] == "163"
        assert not client.get(AUTH + "/methods").json()["email"]
        assert save(client, admin, "email", version=4, provider="163", sender=sender).status_code == 200
        params = dict(account="unit-group", sign="测试", templateId="unit-template", variable="code", dailyLimit=6)
        assert save(client, admin, "phone", accessKey=access, **params).status_code == 422
        assert save(client, admin, "phone", accessKey=access, secretKey=secret, **params).status_code == 200
        delivery = Delivery(client)
        # Check delivery with the panel's key instead of the phone fixture's key.
        def accept(request):
            assert access in request.headers["authorization"]
            info = json.loads(request.content)
            delivery.calls.append((info["PhoneNumbers"], json.loads(info["TemplateParam"])["code"]))
            return httpx.Response(200, json={"ResponseMetadata": {}, "Result": {"MessageID": ["test"]}})
        delivery.sms.sender.transport = httpx.MockTransport(accept)
        otp = delivery.request()
        assert delivery.login(otp).status_code == 200
        assert save(client, admin, "phone", enabled=False, version=1).status_code == 200
        assert delivery.login(otp).status_code == 503
        assert save(client, admin, "phone", version=2, **params).status_code == 200
        assert save(client, admin, "wechat", siteKey=SITE).status_code == 422
        assert save(client, admin, "wechat", siteKey=SITE, siteSecret=SECRET).status_code == 200
        client.cookies.delete("toc_session")
        client.cookies.delete("toc_csrf")
        wx = Gateway(client, monkeypatch)
        assert wx.finish(wx.start()).status_code == 200
        assert save(client, admin, "wechat", version=1, siteKey="different", siteSecret=SECRET).status_code == 409
        issued = wx.start()
        assert save(client, admin, "wechat", version=1, siteKey=SITE).status_code == 200
        assert wx.finish(issued).status_code == 400
        assert all(client.get(AUTH + "/methods").json().values())
        result = client.get(ADMIN)
        assert result.json()["callbackUrl"] == HEADERS["Origin"] + "/workspace/wechat"
        with state.database.connect() as db:
            assert db.execute("SELECT count(*) FROM admin_audit_logs WHERE action='admin.customer_login.update'").fetchone()[0] == 11
            assert db.execute("SELECT count(*) FROM system_monitor_email_settings").fetchone()[0] == 0
            dumped = "\n".join(db.iterdump())
        for value in (access, secret, mail, new_mail, SECRET, CURRENT_PASSWORD):
            assert value not in dumped and value not in result.text and value not in caplog.text
        assert (tmp_path / KEY_FILENAME).is_file()
        backup = state.backup
        backup_id = backup.run_backup()["lastRun"]["backupId"]
        backup.validate_backup(backup_id)
    with ready_client(path, client_factory, toc_email_smtp_host="") as client:
        assert all(client.get(AUTH + "/methods").json().values())
        settings = client.app.state.settings
        report = prepare(settings, False, production=True)
        assert report["wechatConfigured"] and report["smsConfigured"] and report["personalWorkspace"]
        (tmp_path / KEY_FILENAME).unlink()
        assert client.get(AUTH + "/methods").status_code == 503
        with pytest.raises(ValueError, match="toc_login.key"):
            prepare(settings, False)
        assert not (tmp_path / KEY_FILENAME).exists()
        with pytest.raises(ApiError):
            client.app.state.backup.validate_backup(backup_id)


def test_config_incomplete_or_insecure_fails_closed(tmp_path, client_factory):
    with ready_client(tmp_path / "closed.db", client_factory, toc_cookie_secure=False,
                      toc_shared_project_name="toc-platform", toc_wechat_enabled=True, toc_wechat_site_key=SITE,
                      toc_wechat_site_secret=SECRET, toc_wechat_hmac_key=secrets.token_urlsafe(36)) as client:
        assert client.get(AUTH + "/methods").json()["wechat"] is False
        with pytest.raises(ValueError, match="微信登录"):
            prepare(client.app.state.settings, False, production=True)
        assert client.post(AUTH + "/wechat/start", headers=HEADERS).status_code == 503
        admin = setup_super_admin(client)
        assert save(client, admin, "wechat", siteKey=SITE, siteSecret=SECRET).status_code == 422
        assert save(client, admin, "phone", account="abc").status_code == 422
        assert save(client, admin, "wechat", siteKey="bad&key", siteSecret=SECRET).status_code == 422
