"""End-to-end review, one-time claim, and privilege boundaries with local SQLite only."""

import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from app.database import Database
from app.security import hash_api_key
from conftest import ADMIN_HEADERS, create_key, create_project
from test_billing import PASSWORD
from test_enterprises import EMAIL, change, grant, invite
from test_onboarding import CURRENT_PASSWORD, PROJECT, Center
from test_phone_login import OPTIONS, Delivery
from test_toc_admin import setup_super_admin
from test_toc_auth import ready_client
from test_toc_migrations import create_legacy_database

BASE = "/api/customer/key-requests"
ADMIN = "/api/internal/key-requests"
AUTH = "/api/customer/auth"
ORIGIN = {"Origin": "https://api.example.com"}
IPS = ["203.0.113.5", "2001:db8::1"]
APP = "?application=enterprise"


def signup(c, *, email=EMAIL, application=False):
    suffix = APP if application else ""
    credentials = {"email": email, "password": secrets.token_urlsafe(24)}
    sent = []
    c.app.state.toc_email_sender.delivery = sent.append
    r = c.post(AUTH + "/register" + suffix, headers=ORIGIN, json=credentials)
    assert r.status_code == 202
    verify = {**credentials, "code": sent[-1].token}
    if application:
        missing = {"email": email, "code": sent[-1].token}
        assert c.post(AUTH + "/verify-email-code" + APP, headers=ORIGIN, json=missing).status_code == 422
    r = c.post(AUTH + "/verify-email-code" + suffix, headers=ORIGIN, json=verify)
    assert r.status_code == 200
    c.user = credentials
    c.aid = r.json()["account"]["id"]
    c.csrf = {**ORIGIN, "X-CSRF-Token": r.json()["csrfToken"]}
    return r.json()["account"]


@pytest.fixture
def c(tmp_path, client_factory):
    with ready_client(tmp_path / "study.db", client_factory, toc_cookie_secure=False) as c:
        signup(c)
        yield c


def form(kind="personal_key", **extra):
    base = {"name": "生产环境", "purpose": "图像服务测试", "nonce": secrets.token_hex(12), "kind": kind}
    if kind != "credit":
        base["days"] = 30
    if kind == "enterprise_first":
        base.update(company="映像文化", allowedIps=IPS)
    if kind == "enterprise_key":
        base.update(projectName="drama_prod", allowedIps=IPS)
    if kind == "credit":
        base.update(amountYuan="12.50")
    return {**base, **extra}


def submit(c, kind="personal_key", **extra):
    response = c.post(BASE, headers=c.csrf, json=form(kind, **extra))
    assert response.status_code == 201, response.text
    return response.json()["requests"][0]


def inspect(c, item, project=None, headers=ADMIN_HEADERS):
    response = c.get(
        ADMIN + "/" + item["id"], headers=headers, params={"projectName": project} if project else {}
    )
    assert response.status_code == 200, response.text
    return response.json()


def decision(
    c, item, action="approve", *, review=None, headers=ADMIN_HEADERS, password=PASSWORD, project=None, **extra
):
    payload = {"action": action, "revision": item["revision"], "currentPassword": password}
    if action == "approve":
        snapshot = review or inspect(c, item, project, headers)
        assert snapshot["scope"], snapshot["blocked"]
        payload.update(scopeVersion=snapshot["scope"]["scopeVersion"], confirmed=True)
        if project:
            payload.update(projectName=project)
        if item["kind"] == "credit":
            payload.update(amountYuan="10")
        else:
            payload.update(days=7)
    return c.post(ADMIN + "/" + item["id"] + "/decision", headers=headers, json={**payload, **extra})


def approve(c, item, **extra):
    response = decision(c, item, **extra)
    assert response.status_code == 200, response.text
    assert "secret" not in response.text and "vap_live_" not in response.text
    return response.json()["request"]


def claim(c, item, **payload):
    return c.post(
        BASE + "/" + item["id"] + "/claim",
        headers=c.csrf,
        json={"revision": item["revision"], "currentPassword": c.user["password"], **payload},
    )


def test_personal_and_credit_are_separate_atomic_decisions(c, caplog):
    c.app.state.settings.toc_key_creation_mode = "approval"
    assert c.post("/api/customer/keys", headers=c.csrf, json={"name": "bypass"}).status_code == 403
    assert c.get(AUTH + "/session").json()["account"]["keyApprovalRequired"]
    payload = form(name="task-runner", amountYuan="20", allowedIps=IPS)
    response = c.post(BASE, json=payload, headers=c.csrf)
    assert response.status_code == 201 and response.headers["cache-control"] == "no-store"
    key, money = response.json()["requests"]
    assert key["amountYuan"] is None and money["days"] is None and not money["allowedIps"]
    assert c.post(BASE, json=payload, headers=c.csrf).json() == response.json()
    assert c.post(BASE, json={**payload, "name": "other"}, headers=c.csrf).status_code == 409
    assert c.post(BASE, json=form(), headers=c.csrf).status_code == 409
    assert c.get(ADMIN, headers=ADMIN_HEADERS, params={"summary": True}).json() == {"pending": 2}
    assert len(c.get(ADMIN, headers=ADMIN_HEADERS).json()["requests"]) == 2
    assert c.get(BASE, params={"space": "enterprise"}).json()["requests"] == []
    assert claim(c, key).status_code == 409
    assert decision(c, key, days=31).status_code == 409
    assert decision(c, key, qps=3).status_code == 409
    assert decision(c, money, amountYuan="20.01").status_code == 409
    approved = approve(c, key)
    assert approved["status"] == "approved" and not c.app.state.database.list_api_keys()
    assert 86390 < approved["claimDeadline"] - time.time() <= 86400
    assert (
        c.get(ADMIN, headers=ADMIN_HEADERS, params={"queue": "approved"}).json()["requests"][0]["id"]
        == key["id"]
    )
    assert c.get(BASE + "?summary=true").json()["unread"] == 1
    assert c.post(BASE + "/" + key["id"] + "/read", json={"revision": 2}, headers=c.csrf).status_code == 200
    assert not c.get(BASE).json()["unread"]
    assert claim(c, approved, currentPassword="wrong").status_code == 403
    assert claim(c, approved, currentPassword=None).status_code == 403
    claimed = claim(c, approved)
    assert claimed.status_code == 200 and claimed.headers["cache-control"] == "no-store"
    key_id, secret = claimed.json()["keyId"], claimed.json()["secret"]
    assert secret.startswith("vap_live_")
    assert claim(c, approved).status_code == 409
    access = c.get("/api/customer/keys/" + key_id + "/access").json()
    assert access["otherRestrictions"] and access["hasIpLimits"]
    assert not access["allowedIps"]
    assert c.get("/v1/models", headers={"Authorization": "Bearer " + secret}).status_code == 403
    with c.app.state.database.connect() as db:
        row = db.execute("SELECT * FROM api_keys").fetchone()
        assert row["toc_account_id"] == c.aid and row["key_hash"] == hash_api_key(secret)
        assert row["project_name"] == "toc-platform"
        assert db.execute("SELECT available_micro FROM toc_wallet_accounts").fetchone()[0] == 0
        assert secret not in str(list(db.iterdump()))
    assert secret not in c.get(BASE).text + c.get(ADMIN, headers=ADMIN_HEADERS).text + caplog.text
    assert approve(c, money)["approvedYuan"] == "10.000000"
    assert decision(c, money, "reject", message="已处理").status_code == 409
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT available_micro FROM toc_wallet_accounts").fetchone()[0] == 10000000
        assert (
            db.execute("SELECT count(*) FROM toc_wallet_ledger WHERE entry_type='grant'").fetchone()[0] == 1
        )
        assert db.execute("SELECT count(*) FROM key_request_events").fetchone()[0] == 5
        assert (
            db.execute("SELECT count(*) FROM admin_audit_logs WHERE action='toc.wallet.grant'").fetchone()[0]
            == 1
        )
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_rejection_supplement_withdraw_and_expiry(c):
    key = submit(c)
    assert decision(c, key, "reject").status_code == 422
    assert decision(c, key, "prepare").json()["request"]["status"] == "preparing"
    assert decision(c, key, "reject", message="已过时").status_code == 409
    prepared = c.get(BASE).json()["requests"][0]
    back = decision(c, prepared, "return", message="请说明使用场景").json()["request"]
    assert back["status"] == "needs_info"
    url = BASE + "/" + key["id"]
    assert c.post(url + "/supplement", headers=c.csrf, json={"revision": 1}).status_code == 409
    revised = c.post(
        url + "/supplement",
        headers=c.csrf,
        json={
            "name": "批处理",
            "purpose": "内部模型评测",
            "days": 12,
            "revision": back["revision"],
        },
    ).json()["request"]
    assert revised["revision"] == 4 and revised["message"] is None and revised["status"] == "pending"
    yes = approve(c, revised)
    assert c.post(url + "/withdraw", headers=c.csrf, json={"revision": yes["revision"]}).is_success
    assert claim(c, yes).status_code == 409
    other = approve(c, submit(c))
    with c.app.state.database.connect() as db:
        db.execute("UPDATE key_requests SET claim_deadline=0 WHERE id=?", (other["id"],))
    assert c.get(BASE).json()["requests"][0]["status"] == "expired"
    assert claim(c, other).json()["error"]["code"] == "claim_invalidated"
    assert not c.app.state.database.list_api_keys()
    no = submit(c)
    assert decision(c, no, "reject", message="请使用原有服务").json()["request"]["status"] == "rejected"
    assert len(c.get(ADMIN + "?queue=history", headers=ADMIN_HEADERS).json()["requests"]) == 3
    last = approve(c, submit(c))
    assert decision(c, last, "revoke", message="项目调整").is_success
    assert not claim(c, last).is_success


def test_no_credentials_extra_fields_or_cross_account_actions(c):
    for update in (
        {"projectName": "other"},
        {"customerRef": "C-100"},
        {"accountId": "another"},
        {"company": "test"},
        {"allowedIps": ["0.0.0.0/0"]},
        {"purpose": "secret=hidden"},
        {"allowedIps": ["0.0.0.0/1", "128.0.0.0/1"]},
        {"allowedIps": ["::/1", "8000::/1"]},
        {"amountYuan": "0"},
        {"allowedIps": ["192.0.2.3/24"]},
        {"amountYuan": "0.0000001"},
        {"purpose": "sk-sample-not-a-key"},
        {"name": "   "},
        {"purpose": "Bearer not-real"},
    ):
        response = c.post(BASE, headers=c.csrf, json=form(**update))
        assert response.status_code == 422
        assert "hidden" not in response.text and "sk-sample" not in response.text
    assert c.post(BASE, headers=ORIGIN, json=form()).status_code == 403
    assert c.post(BASE, headers={**c.csrf, "Origin": "https://other.example"}, json=form()).status_code == 403
    assert c.post(BASE, headers=c.csrf, json=form("enterprise_key")).status_code == 404
    item = submit(c)
    url = ADMIN + "/" + item["id"] + "/decision"
    assert c.post(url, headers=c.csrf, json={}).status_code == 401
    snapshot = inspect(c, item)
    assert decision(c, item, review=snapshot, headers={}, password=PASSWORD).status_code == 403
    assert decision(c, item, review=snapshot, password="wrong").status_code == 401
    assert decision(c, item, review=snapshot, confirmed=False).status_code == 422
    yes = approve(c, item)
    c.cookies.clear()
    assert c.get(BASE).status_code == 401
    signup(c, email="second@example.test")
    assert not c.get(BASE).json()["requests"]
    assert claim(c, yes).status_code == 404
    assert (
        c.post(BASE + "/" + yes["id"] + "/withdraw", headers=c.csrf, json={"revision": 2}).status_code == 404
    )
    assert not c.app.state.database.list_api_keys()


def test_admin_and_customer_writes_roll_back_atomically(c, monkeypatch):
    key = approve(c, submit(c))
    money = submit(c, "credit")
    preview = inspect(c, money)
    original = c.app.state.database.write_admin_audit

    def reject(**kwargs):
        if kwargs["action"].startswith("key_request."):
            raise RuntimeError("simulated audit failure")
        return original(**kwargs)

    monkeypatch.setattr(c.app.state.database, "write_admin_audit", reject)
    with pytest.raises(RuntimeError, match="simulated"):
        decision(c, money, review=preview)
    with pytest.raises(RuntimeError, match="simulated"):
        claim(c, key)
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT count(*) FROM api_keys").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM toc_wallet_ledger").fetchone()[0] == 0
        assert db.execute("SELECT available_micro FROM toc_wallet_accounts").fetchone()[0] == 0
    monkeypatch.setattr(c.app.state.database, "write_admin_audit", original)
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: decision(c, money, review=preview).status_code, range(2)))
        assert sorted(statuses) == [200, 409]
        responses = list(pool.map(lambda _: claim(c, key), range(2)))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(c.app.state.database.list_api_keys()) == 1
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT available_micro FROM toc_wallet_accounts").fetchone()[0] == 10000000


def test_enterprise_only_application_session_and_first_key(tmp_path, client_factory):
    with ready_client(
        tmp_path / "entry.db", client_factory, toc_shared_project_name="", toc_cookie_secure=False
    ) as c:
        assert c.get(AUTH + "/methods" + APP).json() == {"email": True}
        assert c.post(AUTH + "/register" + APP, json={}).status_code == 403
        assert signup(c, application=True)["applicationOnly"]
        assert c.get(AUTH + "/session").json()["account"]["applicationOnly"]
        for path in (
            "/api/customer/keys",
            "/api/customer/models",
            "/api/customer/wallet",
            "/api/customer/enterprise/overview",
            "/api/customer/studio/keys",
            "/api/customer/studio/v1/models",
        ):
            assert c.get(path).status_code == 403
        assert c.post(BASE, headers=c.csrf, json=form("credit")).status_code == 403
        create_project(c)
        item = submit(c, "enterprise_first", allowedIps=[])
        assert "出口 IP" in inspect(c, item, "drama_prod")["blocked"]
        back = decision(c, item, "return", message="请补充出口地址").json()["request"]
        fixed = c.post(
            BASE + "/" + item["id"] + "/supplement",
            headers=c.csrf,
            json={
                "name": "正式应用",
                "company": "映像文化",
                "purpose": "模型测试",
                "days": 7,
                "allowedIps": IPS,
                "revision": back["revision"],
            },
        ).json()["request"]
        assert inspect(c, fixed)["blocked"]
        approved = approve(c, fixed, project="drama_prod")
        assert approved["projectName"] is None and "drama_prod" not in c.get(BASE).text
        assert (
            c.post(
                "/api/internal/apikey/create",
                headers=ADMIN_HEADERS,
                json={"projectName": "drama_prod", "name": "other", "allowedIps": IPS, "currentPassword": PASSWORD},
            ).status_code
            == 409
        )
        response = claim(c, approved)
        assert response.status_code == 200, response.text
        assert c.get("/api/customer/enterprise/overview").status_code == 403
        assert c.get("/api/customer/studio/keys").json()["error"]["code"] == "application_session_limited"
        result = c.post(AUTH + "/login", json=c.user)
        assert result.json()["account"]["enterprise"]["name"] == "映像文化"
        studio = c.get("/api/customer/studio/keys")
        assert studio.status_code == 200
        assert [key["id"] for key in studio.json()["keys"]] == [response.json()["keyId"]]
        detail = c.get("/api/customer/enterprise/project?projectName=drama_prod").json()
        assert not detail["fullProject"] and len(detail["keys"]) == 1
        assert detail["keys"][0]["id"] == response.json()["keyId"]
        assert (
            c.post(
                BASE,
                headers={**ORIGIN, "X-CSRF-Token": result.json()["csrfToken"]},
                json=form("enterprise_first"),
            ).status_code
            == 409
        )
        restricted = c.post(AUTH + "/login" + APP, headers=ORIGIN, json=c.user).json()["account"]
        assert restricted["applicationOnly"] and "enterprise" not in restricted
        assert c.get("/api/customer/enterprise/overview").status_code == 403


def test_enterprise_key_rechecks_ownership_preserves_full_grant_and_revokes_stale_approval(
    tmp_path, client_factory
):
    with ready_client(tmp_path / "extra.db", client_factory, toc_cookie_secure=False) as c:
        create_project(c)
        first, _ = create_key(c)
        url = invite(c, grant(first, full=True))
        signup(c)
        assert (
            c.post(BASE, headers=c.csrf, json=form("enterprise_key", projectName="toc-platform")).status_code
            == 404
        )
        item = submit(c, "enterprise_key")
        yes = approve(c, item)
        result = claim(c, yes)
        assert result.status_code == 200
        project = c.get("/api/customer/enterprise/project?projectName=drama_prod").json()
        assert project["fullProject"] and len(project["keys"]) == 2
        assert c.get("/api/customer/keys").json()["apiKeys"] == []
        second = result.json()["keyId"]
        with c.app.state.database.connect() as db:
            policies = dict(db.execute("SELECT key_id,operator_networks FROM api_key_access"))
            assert not policies[first]
            assert set(policies[second].split(",")) == set(IPS)
        next_key = submit(c, "enterprise_key")
        reviewed = inspect(c, next_key)
        approved = approve(c, next_key, review=reviewed)
        third, _ = create_key(c, name="unknown")
        assert claim(c, approved).json()["error"]["code"] == "claim_invalidated"
        assert len(c.app.state.database.list_api_keys()) == 3
        mixed = submit(c, "enterprise_key")
        assert "隔离" in inspect(c, mixed)["blocked"]
        replacement = change(grant(first, second, third), revision=2, email="next@example.test")
        assert c.put(url, headers=ADMIN_HEADERS, json=replacement).status_code == 200
        assert c.get(BASE).status_code == 401
        assert inspect(c, mixed)["request"]["status"] == "invalidated"
        signup(c, email="next@example.test")
        assert claim(c, approved).status_code == 404
        assert not c.get(BASE).json()["requests"]


@pytest.mark.parametrize("cancel", [False, True])
def test_first_enterprise_from_prepared_onboarding_is_issued_only_on_claim(tmp_path, client_factory, cancel):
    import json

    accounts = {
        "film-account": {
            "project_name": PROJECT,
            "access_key_id": secrets.token_hex(),
            "secret_access_key": secrets.token_hex(),
            "ark_api_key": secrets.token_hex(),
        }
    }
    with ready_client(
        tmp_path / "order.db",
        client_factory,
        toc_cookie_secure=False,
        toc_shared_project_name="",
        volcengine_onboarding_accounts_json=json.dumps(accounts),
    ) as c:
        center = Center(c)
        with closing(center.worker) as admin:
            url = center.prepare()
            signup(c, application=True)
            item = submit(c, "enterprise_first")
            detail = inspect(admin, item, PROJECT, headers={})
            assert detail["scope"]["usesOnboarding"] and detail["scope"]["fixedQps"] == 3
            assert (
                decision(
                    admin, item, headers={}, project=PROJECT, password=CURRENT_PASSWORD, qps=2
                ).status_code
                == 409
            )
            yes = approve(admin, item, project=PROJECT, headers={}, password=CURRENT_PASSWORD)
            assert admin.get("/api/internal/onboarding").json()["orders"][0]["awaitingClaim"]
            assert admin.post(url + "/issue", json={"currentPassword": CURRENT_PASSWORD}).status_code == 409
            assert not center.db.list_api_keys()
            if cancel:
                result = center.owner.post(url + "/cancel", json={**center.auth(), "stage": "issue"})
                assert result.status_code == 200
                assert c.get(BASE).json()["requests"][0]["status"] == "invalidated"
                assert claim(c, yes).status_code == 409
                assert not center.db.list_api_keys()
                return
            result = claim(c, yes)
            assert result.status_code == 200, result.text
            completed = admin.get("/api/internal/onboarding").json()["orders"][0]
            assert completed["stage"] == "complete" and completed["claimedByApplicant"]
            assert (
                c.app.state.model_rate.settings.override(result.json()["keyId"], "glm-5.2", "inference") == 3
            )
            assert center.db.list_api_keys()[0]["customerRef"] == "C-101"


def test_enterprise_rechecks_orphaned_asset_ownership_at_claim(c):
    create_project(c)
    first, _ = create_key(c)
    invite(c, grant(first))
    login = c.post(AUTH + "/login", headers=ORIGIN, json=c.user)
    c.csrf = {**ORIGIN, "X-CSRF-Token": login.json()["csrfToken"]}
    approved = approve(c, submit(c, "enterprise_key"))
    with c.app.state.database.connect() as db:
        db.execute(
            "INSERT INTO asset_records(record_id,project_name,api_key_id,source_type,source_url,status) "
            "VALUES ('old-asset','drama_prod','old-client','url','https://example.test/orphan','active')"
        )
    assert claim(c, approved).status_code == 409
    assert len(c.app.state.database.list_api_keys()) == 1
    item = submit(c, "enterprise_key")
    assert "素材" in inspect(c, item)["blocked"]


def test_repeated_database_upgrade_and_superadmin_refusal(tmp_path, client_factory):
    path = tmp_path / "legacy.db"
    create_legacy_database(path)
    db = Database(path)
    db.initialize()
    db.initialize()
    with db.connect() as conn:
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        assert not conn.execute("SELECT * FROM key_requests").fetchall()
    with client_factory(tmp_path / "admin.db") as client:
        sup = setup_super_admin(client)
        assert client.get(ADMIN).status_code == 403
        assert (
            client.post(
                ADMIN + "/anything/decision", json={}, headers={"X-CSRF-Token": sup["csrfToken"]}
            ).status_code
            == 403
        )


def test_account_only_submission_waits_for_safe_shared_project(tmp_path, client_factory):
    with ready_client(
        tmp_path / "trial.db",
        client_factory,
        toc_shared_project_name="",
        toc_account_only_enabled=True,
        toc_username_enabled=True,
        toc_cookie_secure=False,
    ) as c:
        c.user = {"username": "only-user", "password": secrets.token_urlsafe(24)}
        registered = c.post(AUTH + "/username/register", headers=ORIGIN, json=c.user)
        assert registered.status_code == 201
        c.csrf = {**ORIGIN, "X-CSRF-Token": registered.json()["csrfToken"]}
        item = submit(c)
        assert "共享项目未就绪" in inspect(c, item)["blocked"]
        assert not c.app.state.database.list_api_keys()
        revised = decision(c, item, "prepare").json()["request"]
        c.app.state.settings.toc_shared_project_name = "toc-platform"
        snapshot = inspect(c, revised)
        assert snapshot["scope"]["projectName"] == "toc-platform"
        assert decision(c, revised, review=snapshot, qps=3).status_code == 409
        approved = approve(c, revised)
        assert claim(c, approved, currentPassword=None).status_code == 403
        assert claim(c, approved, currentPassword=secrets.token_hex()).status_code == 403
        assert claim(c, approved).status_code == 200
        assert len(c.get("/api/customer/keys").json()["apiKeys"]) == 1


def test_passwordless_requires_login_after_decision_within_five_minutes(tmp_path, client_factory):
    with ready_client(tmp_path / "phone.db", client_factory, **OPTIONS, toc_email_smtp_host="") as c:
        sms = Delivery(c)
        sms.time = int(time.time()) - 180
        sign_in = sms.login(sms.request())
        assert sign_in.status_code == 200
        c.csrf = {**ORIGIN, "X-CSRF-Token": sign_in.json()["csrfToken"]}
        item = approve(c, submit(c))
        assert not c.get(BASE).json()["passwordRequired"]
        url = BASE + "/" + item["id"] + "/claim"
        data = {"revision": item["revision"]}
        assert c.post(url, headers=c.csrf, json=data).json()["error"]["code"] == "claim_fresh_login_required"
        with c.app.state.database.connect() as db:
            db.execute(
                "UPDATE key_requests SET reviewed_at=? WHERE id=?", (int(time.time()) - 90, item["id"])
            )
        sms.time = int(time.time())
        again = sms.login(sms.request())
        c.csrf = {**ORIGIN, "X-CSRF-Token": again.json()["csrfToken"]}
        assert c.post(url, headers=c.csrf, json=data).status_code == 200


def test_read_is_versioned_and_summary_keeps_idle_deadline(c):
    item = submit(c)
    url = BASE + "/" + item["id"]
    yes = approve(c, item)
    with c.app.state.database.connect() as db:
        db.execute(
            "UPDATE toc_sessions SET last_seen_at=?,idle_expires_at=?",
            (int(time.time()) - 300, int(time.time()) + 300),
        )
        before = tuple(db.execute("SELECT last_seen_at,idle_expires_at FROM toc_sessions").fetchone())
    assert c.get(BASE + "?summary=true", headers={"X-Workspace-Poll": "1"}).json() == {"unread": 1}
    with c.app.state.database.connect() as db:
        assert tuple(db.execute("SELECT last_seen_at,idle_expires_at FROM toc_sessions").fetchone()) == before
    assert c.post(url + "/read", json={"revision": 1}, headers=c.csrf).status_code == 409
    assert c.post(url + "/read", json={"revision": yes["revision"]}, headers=c.csrf).is_success
    assert c.get(BASE).json()["unread"] == 0
    with c.app.state.database.connect() as db:
        db.execute("UPDATE key_requests SET claim_deadline=1 WHERE id=?", (item["id"],))
    expired = c.get(BASE).json()
    assert expired["requests"][0]["unread"] and expired["unread"] == 1
    assert c.post(url + "/read", json={"revision": yes["revision"]}, headers=c.csrf).is_success
    assert c.get(BASE).json()["unread"] == 0
    assert c.post(url + "/withdraw", json={"revision": 3}, headers=c.csrf).status_code == 409


def test_changed_wallet_and_project_limits_must_be_reviewed_again(c):
    trial = submit(c, "credit")
    snapshot = inspect(c, trial)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE toc_wallet_accounts SET available_micro=12000000 WHERE account_id=?", (c.aid,))
    assert decision(c, trial, review=snapshot).status_code == 409
    assert inspect(c, trial)["activity"]["availableYuan"] == "12.000000"
    approved = approve(c, submit(c))
    with c.app.state.database.connect() as db:
        db.execute("INSERT INTO project_quotas(project_name,enabled,write_qpm) VALUES ('toc-platform',1,5)")
    assert "已变更" in inspect(c, approved)["blocked"]
    assert claim(c, approved).status_code == 409
    assert not c.app.state.database.list_api_keys()


def test_scope_change_and_admin_disable_prevent_issuance(c):
    item = submit(c)
    scope = inspect(c, item)
    with c.app.state.database.connect() as db:
        db.execute("INSERT INTO project_quotas(project_name,enabled,read_qpm) VALUES ('toc-platform',1,50)")
    assert decision(c, item, review=scope).status_code == 409
    assert inspect(c, item)["scope"]["quotas"]["readQpm"] == 50
    yes = approve(c, item)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE admin_users SET status='disabled' WHERE role='admin'")
    assert claim(c, yes).status_code == 409
    assert not c.app.state.database.list_api_keys()
    assert c.get(BASE).json()["requests"][0]["status"] == "invalidated"


def test_first_project_reservation_and_manual_invitation_are_exclusive(c):
    create_project(c)
    create_project(c, "other")
    key, _ = create_key(c, project_name="other")
    first = submit(c, "enterprise_first")
    assert "历史业务" in inspect(c, first, "other")["blocked"]
    approved = approve(c, first, project="drama_prod")
    account = c.aid
    signup(c, email="film@example.test")
    second = submit(c, "enterprise_first")
    assert "待领取申请" in inspect(c, second, "drama_prod")["blocked"]
    with c.app.state.database.connect() as db:
        db.execute(
            "INSERT INTO enterprise_workspaces(id,name,email_normalized,enabled) VALUES('another','已邀请',?,1)",
            (EMAIL.lower(),),
        )
        assert (
            db.execute("SELECT status FROM key_requests WHERE account_id=?", (account,)).fetchone()[0]
            == "invalidated"
        )
        assert db.execute("SELECT 1 FROM api_keys WHERE id=?", (key,)).fetchone()
    assert claim(c, approved).status_code == 404
    assert approve(c, second, project="drama_prod")["status"] == "approved"


def test_mailbox_application_cannot_access_other_requests_or_reset_to_unrestricted_session(c):
    personal = submit(c)
    messages = []
    c.app.state.toc_email_sender.delivery = messages.append
    reset = c.post(AUTH + "/password-reset/request" + APP, headers=ORIGIN, json={"email": EMAIL})
    assert reset.status_code == 202 and messages[-1].enterprise_application
    new = secrets.token_urlsafe(24)
    assert (
        c.post(
            AUTH + "/password-reset/complete" + APP,
            headers=ORIGIN,
            json={"token": messages[-1].token, "newPassword": new},
        ).status_code
        == 200
    )
    assert c.get(BASE).status_code == 401
    login = c.post(AUTH + "/login" + APP, headers=ORIGIN, json={"email": EMAIL, "password": new})
    assert login.json()["account"]["applicationOnly"]
    c.csrf["X-CSRF-Token"] = login.json()["csrfToken"]
    assert c.get(BASE).json()["requests"] == []
    assert (
        c.post(BASE + "/" + personal["id"] + "/withdraw", headers=c.csrf, json={"revision": 1}).status_code
        == 404
    )
    assert c.get("/api/customer/security/events").status_code == 403
    assert c.post(AUTH + "/logout", headers=c.csrf).is_success
    assert c.get(BASE).status_code == 401


def test_owner_requests_independent_downstream_project(tmp_path, client_factory):
    with ready_client(tmp_path / "downstream.db", client_factory, toc_cookie_secure=False) as c:
        create_project(c)
        create_project(c, "customer_two")
        first, _ = create_key(c)
        invite(c, grant(first, full=True))
        owner = signup(c)["enterprise"]
        item = submit(c, "enterprise_first", newProject=True, company=owner["name"])
        assert item["newProject"] and inspect(c, item, "drama_prod")["blocked"]
        approved = approve(c, item, project="customer_two")
        issued = claim(c, approved)
        assert issued.status_code == 200, issued.text
        data = c.get("/api/customer/enterprise/overview").json()
        assert data["enterprise"] == owner
        assert {p["name"] for p in data["projects"] if p["fullProject"]} == {"drama_prod", "customer_two"}
        with c.app.state.database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM enterprise_workspaces").fetchone()[0] == 1
