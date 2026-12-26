import asyncio
import json
from collections import Counter
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.ark_cloud import ArkCloud
from app.ark_cloud_api import WRITES
from app.config import Settings
from app.errors import ApiError
from app.routers.ark_cloud import Target
from conftest import ADMIN_HEADERS, create_project
from test_toc_admin import CURRENT_PASSWORD, next_totp, setup_super_admin

API = "/api/internal/ark-cloud"
TARGET = {"ownerId": "1001", "template": "film", "project": "movie-001", "username": "starter"}
TEMPLATE = {"policy": "FilmProjectOnly", "activate": True, "models": {
    "deepseek-v4-pro": "deepseek-mock", "doubao-seedance-2.6": "seedance-mock",
}}


def config(owner="1001", **changes):
    return {"owner_id": owner, "ak": "auth-" + owner, "sk": "mock-signing-secret-" + owner,
            "templates": {"film": {**TEMPLATE, **changes}}}


class Cloud:
    def __init__(self):
        self.calls = Counter()
        self.projects = {}
        self.users = {}
        self.global_grants = set()
        self.policies = set()
        self.active = set()
        self.fail = None

    def __call__(self, request):
        q = request.url.params
        auth = request.headers["authorization"]
        owner = "1001" if "Credential=auth-1001/" in auth else "1002"
        assert f"Credential=auth-{owner}/" in auth
        action = q["Action"]
        self.calls[action] += 1
        if self.fail == "deny-" + action:
            return httpx.Response(403, json={"Error": "mock-signing-secret-1001"})
        if self.fail == "redirect":
            return httpx.Response(302, headers={"location": "https://example.invalid"})
        if self.fail == "malformed-" + action:
            return httpx.Response(200, content=b"not-json")
        project = owner, q.get("ProjectName")
        user = owner, q.get("UserName")
        data = {}
        if action == "GetCallerIdentity":
            assert request.url.host == "sts.volcengineapi.com"
            data = {"AccountId": "9000" if self.fail == "wrong" else owner,
                    "IdentityType": "User", "Trn": f"trn:iam::{owner}:user/operator"}
        elif action in ("ActivateModels", "GetModelActivation"):
            assert request.method == "POST" and request.url.host == "ark.cn-beijing.volcengineapi.com"
            assert q["Version"] == "2024-01-01" and "/cn-beijing/ark/request" in auth
            payload = json.loads(request.content)
            if action == "GetModelActivation":
                name = payload["FoundationModelName"]
                available = name == "deepseek-mock" or (owner, name) in self.active
                data = {"Item": {"FoundationModelName": name, "IsDeprecated": self.fail == "deprecated",
                                 "State": "Available" if available else "Unavailable"}}
            else:
                assert payload == {"FoundationModelNames": ["seedance-mock"]}
                if self.fail != "slow":
                    self.active.add((owner, "seedance-mock"))
        else:
            assert request.method == "GET" and request.url.host == "iam.volcengineapi.com"
            assert q["Version"] == ("2021-08-01" if "Project" in action else "2018-01-01")
            assert "/cn-beijing/iam/request" in auth
            if action == "GetProject":
                if project not in self.projects:
                    return httpx.Response(404, json={"ResponseMetadata": {"Error": {"Code": "EntityNotFound"}}})
                data = self.projects[project]
            elif action == "GetUser":
                if user not in self.users:
                    return httpx.Response(404, json={"ResponseMetadata": {"Error": {"Code": "UserNotExist"}}})
                data = {"User": self.users[user]}
            elif action == "CreateProject":
                assert project not in self.projects
                self.projects[project] = data = {
                    "AccountID": int(owner), "ProjectName": q["ProjectName"], "Description": q["Description"]}
            elif action == "CreateUser":
                assert user not in self.users
                self.users[user] = {"Id": 567, "AccountId": owner, "UserName": q["UserName"],
                                    "Description": q["Description"]}
                data = {"User": self.users[user]}
            elif action == "ListAttachedUserPolicies":
                grants = [{"PolicyName": "ArkGlobalInitAccess", "PolicyType": "System"}] if user in self.global_grants else []
                for assigned, name in self.policies:
                    if assigned == user:
                        grants.append({"PolicyName": "FilmProjectOnly", "PolicyType": "Custom", "PolicyScope": [{
                            "PolicyScopeType": "Project", "ProjectName": "outside" if self.fail == "scope" else name}]})
                data = {"AttachedPolicyMetadata": grants}
            elif action == "AttachUserPolicy":
                assert q["PolicyName"] == "ArkGlobalInitAccess" and q["PolicyType"] == "System"
                self.global_grants.add(user)
            elif action in ("AttachPolicyInProject", "DetachPolicyInProject"):
                assert q["PrincipalType"] == "User" and q["PolicyType"] == "Custom"
                assert q["PolicyName"] == "FilmProjectOnly"
                grant = ((owner, q["PrincipalName"]), q["ProjectName.1"])
                assert grant[0] in self.users and (owner, grant[1]) in self.projects
                if action.startswith("Detach"):
                    self.policies.remove(grant)
                else:
                    self.policies.add(grant)
            else:
                raise AssertionError(action)
        if self.fail == "timeout-" + action:
            raise httpx.ReadTimeout("mock-signing-secret-1001")
        return httpx.Response(200, json={"ResponseMetadata": {"Action": action}, "Result": data})


@pytest.fixture
def rig(tmp_path, client_factory):
    with client_factory(tmp_path / "cloud.db") as c:
        identity = setup_super_admin(c)
        c.headers["X-CSRF-Token"] = identity["csrfToken"]
        state = c.app.state
        cloud = Cloud()
        state.settings.volcengine_provision_accounts_json = Settings(
            _env_file=None, volcengine_provision_accounts_json=json.dumps([config(), config("1002")])
        ).volcengine_provision_accounts_json
        worker = ArkCloud(state.volcengine, state.maintenance_gate, transport=httpx.MockTransport(cloud))
        state.ark_cloud = worker

        def confirm(**data):
            return {"currentPassword": CURRENT_PASSWORD, "totpCode": next_totp(c, identity["secret"]),
                    "confirmCloudChanges": True, **data}

        def preview(*targets):
            result = c.post(API + "/preview", json={"targets": targets or [TARGET]})
            assert result.is_success, result.text
            assert "mock-signing-secret" not in result.text
            return result.json()["batchId"]

        def submit(*targets):
            batch = preview(*targets)
            result = c.post(API + "/submit", json=confirm(batchId=batch))
            assert result.status_code == 202, result.text
            return batch

        def manage(action, *tasks):
            tasks = tasks or worker.inventory()["jobs"]
            return c.post(API + "/manage", json=confirm(
                action=action, jobs=[{"id": j["id"], "revision": j["revision"]} for j in tasks]))

        def run():
            while job := worker._claim():
                asyncio.run(worker.execute(job))
            return worker.inventory()["jobs"][0]

        yield SimpleNamespace(**locals())


def test_multi_owner_approval_roles_scopes_and_suspend_resume(rig, caplog):
    r = rig
    c, source, worker = r.c, r.cloud, r.worker
    a = TestClient(c.app)
    assert a.get(API).status_code == 401
    a.close()
    assert c.get(API).json()["configuration"] == "ready"
    assert c.get("/api/internal/ark-keys").status_code == 403
    assert c.post(API + "/preview", headers={"X-CSRF-Token": ""}, json={"targets": [TARGET]}).status_code == 403
    assert c.post(API + "/preview", json={"targets": [TARGET, TARGET]}).status_code == 409
    for changes in ({"ownerId": "999"}, {"template": "other"}, {"project": "default"}, {"username": "root"},
                    {"project": "bad.test"}, {"ak": "test"}, {"url": "https://example.test"}):
        assert c.post(API + "/preview", json={"targets": [{**TARGET, **changes}]}).status_code == 422
    old = r.preview()
    batch = r.preview(TARGET, dict(TARGET, ownerId="1002"))
    url = API + "/submit"
    assert c.post(url, json=r.confirm(batchId=old)).status_code == 409
    assert c.post(url, json=r.confirm(batchId=batch, confirmCloudChanges=False)).status_code == 422
    assert c.post(url, json=r.confirm(batchId=batch, currentPassword="bad")).status_code == 401
    assert c.post(url, json=r.confirm(batchId=batch, totpCode="xxxxxx")).status_code in (401, 422)
    assert not source.calls and not worker.inventory()["jobs"]
    assert c.post(url, json=r.confirm(batchId=batch)).json()["count"] == 2
    assert c.post(url, json=r.confirm(batchId=batch)).json()["duplicate"]
    assert c.post(API + "/preview", json={"targets": [TARGET]}).status_code == 409
    assert not source.calls
    assert r.run()["state"] == "active"
    assert len(source.global_grants) == len(source.users) == len(source.projects) == len(source.policies) == 2
    assert source.calls["ActivateModels"] == 2
    assert r.manage("suspend").is_success
    assert r.run()["state"] == "suspended" and not source.policies
    assert r.manage("resume").is_success
    assert r.run()["state"] == "active" and len(source.policies) == 2
    assert r.manage("retry").status_code == 409
    assert r.manage("cancel").status_code == 409
    previous = source.calls.copy()
    assert r.manage("inspect").is_success
    assert r.run()["state"] == "active"
    assert all(source.calls[k] == previous[k] for k in WRITES)
    worker.database.initialize()
    worker.database.initialize()
    with worker.database.connect() as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0
        assert db.execute("SELECT 1 FROM admin_audit_logs WHERE action='ark.cloud.step'").fetchone()
        assert "mock-signing-secret" not in " ".join(db.iterdump()) + caplog.text + c.get(API).text


@pytest.mark.parametrize("action", ["CreateProject", "CreateUser", "AttachUserPolicy", "AttachPolicyInProject",
                                    "ActivateModels"])
def test_unknown_write_requires_explicit_read_only_inspection(rig, action):
    r = rig
    r.submit()
    r.cloud.fail = "timeout-" + action
    job = r.run()
    assert job["state"] == "review" and job["error"] == "network"
    assert r.manage("retry").status_code == 409
    r.cloud.fail = None
    before = r.cloud.calls.copy()
    assert r.manage("inspect").is_success
    job = r.run()
    assert all(r.cloud.calls[k] == before[k] for k in WRITES)
    if job["state"] == "failed":
        assert r.manage("retry").is_success
        job = r.run()
    assert job["state"] == "active" and r.cloud.calls[action] == 1


@pytest.mark.parametrize("fault,reason", [
    ("wrong", "identity"), ("redirect", "upstream"), ("deny-GetUser", "forbidden"),
    ("malformed-GetProject", "response"), ("deprecated", "model"),
])
def test_cloud_preflight_errors_never_create_resources(rig, fault, reason):
    rig.submit()
    rig.cloud.fail = fault
    assert rig.run()["error"] == reason
    assert not any(rig.cloud.calls[k] for k in WRITES)
    assert rig.manage("cancel").is_success
    assert rig.worker.inventory()["jobs"][0]["state"] == "cancelled"


def test_conflict_identity_replacement_and_interrupted_recovery(rig):
    r = rig
    r.submit()
    assert r.worker._claim()
    r.worker.recover()
    assert r.worker._claim() is None and r.worker.inventory()["jobs"][0]["state"] == "review"
    assert r.manage("inspect").is_success
    assert r.run()["error"] == "incomplete"
    r.cloud.users["1001", "starter"] = {"UserName": "starter"}
    assert r.manage("retry").is_success
    assert r.run()["error"] == "conflict"
    assert not r.cloud.projects
    r.cloud.users.clear()
    assert r.manage("retry").is_success
    assert r.run()["state"] == "active"
    r.cloud.users["1001", "starter"]["Id"] = 1234
    assert r.manage("suspend").is_success
    assert r.run()["error"] == "conflict"
    assert r.cloud.policies and not r.cloud.calls["DetachPolicyInProject"]


def test_disabled_invalid_and_role_isolation(tmp_path, client_factory):
    with client_factory(tmp_path / "disabled.db") as c:
        create_project(c)
        state = c.app.state
        assert state.ark_cloud.configuration == "disabled"
        assert c.get(API, headers=ADMIN_HEADERS).status_code == 403
        assert c.post(API + "/preview", json={"targets": [TARGET]}, headers=ADMIN_HEADERS).status_code == 403
        for invalid in ([], [config(), config()], [config(policy="*")], [config(activate=1)], [config(models={})]):
            state.settings.volcengine_provision_accounts_json = Settings(
                _env_file=None, volcengine_provision_accounts_json=json.dumps(invalid)
            ).volcengine_provision_accounts_json
            worker = ArkCloud(state.volcengine, state.maintenance_gate)
            assert worker.configuration == "invalid"
            assert "mock-signing-secret" not in repr(state.settings) + state.settings.model_dump_json()
            with pytest.raises(ApiError):
                worker.preview(None, [Target(**TARGET)])


def test_changed_policy_cannot_execute_unapproved_grants(rig):
    r = rig
    r.submit()
    r.worker.accounts["1001"][1]["film"]["policy"] = "OtherPolicy"
    assert r.run()["error"] == "configuration"
    assert not r.cloud.calls
    assert r.manage("cancel").is_success
    r.worker.accounts["1001"][1]["film"] = {**TEMPLATE, "activate": False}
    r.submit()
    assert r.run()["error"] == "inactive"
    assert not any(r.cloud.calls[k] for k in WRITES)


@pytest.mark.asyncio
async def test_worker_picks_up_confirmed_batch(rig):
    rig.submit()
    task = asyncio.create_task(rig.worker.run())
    try:
        async with asyncio.timeout(8):
            while rig.worker.inventory()["jobs"][0]["state"] in ("queued", "running"):
                await asyncio.sleep(0.03)
        assert rig.worker.inventory()["jobs"][0]["state"] == "active"
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


def test_ambiguous_write_followed_by_failed_read_stays_read_only(rig):
    r = rig
    r.submit()
    r.cloud.fail = "timeout-ActivateModels"
    assert r.run()["state"] == "review"
    calls = r.cloud.calls.copy()
    for fault in ("deny-GetUser", "malformed-GetModelActivation", "timeout-ListAttachedUserPolicies", "scope"):
        r.cloud.fail = fault
        assert r.manage("inspect").is_success
        assert r.run()["state"] == "review"
        assert r.manage("retry").status_code == 409
        assert all(r.cloud.calls[k] == calls[k] for k in WRITES)
    r.cloud.fail = None
    assert r.manage("inspect").is_success
    assert r.run()["state"] == "active"
    assert all(r.cloud.calls[k] == calls[k] for k in WRITES)


def test_expired_changed_or_invalid_preview_never_queues(rig, monkeypatch):
    r = rig
    batch = r.preview()
    r.worker.accounts["1001"][1]["film"]["models"]["deepseek-v4-pro"] = "changed"
    assert r.c.post(API + "/submit", json=r.confirm(batchId=batch)).status_code == 409
    monkeypatch.setattr("app.ark_cloud.PREVIEW_TTL", -1)
    assert r.c.post(API + "/submit", json=r.confirm(batchId=r.preview())).status_code == 409
    r.worker.accounts["1001"][1]["film"]["models"]["not-in-catalog"] = "invalid"
    assert not r.worker.inventory()["accounts"][0]["templates"][0]["available"]
    assert r.c.post(API + "/preview", json={"targets": [TARGET]}).status_code == 409
    assert not r.worker.inventory()["jobs"] and not r.cloud.calls


def test_stop_before_user_creation_when_admin_authority_changes(rig):
    r = rig
    r.submit()

    def revoke(request):
        response = r.cloud(request)
        if request.url.params["Action"] == "CreateProject":
            with r.worker.database.connect() as db:
                db.execute("UPDATE admin_users SET must_change_password=1 WHERE role='super_admin'")
        return response

    r.worker.transport = httpx.MockTransport(revoke)
    job = r.run()
    assert job["error"] == "actor" and job["state"] == "review"
    assert r.cloud.projects and not r.cloud.users
    assert not r.cloud.calls["AttachPolicyInProject"]


def test_batch_management_is_atomic_and_duplicates_are_rejected(rig):
    r = rig
    r.submit(TARGET, dict(TARGET, ownerId="1002"))
    one, two = r.worker.inventory()["jobs"]
    assert r.manage("cancel", one, one).status_code == 409
    assert r.manage("cancel", one, dict(two, revision=222)).status_code == 409
    assert all(j["state"] == "queued" for j in r.worker.inventory()["jobs"])
    assert r.manage("cancel", one, two).is_success
    assert not r.worker._claim()
    assert not r.cloud.calls


def test_activation_not_immediately_visible_requires_inspection(rig):
    r = rig
    r.submit()
    r.cloud.fail = "slow"
    assert r.run()["error"] == "activating"
    assert r.manage("retry").status_code == 409
    r.cloud.active.add(("1001", "seedance-mock"))
    assert r.manage("inspect").is_success
    assert r.run()["state"] == "active"
    assert r.cloud.calls["ActivateModels"] == 1
