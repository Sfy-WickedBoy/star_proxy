import json
import secrets
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from pydantic import SecretStr

from app.errors import ApiError
from app.toc_phone import VolcSmsSender
from test_toc_auth import ready_client

AUTH = "/api/customer/auth"
PHONE = AUTH + "/phone"
ORIGIN = {"Origin": "https://api.example.com"}
NUMBER = "13800000000"
OPTIONS = {
    "toc_cookie_secure": False,
    "toc_sms_enabled": True,
    "toc_sms_access_key": "unit-access",
    "toc_sms_secret_key": "unit-signing-key",
    "toc_sms_hmac_key": secrets.token_urlsafe(36),
    "toc_sms_account": "unit-group",
    "toc_sms_template_id": "unit-template",
    "toc_sms_sign": "测试",
}


class Delivery:
    def __init__(self, client):
        self.calls = []
        self.time = 1789000000
        self.sms = client.app.state.toc_phone
        self.sms.auth.clock = lambda: self.time
        self.sms.sender.transport = httpx.MockTransport(self.receive)
        self.client = client

    def receive(self, request):
        assert str(request.url) == "https://sms.volcengineapi.com/?Action=SendSms&Version=2020-01-01"
        assert "/cn-north-1/volcSMS/request" in request.headers["authorization"]
        assert request.headers["content-type"] == "application/json;charset=utf-8"
        assert request.method == "POST"
        payload = json.loads(request.content)
        assert payload["SmsAccount"] == "unit-group" and payload["TemplateID"] == "unit-template"
        code = json.loads(payload["TemplateParam"])["code"]
        assert len(code) == 6 and code.isdecimal()
        self.calls.append((payload["PhoneNumbers"], code))
        return httpx.Response(200, json={"ResponseMetadata": {}, "Result": {"MessageID": ["mock"]}})

    def request(self, number=NUMBER, prefix="", headers=ORIGIN):
        response = self.client.post(PHONE + prefix + "/request", headers=headers, json={"phone": number})
        assert response.status_code == 202, response.text
        assert response.json() == {"resendAfterSeconds": 60}
        return self.calls[-1][1]

    def login(self, code, number=NUMBER):
        return self.client.post(PHONE + "/login", headers=ORIGIN, json={"phone": number, "code": code})


def test_phone_only_signup_login_session_key_and_account_isolation(tmp_path, client_factory, caplog):
    with ready_client(tmp_path / "login.db", client_factory, **OPTIONS, toc_email_smtp_host="") as client:
        sms = Delivery(client)
        assert client.get(AUTH + "/methods").json() == {"email": False, "phone": True, "wechat": False, "username": False}
        assert client.post(AUTH + "/register", json={"email": "a@example.test", "password": "unused"}).status_code == 503
        assert client.post(PHONE + "/request", json={"phone": NUMBER}).status_code == 403
        for number in ("+441234567890", "invalid", "13800000000,13900000001"):
            assert client.post(PHONE + "/request", headers=ORIGIN, json={"phone": number}).status_code == 422
        assert not sms.calls
        code = sms.request("+86 138-0000-0000")
        assert sms.calls[-1][0] == "+86" + NUMBER
        logged = sms.login(code)
        assert logged.status_code == 200 and "HttpOnly" in logged.headers["set-cookie"]
        assert logged.headers["cache-control"] == "no-store"
        account = logged.json()["account"]
        assert account == {"id": account["id"], "email": "", "phoneMasked": "138****0000"}
        assert client.get(AUTH + "/session").json()["account"] == account
        assert sms.login(code).status_code == 400
        headers = {**ORIGIN, "X-CSRF-Token": logged.json()["csrfToken"]}
        assert client.post("/api/customer/keys", json={"name": "Owner"}).status_code == 403
        new = client.post("/api/customer/keys", headers=headers, json={"name": "Owner"})
        assert new.status_code == 201, new.text
        auth = {"Authorization": "Bearer " + new.json()["secret"]}
        assert client.get("/api/auth/me", headers=auth).status_code == 200
        assert client.get("/api/internal/apikey/list", headers=auth).status_code == 401
        assert client.post(AUTH + "/logout", headers=headers).status_code == 200
        assert client.get(AUTH + "/session").status_code == 401
        sms.time += 60
        assert sms.login(sms.request()).json()["account"] == account
        assert len(client.get("/api/customer/keys").json()["apiKeys"]) == 1
        db = client.app.state.database
        db.initialize()
        with db.connect() as connection:
            assert connection.execute("SELECT available_micro FROM toc_wallet_accounts").fetchone()[0] == 0
            assert connection.execute("SELECT COUNT(*) FROM toc_accounts").fetchone()[0] == 1
            stored = "\n".join(connection.iterdump())
            assert NUMBER not in stored and f"'{code}'" not in stored and "unit-signing-key" not in stored
            connection.execute("UPDATE toc_accounts SET status='disabled'")
        assert NUMBER not in caplog.text and NUMBER not in logged.text
        assert client.get("/api/auth/me", headers=auth).status_code == 401
        assert client.get(AUTH + "/session").status_code == 401
        sms.time += 60
        assert sms.login(sms.request()).status_code == 400
        sms.sms.settings.toc_sms_hmac_key = SecretStr(secrets.token_urlsafe(36))
        sms.time += 60
        assert client.post(PHONE + "/request", headers=ORIGIN, json={"phone": NUMBER}).status_code == 503


def test_challenge_limits_expiry_concurrency_and_failed_sends(tmp_path, client_factory):
    with ready_client(tmp_path / "limits.db", client_factory, **OPTIONS, toc_sms_daily_limit=6) as client:
        sms = Delivery(client)
        first = sms.request()
        limited = client.post(PHONE + "/request", headers=ORIGIN, json={"phone": NUMBER})
        assert limited.status_code == 429 and limited.headers["Retry-After"] == "60"
        wrong = "111111" if first != "111111" else "222222"
        for _ in range(5):
            assert sms.login(wrong).status_code == 400
        assert sms.login(first).status_code == 400
        sms.time += 60
        code = sms.request()
        sms.time += 300
        assert sms.login(code).status_code == 400
        valid = sms.request()

        def concurrent_login(_):
            try:
                sms.sms.verify(NUMBER, valid, "192.0.2.10")
                return True
            except ApiError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sum(pool.map(concurrent_login, range(2))) == 1
        sms.time += 60
        sms.request()
        sms.time += 60
        sms.request()
        sms.time += 60
        assert client.post(PHONE + "/request", headers=ORIGIN, json={"phone": NUMBER}).status_code == 429
        sms.request("13900000000")
        assert client.post(PHONE + "/request", headers=ORIGIN, json={"phone": "13900000001"}).status_code == 429
        sms.time += 86400
        sms.request()
        assert len(sms.calls) == 7


@pytest.mark.parametrize("reply", [None, {"ResponseMetadata": {"Error": {"Message": "private"}}, "Result": {"MessageID": ["id"]}}, {}])
def test_sms_delivery_fails_closed_and_does_not_leak(tmp_path, client_factory, reply, caplog):
    with ready_client(tmp_path / "error.db", client_factory, **OPTIONS) as client:
        sms = Delivery(client)
        def fail(request):
            sms.receive(request)
            if reply is None:
                raise httpx.ReadTimeout("private")
            return httpx.Response(200, json=reply)
        sms.sms.sender.transport = httpx.MockTransport(fail)
        response = client.post(PHONE + "/request", headers=ORIGIN, json={"phone": NUMBER})
        assert response.status_code == 503 and "private" not in response.text
        assert sms.login(sms.calls[-1][1]).status_code == 400
        assert NUMBER not in caplog.text and "private" not in caplog.text
        assert len(sms.calls) == 1


def test_binding_requires_password_csrf_and_separate_challenge(tmp_path, client_factory):
    with ready_client(tmp_path / "bind.db", client_factory, **OPTIONS) as client:
        sms = Delivery(client)
        auth = client.app.state.toc_auth
        password = "unit-password-long-only"
        issued = auth.register("owner@example.test", password)
        session = auth.verify_email_code(issued.recipient, issued.token)
        client.cookies.set("toc_session", session["sessionToken"])
        client.cookies.set("toc_csrf", session["csrfToken"])
        headers = {**ORIGIN, "X-CSRF-Token": session["csrfToken"]}
        assert client.post(PHONE + "/bind/request", headers=ORIGIN, json={"phone": NUMBER}).status_code == 403
        code = sms.request(prefix="/bind", headers=headers)
        assert sms.login(code).status_code == 400
        payload = {"phone": NUMBER, "code": code, "currentPassword": password}
        assert client.post(PHONE + "/bind", json={**payload, "currentPassword": "wrong"}, headers=headers).status_code == 403
        bound = client.post(PHONE + "/bind", json=payload, headers=headers)
        assert bound.json() == {"phoneMasked": "138****0000"}
        assert client.post(PHONE + "/bind/request", json={"phone": NUMBER}, headers=headers).status_code == 409
        client.cookies.clear()
        sms.time += 60
        result = sms.login(sms.request()).json()["account"]
        assert result["id"] == session["account"]["id"] and result["email"] == issued.recipient
        assert client.get("/api/customer/security/events").json()["events"][1]["action"] == "phone.bound"


def test_sms_disabled_by_default(tmp_path, client_factory):
    with client_factory(tmp_path / "not-ready.db", **OPTIONS) as client:
        assert client.get(AUTH + "/methods").json() == {"email": False, "phone": False, "wechat": False, "username": False}
    with ready_client(tmp_path / "disabled.db", client_factory) as client:
        assert client.get(AUTH + "/methods").json()["phone"] is False
        assert client.post(PHONE + "/request", headers=ORIGIN, json={"phone": NUMBER}).status_code == 503
        with pytest.raises(ApiError):
            VolcSmsSender(client.app.state.settings, httpx.MockTransport(lambda r: None)).send(NUMBER, "123456")


def test_phone_rate_buckets_and_provider_notification_isolation(client_factory, tmp_path):
    with ready_client(tmp_path / "throttle.db", client_factory, **OPTIONS) as client:
        sms = Delivery(client)
        for i in range(20):
            sms.request("1380000" + str(1000 + i))
        assert client.post(PHONE + "/request", json={"phone": NUMBER}, headers=ORIGIN).status_code == 429
        assert len(sms.calls) == 20
        sms.time += 3601
        for _ in range(5):
            sms.request()
            sms.time += 60
        assert client.post(PHONE + "/request", json={"phone": NUMBER}, headers=ORIGIN).status_code == 429
        sms.time += 3601
        for _ in range(5):
            sms.request()
            sms.time += 60
        sms.time += 3601
        assert client.post(PHONE + "/request", json={"phone": NUMBER}, headers=ORIGIN).status_code == 429
        sms.time += 86401
        assert sms.login(sms.request()).status_code == 200
        with client.app.state.database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM toc_sms_challenges").fetchone()[0] == 1


def test_backup_detects_mismatched_sms_lookup_key(tmp_path, client_factory):
    with ready_client(tmp_path / "backup.db", client_factory, **OPTIONS) as client:
        sms = Delivery(client)
        assert sms.login(sms.request()).status_code == 200
        backup = client.app.state.backup
        backup_id = backup.run_backup()["lastRun"]["backupId"]
        sms.sms.settings.toc_sms_hmac_key = SecretStr(secrets.token_urlsafe(36))
        with pytest.raises(ApiError) as mismatch:
            backup.validate_backup(backup_id)
        assert mismatch.value.code == "admin_backup_sms_key_mismatch"
        sms.sms.settings.toc_sms_hmac_key = None
        with pytest.raises(ApiError) as missing:
            backup.validate_backup(backup_id)
        assert missing.value.code == "admin_backup_sms_key_mismatch"
