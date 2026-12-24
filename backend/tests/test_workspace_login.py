import hashlib
import hmac
import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest
from pydantic import SecretStr

from app.errors import ApiError
from app.toc_wechat import WechatLogin
from test_phone_login import Delivery, NUMBER, OPTIONS
from test_toc_auth import ready_client

ORIGIN = "https://api.example.com"
HEADERS = {"Origin": ORIGIN}
AUTH = "/api/customer/auth"
WX = AUTH + "/wechat"
USER = AUTH + "/username"
SITE = "test_site-45"
SECRET = secrets.token_urlsafe(36)
FLAGS = {"toc_wechat_enabled": True, "toc_wechat_site_key": SITE, "toc_wechat_site_secret": SECRET,
         "toc_wechat_hmac_key": secrets.token_urlsafe(36), "toc_email_smtp_host": ""}


def credentials(name="Test_Account"):
    return {"username": name, "password": secrets.token_urlsafe(22)}


def csrf(res):
    return {**HEADERS, "X-CSRF-Token": res.json()["csrfToken"]}


def check_user(client, logged):
    account = logged.json()["account"]
    assert client.get(AUTH + "/session").json()["account"] == account
    assert client.get("/api/customer/wallet").json()["wallet"]["availableMicros"] == "0"
    assert client.post("/api/customer/keys", json={"name": "abc"}, headers=HEADERS).status_code == 403
    key = client.post("/api/customer/keys", json={"name": "abc"}, headers=csrf(logged))
    assert key.status_code == 201
    auth = {"Authorization": "Bearer " + key.json()["secret"]}
    assert client.get("/api/auth/me", headers=auth).status_code == 200
    assert client.get("/api/internal/admin/customer-login").status_code == 401
    assert client.post(AUTH + "/logout", headers=csrf(logged)).status_code == 200
    assert client.get(AUTH + "/session").status_code == 401
    return auth


def test_mailbox_owner_confirms_password_when_registration_is_restarted(tmp_path, client_factory):
    with ready_client(tmp_path / "restarted.db", client_factory) as client:
        client.base_url = httpx.URL(ORIGIN)
        outbox = []
        client.app.state.toc_email_sender.delivery = outbox.append
        first = {"email": "mailbox@qq.com", "password": secrets.token_urlsafe(24)}
        latest = {**first, "password": secrets.token_urlsafe(24)}
        assert client.post(AUTH + "/register", json=first).status_code == 202
        assert client.post(AUTH + "/register", json=latest).status_code == 202
        assert len(outbox) == 1
        fields = {"code": outbox[0].token, **latest}
        assert client.post(AUTH + "/verify-email-code", json={**fields, "password": "tiny"}).status_code == 422
        logged = client.post(AUTH + "/verify-email-code", json=fields)
        assert logged.status_code == 200
        assert client.post(AUTH + "/logout", headers=csrf(logged)).status_code == 200
        assert client.post(AUTH + "/login", json=first).status_code == 401
        assert client.post(AUTH + "/login", json=latest).status_code == 200
        for _ in range(2):
            assert client.post(AUTH + "/password-reset/request", json={"email": first["email"]}).status_code == 202
        assert len(outbox) == 2 and outbox[-1].purpose == "reset_password"
        for _ in range(16):
            assert client.post(AUTH + "/resend-verification", json={"email": first["email"]}).status_code == 202
        assert client.post(AUTH + "/password-reset/request", json={"email": first["email"]}).status_code == 429
        assert len(outbox) == 2


def test_username_only_roundtrip_and_no_implicit_email_or_admin_access(tmp_path, client_factory):
    options = {"toc_email_smtp_host": "", "toc_username_enabled": True, "toc_cookie_secure": False}
    with ready_client(tmp_path / "username.db", client_factory, **options) as client:
        assert client.get(AUTH + "/methods").json() == dict(username=True, email=False, phone=False, wechat=False)
        profile = credentials()
        for name in ("bad", "13800000000", "admin@mail.test", "bad name", "q" * 33, "折叠"):
            assert client.post(USER + "/register", json=credentials(name), headers=HEADERS).status_code == 422
        for password in ("short", "LongUsernameTest", "q" * 129):
            assert client.post(USER + "/register", json={"username": "LongUserNameTest", "password": password},
                               headers=HEADERS).status_code == 422
        for headers in ({}, {"Origin": "https://other.example"}):
            assert client.post(USER + "/register", json=profile, headers=headers).status_code == 403
        result = client.post(USER + "/register", json=profile, headers=HEADERS)
        assert result.status_code == 201
        account = result.json()["account"]
        assert account == {"id": account["id"], "username": profile["username"], "email": ""}
        auth = check_user(client, result)
        profile["username"] = profile["username"].upper()
        assert client.post(USER + "/register", json=profile, headers=HEADERS).status_code == 409
        assert client.post(USER + "/login", json=credentials(), headers=HEADERS).status_code == 401
        again = client.post(USER + "/login", json=profile, headers=HEADERS)
        assert again.json()["account"] == account
        assert len(client.get("/api/customer/keys").json()["apiKeys"]) == 1
        state = client.app.state
        state.database.initialize()
        assert state.toc_wallet.list_accounts()[0]["username"] == "Test_Account"
        assert state.database.list_toc_accounts_for_admin()[0]["emailVerifiedAt"] is None
        with state.database.connect() as db:
            assert profile["password"] not in "\n".join(db.iterdump())
            assert db.execute("SELECT COUNT(*) FROM toc_wallet_accounts").fetchone()[0] == 1
            db.execute("UPDATE toc_accounts SET status='disabled'")
        assert client.get(AUTH + "/session").status_code == client.get("/api/auth/me", headers=auth).status_code == 401
        assert client.post(USER + "/login", json=profile, headers=HEADERS).status_code == 401


def test_username_recovery_rotation_requires_session_csrf_and_password(tmp_path, client_factory, caplog):
    with ready_client(tmp_path / "recovery.db", client_factory, toc_username_enabled=True, toc_cookie_secure=False) as c:
        profile = credentials()
        issued = c.post(USER + "/register", json=profile, headers=HEADERS)
        code = issued.json()["recoveryCode"]
        assert issued.headers["cache-control"] == "no-store"
        assert "recoveryCode" not in c.get(AUTH + "/session").json()
        path = USER + "/recovery-code"
        payload = {"currentPassword": profile["password"]}
        assert c.post(path, json=payload, headers=HEADERS).status_code == 403
        assert c.post(path, json={"currentPassword": secrets.token_hex()}, headers=csrf(issued)).status_code == 403
        rotated = c.post(path, json=payload, headers=csrf(issued))
        assert rotated.status_code == 200 and rotated.headers["cache-control"] == "no-store"
        fresh = rotated.json()["recoveryCode"]
        assert fresh != code
        again = c.post(USER + "/login", json=profile, headers=HEADERS)
        assert again.status_code == 200 and "recoveryCode" not in again.json()
        c.cookies.clear()
        assert c.post(path, json=payload, headers=csrf(issued)).status_code == 401
        reset = USER + "/password-reset"
        new = secrets.token_urlsafe(22)
        data = {"username": profile["username"].upper(), "recoveryCode": fresh, "newPassword": new}
        assert c.post(reset, json=data).status_code == 403
        assert c.post(reset, json=data, headers={"Origin": "https://other.example"}).status_code == 403
        for password in ("short", fresh, "a" * 129):
            assert c.post(reset, json={**data, "newPassword": password}, headers=HEADERS).status_code == 422
        bad = c.post(reset, json={**data, "recoveryCode": code}, headers=HEADERS)
        unknown = c.post(reset, json={**data, "username": "Other"}, headers=HEADERS)
        assert bad.status_code == unknown.status_code == 400 and bad.json() == unknown.json()
        db = c.app.state.database
        db.initialize()
        with db.connect() as connection:
            dump = "\n".join(connection.iterdump())
            for secret in (code, fresh, fresh.replace("-", ""), profile["password"], new):
                assert secret not in dump and secret not in caplog.text
        for _ in range(5):
            failed = c.post(USER + "/login", json=credentials(), headers=HEADERS)
        assert failed.status_code == 429
        assert c.post(reset, json=data, headers=HEADERS).status_code == 200
        assert c.post(reset, json=data, headers=HEADERS).json() == bad.json()
        with db.connect() as connection:
            assert not connection.execute("SELECT 1 FROM toc_sessions WHERE revoked_at IS NULL").fetchone()
            assert not connection.execute("SELECT 1 FROM toc_username_recovery").fetchone()
            assert [r[0] for r in connection.execute(
                "SELECT action FROM toc_security_events WHERE action IN ('recovery.issued','password.reset') ORDER BY id"
            )] == ["recovery.issued", "password.reset"]
        assert c.post(USER + "/login", json=profile, headers=HEADERS).status_code == 401
        login = c.post(USER + "/login", json={**profile, "password": new}, headers=HEADERS)
        assert login.json()["account"] == issued.json()["account"]


def test_legacy_username_can_issue_code_and_concurrent_reset_consumes_once(tmp_path, client_factory, monkeypatch):
    with ready_client(tmp_path / "old.db", client_factory, toc_username_enabled=True, toc_cookie_secure=False) as c:
        profile = credentials()
        issued = c.post(USER + "/register", json=profile, headers=HEADERS)
        service = c.app.state.toc_auth
        db = service.database
        with db.connect() as connection:
            connection.execute("DROP TABLE toc_username_recovery")
        db.initialize()
        db.initialize()
        result = c.post(USER + "/recovery-code", json={"currentPassword": profile["password"]}, headers=csrf(issued))
        code = result.json()["recoveryCode"].lower().replace("-", "")

        def attempt(_):
            try:
                service.reset_username_password(profile["username"], code, secrets.token_urlsafe(24), "127.0.0.1")
                return 200
            except ApiError as error:
                return error.status_code

        with monkeypatch.context() as patch:
            def fail(*args):
                raise RuntimeError("fail audit")
            patch.setattr(db, "record_customer_event", fail)
            with pytest.raises(RuntimeError, match="fail audit"):
                attempt(0)
        assert c.get(AUTH + "/session").status_code == 200
        with ThreadPoolExecutor(3) as pool:
            assert sorted(pool.map(attempt, range(3))) == [200, 400, 400]
        assert c.get(AUTH + "/session").status_code == 401


def test_recovery_code_cannot_be_issued_for_email_or_revoked_session(tmp_path, client_factory, monkeypatch):
    with ready_client(tmp_path / "boundary.db", client_factory, toc_username_enabled=True, toc_cookie_secure=False) as c:
        outbox = []
        c.app.state.toc_email_sender.delivery = outbox.append
        email = {"email": "owner@example.test", "password": secrets.token_urlsafe(22)}
        assert c.post(AUTH + "/register", json=email).status_code == 202
        verified = c.post(AUTH + "/verify-email-code", json={**email, "code": outbox[0].token})
        path = USER + "/recovery-code"
        denied = c.post(path, json={"currentPassword": email["password"]}, headers=csrf(verified))
        assert denied.status_code == 403 and denied.json()["error"]["code"] == "username_required"

        profile = credentials()
        registered = c.post(USER + "/register", json=profile, headers=HEADERS)
        service = c.app.state.toc_auth
        principal = service.authenticate_session(c.cookies["toc_session"])
        verify = service.verify_binding_password

        def revoke_during_verification(*args, **kwargs):
            digest = verify(*args, **kwargs)
            service.revoke_session(principal.session_id)
            return digest

        monkeypatch.setattr(service, "verify_binding_password", revoke_during_verification)
        stale = c.post(path, json={"currentPassword": profile["password"]}, headers=csrf(registered))
        assert stale.status_code == 401 and "recoveryCode" not in stale.json()
        reset = {"username": profile["username"], "newPassword": secrets.token_urlsafe(22),
                 "recoveryCode": registered.json()["recoveryCode"]}
        assert c.post(USER + "/password-reset", headers=HEADERS, json=reset).status_code == 200


def test_disabled_and_unknown_username_recovery_are_indistinguishable_and_throttled(tmp_path, client_factory):
    with ready_client(tmp_path / "limits.db", client_factory, toc_username_enabled=True) as c:
        profile = credentials()
        registered = c.post(USER + "/register", json=profile, headers=HEADERS)
        data = {"username": profile["username"], "recoveryCode": registered.json()["recoveryCode"],
                "newPassword": secrets.token_urlsafe(24)}
        with c.app.state.database.connect() as db:
            db.execute("UPDATE toc_accounts SET status='disabled'")
        for i in range(21):
            response = c.post(USER + "/password-reset", headers=HEADERS,
                              json={**data, "username": data["username"] if i % 2 else "unknown"})
            if i == 20:
                assert response.status_code == 429
            else:
                assert response.status_code == 400 and response.json()["error"]["code"] == "invalid_recovery_code"


def test_concurrent_username_and_registration_limits(tmp_path, client_factory):
    with ready_client(tmp_path / "dupe.db", client_factory, toc_username_enabled=True) as client:
        service = client.app.state.toc_auth
        def register(_):
            try:
                service.register_username("example", secrets.token_urlsafe(20), "127.0.0.1")
                return 201
            except ApiError as error:
                return error.status_code
        with ThreadPoolExecutor(4) as pool:
            assert sorted(pool.map(register, range(4))) == [201, 409, 409, 409]
        for n in range(6):
            assert register(n) == 409
        assert register(0) == 429
        for attempt in range(5):
            result = client.post(USER + "/login", json=credentials("EXAMPLE"), headers=HEADERS)
            assert result.status_code == (401 if attempt < 4 else 429)
        with service.database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM toc_accounts").fetchone()[0] == 1


def test_username_binds_sms_for_same_wallet(tmp_path, client_factory):
    with ready_client(tmp_path / "sms.db", client_factory, toc_username_enabled=True, **OPTIONS) as client:
        delivery = Delivery(client)
        profile = credentials()
        registered = client.post(USER + "/register", json=profile, headers=HEADERS)
        code = delivery.request(prefix="/bind", headers=csrf(registered))
        bound = client.post(AUTH + "/phone/bind", headers=csrf(registered),
                            json={"phone": NUMBER, "code": code, "currentPassword": profile["password"]})
        assert bound.status_code == 200
        delivery.time += 60
        client.cookies.clear()
        login = delivery.login(delivery.request())
        assert login.json()["account"]["id"] == registered.json()["account"]["id"]
        assert login.json()["account"]["username"] == profile["username"]


def signed(data):
    raw = "&".join(f"{key}={value}" for key, value in sorted(data.items()) if key != "sign" and value != "")
    return hmac.new(SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()


class Gateway:
    def __init__(self, client, monkeypatch):
        self.client = client
        client.base_url = httpx.URL(ORIGIN)
        self.auth = client.app.state.toc_auth
        self.time = 1800000000
        self.auth.clock = lambda: self.time
        self.calls = 0
        self.identity = {"openid": secrets.token_hex(15), "unionid": secrets.token_hex(15)}
        self.error = ""
        monkeypatch.setattr("app.routers.customer_auth.WechatLogin",
                            lambda auth, settings: WechatLogin(auth, settings, httpx.MockTransport(self.exchange)))

    def exchange(self, request):
        self.calls += 1
        assert str(request.url) == "https://auth.aikelaidev.cn/api/oauth/ticket/verify"
        assert request.method == "POST"
        params = json.loads(request.content)
        assert set(params) == {"ticket", "timestamp", "nonce", "site_key", "sign"}
        assert params["site_key"] == SITE and params["timestamp"] == self.time
        assert params["sign"] == signed(params)
        if self.error == "timeout":
            raise httpx.ReadTimeout("mock")
        if self.error == "redirect":
            return httpx.Response(302, headers={"location": "https://other.example"})
        if self.error == "broken":
            return httpx.Response(200, content=b"bad")
        if self.error == "reject":
            return httpx.Response(200, json={"code": 1, "message": "sensitive provider diagnostics"})
        return httpx.Response(200, json={"code": 0, "data": self.identity})

    def start(self, binding=None):
        res = self.client.post(WX + ("/bind/start" if binding else "/start"),
                               headers=csrf(binding[0]) if binding else HEADERS,
                               json={"currentPassword": binding[1]} if binding else {})
        assert res.status_code == 200
        assert "HttpOnly" in res.headers["set-cookie"] and "Secure" in res.headers["set-cookie"]
        assert res.headers["cache-control"] == "no-store"
        url = urlsplit(res.json()["url"])
        assert url.scheme == "https" and url.netloc == "auth.aikelaidev.cn" and url.path == "/oauth/authorize"
        fields = dict(parse_qsl(url.query))
        assert fields["login_mode"] == "auto"
        assert fields["entry_url"] == ORIGIN + "/workspace/app/"
        assert fields["site_key"] == SITE and fields["redirect_uri"] == ORIGIN + "/workspace/wechat"
        assert fields["sign"] == signed(fields) and SECRET not in res.text
        return {"ticket": secrets.token_urlsafe(21), "clientState": fields["client_state"]}

    def finish(self, info, binding=None):
        return self.client.post(WX + ("/bind/complete" if binding else "/complete"),
                                headers=csrf(binding) if binding else HEADERS, json=info)


def test_wechat_only_login_reuse_by_unionid_and_block_disabled(tmp_path, client_factory, monkeypatch, caplog):
    with ready_client(tmp_path / "wx.db", client_factory, **FLAGS) as client:
        wx = Gateway(client, monkeypatch)
        assert client.get(AUTH + "/methods").json() == dict(username=False, email=False, phone=False, wechat=True)
        auth = wx.start()
        registered = wx.finish(auth)
        assert registered.status_code == 200
        acc = registered.json()["account"]
        assert acc == {"id": acc["id"], "email": "", "wechatBound": True}
        assert wx.finish(auth).status_code == 400 and wx.calls == 1
        key_headers = check_user(client, registered)
        raw = [SECRET, auth["ticket"], auth["clientState"], *wx.identity.values()]
        wx.identity["openid"] = secrets.token_hex(14)
        assert wx.finish(wx.start()).json()["account"] == acc
        wx.identity.pop("unionid")
        assert wx.finish(wx.start()).json()["account"] == acc
        wx.identity["unionid"] = "unrelated"
        assert wx.finish(wx.start()).status_code == 409
        wx.identity.pop("unionid")
        db = client.app.state.database
        db.initialize()
        assert client.app.state.toc_wallet.list_accounts()[0]["wechatBound"]
        with db.connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM toc_wallet_accounts").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM toc_wechat_openids").fetchone()[0] == 2
            saved = "\n".join(connection.iterdump())
            assert all(s not in saved and s not in registered.text and s not in caplog.text for s in raw)
            connection.execute("UPDATE toc_accounts SET status='disabled'")
        assert client.get("/api/auth/me", headers=key_headers).status_code == 401
        assert client.get(AUTH + "/session").status_code == 401
        assert wx.finish(wx.start()).status_code == 400
        backup = client.app.state.backup
        backup_id = backup.run_backup()["lastRun"]["backupId"]
        client.app.state.settings.toc_wechat_hmac_key = SecretStr(secrets.token_urlsafe(35))
        assert client.post(WX + "/start", headers=HEADERS).status_code == 503
        with pytest.raises(ApiError) as mismatch:
            backup.validate_backup(backup_id)
        assert mismatch.value.code == "admin_backup_wechat_key_mismatch"


def test_wechat_browser_csrf_state_expiration_and_fail_closed(tmp_path, client_factory, monkeypatch):
    with ready_client(tmp_path / "bad.db", client_factory, **FLAGS) as client:
        wx = Gateway(client, monkeypatch)
        assert client.post(WX + "/start").status_code == 403
        info = wx.start()
        assert client.post(WX + "/complete", json=info).status_code == 403
        assert wx.finish({**info, "clientState": "wrong"}).status_code == 400
        assert wx.finish({**info, "openid": "not trusted"}).status_code == 422
        client.cookies.clear()
        assert wx.finish(info).status_code == 400
        wx.finish({**wx.start(), "clientState": info["clientState"]})
        expired = wx.start()
        wx.time += 301
        assert wx.finish(expired).status_code == 400
        assert not wx.calls
        for error, status in [("timeout", 503), ("redirect", 503), ("broken", 503), ("reject", 400)]:
            wx.error = error
            data = wx.start()
            result = wx.finish(data)
            assert result.status_code == status and "diagnostics" not in result.text
            assert wx.finish(data).status_code == 400
            assert wx.finish({**wx.start(), "ticket": data["ticket"]}).status_code == 400
        assert wx.calls == 4
        wx.error = ""
        for invalid in ({"openid": ""}, {"openid": None}, {"openid": "id", "unionid": 55}):
            wx.identity = invalid
            assert wx.finish(wx.start()).status_code == 400
        with wx.auth.database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM toc_accounts").fetchone()[0] == 0


def test_bound_wechat_requires_reauth_both_csrf_and_live_session(tmp_path, client_factory, monkeypatch):
    with ready_client(tmp_path / "bind.db", client_factory, toc_username_enabled=True, **FLAGS) as client:
        wx = Gateway(client, monkeypatch)
        profile = credentials()
        register = client.post(USER + "/register", json=profile, headers=HEADERS)
        assert client.post(WX + "/bind/start", headers=HEADERS,
                           json={"currentPassword": profile["password"]}).status_code == 403
        denied = client.post(WX + "/bind/start", headers=csrf(register), json={"currentPassword": "wrong"})
        assert denied.status_code == 403 and denied.json()["error"]["code"] == "wechat_binding_verification_failed"
        info = wx.start((register, profile["password"]))
        assert client.post(WX + "/bind/complete", headers=HEADERS, json=info).status_code == 403
        assert wx.finish(info).status_code == 400
        assert wx.finish(info, register).json() == {"wechatBound": True}
        bound = client.get(AUTH + "/session").json()["account"]
        assert bound["wechatBound"] and bound["id"] == register.json()["account"]["id"]
        assert client.post(WX + "/bind/start", headers=csrf(register),
                           json={"currentPassword": profile["password"]}).status_code == 409
        client.cookies.clear()
        assert wx.finish(wx.start()).json()["account"] == bound
        client.cookies.clear()
        other = credentials("second")
        second = client.post(USER + "/register", json=other, headers=HEADERS)
        assert wx.finish(wx.start((second, other["password"])), second).status_code == 409
        issued = wx.start((second, other["password"]))
        assert client.post(AUTH + "/logout", headers=csrf(second)).status_code == 200
        assert wx.finish(issued, second).status_code == 401
