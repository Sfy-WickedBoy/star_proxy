import json
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import partial
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.credential_checks import verify_deployment_keys
from app.database import Database
from app.errors import ApiError
from app.model_rate_limit import RateLimiter
from app.project_credentials import ProjectCredentials
from app.volcengine import VolcengineClient
from conftest import build_settings
from test_admin_auth import login
from test_project_credentials import ACTOR, Cloud, active, pair
from test_toc_admin import CURRENT_PASSWORD, next_totp, setup_super_admin


BASE = "/api/internal/onboarding"
GET_PROJECT = VolcengineClient.get_project
PROJECT = "Film-A"
ORDER = {
    "projectName": PROJECT, "credentialRef": "film-account", "volcengineUsername": "studio",
    "customerName": "影视客户", "customerRef": "C-101", "keyName": "后端服务",
    "models": ["glm-5.2", "doubao-seedream-4.0"], "qps": 3,
    "quotas": {"readQpm": 60, "maxConcurrency": 2, "totalAssets": 800},
    "access": {"mode": "pending"}, "expiresAt": "2099-01-01T00:00:00Z",
}
IPS = {"mode": "allowlist", "allowedIps": ["203.0.113.0/24", "2001:db8::1"]}
AUTH = {"currentPassword": CURRENT_PASSWORD}
ISSUE = {**AUTH, "access": IPS}


class Center:
    def __init__(self, client):
        self.owner = client
        self.state = client.app.state
        self.db = self.state.database
        self.state.volcengine.get_project = GET_PROJECT.__get__(self.state.volcengine)
        self.state.volcengine.transport = httpx.MockTransport(self.upstream)
        self.iam_result = PROJECT
        self.calls = []
        self.account = self.state.settings.onboarding_account("film-account", PROJECT)
        identity = setup_super_admin(client)
        self.secret = identity["secret"]
        client.headers["X-CSRF-Token"] = identity["csrfToken"]
        new = client.post("/api/internal/admin/users", json={
            "username": "worker", "displayName": "业务管理员", **AUTH,
        }).json()
        self.worker = TestClient(client.app)
        initial = login(self.worker, "worker", new["initialPassword"])
        self.worker.post(
            "/api/internal/auth/change-password", headers={"X-CSRF-Token": initial["csrfToken"]},
            json={"currentPassword": new["initialPassword"], "newPassword": CURRENT_PASSWORD},
        )
        self.worker.headers["X-CSRF-Token"] = login(self.worker, "worker", CURRENT_PASSWORD)["csrfToken"]

    def upstream(self, request):
        assert f"Credential={self.account['access_key_id']}/" in request.headers["authorization"]
        self.calls.append(request.url.params["Action"])
        if request.method == "GET":
            assert request.url.params["ProjectName"] == PROJECT
            if not self.iam_result:
                return httpx.Response(404, json={})
            return httpx.Response(200, json={"Result": {"ProjectName": self.iam_result}})
        assert json.loads(request.content)["ProjectName"] == PROJECT
        return httpx.Response(200, json={"Result": {"Items": []}})

    def auth(self):
        return {**AUTH, "totpCode": next_totp(self.owner, self.secret)}

    def submit(self, **changes):
        response = self.owner.post(BASE, json={**ORDER, **changes})
        assert response.status_code == 201, response.text
        return BASE + "/" + response.json()["order"]["id"]

    def prepare(self, **changes):
        url = self.submit(**changes)
        assert self.worker.post(url + "/project").status_code == 200
        assert self.owner.post(url + "/channel", json=self.auth()).status_code == 200
        return url


@pytest.fixture
def center(tmp_path, client_factory):
    accounts = {"film-account": {
        "project_name": PROJECT, "access_key_id": secrets.token_hex(), "secret_access_key": secrets.token_hex(),
        "ark_api_key": secrets.token_hex(),
    }}
    with client_factory(tmp_path / "center.db", volcengine_onboarding_accounts_json=json.dumps(accounts),
                        trusted_proxy_cidrs="10.1.2.3") as client:
        fixture = Center(client)
        yield fixture
        fixture.worker.close()


@pytest.mark.parametrize("versions", [("1017",), ("1214",), ("1017", "1214")])
def test_flash_releases_are_separately_issued_routed_and_metered(center, versions):
    base = "deepseek-v4.1-flash"
    aliases = [f"{base}-{version}" for version in versions]
    models = {row["model"]: row for row in center.owner.get(BASE).json()["models"]}
    assert models[base]["compatibilityOnly"] is True and "releaseDate" not in models[base]
    for version, date in (("1017", "2026-10-17"), ("1214", "2026-12-14")):
        row = models[f"{base}-{version}"]
        assert row["releaseDate"] == date and version in row["displayName"]
        assert (row["defaultQps"], row["maxQps"]) == (10, 200)
    parsed = center.owner.post(BASE + "/parse-txt", content=("models: " + ", ".join(aliases)).encode(),
                               headers={"content-type": "application/octet-stream"})
    assert parsed.json()["spec"]["models"] == aliases
    url = center.prepare(models=aliases, qps=1)
    issued = center.worker.post(url + "/issue", json=ISSUE)
    assert issued.is_success, issued.status_code
    order = issued.json()["order"]
    assert order["spec"]["models"] == aliases
    for alias in aliases:
        assert center.state.model_rate.settings.override(order["keyId"], alias, "inference") == 1

    upstream = []

    def handler(request):
        model = json.loads(request.content)["model"]
        upstream.append(model)
        return httpx.Response(200, json={"id": "mock", "model": model, "choices": [],
                                         "usage": {"prompt_tokens": 8, "completion_tokens": 1, "total_tokens": 9}})

    center.state.provider_relay.transport = httpx.MockTransport(handler)
    center.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
    with closing(TestClient(center.owner.app, client=("10.1.2.3", 8000))) as customer:
        headers = {"Authorization": "Bearer " + issued.json()["secret"], "X-Real-IP": "203.0.113.2"}
        visible = customer.get("/v1/models", headers=headers).json()["data"]
        assert {model["id"] for model in visible} == set(aliases)
        for alias in (base, base + "-1017", base + "-1214", "deepseek-v4-1-flash-261214"):
            response = customer.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user",
                "model": alias, "messages": [{"role": "user", "content": "hi"}],
            })
            if alias in aliases:
                assert response.status_code == 200 and response.json()["model"] == alias
                limited = customer.post("/v1/responses", headers=headers, json={"safety_identifier": "test-user", "model": alias, "input": "hi"})
                assert limited.status_code == 429 and limited.json()["error"]["code"] == "model_rate_limited"
            else:
                assert response.status_code == 403 and response.json()["error"]["code"] == "model_not_allowed"
    assert upstream == [f"deepseek-v4-1-flash-26{version}" for version in versions]
    with center.db.connect() as connection:
        usage = connection.execute(
            "SELECT model_alias,total_tokens FROM inference_usage WHERE status='succeeded' ORDER BY model_alias"
        )
        assert [tuple(row) for row in usage] == [(alias, 9) for alias in aliases]


def test_new_seedance_models_can_be_selected_and_issued_with_video_limits(mock_video_grant, center):
    aliases = ["doubao-seedance-2.6", "doubao-seedance-2.6-flash", "doubao-seedance-2.5-flash"]
    models = {row["model"]: row for row in center.owner.get(BASE).json()["models"]}
    for alias in aliases:
        assert models[alias]["modality"] == "video"
        assert (models[alias]["defaultQps"], models[alias]["maxQps"]) == (1, 10)
    assert "dreamina-seedance-2.5" not in models
    parsed = center.owner.post(BASE + "/parse-txt", content=("models: " + ", ".join(aliases)).encode(),
                               headers={"content-type": "application/octet-stream"})
    assert parsed.json()["spec"]["models"] == aliases
    invalid = center.owner.post(BASE + "/preview", json={**ORDER, "models": aliases, "qps": 11})
    assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "onboarding_qps_invalid"
    url = center.prepare(models=aliases, qps=10)
    issued = center.worker.post(url + "/issue", json=ISSUE)
    assert issued.is_success, issued.status_code
    for alias in aliases:
        assert center.state.model_rate.settings.override(issued.json()["order"]["keyId"], alias, "inference") == 10
    with center.db.connect() as connection:
        assert {row[0] for row in connection.execute(
            "SELECT model_alias FROM project_model_bindings WHERE project_name=? AND enabled=1", (PROJECT,)
        )} == set(aliases)
    center.state.provider_relay.transport = httpx.MockTransport(lambda _: pytest.fail("unexpected upstream"))
    with closing(TestClient(center.owner.app, client=("10.1.2.3", 8000))) as customer:
        headers = {"Authorization": "Bearer " + issued.json()["secret"], "X-Real-IP": "203.0.113.2"}
        visible = customer.get("/v1/models", headers=headers).json()["data"]
        assert {row["id"] for row in visible} == set(aliases)
        denied = customer.post("/api/v3/contents/generations/tasks", headers=headers, json={
            "model": "doubao-seedance-2.5", "safety_identifier": "mock-artist",
            "content": [{"type": "text", "text": "A paper boat."}],
        })
        assert denied.status_code == 403 and denied.json()["error"]["code"] == "model_not_allowed"


def test_full_flow_secret_redaction_real_policy_and_dedicated_ak(center, caplog):
    owner, worker = center.owner, center.worker
    listing = owner.get(BASE).json()
    assert listing["references"] == [{"ref": "film-account", "projectName": PROJECT}] and not listing["orders"]
    assert "glm-5.2" in [item["model"] for item in listing["models"]]
    assert owner.post(BASE + "/preview", json=ORDER).json()["spec"]["access"]["mode"] == "pending"
    assert not center.db.list_projects() and not owner.get(BASE).json()["orders"]
    url = center.prepare()
    center.db.initialize()
    center.db.initialize()
    assert worker.post(url + "/issue", json=AUTH).json()["error"]["code"] == "onboarding_ip_pending"
    assert not center.db.list_api_keys()
    result = worker.post(url + "/issue", json=ISSUE)
    assert result.status_code == 200 and result.headers["Cache-Control"] == "no-store"
    key, order = result.json()["secret"], result.json()["order"]
    assert key.startswith("vap_live_") and order["stage"] == "complete"
    assert order["spec"]["access"] == IPS
    assert worker.post(url + "/issue", json=ISSUE).status_code == 409
    assert owner.post(BASE, json=ORDER).status_code == 409
    audit = owner.get("/api/internal/admin/audits?keysOnly=true").json()["audits"][0]
    assert audit["targetId"] == order["keyId"] and json.loads(audit["afterJson"])["onboardingId"] == order["id"]
    assert center.calls == ["GetProject"] * 3
    assert [key["projectFixed"] for key in center.db.list_api_keys()] == [True]
    assert center.state.quota.project_quota(PROJECT)["totalAssets"] == 800
    for alias in ORDER["models"]:
        assert center.state.model_rate.settings.override(order["keyId"], alias, "inference") == 3
    key_headers = {"Authorization": "Bearer " + key}
    assert owner.get("/v1/models", headers=key_headers).json()["error"]["code"] == "api_key_ip_denied"
    with closing(TestClient(owner.app, client=("10.1.2.3", 8000))) as trusted:
        headers = {**key_headers, "X-Real-IP": "203.0.113.2"}
        me = trusted.get("/api/auth/me", headers=headers)
        assert me.status_code == 200 and "arkVideoSafetyRequired" not in me.json()
        assert "videoAccess" not in me.json()
        assert trusted.get("/api/asset-group/list", headers=headers).status_code == 200
        assert set(item["id"] for item in trusted.get("/v1/models", headers=headers).json()["data"]) == set(ORDER["models"])
        another = worker.post("/api/internal/apikey/create", json={**AUTH, "projectName": PROJECT, "name": "another",
                                                               "allowedIps": ["198.51.100.1"]})
        other_headers = {"Authorization": "Bearer " + another.json()["secret"], "X-Real-IP": "198.51.100.1"}
        assert trusted.get("/v1/models", headers=other_headers).json() == trusted.get("/v1/models", headers=headers).json()
        assert trusted.get("/v1/models", headers={**other_headers, "X-Real-IP": "203.0.113.2"}).status_code == 403
        assert trusted.get("/v1/models", headers={**headers, "X-Real-IP": "198.51.100.1"}).status_code == 403
        assert trusted.get("/api/asset-group/list", headers=other_headers).status_code == 200
        center.state.settings.volcengine_onboarding_accounts_json = None
        assert trusted.get("/api/asset-group/list", headers=headers).status_code == 503
        assert trusted.get("/api/asset-group/list", headers=other_headers).status_code == 503
    assert center.calls[-1] == "ListAssetGroups"
    center.db.create_project("other", "Other", "")
    assert worker.post("/api/internal/apikey/bind-project", json={
        "keyId": order["keyId"], "projectName": "other",
    }).status_code == 409
    with center.db.connect() as c:
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
        actions = [r[0] for r in c.execute("SELECT action FROM admin_audit_logs WHERE action LIKE 'onboarding.%' ORDER BY id")]
        assert actions == ["onboarding." + a for a in ("submit", "project", "channel", "issue")]
        all_text = str(list(c.iterdump())) + caplog.text + worker.get(BASE).text + owner.get(BASE).text
    for value in (key, CURRENT_PASSWORD, center.secret, *(v for k, v in center.account.items() if k != "project_name")):
        assert value not in all_text


def test_roles_csrf_reauth_pending_guards_and_cancel(center):
    worker, owner = center.worker, center.owner
    with closing(TestClient(owner.app)) as anonymous:
        assert anonymous.get(BASE).status_code == 401
    for endpoint in ("", "/preview"):
        assert worker.post(BASE + endpoint, json=ORDER).status_code == 403
        assert owner.post(BASE + endpoint, headers={"X-CSRF-Token": "invalid"}, json=ORDER).status_code == 403
    url = center.submit()
    assert center.owner.post(BASE, json=ORDER).json()["error"]["code"] == "onboarding_duplicate"
    assert worker.post(BASE + "/missing/project").status_code == 404
    listing = worker.get(BASE)
    assert "credentialRef" not in listing.text and "studio" not in listing.text and "references" not in listing.json()
    assert owner.post(url + "/project").status_code == 403
    assert owner.post(url + "/issue", json=ISSUE).status_code == 403
    assert worker.post(url + "/channel", json=center.auth()).status_code == 403
    assert worker.post(url + "/cancel", json={**center.auth(), "stage": "project"}).status_code == 403
    assert worker.post(url + "/project", headers={"X-CSRF-Token": "bad"}).status_code == 403
    with pytest.raises(ApiError):
        center.db.create_project(PROJECT, "conflict", "")
    assert worker.post(url + "/project").status_code == 200
    assert worker.post(url + "/project").status_code == 409
    assert owner.post(url + "/channel", json={**center.auth(), "currentPassword": "wrong"}).status_code == 401
    assert owner.post(url + "/channel", json={**AUTH, "totpCode": "------"}).status_code == 401
    assert worker.post(url + "/issue", json=ISSUE).status_code == 409
    assert worker.post("/api/internal/apikey/create", json={**AUTH, "projectName": PROJECT, "name": "bypass",
                                                         "allowedIps": ["192.0.2.10"]}).status_code == 409
    with pytest.raises(ApiError):
        center.db.delete_project(PROJECT)
    with pytest.raises(ApiError):
        center.state.quota.set_project_quota({"project_name": PROJECT, "enabled": True}, None)
    with pytest.raises(ApiError):
        center.state.provider_relay.set_model_channel_group(PROJECT, "glm-5.2", [], True, 0, "worker")
    created = owner.post(url + "/channel", json=center.auth()).json()["order"]
    with pytest.raises(ApiError):
        center.state.provider_relay.delete_channel(created["channelId"])
    assert worker.post(url + "/issue", json={**ISSUE, "currentPassword": "wrong"}).status_code == 401
    assert owner.post(url + "/cancel", json={**center.auth(), "stage": "project"}).status_code == 409
    assert owner.post(url + "/cancel", json={**center.auth(), "stage": "issue"}).status_code == 200
    assert worker.post(url + "/issue", json=ISSUE).status_code == 409
    assert center.db.project_exists(PROJECT) and center.state.provider_relay.get_channel(created["channelId"])
    assert not center.db.list_api_keys()


def test_checks_before_import_no_secrets_or_implicit_open_access(center):
    owner = center.owner
    raw_secret = secrets.token_urlsafe(20)
    for changes in [
        {"password": raw_secret}, {"ak": raw_secret}, {"sk": raw_secret}, {"arkKey": raw_secret},
        {"keyName": "vap_live_" + raw_secret}, {"customerName": "  AKLT" + raw_secret},
        {"customerName": "  "}, {"models": ["glm-5.2"] * 2},
        {"qps": "10"}, {"quotas": {"readQpm": 0}}, {"access": {"mode": "allowlist"}},
        {"access": {"mode": "allowlist", "allowedIps": ["0.0.0.0/0"]}},
        {"access": {"mode": "allowlist", "allowedIps": ["203.0.113.2/24"]}},
        {"access": {"mode": "pending", "allowedIps": ["127.0.0.1"]}},
        {"access": {"mode": "unrestricted", "allowedIps": ["::1"]}}, {"access": {}},
        {"access": {"mode": "allowlist", "allowedIps": ["::1"] * 65}},
        {"models": ["missing"]}, {"qps": 21}, {"expiresAt": "2000-01-01T00:00:00Z"},
    ]:
        error = owner.post(BASE, json={**ORDER, **changes})
        assert error.status_code == 422 and raw_secret not in error.text
    assert owner.post(BASE, json={**ORDER, "credentialRef": "unknown"}).status_code == 503
    assert owner.post(BASE, json={**ORDER, "projectName": PROJECT.lower()}).status_code == 503
    center.state.settings.toc_shared_project_name = PROJECT.lower()
    assert owner.post(BASE, json=ORDER).status_code == 409
    center.state.settings.toc_shared_project_name = ""
    center.state.model_rate.set_enabled(False, actor="test")
    assert owner.post(BASE, json=ORDER).status_code == 409
    assert not center.calls
    for invalid in (None, PROJECT.upper()):
        center.iam_result = invalid
        assert owner.post(BASE, json={**ORDER, "qps": None}).status_code == 422
    assert not owner.get(BASE).json()["orders"]


def test_transaction_rollback_then_concurrent_retry(center, monkeypatch):
    url = center.prepare(access=IPS)
    worker = center.worker
    assert worker.post(url + "/issue", json={**AUTH, "access": {"mode": "unrestricted"}}).status_code == 409
    assert worker.post(url + "/issue", json={**AUTH, "expiresAt": ORDER["expiresAt"]}).status_code == 409
    original = center.db.write_admin_audit

    def fail(**params):
        if params["action"] == "onboarding.issue":
            raise ApiError("模拟故障", 503, "unavailable")
        return original(**params)

    monkeypatch.setattr(center.db, "write_admin_audit", fail)
    assert worker.post(url + "/issue", json=AUTH).status_code == 503
    with center.db.connect() as c:
        for table in ("api_keys", "api_key_access", "project_quotas", "project_model_bindings", "model_rate_overrides"):
            assert not c.execute(f"SELECT * FROM {table}").fetchall()
    monkeypatch.setattr(center.db, "write_admin_audit", original)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker.post(url + "/issue", json=AUTH), range(2)))
    assert sorted(item.status_code for item in results) == [200, 409]
    assert sum("secret" in item.json() for item in results) == 1
    assert len(center.db.list_api_keys()) == 1


def test_removed_bootstrap_ark_secret_and_duplicate_submission(center):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: center.owner.post(BASE, json=ORDER), range(2)))
    assert sorted(result.status_code for result in results) == [201, 409]
    url = BASE + "/" + next(result.json()["order"]["id"] for result in results if result.is_success)
    assert center.worker.post(url + "/project").status_code == 200
    original = center.state.settings.volcengine_onboarding_accounts_json
    config = json.loads(original.get_secret_value())
    del config["film-account"]["ark_api_key"]
    reduced = SecretStr(json.dumps(config))
    center.state.settings.volcengine_onboarding_accounts_json = reduced
    assert center.owner.post(url + "/channel", json=center.auth()).status_code == 503
    assert not center.state.provider_relay.list_channels()
    center.state.settings.volcengine_onboarding_accounts_json = original
    assert center.owner.post(url + "/channel", json=center.auth()).is_success
    center.state.settings.volcengine_onboarding_accounts_json = reduced
    assert center.worker.post(url + "/issue", json=ISSUE).is_success
    assert not center.owner.get(BASE).json()["references"]
    assert len(center.state.provider_relay.list_channels()) == 1


def test_invalidated_channel_existing_configuration_and_expiry(center):
    url = center.submit(qps=None, quotas={})
    with center.db.connect() as c:
        c.execute("UPDATE customer_onboardings SET spec_json=json_set(spec_json,'$.expiresAt','2000-01-01T00:00:00Z')")
    assert center.worker.post(url + "/project").is_success
    assert center.owner.post(url + "/channel", json=center.auth()).is_success
    assert center.worker.post(url + "/issue", json=ISSUE).json()["error"]["code"] == "invalid_key_expiry"
    renewed = {**ISSUE, "expiresAt": (datetime.now(UTC) + timedelta(days=1)).isoformat()}
    channel = center.owner.get(BASE).json()["orders"][0]["channelId"]
    with center.db.connect() as c:
        c.execute("UPDATE provider_channels SET status='disabled' WHERE id=?", (channel,))
    assert center.worker.post(url + "/issue", json=renewed).status_code == 409
    with center.db.connect() as c:
        c.execute("UPDATE provider_channels SET status='active' WHERE id=?", (channel,))
        c.execute("INSERT INTO project_quotas(project_name,enabled,read_qpm) VALUES (?,1,1)", (PROJECT,))
    assert center.worker.post(url + "/issue", json=renewed).status_code == 409
    with center.db.connect() as c:
        c.execute("DELETE FROM project_quotas WHERE project_name=?", (PROJECT,))
    unrestricted = {**renewed, "access": {"mode": "unrestricted"}}
    assert center.worker.post(url + "/issue", json=unrestricted).status_code == 422
    assert center.worker.post(url + "/issue", json={**unrestricted, "confirmUnrestricted": "true"}).status_code == 422
    assert not center.db.list_api_keys()
    result = center.worker.post(url + "/issue", json={**unrestricted, "confirmUnrestricted": True})
    assert result.status_code == 200
    assert center.worker.get("/api/auth/me", headers={"Authorization": "Bearer " + result.json()["secret"]}).status_code == 200


def test_preset_unrestricted_policy_still_needs_operator_consent(center):
    url = center.prepare(access={"mode": "unrestricted"})
    blocked = center.worker.post(url + "/issue", json=AUTH)
    assert blocked.status_code == 422 and blocked.json()["error"]["code"] == "onboarding_unrestricted_unconfirmed"
    assert not center.db.list_api_keys()
    assert center.worker.post(url + "/issue", json={**AUTH, "confirmUnrestricted": True}).is_success


def test_registered_identity_required_bound_and_rechecked(center):
    settings, cloud = center.state.settings, Cloud()
    settings.volcengine_project_encryption_key = SecretStr(Fernet.generate_key().decode())
    assert center.owner.post(BASE, json=ORDER).json()["error"]["code"] == "volc_credential_required"
    client = center.state.volcengine
    client.transport = httpx.MockTransport(cloud)
    store = ProjectCredentials(client)
    run = center.owner.portal.call
    cid = run(partial(active, store, name=PROJECT))
    other = run(partial(active, store, label="b", name=PROJECT))

    def select(ref):
        settings.volcengine_onboarding_accounts_json = SecretStr(json.dumps({
            ORDER["credentialRef"]: {"project_name": PROJECT, "credential_id": ref,
                                     "ark_api_key": center.account["ark_api_key"]},
        }))

    select(cid)
    url = center.submit()
    assert center.worker.post("/api/internal/project/create", json={"credentialId": cid, "revision": 2}).status_code == 409
    select(other)
    assert center.worker.post(url + "/project").status_code == 409
    assert not center.db.list_projects()
    select(cid)
    assert center.worker.post(url + "/project").is_success
    assert center.db.list_projects()[0]["volcAccountSuffix"] == "0101"
    assert center.owner.post(url + "/channel", json=center.auth()).is_success
    run(store.change, cid, 3, "disable", ACTOR)
    assert center.worker.post(url + "/issue", json=ISSUE).status_code == 409
    run(store.change, cid, 4, "enable", ACTOR)
    result = center.worker.post(url + "/issue", json=ISSUE)
    assert result.status_code == 200
    settings.volcengine_onboarding_accounts_json = None
    with closing(TestClient(center.owner.app, client=("10.1.2.3", 8000))) as consumer:
        headers = {"Authorization": "Bearer " + result.json()["secret"], "X-Real-IP": "203.0.113.1"}
        assert consumer.get("/api/asset-group/list", headers=headers).is_success
    assert cloud.calls[-1] == ("ListAssetGroups", "a", PROJECT)
    assert not center.calls


def test_old_database_and_safe_configuration(tmp_path):
    path = tmp_path / "old.db"
    with closing(sqlite3.connect(path)) as c, c:
        c.executescript("""
            CREATE TABLE projects(name TEXT PRIMARY KEY, display_name TEXT NOT NULL,
              description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO projects(name,display_name) VALUES ('legacy','Legacy');
            CREATE TABLE api_keys(id TEXT PRIMARY KEY, name TEXT, key_prefix TEXT, key_hash TEXT UNIQUE,
              project_name TEXT, status TEXT, created_at TEXT, last_used_at TEXT);
            INSERT INTO api_keys VALUES ('old','Legacy','p','hash','legacy','active',CURRENT_TIMESTAMP,NULL);
        """)
    db = Database(path)
    db.initialize()
    db.initialize()
    assert db.find_api_key("hash")["onboarding_ref"] is None
    assert db.find_api_key("hash")["bound_ip"] is None
    assert db.bind_api_key_ip("old", 1, 0, "192.0.2.10")
    db.initialize()
    assert db.find_api_key("hash")["bound_ip"] == "192.0.2.10"
    assert not db.bind_api_key_ip("old", 1, 0, "192.0.2.11")
    assert db.list_projects()[0]["name"] == "legacy"
    for invalid in ("{", "[]", '{"bad":{"password":"untrusted"}}'):
        with pytest.raises(ValidationError) as failure:
            build_settings(path, volcengine_onboarding_accounts_json=invalid)
        assert "untrusted" not in str(failure.value)


@pytest.fixture
def txt(center):
    center.state.settings.volcengine_onboarding_accounts_json = None
    return {
        "ak": center.account["access_key_id"], "sk": center.account["secret_access_key"],
        "apiKey": center.account["ark_api_key"], "password": secrets.token_hex(16),
        "url": "https://example.invalid/" + secrets.token_hex(8), "endpoint": "ep-" + secrets.token_hex(8),
    }


def _txt_body(txt, missing=(), encoding="utf-8-sig"):
    lines = [
        f"项目名：{PROJECT}", "用户名：studio", f"密码：{txt['password']}", f"登录地址：{txt['url']}",
        f"doubao-audio1.5：{txt['endpoint']}",
    ]
    for name, label in (("ak", "ak"), ("sk", "sk"), ("apiKey", "api-key")):
        if name not in missing:
            lines.append(f"{label}：{txt[name]}")
    return "\r\n".join(lines).encode(encoding)


def _parse_txt(client, raw, headers=None):
    return client.post(
        BASE + "/parse-txt", content=raw, headers={"Content-Type": "application/octet-stream", **(headers or {})},
    )


def _import_txt(client, raw, spec, headers=None, **fields):
    return client.post(
        BASE + "/import-txt", headers=headers, files={"file": ("customer.txt", raw, "text/plain")},
        data={"spec": json.dumps(spec), **AUTH, **fields},
    )


def _check_redaction(txt, *responses, logs=""):
    public = logs + "".join(response.text for response in responses)
    assert not any(value in public for value in (*txt.values(), CURRENT_PASSWORD))


@pytest.mark.parametrize("missing", [(), ("ak", "sk", "apiKey")])
def test_txt_import_through_issuance_and_customer_requests(center, txt, missing, caplog):
    owner, worker = center.owner, center.worker
    raw = _txt_body(txt, missing)
    parsed = _parse_txt(owner, raw)
    assert parsed.status_code == 200 and parsed.headers["Cache-Control"] == "no-store"
    draft = parsed.json()
    spec = draft["spec"]
    assert set(draft["missing"]) == set(missing) and draft["warnings"]
    assert spec["projectName"] == PROJECT and spec["volcengineUsername"] == "studio"
    assert spec["customerRef"] and "credentialRef" not in spec
    assert spec["models"] == [] and spec["access"]["mode"] == "pending"
    assert not center.calls and not center.db.list_projects() and not owner.get(BASE).json()["orders"]

    confirmed = {**spec, "models": ORDER["models"], "customerName": ORDER["customerName"]}
    imported = _import_txt(owner, raw, confirmed, **{name: txt[name] for name in missing})
    assert imported.status_code == 201 and center.calls == ["GetProject"]
    order = imported.json()["order"]
    assert order["stage"] == "project" and order["txtArchived"] is True
    assert order["spec"]["customerRef"] == spec["customerRef"]
    assert owner.get(BASE).json()["orders"][0]["txtArchived"] is True
    url = BASE + "/" + order["id"]
    project = worker.post(url + "/project")
    assert project.status_code == 200
    channel = owner.post(url + "/channel", json=center.auth())
    assert channel.status_code == 200
    pending = worker.post(url + "/issue", json=AUTH)
    assert pending.json()["error"]["code"] == "onboarding_ip_pending" and not center.db.list_api_keys()
    issued = worker.post(url + "/issue", json=ISSUE)
    assert issued.status_code == 200 and issued.json()["order"]["stage"] == "complete"
    listing = worker.get(BASE)
    for response in (project, issued, listing):
        assert "txtArchived" not in response.text and "studio" not in response.text
        assert "credentialRef" not in response.text

    def ark(request):
        assert request.headers["authorization"] == "Bearer " + txt["apiKey"]
        return httpx.Response(200, json={
            "id": "chatcmpl-test", "model": json.loads(request.content)["model"], "choices": [],
        })

    center.state.provider_relay.transport = httpx.MockTransport(ark)
    key = issued.json()["secret"]
    with closing(TestClient(owner.app, client=("10.1.2.3", 8000))) as customer:
        headers = {"Authorization": "Bearer " + key, "X-Real-IP": "203.0.113.2"}
        assert customer.get("/api/asset-group/list", headers=headers).status_code == 200
        assert center.calls == ["GetProject", "GetProject", "ListAssetGroups"]
        chat = customer.post("/v1/chat/completions", headers=headers, json={"safety_identifier": "test-user",
            "model": "glm-5.2", "messages": [{"role": "user", "content": "hi"}],
        })
        assert chat.status_code == 200
    audits = owner.get("/api/internal/admin/audits")
    assert any(row["targetId"] == order["id"] and row["action"] == "onboarding.submit"
               for row in audits.json()["audits"])
    _check_redaction(txt, parsed, imported, project, channel, pending, issued, listing, chat, audits,
                     owner.get(BASE), logs=caplog.text)
    assert key not in listing.text + audits.text + caplog.text


def test_txt_super_admin_csrf_password_and_project_checks(center, txt):
    owner = center.owner
    raw = _txt_body(txt)
    spec = {k: v for k, v in ORDER.items() if k != "credentialRef"}
    with closing(TestClient(owner.app)) as anonymous:
        for client, headers, status in (
            (anonymous, None, 401), (center.worker, None, 403), (owner, {"X-CSRF-Token": "bad"}, 403),
        ):
            parsed = _parse_txt(client, raw, headers)
            submitted = _import_txt(client, raw, spec, headers)
            assert parsed.status_code == submitted.status_code == status
            _check_redaction(txt, parsed, submitted)
    denied = _import_txt(owner, raw, spec, currentPassword=txt["password"])
    assert denied.status_code == 401 and not center.calls
    _check_redaction(txt, denied)
    for project in (None, PROJECT.upper()):
        center.iam_result = project
        rejected = _import_txt(owner, raw, spec)
        assert rejected.status_code == 422
        _check_redaction(txt, rejected)
    assert center.calls == ["GetProject", "GetProject"] and not owner.get(BASE).json()["orders"]


def test_txt_iam_error_cannot_expose_identity(center, txt, caplog):
    def forbidden(request):
        assert request.url.params["Action"] == "GetProject"
        return httpx.Response(403, json={"ResponseMetadata": {"Error": {"Code": txt["ak"]}}})

    center.state.volcengine.transport = httpx.MockTransport(forbidden)
    spec = {k: v for k, v in ORDER.items() if k != "credentialRef"}
    rejected = _import_txt(center.owner, _txt_body(txt), spec)
    assert rejected.status_code == 502 and not center.owner.get(BASE).json()["orders"]
    _check_redaction(txt, rejected, center.owner.get("/api/internal/admin/audits"), logs=caplog.text)


def test_txt_invalid_files_and_rejected_edits_never_echo_credentials(center, txt, caplog):
    owner = center.owner
    raw = _txt_body(txt, missing=("sk",))
    for body, status in (
        (b"", 422), (raw + b"\0", 422), (raw + b"\nAK:duplicate", 422), (b"\xff", 422),
        (raw + f"\n客户名：{txt['password']}".encode(), 422), (b"x" * (65536 + 1), 413),
    ):
        failed = _parse_txt(owner, body)
        assert failed.status_code == status
        _check_redaction(txt, failed)
    spec = _parse_txt(owner, raw).json()["spec"]
    spec["models"] = ORDER["models"]
    for changes, fields in (
        ({}, {}), ({}, {"sk": txt["sk"], "ak": txt["password"]}),
        ({}, {"sk": CURRENT_PASSWORD}),
        ({"customerName": CURRENT_PASSWORD}, {"sk": txt["sk"]}),
        ({"projectName": PROJECT.lower()}, {"sk": txt["sk"]}),
        ({"credentialRef": ORDER["credentialRef"]}, {"sk": txt["sk"]}),
        ({"models": []}, {"sk": txt["sk"]}),
        ({"keyName": txt["sk"]}, {"sk": txt["sk"]}),
        ({"customerName": txt["apiKey"]}, {"sk": txt["sk"]}),
    ):
        failed = _import_txt(owner, raw, {**spec, **changes}, **fields)
        assert failed.status_code == 422
        _check_redaction(txt, failed, logs=caplog.text)
    failed = _import_txt(owner, _txt_body({**txt, "ak": CURRENT_PASSWORD}), spec)
    assert failed.status_code == 422
    _check_redaction(txt, failed, logs=caplog.text)
    assert not center.calls and not owner.get(BASE).json()["orders"]


def test_txt_rejects_ambiguous_or_oversized_forms_before_iam(center, txt):
    owner = center.owner
    raw = _txt_body(txt)
    spec = {k: v for k, v in ORDER.items() if k != "credentialRef"}
    assert _parse_txt(owner, raw, {"Content-Type": "application/json"}).status_code == 415
    assert owner.post(BASE + "/import-txt", content=raw).status_code == 415
    for fields in ({"currentPassword": ""}, {"currentPassword": [CURRENT_PASSWORD, txt["password"]]},
                   {"credentialRef": txt["password"]}):
        rejected = _import_txt(owner, raw, spec, **fields)
        assert rejected.status_code == 422
        _check_redaction(txt, rejected)
    for size in (64 * 1024 + 1, 128 * 1024):
        rejected = _import_txt(owner, raw.ljust(size), spec)
        assert rejected.status_code == 413
        _check_redaction(txt, rejected)
    assert not center.calls and not owner.get(BASE).json()["orders"]


def test_txt_gbk_model_matching_and_concurrent_partial_import(center, txt):
    owner = center.owner
    raw = _txt_body(txt, missing=("sk",), encoding="gbk") + "\r\n模型列表：glm-5.2、unknown".encode("gbk")
    draft = _parse_txt(owner, raw).json()
    assert draft["missing"] == ["sk"] and draft["spec"]["models"] == ["glm-5.2"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _import_txt(owner, raw, draft["spec"], sk=txt["sk"]), range(2)))
    assert sorted(result.status_code for result in results) == [201, 409]
    assert len(owner.get(BASE).json()["orders"]) == 1
    _check_redaction(txt, *results)


def test_txt_must_match_active_dedicated_project_identity(center, txt):
    settings = center.state.settings
    settings.volcengine_project_encryption_key = SecretStr(Fernet.generate_key().decode())
    spec = {k: v for k, v in ORDER.items() if k != "credentialRef"}
    client = center.state.volcengine
    client.transport = httpx.MockTransport(Cloud())
    store = ProjectCredentials(client)
    cid = center.owner.portal.call(partial(active, store, name=PROJECT))
    txt["ak"] = pair("a").access
    rejected = _import_txt(center.owner, _txt_body(txt), spec)
    assert rejected.json()["error"]["code"] == "volc_credential_required"
    assert not center.owner.get(BASE).json()["orders"]
    txt["sk"] = pair("a").secret
    created = _import_txt(center.owner, _txt_body(txt), spec)
    assert created.status_code == 201
    _check_redaction(txt, created, rejected)
    url = BASE + "/" + created.json()["order"]["id"]
    with center.db.connect() as db:
        assert db.execute("SELECT iam_credential_id FROM customer_onboardings").fetchone()[0] == cid
        assert db.execute("SELECT iam_ciphertext FROM customer_onboarding_txt").fetchone()[0] is None
        verify_deployment_keys(settings, db)
    assert center.worker.post(url + "/project").is_success
    assert center.owner.post(url + "/channel", json=center.auth()).is_success
    assert center.worker.post(url + "/issue", json=ISSUE).is_success
    assert client.asset_binding(PROJECT)[1] == pair("a")
