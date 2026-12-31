import secrets

import pytest

from app.billing import current_month, next_month, previous_month
from app.database import Database
from app.errors import ApiError
from conftest import ADMIN_HEADERS, create_key, create_project
from scripts.platform_setup import prepare
from test_billing import PASSWORD, _insert_relay_usage, _put_text_rate, _enable_project
from test_toc_admin import setup_super_admin
from test_toc_auth import ready_client
from test_toc_migrations import create_legacy_database


ADMIN = "/api/internal/enterprises"
AUTH = "/api/customer/auth"
OVERVIEW = "/api/customer/enterprise/overview"
DETAIL = "/api/customer/enterprise/project"
USAGE = "/api/customer/enterprise/usage"
EMAIL = "business@example.test"


def grant(*keys, name="drama_prod", full=False):
    return {"projectName": name, "keyIds": list(keys), "fullProject": full}


def change(*projects, email=EMAIL, revision=0, enabled=True):
    return {"name": "测试企业", "email": email, "projects": list(projects), "revision": revision,
            "enabled": enabled, "currentPassword": PASSWORD}


@pytest.fixture
def client(tmp_path, client_factory):
    with ready_client(tmp_path / "enterprise.db", client_factory, toc_shared_project_name="",
                      toc_cookie_secure=False) as c:
        c.sent = []
        c.app.state.toc_email_sender.delivery = c.sent.append
        create_project(c)
        create_project(c, "ads")
        c.film, _ = create_key(c)
        c.ads, _ = create_key(c, "ads", "Ad service")
        yield c


def invite(c, *projects, email=EMAIL):
    result = c.post(ADMIN, headers=ADMIN_HEADERS, json=change(*projects, email=email))
    assert result.status_code == 201, result.text
    return ADMIN + "/" + result.json()["id"]


def activate(c, email=EMAIL):
    credentials = {"email": email, "password": secrets.token_urlsafe(20)}
    assert c.post(AUTH + "/register", json=credentials).status_code == 202
    action = c.sent[-1]
    verify = c.post(AUTH + "/verify-email-code", json={**credentials, "code": action.token})
    assert verify.status_code == 200
    return credentials, verify.json()["account"]


def test_enterprise_registration_without_personal_workspace(client):
    c = client
    assert not any(c.get(AUTH + "/methods").json().values())
    assert c.get(OVERVIEW).status_code == 401  # admin cookie alone is insufficient
    invite(c, grant(c.film), grant(c.ads, name="ads"), email=EMAIL.upper())
    methods = c.get(AUTH + "/methods").json()
    assert methods["email"] and methods["enterpriseOnly"] and not methods["phone"]
    other = {"email": "outside@example.test", "password": secrets.token_urlsafe(22)}
    for route in ("/register", "/resend-verification", "/password-reset/request"):
        assert c.post(AUTH + route, json=other).status_code == 202
    assert c.sent == []
    assert c.post(AUTH + "/login", json=other).status_code == 401
    credentials = {**other, "email": EMAIL}
    assert c.post(AUTH + "/register", json=credentials).status_code == 202
    proof = {"email": EMAIL, "code": c.sent[-1].token}
    assert c.post(AUTH + "/verify-email-code", json=proof).status_code == 400
    credentials["password"] = secrets.token_urlsafe(20)
    account = c.post(AUTH + "/verify-email-code", json={**proof, **credentials}).json()["account"]
    assert account["enterprise"]["name"] == "测试企业" and not account["personalWorkspaceReady"]
    assert c.get(AUTH + "/session").json()["account"] == account
    assert c.get(ADMIN, headers=ADMIN_HEADERS).json()["enterprises"][0]["verification"] == "verified"
    assert c.get("/api/customer/keys").json()["apiKeys"] == []
    assert c.get("/v1/models").status_code == 401
    assert c.get("/api/customer/keys/" + c.film + "/access").status_code == 404
    assert c.post(AUTH + "/password-reset/request", json=credentials).status_code == 202
    new = secrets.token_urlsafe(20)
    assert c.post(AUTH + "/password-reset/complete",
                  json={"newPassword": new, "token": c.sent[-1].token}).status_code == 200
    assert c.get(OVERVIEW).status_code == 401
    assert c.post(AUTH + "/login", json=credentials).status_code == 401
    assert c.post(AUTH + "/login", json={**credentials, "password": new}).json()["account"] == account
    assert {p["name"] for p in c.get(OVERVIEW).json()["projects"]} == {"ads", "drama_prod"}


def test_existing_personal_login_with_grant_then_revocation(tmp_path, client_factory):
    with ready_client(tmp_path / "personal.db", client_factory, toc_cookie_secure=False) as c:
        c.sent = []
        c.app.state.toc_email_sender.delivery = c.sent.append
        credentials, account = activate(c)
        assert "enterprise" not in account
        assert c.get(OVERVIEW).status_code == 403
        create_project(c)
        key, _ = create_key(c)
        url = invite(c, grant(key))
        assert c.get(OVERVIEW).status_code == 401
        account = c.post(AUTH + "/login", json=credentials).json()["account"]
        assert account["enterprise"] and account["personalWorkspaceReady"]
        assert c.get(OVERVIEW).status_code == 200
        disabled = change(revision=1, enabled=False)
        assert c.put(url, headers=ADMIN_HEADERS, json=disabled).status_code == 200
        assert c.get(OVERVIEW).status_code == 401
        assert "enterprise" not in c.post(AUTH + "/login", json=credentials).json()["account"]
        assert c.get(OVERVIEW).status_code == 403
        bad = change(grant(key, name="toc-platform"))
        assert c.post(ADMIN, headers=ADMIN_HEADERS, json={**bad, "email": "a@b.test"}).status_code == 409
        with c.app.state.database.connect() as db:
            assert db.execute("SELECT status FROM api_keys WHERE id=?", (key,)).fetchone()[0] == "active"


def test_operator_reauthentication_csrf_audit_and_atomicity(client):
    c = client
    body = change(grant(c.film))
    assert c.post(ADMIN, json=body).status_code == 403
    wrong = c.post(ADMIN, headers=ADMIN_HEADERS, json={**body, "currentPassword": "wrong"})
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "admin_reauthentication_failed"
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=change()).status_code == 422
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json={**body, "name": " "}).status_code == 422
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json={**body, "email": "not-email"}).status_code == 422
    bad = c.post(ADMIN, headers=ADMIN_HEADERS, json={**body, "admin": "pretend"})
    assert bad.status_code == 422 and PASSWORD not in bad.text
    assert c.put(ADMIN + "/wrong", headers=ADMIN_HEADERS, json=body).status_code == 404
    url = invite(c, grant(c.film))
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=body).status_code == 409
    conflict = change(grant(c.film), email="other@example.test")
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=conflict).status_code == 409
    assert c.put(url, headers=ADMIN_HEADERS, json=body).status_code == 409
    for invalid in (grant(c.ads), grant(c.film, c.film), grant(c.film, name="corp")):
        failure = change(grant(c.ads, name="ads"), invalid, revision=1)
        assert c.put(url, headers=ADMIN_HEADERS, json=failure).status_code == 409
    data = c.get(ADMIN, headers=ADMIN_HEADERS).json()
    assert data["emailConfigured"] and len(data["enterprises"]) == 1
    assert data["enterprises"][0]["projects"][0]["keyIds"] == [c.film]
    assert data["enterprises"][0]["revision"] == 1
    with c.app.state.database.connect() as db:
        audit = db.execute("SELECT * FROM admin_audit_logs WHERE action='enterprise.create'").fetchone()
        assert audit and PASSWORD not in str(tuple(audit)) and EMAIL not in str(tuple(audit))
    c.cookies.clear()
    assert c.get(ADMIN).status_code == 401


def test_super_admin_cannot_inspect_or_assign_customer_scopes(tmp_path, client_factory):
    with client_factory(tmp_path / "roles.db") as c:
        admin = setup_super_admin(c)
        assert c.get(ADMIN).status_code == 403
        assert c.post(ADMIN, json=change(), headers={"X-CSRF-Token": admin["csrfToken"]}).status_code == 403


def test_usage_logs_models_and_keys_never_cross_projects_or_customers(client, monkeypatch):
    c = client
    foreign, _ = create_key(c, name="private customer")
    invite(c, grant(c.film))
    invite(c, grant(foreign), email="other@example.test")
    activate(c)
    state = c.app.state
    _insert_relay_usage(c.app, c.film, input_tokens=33, output_tokens=7)
    _insert_relay_usage(c.app, foreign, usage_id="other")
    _insert_relay_usage(c.app, c.film, usage_id="failed")
    with state.database.connect() as db:
        db.execute("UPDATE inference_usage SET status='failed' WHERE id='failed'")
        db.execute("INSERT INTO project_quotas(project_name,enabled,read_qpm) VALUES ('drama_prod',1,34)")
        db.execute("INSERT INTO api_key_quotas(api_key_id,read_qpm) VALUES (?,7)", (c.film,))
        for key, request in [(c.film, "own-1"), (c.film, "own-2"), (foreign, "private-request")]:
            db.execute("""INSERT INTO request_logs(api_key_id,project_name,action,status_code,duration_ms,
                log_type,request_id,source_ip,error_message) VALUES (?,'drama_prod','chat',200,12,'http',?,
                '192.0.2.9','private-error')""", (key, request))
    monkeypatch.setattr(state.provider_relay, "available_models", lambda principal: [
        {"id": "glm-5.2", "display_name": "GLM", "modality": "text", "channel": "private-channel",
         "capabilities": {"chat": True, "responses": False, "channel": "private-channel"}}])
    assert c.get(DETAIL, params={"projectName": "ads"}).status_code == 404
    for key in (foreign, c.ads, "unknown"):
        assert c.get(DETAIL, params={"projectName": "drama_prod", "keyId": key}).status_code == 404
    for month in ("2001-13", "0000-01", next_month(current_month())):
        assert c.get(OVERVIEW, params={"month": month}).status_code == 422
    params = {"projectName": "drama_prod", "keyId": c.film, "limit": 1}
    response = c.get(DETAIL, params=params)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    assert all(word not in response.text for word in ("private", "192.0.2.9", foreign, "key_hash", "credential"))
    data = response.json()
    assert len(data["keys"]) == 1 and data["keys"][0]["quota"]["readQpm"] == 7
    assert data["quota"] is None and data["models"][0]["id"] == "glm-5.2"
    assert data["models"][0]["capabilities"] == {"chat": True, "responses": False}
    assert data["usage"][0]["tokens"] == 40 and data["usage"][0]["images"] is None
    assert data["usage"][0]["calls"] == 1 and data["logs"][0]["requestId"] == "own-2"
    second = c.get(DETAIL, params={**params, "before": data["nextBefore"]}).json()
    assert second["nextBefore"] is None and second["logs"][0]["requestId"] == "own-1"
    monkeypatch.setattr(state.provider_relay, "available_models",
                        lambda p: (_ for _ in ()).throw(ApiError("private", 503, "unavailable")))
    assert c.get(DETAIL, params=params).json()["models"] is None
    assert c.get(OVERVIEW).json()["projects"][0]["usage"] == data["usage"]
    state.database.bind_api_key_project(c.film, "ads")
    state.database.bind_api_key_project(c.film, "drama_prod")
    assert c.get(OVERVIEW).json()["projects"] == []


def test_enterprise_request_history_scopes_each_record_and_excludes_wallet_and_channel_data(client):
    c = client
    params = {"projectName": "drama_prod"}
    other, _ = create_key(c, name="foreign")
    second, _ = create_key(c, name="other service")
    url = invite(c, grant(c.film, second), grant(c.ads, name="ads"))
    invite(c, grant(other), email="other@example.test")
    assert c.get(USAGE, params=params).status_code == 401
    activate(c)
    for key, uid in [(c.film, "first"), (second, "second"), (other, "foreign"), (c.ads, "wrong-project")]:
        _insert_relay_usage(c.app, key, usage_id=uid, input_tokens=0, output_tokens=7)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE inference_usage SET created_at='2026-05-01 23:59:59', provider_request_id='private-id'")
        db.execute("UPDATE inference_usage SET created_at='2026-05-02 00:00:00', status='failed',"
                   "input_tokens=NULL,output_tokens=NULL,total_tokens=NULL WHERE id='second'")
        db.execute("UPDATE api_keys SET status='disabled' WHERE id=?", (second,))
    response = c.get(USAGE, params=params)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    assert all(name not in response.text for name in (
        "reservationStatus", "reservedYuan", "billedYuan", "billing-channel", "private-id", "foreign", "wrong-project",
    ))
    assert response.json()["limit"] == 100
    failed, first = response.json()["usage"]
    assert failed["status"] == "failed" and failed["usageStatus"] == "unknown"
    assert failed["usage"]["totalTokens"] is None and failed["apiKeyId"] == second
    assert first["requestId"] == "request-first" and first["usage"]["inputTokens"] == 0
    assert first["usage"]["outputTokens"] == 7 and first["usageStatus"] == "known"
    dates = dict(params, model="glm-5.2", startDate="2026-05-01", endDate="2026-05-01")
    assert c.get(USAGE, params=dates).json()["usage"] == [first]
    assert c.get(USAGE, params=dict(params, keyId=second)).json()["usage"] == [failed]
    limited = c.get(USAGE, params=dict(params, limit=1)).json()
    assert limited["usage"] == [failed]
    stats = limited["statistics"]
    assert stats["startDate"] == "2026-05-01" and stats["endDate"] == "2026-05-02"
    assert stats["intervalHours"] == 24
    assert [(point["requests"], point["calls"], point["failed"], point["tokens"]) for point in stats["series"]] == [
        (1, 1, 0, 7), (1, 0, 1, None),
    ]
    assert stats["models"] == [{"model": "glm-5.2", "requests": 2, "calls": 1, "failed": 1,
                                "tokens": 7, "images": None, "videoSeconds": None,
                                "audioSeconds": None, "characters": None}]
    hourly = c.get(USAGE, params=dates).json()["statistics"]
    assert hourly["intervalHours"] == 1 and len(hourly["series"]) == 24
    assert hourly["series"][23]["tokens"] == 7 and hourly["series"][0]["requests"] == 0
    assert hourly["models"][0]["requests"] == 1
    assert c.get(USAGE, params=dict(params, keyId=second)).json()["statistics"]["models"][0]["tokens"] is None
    assert c.get(USAGE, params=dict(params, model="different")).json() == {"usage": [], "limit": 100, "statistics": None}
    assert c.get(USAGE, params={"projectName": "ads"}).json()["usage"] == []
    assert c.get(USAGE, params=dict(params, projectName="unknown")).status_code == 404
    for key in (other, c.ads, "missing"):
        denied = c.get(USAGE, params=dict(params, keyId=key))
        assert denied.status_code == 404 and denied.json()["error"]["code"] == "enterprise_key_not_found"
    for invalid in ({"limit": 201}, {"startDate": "bad"}, {"startDate": "2026-05-10", "endDate": "2026-05-01"}):
        assert c.get(USAGE, params={**params, **invalid}).status_code == 422
    assert c.get(USAGE).status_code == 422
    assert c.get("/api/customer/usage", params=params).json()["usage"] == []
    c.app.state.database.bind_api_key_project(c.film, "ads")
    remaining = c.get(USAGE, params=params).json()
    assert remaining["usage"] == [failed]
    assert remaining["statistics"]["models"][0]["requests"] == 1
    assert remaining["statistics"]["models"][0]["calls"] == 0
    assert c.get(USAGE, params=dict(params, keyId=c.film)).status_code == 404
    assert c.put(url, headers=ADMIN_HEADERS, json=change(revision=2, enabled=False)).status_code == 200
    assert c.get(USAGE, params=params).status_code == 401


def test_usage_statistics_cover_every_record_and_only_successful_measurements(client):
    c = client
    invite(c, grant(c.film))
    activate(c)
    _insert_relay_usage(c.app, c.film, input_tokens=0, output_tokens=0)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE inference_usage SET created_at='2026-01-01 00:00:00'")
        db.executemany("""
            INSERT INTO inference_usage(id,request_id,api_key_id,project_name,model_alias,channel_id,status,
                total_tokens,generated_images,video_seconds,audio_seconds,input_characters,created_at)
            VALUES (?,?,?,'drama_prod','deepseek-v4-pro','billing-channel',?,?,?,?,?,?,'2026-02-01 00:15:00')
        """, [(f"test-{i}", f"req-{i}", c.film, status, None, 1, 2.25, 0.5, 3)
              for i, status in enumerate(["succeeded"] * 101 + ["failed", "unknown"])])
    params = {"projectName": "drama_prod", "startDate": "2026-01-01", "endDate": "2026-02-01"}
    report = c.get(USAGE, params=params).json()
    assert len(report["usage"]) == 100
    stats = report["statistics"]
    assert stats["intervalHours"] == 48 and len(stats["series"]) == 16
    assert stats["series"][0]["tokens"] == 0
    assert all(row["requests"] == 0 and row["tokens"] is None for row in stats["series"][1:-1])
    last = stats["series"][-1]
    assert last == {"requests": 103, "calls": 101, "failed": 1, "tokens": None,
                    "images": 101, "videoSeconds": 227.25, "audioSeconds": 50.5, "characters": 303}
    assert {row["model"] for row in stats["models"]} == {"glm-5.2", "deepseek-v4-pro"}
    model = c.get(USAGE, params=dict(params, model="deepseek-v4-pro", limit=1)).json()["statistics"]
    assert model["models"] == [{"model": "deepseek-v4-pro", **last}]
    assert model["series"][0]["requests"] == 0
    wide = c.get(USAGE, params=dict(params, endDate="9999-12-31")).json()["statistics"]
    assert len(wide["series"]) <= 31 and sum(row["requests"] for row in wide["series"]) == 104


def test_daily_monthly_totals_share_beijing_boundaries_video_history_and_key_grants(client):
    c = client
    second, _ = create_key(c, name="second")
    foreign, _ = create_key(c, name="private")
    invite(c, grant(c.film, second))
    activate(c)
    for uid in ("before", "start", "next", "failed", "foreign"):
        _insert_relay_usage(c.app, foreign if uid == "foreign" else c.film, usage_id=uid, input_tokens=1, output_tokens=2)
    with c.app.state.database.connect() as db:
        db.execute("UPDATE inference_usage SET created_at='2024-01-31 16:00:00'")
        db.execute("UPDATE inference_usage SET created_at='2024-01-31 15:59:59' WHERE id='before'")
        db.execute("UPDATE inference_usage SET created_at='2024-02-29 16:00:00' WHERE id='next'")
        db.execute("UPDATE inference_usage SET status='failed' WHERE id='failed'")
        for key, task, status in [(second, "ok", "success"), (second, "bad", "failed"), (foreign, "hidden", "succeeded")]:
            db.execute("""INSERT INTO video_tasks(api_key_id,project_name,task_id,record_json,status,created_at)
                          VALUES (?,'drama_prod',?,'{}',?,0)""", (key, task, status))
            db.execute("""INSERT INTO video_usage(api_key_id,project_name,task_id,total_tokens,created_at)
                          VALUES (?,'drama_prod',?,20,'2024-02-29 15:59:59')""", (key, task))
    params = {"projectName": "drama_prod", "month": "2024-02"}
    report = c.get(DETAIL, params=params).json()
    days = report["dailyUsage"]
    assert len(days) == 29 and days[0]["tokens"] == 3 and days[-1]["tokens"] == 20
    assert all(day["calls"] == 0 and day["tokens"] is None for day in days[1:-1])
    assert sum(day["calls"] for day in days) == sum(row["calls"] for row in report["usage"]) == 2
    overview = c.get(OVERVIEW, params={"month": "2024-02"}).json()["projects"][0]
    assert overview["usage"] == report["usage"] and "dailyUsage" not in overview
    selected = c.get(DETAIL, params=dict(params, keyId=second, before=1)).json()
    assert selected["dailyUsage"][0]["calls"] == 0 and selected["dailyUsage"][-1]["tokens"] == 20
    assert selected["usage"][0]["model"] == "视频"
    assert c.get(DETAIL, params=dict(params, keyId=foreign)).status_code == 404


def test_whole_project_billing_and_downgrade_on_unapproved_key(client):
    c = client
    url = invite(c, grant(c.film, full=True), grant(c.ads, name="ads", full=True))
    activate(c)
    month = current_month()
    past = previous_month(month)
    with c.app.state.database.connect() as db:
        db.execute("INSERT INTO project_quotas(project_name,enabled,write_qpm) VALUES ('ads',1,20)")
        db.execute("INSERT INTO project_billing_terms(id,project_name,effective_month,enabled,updated_by) "
                   "VALUES ('terms','ads',?,1,'admin')", (month,))
        for i, (project, status, period, value) in enumerate([
            ("ads", "draft", month, 0), ("drama_prod", "draft", month, 98765),
            ("ads", "paid", past, 4000000), ("drama_prod", "confirmed", past, 2000001),
            ("ads", "draft", previous_month(past), 9999999),
        ]):
            db.execute("""INSERT INTO billing_statements(id,statement_number,project_name,billing_month,status,
                total_micros,payment_reference,payment_note) VALUES (?,?,?,?,?,?,'hidden-reference','hidden-note')""",
                       (str(i), str(i), project, period, status, value))
    assert c.get(DETAIL, params={"projectName": "ads"}).json()["quota"]["writeQpm"] == 20
    assert c.get(OVERVIEW).json()["billing"]["totalYuan"] == "0.000000"
    assert c.get(OVERVIEW, params={"month": previous_month(past)}).json()["billing"]["totalYuan"] is None
    response = c.get(OVERVIEW, params={"month": past})
    assert "hidden" not in response.text
    assert response.json()["billing"] == {
        "count": 2, "totalYuan": "6.000001", "paidYuan": "4.000000", "unpaidYuan": "2.000001", "pendingCount": 0,
    }
    path = f"/api/customer/bill-details?projectName=drama_prod&month={past}"
    assert c.get(path.replace(past, month)).status_code == 404
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_keys SET name='=unsafe' WHERE id=?", (c.film,))
        db.executemany("""INSERT INTO billing_usage_items(id,source_type,source_id,api_key_id,project_name,
            model_alias,usage_month,billing_month,occurred_at,status,statement_id,net_amount_micros,late_from_month)
            VALUES (?,'legacy_video',?,?,'drama_prod','demo',?,?,'2026-01-01 16:00:00','rated','3',?,?)""",
            [(str(i), c.film + ':task-' + str(i), c.film, past, past, 100000, past if i == 0 else None)
             for i in range(26)])
        db.execute("""INSERT INTO billing_adjustments(id,statement_id,amount_micros,reason,created_by)
                      VALUES ('manual','3',-599999,'hidden','admin')""")
    details = c.get(path).json()
    assert details["count"] == 27 and details["totalYuan"] == "2.000001"
    assert len(c.get(path + "&page=2").json()["items"]) == 2
    exported = c.get(path + "&format=csv&model=demo")
    assert len(exported.text.splitlines()) == 27 and "'=unsafe" in exported.text
    assert "hidden" not in exported.text
    new, _ = create_key(c, name="unseen")
    assert c.get(path + "&format=csv").status_code == 403
    after = c.get(OVERVIEW, params={"month": past}).json()
    assert after["billing"]["totalYuan"] == "4.000000"
    assert c.get(DETAIL, params={"projectName": "drama_prod", "keyId": new}).status_code == 404
    invalid = change(grant(c.film, full=True), revision=1)
    assert c.put(url, headers=ADMIN_HEADERS, json=invalid).status_code == 409
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_keys SET customer_ref='C-22' WHERE id=?", (new,))
    mixed = change(grant(c.film, new, full=True), revision=1)
    assert c.put(url, headers=ADMIN_HEADERS, json=mixed).status_code == 409
    assert c.get(OVERVIEW).status_code == 200


def retire_with_usage(c, key_id):
    _insert_relay_usage(c.app, key_id)
    body = {"keyId": key_id}
    assert c.put("/api/internal/apikey/disable", headers=ADMIN_HEADERS, json=body).status_code == 200
    assert c.request("DELETE", "/api/internal/apikey/delete", headers=ADMIN_HEADERS, json=body).status_code == 200


def test_deleted_key_is_never_an_enterprise_option_or_a_new_grant(client):
    c = client
    url = invite(c, grant(c.ads, name="ads"))
    retire_with_usage(c, c.film)
    data = c.get(ADMIN, headers=ADMIN_HEADERS).json()
    assert [p["name"] for p in data["projects"]] == ["ads"]
    stale = change(grant(c.film), email="another@example.test")
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=stale).status_code == 409
    assert c.put(url, headers=ADMIN_HEADERS, json=change(grant(), revision=1)).status_code == 422
    for invalid in (grant(c.film), {**grant(), "historyCount": 1}):
        result = c.put(url, headers=ADMIN_HEADERS, json=change(invalid, revision=1))
        assert result.status_code == 409 and result.json()["error"]["code"] == "enterprise_grant_invalid"
    assert c.get(ADMIN, headers=ADMIN_HEADERS).json()["enterprises"] == data["enterprises"]
    replacement, _ = create_key(c, name="replacement")
    assert c.app.state.database.disable_api_key(replacement)
    project = next(p for p in c.get(ADMIN, headers=ADMIN_HEADERS).json()["projects"] if p["name"] == "drama_prod")
    assert [k["id"] for k in project["keys"]] == [replacement]
    assert project["historyCount"] == 1
    exclusive = change(grant(replacement, full=True), email="another@example.test")
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=exclusive).status_code == 409
    invite(c, grant(replacement), email="another@example.test")


def test_deleted_key_history_stays_with_original_enterprise_until_revoked(client):
    c = client
    url = invite(c, grant(c.film, full=True))
    retire_with_usage(c, c.film)
    data = c.get(ADMIN, headers=ADMIN_HEADERS)
    assert c.film not in data.text
    history = {**grant(full=True), "historyCount": 1}
    assert data.json()["enterprises"][0]["projects"] == [{**history, "billingAvailable": True}]
    stale = change(grant(c.film), revision=1)
    assert c.put(url, headers=ADMIN_HEADERS, json=stale).status_code == 409
    assert c.put(url, headers=ADMIN_HEADERS, json=change(history, revision=1)).status_code == 200
    activate(c)
    detail = c.get(DETAIL, params={"projectName": "drama_prod", "keyId": c.film}).json()
    assert detail["fullProject"] and detail["usage"][0]["tokens"] == 750000
    replacement, _ = create_key(c, name="replacement")
    mixed = {**history, "keyIds": [replacement]}
    assert c.put(url, headers=ADMIN_HEADERS, json=change(mixed, revision=2)).status_code == 200
    assert c.get(ADMIN, headers=ADMIN_HEADERS).json()["enterprises"][0]["projects"] == [{**mixed, "billingAvailable": True}]
    assert c.put(url, headers=ADMIN_HEADERS, json=change(enabled=False, revision=3)).status_code == 200
    assert c.put(url, headers=ADMIN_HEADERS, json=change(history, revision=4)).status_code == 409
    with c.app.state.database.connect() as db:
        assert db.execute("SELECT api_key_id FROM inference_usage").fetchone()[0] == c.film


def test_mixed_customer_keys_allow_partial_grants_only(client):
    c = client
    second, _ = create_key(c, name="second")
    third, _ = create_key(c, name="unregistered")
    with c.app.state.database.connect() as db:
        db.executemany("UPDATE api_keys SET customer_ref=? WHERE id=?", [("C-01", c.film), ("C-02", second)])
    keys = [c.film, second, third]
    url = invite(c, grant(*keys))
    data = c.get(ADMIN, headers=ADMIN_HEADERS).json()
    project = next(p for p in data["projects"] if p["name"] == "drama_prod")
    assert {k["id"]: k["owner"] for k in project["keys"]} == dict.fromkeys(keys, url.split("/")[-1])
    result = c.put(url, headers=ADMIN_HEADERS, json=change(grant(*keys, full=True), revision=1))
    assert result.status_code == 409 and result.json()["error"]["code"] == "enterprise_not_exclusive"
    conflict = change(grant(second), email="another@example.test")
    assert c.post(ADMIN, headers=ADMIN_HEADERS, json=conflict).status_code == 409


def test_replacing_contact_revokes_old_login_and_recovery_link(client):
    c = client
    url = invite(c, grant(c.film))
    credentials, original = activate(c)
    assert c.post(AUTH + "/password-reset/request", json=credentials).status_code == 202
    reset = c.sent[-1]
    replacement = "new-contact@example.test"
    new = change(grant(c.film), email=replacement, revision=1)
    assert c.put(url, headers=ADMIN_HEADERS, json=new).status_code == 200
    assert c.sent[-1] is reset
    assert c.get(OVERVIEW).status_code == 401
    assert c.post(AUTH + "/login", json=credentials).status_code == 401
    assert c.post(AUTH + "/password-reset/complete", json={
        "token": reset.token, "newPassword": secrets.token_urlsafe(20),
    }).status_code == 400
    _, updated = activate(c, replacement)
    assert updated["id"] != original["id"] and updated["enterprise"] == original["enterprise"]
    assert c.get(OVERVIEW).json()["projects"][0]["name"] == "drama_prod"


def test_rotation_preserves_access_but_customer_assignment_invalidates_grant_and_editor(client):
    c = client
    companion, _ = create_key(c, name="second")
    project = grant(c.film, companion, full=True)
    url = invite(c, project)
    activate(c)
    path = "/api/internal/apikey/" + c.film
    rotated = c.post(path + "/rotate", headers=ADMIN_HEADERS, json={"revision": 0, "currentPassword": PASSWORD})
    assert rotated.status_code == 200
    detail = c.get(DETAIL, params={"projectName": "drama_prod"})
    assert detail.json()["fullProject"] and rotated.json()["secret"] not in detail.text
    assert rotated.json()["keyPrefix"] in {key["keyPrefix"] for key in detail.json()["keys"]}
    result = c.put(path + "/access", headers=ADMIN_HEADERS, json={
        "revision": 1, "customerRef": "C-22", "currentPassword": PASSWORD, "allowedIps": [], "expiresAt": None,
        "confirmUnrestricted": True,
    })
    assert result.status_code == 200
    assert c.get(DETAIL, params={"projectName": "drama_prod", "keyId": c.film}).status_code == 404
    item = c.get(OVERVIEW).json()["projects"][0]
    assert item["keyCount"] == 1 and not item["fullProject"]
    stale = c.put(url, headers=ADMIN_HEADERS, json=change(project, revision=1))
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "enterprise_revision_conflict"
    data = c.get(ADMIN, headers=ADMIN_HEADERS).json()["enterprises"][0]
    assert data["revision"] == 2 and not data["projects"][0]["fullProject"]
    assert data["projects"][0]["keyIds"] == [companion]


def test_old_charges_prevent_full_billing_but_expired_key_does_not_hide_project_models(client):
    c = client
    db = c.app.state.database
    with db.connect() as connection:
        connection.execute("""
            INSERT INTO billing_usage_items(id,source_type,source_id,api_key_id,project_name,model_alias,
                usage_month,billing_month,occurred_at,status)
            VALUES ('history','relay','event',?,'drama_prod','sample','2025-01','2025-01',CURRENT_TIMESTAMP,'rated')
        """, (c.ads,))
        connection.execute("UPDATE api_key_access SET operator_expiry=1 WHERE key_id=?", (c.film,))
    result = c.post(ADMIN, headers=ADMIN_HEADERS, json=change(grant(c.film, full=True)))
    assert result.status_code == 409 and result.json()["error"]["code"] == "enterprise_not_exclusive"
    invite(c, grant(c.film))
    activate(c)
    relay = c.app.state.provider_relay
    channel = relay.create_channel(project_name="drama_prod", name="example", provider="volcengine_ark",
                                   config={}, secret="mock-ark-credential", actor_id="owner")
    relay.set_model_channel_group("drama_prod", "glm-5.2", [{"channelId": channel["id"], "weight": 1}],
                                  True, 0, "admin")
    detail = c.get(DETAIL, params={"projectName": "drama_prod"}).json()
    assert [model["id"] for model in detail["models"]] == ["glm-5.2"]
    assert detail["keys"][0]["effectiveExpiresAt"] == "1970-01-01T00:00:01Z"
    assert db.disable_api_key(c.film)
    disabled = c.get(DETAIL, params={"projectName": "drama_prod", "keyId": c.film}).json()
    assert disabled["keys"][0]["status"] == "disabled"
    assert disabled["models"] == detail["models"]
    assert c.get(OVERVIEW).json()["billing"]["totalYuan"] is None


def test_enterprise_preflight_is_read_only_and_detects_missing_revocation_trigger(client):
    c = client
    invite(c, grant(c.film))
    settings = c.app.state.settings
    report = prepare(settings, False)
    assert report["enterpriseInvitations"] == 1 and report["enterpriseEmailLogin"]
    assert not report["personalWorkspace"] and EMAIL not in str(report)
    with c.app.state.database.connect() as db:
        db.execute("DROP TRIGGER revoke_reassigned_enterprise_key")
    with pytest.raises(ValueError, match="企业 Key 归属变更"):
        prepare(settings, False)
    c.app.state.database.initialize()
    assert prepare(settings, False)["enterpriseInvitations"] == 1


def test_legacy_key_is_not_automatically_granted_and_reinitialization_keeps_grants(tmp_path):
    path = tmp_path / "legacy.db"
    create_legacy_database(path)
    database = Database(path)
    database.initialize()
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM enterprise_workspaces").fetchone()[0] == 0
        db.execute("INSERT INTO enterprise_workspaces(id,name,email_normalized,enabled) VALUES ('org','org',?,1)", (EMAIL,))
        db.execute("INSERT INTO enterprise_projects VALUES ('org','legacy-project',1)")
        db.execute("INSERT INTO enterprise_key_grants VALUES ('legacy-key','org','legacy-project')")
    database.initialize()
    database.initialize()
    with database.connect() as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT key_id FROM enterprise_key_grants").fetchone()[0] == "legacy-key"


def test_next_day_calls_at_beijing_month_boundary(client, monkeypatch):
    import asyncio
    from datetime import datetime, timedelta
    from app.billing import month_bounds_utc

    c = client
    invite(c, grant(c.film, full=True))
    activate(c)
    month = current_month()
    _put_text_rate(c, month, "1.20", "4.00")
    assert _enable_project(c, month, 8000).status_code == 200
    midnight = datetime.fromisoformat(month_bounds_utc(month)[1])
    for offset in (-1, 0):
        usage_id = f"boundary-{offset}"
        _insert_relay_usage(c.app, c.film, usage_id=usage_id)
        with c.app.state.database.connect() as db:
            db.execute("UPDATE inference_usage SET created_at=? WHERE id=?",
                       (str(midnight + timedelta(seconds=offset)), usage_id))
    monkeypatch.setattr("app.enterprise.current_month", lambda: next_month(month))
    monkeypatch.setattr("app.billing.current_month", lambda: next_month(month))
    asyncio.run(c.app.state.billing.reconcile())
    overview = c.get(OVERVIEW, params={"month": month}).json()
    assert overview["projects"][0]["statement"]["status"] == "estimated"
    assert overview["billing"]["unpaidYuan"] == "0.000000"
    params = {"month": month, "projectName": "drama_prod", "startDate": str(midnight.date()),
              "endDate": str(midnight.date())}
    path = "/api/customer/bill-details"
    result = c.get(path, params=params).json()
    assert result["count"] == 1 and result["totalYuan"] == "1.280000"
    assert result["items"][0]["occurred"].endswith("23:59:59")
    assert len(result["items"][0]["breakdown"]) == 2
    assert any("0.480000" in detail for detail in result["items"][0]["breakdown"])
    assert "1.280000" in c.get(path, params={**params, "format": "csv"}).text


@pytest.fixture
def enterprise_guide(client):
    path = client.app.state.database.path.parent / "enterprise-guides" / "access.md"
    path.parent.mkdir()
    path.write_text("测试企业专属资料", encoding="utf-8")
    return path


def test_enterprise_video_access(client, enterprise_guide):
    import time
    import httpx
    c = client
    key, secret = create_key(c, name="restricted")
    _, other = create_key(c, name="unassigned")
    bearer = {"Authorization": "Bearer " + secret}
    path = "/api/v3/contents/generations/tasks"
    access = "/api/customer/enterprise/access"
    project = "?projectName=drama_prod"
    admin = ADMIN + "/access"
    invite(c, grant(key))
    activate(c)
    csrf = {"Origin": c.app.state.settings.toc_public_base_url, "X-CSRF-Token": c.cookies["toc_csrf"]}
    studio = {**csrf, "X-Studio-Key-Id": key}
    relay = c.app.state.provider_relay
    alias = "doubao-seedance-2.5"
    channel = relay.create_channel(project_name="drama_prod", name="example", provider="volcengine_ark",
                                   config={}, secret="mock-ark-credential", actor_id="owner")
    for model in (alias, "glm-5.2"):
        relay.set_model_channel_group("drama_prod", model, [{"channelId": channel["id"], "weight": 1}],
                                      True, 0, "admin")
    calls = []
    def upstream(request):
        calls.append(request.method)
        return httpx.Response(200, json={"id": "upstream-job", "status": "queued"})

    relay.transport = httpx.MockTransport(upstream)
    body = {"model": alias, "safety_identifier": "artist_one", "content": [{"type": "text", "text": "paper boat"}]}
    assert alias not in c.get(DETAIL + project).text
    assert alias not in c.get("/v1/pricing", headers=bearer).text
    assert c.get(access + "/guide" + project).status_code == 403
    assert c.get("/v1/models", headers=bearer).json()["data"][0]["id"] == "glm-5.2"
    assert c.post(path, headers=bearer, json={}).status_code == 403
    assert c.post("/api/customer/studio" + path, headers=studio, json={}).status_code == 403
    assert c.get(path + "/task", headers=bearer).status_code == 403
    assert c.delete(path + "/task", headers=bearer).status_code == 403
    payload = dict(projectName="drama_prod", registration="9"*18, contact="负责人", phone="123456789",
                   purpose="企业内部演示", commitment=c.get(access + project).json()["commitment"])
    assert c.post(access, json=payload).status_code == 403
    assert c.post(access, headers=csrf, json={**payload, "projectName": "ads"}).status_code == 403
    assert c.post(access, headers=csrf, json={**payload, "commitment": ""}).status_code == 422
    rid = c.post(access, headers=csrf, json=payload).json()["id"]
    assert c.post(access, headers=csrf, json=payload).status_code == 409
    assert c.get(admin, headers=ADMIN_HEADERS).json()["items"][0]["id"] == rid
    review = admin + "/" + rid
    decision = dict(currentPassword=PASSWORD, decision="approved", expires=int(time.time())+3600)
    assert c.post(review, headers=ADMIN_HEADERS, json=decision).status_code == 422
    decision.update(confirmed=True, permission="test-reference")
    assert c.post(review, headers=ADMIN_HEADERS, json=decision).status_code == 200
    assert c.post(review, headers=ADMIN_HEADERS, json=decision).status_code == 409
    assert c.get("/api/auth/me", headers=bearer).json()["videoAccess"]
    listed = c.get("/v1/models", headers=bearer)
    assert listed.headers["cache-control"] == "no-store"
    assert next(m for m in listed.json()["data"] if m["id"] == alias)["capabilities"]["supportsUserIdentifier"]
    assert alias not in c.get("/v1/models", headers={"Authorization": "Bearer " + other}).text
    assert alias not in c.get("/api/public/models").text
    assert c.get(access + "/guide?projectName=ads").status_code == 404
    with c.app.state.database.connect() as db:
        db.execute("INSERT INTO api_key_access(key_id,operator_expiry) VALUES (?,1) "
                   "ON CONFLICT(key_id) DO UPDATE SET operator_expiry=1", (key,))
    assert not c.get(access + project).json()["enabled"]
    assert c.get(access + "/guide" + project).status_code == 403
    with c.app.state.database.connect() as db:
        db.execute("UPDATE api_key_access SET operator_expiry=NULL WHERE key_id=?", (key,))
    assert alias in c.get("/v1/pricing", headers=bearer).text
    assert alias in c.get(DETAIL + project).text
    assert calls == []
    created = c.post(path, headers={**bearer, "Idempotency-Key": "one"}, json=body)
    assert created.status_code == 200, created.text
    assert calls == ["POST"]
    assert c.post(path, headers={"Authorization": "Bearer " + other}, json={}).status_code == 403
    assert c.post(path, headers=bearer, json={}).status_code == 422
    assert c.post("/api/customer/studio" + path, headers=studio, json={}).status_code == 422
    assert c.get(access + "/guide" + project).json() == {"guide": "测试企业专属资料"}
    for content in (None, b"  ", b"\xfe\xff"):
        if content is None:
            enterprise_guide.unlink()
        else:
            enterprise_guide.write_bytes(content)
        missing = c.get(access + "/guide" + project)
        assert missing.status_code == 503 and missing.json()["error"]["code"] == "guide_unavailable"
        assert "access.md" not in missing.text
    with c.app.state.database.connect() as db:
        db.execute("UPDATE enterprise_video_requests SET expires=1")
    assert c.post(path, headers=bearer, json={}).status_code == 403
    with c.app.state.database.connect() as db:
        db.execute("UPDATE enterprise_video_requests SET expires=?", (decision["expires"],))
    assert c.post(review, headers=ADMIN_HEADERS, json=dict(currentPassword=PASSWORD, decision="revoked")).is_success
    assert c.get(access + "/guide" + project).status_code == 403
    assert c.get(path + "/" + created.json()["id"], headers=bearer).status_code == 403
    assert calls == ["POST"]


def test_video_review_security_and_owner_change(client, enterprise_guide):
    import time

    c = client
    key, token = create_key(c, name="owner-bound")
    url = invite(c, grant(key))
    activate(c)
    access = "/api/customer/enterprise/access"
    query = "?projectName=drama_prod"
    csrf = {"Origin": c.app.state.settings.toc_public_base_url, "X-CSRF-Token": c.cookies["toc_csrf"]}
    payload = dict(projectName="drama_prod", registration="9" * 18, contact="负责人", phone="123456789",
                   purpose="企业内部演示", commitment=c.get(access + query).json()["commitment"])

    def apply():
        return ADMIN + "/access/" + c.post(access, headers=csrf, json=payload).json()["id"]

    review = apply()
    decision = dict(currentPassword=PASSWORD, decision="approved", confirmed=True, permission="ref",
                    expires=int(time.time()) + 3600)
    assert c.post(review, json=decision).status_code in (401, 403)
    failure = c.post(review, headers=ADMIN_HEADERS, json=dict(decision, currentPassword="invalid"))
    assert failure.status_code == 401 and failure.json()["error"]["code"] == "admin_reauthentication_failed"
    assert c.post(review, headers=ADMIN_HEADERS, json=dict(decision, expires=1)).status_code == 422
    assert c.post(review, headers=ADMIN_HEADERS, json=dict(decision, confirmed=False)).status_code == 422
    assert c.post(review, headers=ADMIN_HEADERS, json=dict(decision, decision="rejected")).is_success
    assert c.get(access + query).json()["status"] == "rejected"
    review = apply()
    assert c.post(review, headers=ADMIN_HEADERS, json=decision).is_success
    auth = {"Authorization": "Bearer " + token}
    assert c.get("/api/auth/me", headers=auth).json()["videoAccess"]
    assert c.get(access + "/guide" + query).headers["cache-control"] == "no-store"
    assert c.put(url, headers=ADMIN_HEADERS, json=change(grant(key), email="new@example.test", revision=1)).is_success
    assert "videoAccess" not in c.get("/api/auth/me", headers=auth).json()
    assert c.get(access + "/guide" + query).status_code == 401
    assert c.get(ADMIN + "/access", headers=ADMIN_HEADERS).json()["items"][0]["status"] == "revoked"


def test_existing_enterprise_upgrade_needs_explicit_review_and_preserves_approval(client, enterprise_guide):
    import time

    c = client
    invite(c, grant(c.film))
    activate(c)
    status = "/api/customer/enterprise/access?projectName=drama_prod"
    guide = status.replace("access?", "access/guide?")
    database = c.app.state.database
    with database.connect() as db:
        db.execute("DROP TABLE enterprise_video_requests")
    for _ in range(2):
        database.initialize()
    assert c.get(status).json()["status"] is None
    assert c.get(guide).status_code == 403
    csrf = {"Origin": c.app.state.settings.toc_public_base_url, "X-CSRF-Token": c.cookies["toc_csrf"]}
    request = c.post(status.split("?")[0], headers=csrf, json={
        "projectName": "drama_prod", "registration": "9" * 18, "phone": "123456789",
        "contact": "负责人", "purpose": "仅企业内部制作素材", "commitment": c.get(status).json()["commitment"],
    })
    review = ADMIN + "/access/" + request.json()["id"]
    assert c.post(review, headers=ADMIN_HEADERS, json={
        "currentPassword": PASSWORD, "decision": "approved", "confirmed": True, "permission": "proof",
        "expires": int(time.time()) + 3600,
    }).is_success
    for _ in range(2):
        database.initialize()
    assert c.get(status).json()["enabled"]
    assert c.get(guide).is_success


def test_owner_manages_project_members(client):
    c = client
    members = "/api/customer/enterprise/members"
    member = {"email": "member@example.test", "projectNames": ["drama_prod"]}
    extra, _ = create_key(c, name="second")
    payload = change(grant(c.film, extra, full=True), grant(c.ads, name="ads", full=True))
    url = invite(c, *payload["projects"])
    owner, _ = activate(c)

    def headers():
        return {"Origin": c.app.state.settings.toc_public_base_url, "X-CSRF-Token": c.cookies["toc_csrf"]}

    body = dict(member, revision=1, currentPassword=owner["password"])
    assert c.get(members).json() == {"revision": 1, "members": []}
    assert c.put(members, json=body).status_code == 403
    assert c.put(members, headers=headers(), json=dict(body, currentPassword="invalid")).status_code == 403
    for invalid in (dict(body, email=EMAIL.upper()), dict(body, projectNames=["unknown"])):
        assert c.put(members, headers=headers(), json=invalid).status_code == 409
    result = c.put(members, headers=headers(), json=body)
    assert result.status_code == 200, result.text
    assert result.json()["members"] == [member]
    assert c.put(members, headers=headers(), json=body).status_code == 409
    credentials, account = activate(c, member["email"])
    assert account["enterprise"]["isMember"] and not account["personalWorkspaceReady"]
    assert c.get(AUTH + "/session").json()["account"] == account
    past = previous_month(current_month())
    _insert_relay_usage(c.app, c.film, input_tokens=33, output_tokens=7)
    with c.app.state.database.connect() as db:
        db.executemany("""INSERT INTO billing_statements(id,statement_number,project_name,billing_month,status,
            total_micros) VALUES (?,?,?,?,'confirmed',?)""",
            [("one", "one", "drama_prod", past, 1000000), ("two", "two", "ads", past, 2000000)])
    summary = c.get(OVERVIEW, params={"month": past}).json()
    assert [p["name"] for p in summary["projects"]] == ["drama_prod"]
    assert summary["billing"]["totalYuan"] == "1.000000"
    bill = "/api/customer/bill-details?month=" + past
    assert c.get(bill + "&projectName=drama_prod").status_code == 200
    assert c.get(bill).status_code == 403
    assert c.get(bill + "&projectName=ads").status_code == 404
    batch = {"month": past, "projectName": ["drama_prod"], "format": "zip", "reference": ["r1", "r2"]}
    assert c.post("/api/customer/bill-details", json=batch).status_code == 403
    assert c.post("/api/customer/bill-details", headers=headers(), json=batch).status_code == 200
    assert c.post("/api/customer/bill-details", headers=headers(), json=dict(batch, projectName=[])).status_code == 403
    for fmt in ("json", "preview", "csv", "zip"):
        denied = dict(batch, projectName=["drama_prod", "ads"], format=fmt)
        assert c.post("/api/customer/bill-details", headers=headers(), json=denied).status_code == 404
        assert c.get("/api/customer/bill-details", params=denied).status_code == 404
    detail = c.get(DETAIL + "?projectName=drama_prod").json()
    assert detail["usage"][0]["tokens"] == 40 and len(detail["keys"]) == 2
    for path in (DETAIL, USAGE):
        assert c.get(path + "?projectName=ads").status_code == 404
        assert c.get(path + "?projectName=drama_prod&keyId=" + c.ads).status_code == 404
    access = "/api/customer/enterprise/access"
    assert c.get(access + "?projectName=drama_prod").json()["owner"] is False
    assert c.get(access + "?projectName=ads").status_code == 404
    assert c.post(access, headers=headers()).status_code == 403
    studio = "/api/customer/studio"
    assert {k["id"] for k in c.get(studio + "/keys").json()["keys"]} == {c.film, extra}
    for key, status in [(extra, 200), (c.ads, 404)]:
        assert c.get(studio + "/api/auth/me", headers={**headers(), "X-Studio-Key-Id": key}).status_code == status
    for path in ("keys", "key-requests", "key-requests/example/claim", "enterprise/members"):
        for method in (c.get, c.post, c.put):
            denied = method("/api/customer/" + path, headers=headers())
            assert denied.status_code == 403 and denied.json()["error"]["code"] == "enterprise_member_limited"
    # Rebuilding enterprise grants must preserve unchanged assignments but revoke live sessions.
    assert c.put(url, headers=ADMIN_HEADERS, json=dict(payload, revision=2)).status_code == 200
    assert c.get(OVERVIEW).status_code == 401
    assert c.post(AUTH + "/login", json=credentials).status_code == 200
    assert len(c.get(OVERVIEW).json()["projects"]) == 1
    old = c.cookies["toc_session"]
    assert c.post(AUTH + "/login", json=owner).status_code == 200
    assert c.put(members, headers=headers(), json=dict(body, revision=3, projectNames=[])).status_code == 200
    assert c.get(members).json()["members"] == []
    assert c.get(OVERVIEW, headers={"Cookie": "toc_session=" + old}).status_code == 401
    assert c.post(AUTH + "/login", json=credentials).status_code == 401
    assert c.put(members, headers=headers(), json=dict(body, revision=4, projectNames=["ads"])).status_code == 200
    assert c.post(AUTH + "/login", json=credentials).status_code == 200
    assert [p["name"] for p in c.get(OVERVIEW).json()["projects"]] == ["ads"]
    assert c.get(DETAIL + "?projectName=drama_prod").status_code == 404
