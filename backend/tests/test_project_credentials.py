import asyncio
import hashlib
import hmac
import json
import sqlite3

import httpx
import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app import volcengine_cli
from app.credential_checks import verify_deployment_keys
from app.database import Database
from app.errors import ApiError
from app.main import create_app
from app.project_credentials import ProjectCredentials
from app.project_secrets import ProjectKeys, verify_project_files
from app.security import ApiPrincipal
from app.volcengine import VolcengineClient
from conftest import ADMIN_HEADERS, build_settings, create_key
from test_admin_security_deep import BASE_TIME, CHANGED_PASSWORD, enroll_super

REAL_GET_PROJECT = VolcengineClient.get_project
ADMIN = "/api/internal/volcengine/credentials"
PROJECT = "/api/internal/project"
ACTOR = dict(actor="mock-owner", actor_id=None, source_ip=None, user_agent=None)


def pair(label: str) -> ProjectKeys:
    return ProjectKeys("mock-access-" + label, "mock-secret-" + label)


def verify_signature(request: httpx.Request, expected: ProjectKeys) -> None:
    """Recompute the signature from the wire request, independently of the proxy's signer."""
    auth = request.headers["authorization"]
    credential, signed, signature = auth.split(", ")
    access, scope = credential.removeprefix("HMAC-SHA256 Credential=").split("/", 1)
    assert access == expected.access
    fields = signed.removeprefix("SignedHeaders=")
    headers = "".join(f"{key}:{request.headers[key]}\n" for key in fields.split(";"))
    canonical = "\n".join([request.method, request.url.path, request.url.query.decode(), headers, fields,
                           hashlib.sha256(request.content).hexdigest()])
    message = "\n".join(["HMAC-SHA256", request.headers["x-date"], scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = expected.secret.encode()
    for part in scope.split("/"):
        key = hmac.digest(key, part.encode(), "sha256")
    assert hmac.compare_digest(signature, "Signature=" + hmac.digest(key, message.encode(), "sha256").hex())


class Cloud:
    def __init__(self):
        self.calls = []
        self.fault = ""
        self.accounts = {"global": (10101, 100), "a": (10101, 101), "b": (20202, 202),
                         "a2": (10101, 101), "c": (10101, 103)}

    def __call__(self, request: httpx.Request):
        action = request.url.params["Action"]
        auth = request.headers["Authorization"]
        key = auth.split("Credential=")[1].split("/")[0]
        label = "global" if key == "test-ak" else key.removeprefix("mock-access-")
        if label != "global":
            verify_signature(request, pair(label))
        account, user = self.accounts[label]
        body = json.loads(request.content) if request.content else request.url.params
        name = body.get("ProjectName")
        self.calls.append((action, label, name))
        if self.fault == action:
            return httpx.Response(403, json={"ResponseMetadata": {"Error": {"Code": key}}})
        if self.fault == "timeout":
            raise httpx.ConnectTimeout("mock failure")
        if self.fault == "invalid":
            return httpx.Response(200, json={"Result": {}})
        if action == "GetCallerIdentity":
            assert request.url.host == "sts.volcengineapi.com" and "/sts/request" in auth
            return httpx.Response(200, json={"Result": {
                "IdentityType": "Account" if self.fault == "root" else "User", "IdentityId": str(user),
                "AccountId": account, "Trn": f"trn:iam::{account}:user/" + (key if self.fault == "echo-user" else f"studio{user}"),
            }})
        if action == "GetProject":
            assert request.url.host == "iam.volcengineapi.com" and "/iam/request" in auth
            return httpx.Response(200, json={"Result": {
                "ProjectName": name.upper() if self.fault == "case" else name,
                "AccountID": 9999 if self.fault == "account" else account,
            }})
        assert request.url.host == "ark.cn-beijing.volcengineapi.com" and "/ark/request" in auth
        if self.fault == "echo":
            return httpx.Response(403, text=key)
        if self.fault == "escaped":
            # An escaped key must not reappear after the proxy decodes and re-encodes JSON.
            escaped = key.replace("m", r"\u006d")
            return httpx.Response(200, content='{"Result":{"Id":"asset-demo","Note":"' + escaped + '"}}')
        return httpx.Response(200, json={"Result": {"Items": [{"ProjectName": "other" if self.fault == "group" else name}]}})


def setup(tmp_path):
    settings = build_settings(tmp_path / "test.db", volcengine_project_encryption_key=Fernet.generate_key().decode())
    db = Database(settings.database_path)
    db.initialize()
    cloud = Cloud()
    return settings, db, cloud, ProjectCredentials(VolcengineClient(settings, db, httpx.MockTransport(cloud)))


async def active(store, label="a", name="drama"):
    cid = await store.stage(name, pair(label))
    await store.change(cid, 1, "activate", ACTOR)
    return cid


def test_same_name_projects_route_and_bill_separately_across_restart(tmp_path):
    settings, db, cloud, store = setup(tmp_path)
    settings.volcengine_access_key = settings.volcengine_secret_key = ""
    first = asyncio.run(active(store))
    second = asyncio.run(active(store, "b"))
    with TestClient(create_app(settings)) as c:
        c.app.state.volcengine.transport = httpx.MockTransport(cloud)
        assert c.get(ADMIN, headers=ADMIN_HEADERS).status_code == 403
        sources = c.get(PROJECT + "/sources", headers=ADMIN_HEADERS).json()
        assert sources["required"] and {s["accountSuffix"] for s in sources["sources"]} == {"0101", "0202"}
        for invalid in ({"name": "bypass"}, {"name": "drama", "credentialId": first, "revision": 2},
                        {"credentialId": first, "revision": 2, "secretKey": "ignored"}):
            assert c.post(PROJECT + "/create", headers=ADMIN_HEADERS, json=invalid).status_code == 422
        local = []
        for cid in [first, second]:
            payload = {"credentialId": cid, "revision": 2}
            res = c.post(PROJECT + "/create", headers=ADMIN_HEADERS, json=payload)
            assert res.status_code == 201
            project = res.json()["project"]["name"]
            local.append(project)
            assert db.upstream_project_name(project) == "drama"
            assert c.post(PROJECT + "/create", headers=ADMIN_HEADERS, json=payload).status_code == 409
        assert local[0].lower() != local[1].lower()
        assert {p["name"]: p["arkVideoSafetyRequired"] for p in db.list_projects()} == dict.fromkeys(local, True)
        channel = c.app.state.provider_relay.create_channel(
            project_name=local[1], name="studio", provider="volcengine_ark", config={"projectName": "untrusted"},
            secret="mock-model-channel-credential", actor_id="owner",
        )
        assert channel["projectName"] == local[1] and channel["config"]["projectName"] == "drama"
        assert c.get(PROJECT + "/sources", headers=ADMIN_HEADERS).json()["sources"] == []
        keys = [create_key(c, name)[1] for name in local]
    with TestClient(create_app(settings)) as c:
        c.app.state.volcengine.transport = httpx.MockTransport(cloud)
        cloud.calls.clear()
        for key in keys:
            resp = c.post("/api/asset-group/create", headers={"Authorization": "Bearer " + key},
                          json={"name": "studio", "projectName": "other", "credentialId": second})
            assert resp.status_code == 200
        assert cloud.calls == [("CreateAssetGroup", "a", "drama"), ("CreateAssetGroup", "b", "drama")]
        cloud.fault = "echo"
        resp = c.get("/api/asset-group/list", headers={"Authorization": "Bearer " + keys[1]})
        assert resp.status_code == 502 and "mock-access-" not in resp.text
        assert store._row(second)["check_error"] and not store._row(first)["check_error"]
        with db.connect() as conn:
            assert {r[0] for r in conn.execute("SELECT DISTINCT project_name FROM request_logs")} == set(local)
            contents = " ".join(conn.iterdump())
        for secret in [pair("a").access, pair("a").secret, pair("b").access, pair("b").secret]:
            assert secret not in contents and secret not in json.dumps(store.list_credentials(admin=True))
            assert all(secret.encode() not in f.read_bytes() for f in tmp_path.glob("volcengine-projects/*.sealed"))


@pytest.mark.asyncio
async def test_rotation_permissions_and_fail_closed(tmp_path):
    settings, db, cloud, store = setup(tmp_path)
    cid = await active(store)
    await store.bind(cid, 2, ACTOR)
    for name, label in [("other", "a"), ("drama", "c")]:
        with pytest.raises(ApiError, match="已登记"):
            await store.stage(name, pair(label))
    assert await store.stage("drama", pair("a2")) == cid
    with pytest.raises(ApiError, match="待确认"):
        await store.stage("drama", pair("a2"))
    cloud.fault = "ListAssetGroups"
    with pytest.raises(ApiError, match="素材组"):
        await store.change(cid, 4, "activate", ACTOR)
    assert store.client.asset_binding("drama")[1].access == pair("a").access
    assert not store.list_credentials(admin=True)[0]["checkError"]
    cloud.fault = ""
    await store.change(cid, 4, "activate", ACTOR)
    assert store.client.asset_binding("drama")[1].access == pair("a2").access
    with pytest.raises(ApiError):
        await store.change(cid, 4, "disable", ACTOR)
    await store.change(cid, 5, "disable", ACTOR)
    with pytest.raises(ApiError):
        store.client.asset_binding("drama")
    await store.stage("drama", pair("a"))
    await store.change(cid, 7, "activate", ACTOR)
    with pytest.raises(ApiError):
        store.client.asset_binding("drama")
    await store.change(cid, 8, "enable", ACTOR)
    await store.change(cid, 9, "check", ACTOR)
    cloud.accounts["a"] = (10101, 500)
    with pytest.raises(ApiError, match="已变化"):
        await store.change(cid, 10, "check", ACTOR)
    assert store.list_credentials(admin=True)[0]["checkError"]
    assert [h["action"] for h in store.history(cid)].count("volc.rotate") == 2
    ref = store._row(cid)["active_ref"]
    path = tmp_path / "volcengine-projects" / (ref + ".sealed")
    path.write_bytes(b"corrupt")
    with pytest.raises(ApiError, match="不可用"):
        store.client.asset_binding("drama")
    settings.volcengine_project_encryption_key = None
    assert store.required()
    with pytest.raises(ApiError):
        store.client.asset_binding("drama")
    await store.client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", ["GetCallerIdentity", "root", "GetProject", "case", "account",
                                   "ListAssetGroups", "group", "invalid", "timeout", "echo-user"])
async def test_bad_candidate_is_never_stored(tmp_path, fault, caplog):
    _, _, cloud, store = setup(tmp_path)
    cloud.fault = fault
    with pytest.raises(ApiError) as err:
        await store.stage("project", pair("a"))
    assert "mock-access-" not in str(err.value) + caplog.text + str(err.value.details)
    assert not store.list_credentials(admin=True)
    assert not list(tmp_path.glob("volcengine-projects/*.sealed"))
    await store.client.aclose()


@pytest.mark.asyncio
async def test_one_binding_wins_and_revoked_revision_cannot_commit(tmp_path, monkeypatch):
    _, db, _, store = setup(tmp_path)
    cid = await active(store)
    verify = store.client.verify_binding
    async def revoke(name, keys):
        await store.change(cid, 2, "disable", ACTOR)
        return await verify(name, keys)
    monkeypatch.setattr(store.client, "verify_binding", revoke)
    with pytest.raises(ApiError) as err:
        await store.bind(cid, 2, ACTOR)
    assert err.value.status_code == 409 and not db.list_projects()
    monkeypatch.setattr(store.client, "verify_binding", verify)
    await store.change(cid, 3, "enable", ACTOR)
    outcomes = await asyncio.gather(store.bind(cid, 4, ACTOR), store.bind(cid, 4, ACTOR), return_exceptions=True)
    assert sum(isinstance(x, ApiError) for x in outcomes) == 1 and len(db.list_projects()) == 1
    with pytest.raises(ApiError):
        await store.bind(cid, 5, ACTOR)
    assert db.delete_project("drama", actor=ACTOR)["deleted"]
    event = store.history(cid)[0]
    assert event["action"] == "volc.unbind" and event["version"] == 1
    assert len(store.list_credentials(admin=False)) == 1
    await store.client.aclose()


def test_legacy_migration_verifies_original_account_preserves_key_and_can_repeat_startup(tmp_path):
    with sqlite3.connect(tmp_path / "test.db") as conn:
        conn.execute("CREATE TABLE projects(name TEXT PRIMARY KEY, display_name TEXT NOT NULL, "
                     "description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        conn.execute("INSERT INTO projects(name,display_name) VALUES ('drama','原客户')")
    settings, db, cloud, store = setup(tmp_path)
    first = asyncio.run(active(store))
    other = asyncio.run(active(store, "b"))
    with TestClient(create_app(settings)) as c:
        volc = c.app.state.volcengine
        volc.transport = httpx.MockTransport(cloud)
        volc.get_project = REAL_GET_PROJECT.__get__(volc, VolcengineClient)
        _, key = create_key(c, "drama")
        assert volc.asset_binding("drama")[1].access == "test-ak"
        request = {"revision": 2, "credentialId": first}
        assert c.post(PROJECT + "/create", headers=ADMIN_HEADERS, json=request).status_code == 409
        request.update(name="drama", currentPassword="Test-admin-password!2026")
        for override, status in [({"credentialId": other}, 409), ({"name": "other"}, 409),
                                 ({"currentPassword": "wrong"}, 401)]:
            assert c.post(PROJECT + "/migrate", headers=ADMIN_HEADERS, json=request | override).status_code == status
        volc.settings.volcengine_asset_accounts_json = SecretStr(json.dumps({
            "mapped": {"project_name": "drama", "access_key_id": "mock", "secret_access_key": "mock"},
        }))
        blocked = c.post(PROJECT + "/migrate", headers=ADMIN_HEADERS, json=request)
        assert blocked.status_code == 409
        assert volc.asset_binding("drama", "mapped")[1].access == "mock"
        volc.settings.volcengine_asset_accounts_json = None
        assert c.post(PROJECT + "/migrate", headers=ADMIN_HEADERS, json=request).status_code == 200
        db.initialize()
        assert db.list_projects()[0]["displayName"] == "原客户"
        assert db.list_projects()[0]["arkVideoSafetyRequired"] is False
        assert c.get("/api/asset-group/list", headers={"Authorization": "Bearer " + key}).status_code == 200
        assert cloud.calls[-1] == ("ListAssetGroups", "a", "drama")
        assert not db.delete_project("drama")["deleted"]


def test_sensitive_actions_require_super_session_csrf_and_fresh_totp(tmp_path):
    settings, _, cloud, store = setup(tmp_path)
    cid = asyncio.run(store.stage("drama", pair("a")))
    app = create_app(settings)
    with TestClient(app) as c:
        login, secret, _ = enroll_super(c, app)
        app.state.volcengine.transport = httpx.MockTransport(cloud)
        app.state.admin_auth.clock = lambda: BASE_TIME + 30
        csrf = {"X-CSRF-Token": login["csrfToken"]}
        body = {"revision": 1, "currentPassword": CHANGED_PASSWORD, "totpCode": pyotp.TOTP(secret).at(BASE_TIME + 30)}
        url = f"{ADMIN}/{cid}"
        assert c.get(PROJECT + "/sources").status_code == 403
        assert c.post(url + "/activate", json=body).status_code == 403
        assert c.post(url + "/activate", headers=csrf, json=body | {"currentPassword": "wrong"}).status_code == 401
        assert c.post(url + "/activate", headers=csrf, json=body | {"totpCode": "abcdef"}).status_code == 401
        assert c.post(url + "/activate", headers=csrf, json=body).status_code == 200
        assert c.post(url + "/disable", headers=csrf, json=body | {"revision": 2}).status_code == 401
        assert c.post(url + "/check", headers=csrf, json={"revision": 2}).status_code == 200
        listing = c.get(ADMIN).json()
        assert listing["credentials"][0]["enabled"] and "mock-access-" not in json.dumps(listing)
        events = c.get(url + "/history").json()["history"]
        assert events[0]["action"] == "volc.check" and all(event["version"] == 1 for event in events)
        app.state.backup.run_backup()
        backup_id = app.state.backup.list_backups()[0]["id"]
        app.state.backup.validate_backup(backup_id)
        next(tmp_path.glob("volcengine-projects/*.sealed")).unlink()
        with pytest.raises(ApiError) as err:
            app.state.backup.validate_backup(backup_id)
        assert err.value.code == "admin_backup_project_key_mismatch"


def test_store_rejects_swapped_ciphertext_and_reused_master(tmp_path):
    settings, db, _, store = setup(tmp_path)
    asyncio.run(active(store))
    asyncio.run(active(store, "b"))
    files = list(tmp_path.glob("volcengine-projects/*.sealed"))
    with db.connect() as conn:
        verify_deployment_keys(settings, conn)
        files[0].write_bytes(files[1].read_bytes())
        with pytest.raises(ValueError, match="不匹配"):
            verify_project_files(conn, settings)
    with pytest.raises(ValidationError):
        build_settings(db.path, volcengine_project_encryption_key="invalid")
    with pytest.raises(ValidationError):
        build_settings(db.path, volcengine_project_encryption_key=settings.volcengine_project_encryption_key,
                       provider_credential_encryption_key=settings.volcengine_project_encryption_key)


def test_interactive_registration_discard_and_input_protection(tmp_path, monkeypatch, capsys):
    settings, _, cloud, store = setup(tmp_path)
    monkeypatch.setattr(volcengine_cli, "get_settings", lambda: settings)
    monkeypatch.setattr(volcengine_cli.sys.stdin, "isatty", lambda: False)
    assert volcengine_cli.main() == 2
    monkeypatch.setattr(volcengine_cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(volcengine_cli.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "demo")
    monkeypatch.setattr(volcengine_cli, "VolcengineClient",
                        lambda s, d: VolcengineClient(s, d, httpx.MockTransport(cloud)))
    values = iter(["mock-access-a", "mock-secret-a", "bad value", "mock-secret-a"])
    monkeypatch.setattr(volcengine_cli.getpass, "getpass", lambda _: next(values))
    assert volcengine_cli.main() == 0
    assert volcengine_cli.main() == 1
    output = capsys.readouterr()
    assert "mock-" not in output.out + output.err
    assert not store.list_credentials(admin=False)
    row = store.list_credentials(admin=True)[0]
    asyncio.run(store.change(row["id"], row["revision"], "discard", ACTOR))
    assert not store.list_credentials(admin=True)


def test_cli_rejects_wrong_master_before_prompt_or_upstream_call(tmp_path, monkeypatch, capsys):
    settings, db, cloud, store = setup(tmp_path)
    cid = asyncio.run(active(store))
    cloud.calls.clear()
    wrong = build_settings(db.path, volcengine_project_encryption_key=Fernet.generate_key().decode())
    monkeypatch.setattr(volcengine_cli, "get_settings", lambda: wrong)
    monkeypatch.setattr(volcengine_cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(volcengine_cli.sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("should refuse before prompting"))
    assert volcengine_cli.main() == 1
    assert "加密密钥" in capsys.readouterr().err and not cloud.calls
    assert store._row(cid)["version"] == 1 and store._row(cid)["pending_ref"] is None
    assert settings.volcengine_project_encryption_key != wrong.volcengine_project_encryption_key


def test_backup_restores_original_credential_and_rejects_missing_file_before_restore(tmp_path):
    settings, _, cloud, store = setup(tmp_path)
    cid = asyncio.run(active(store))
    asyncio.run(store.bind(cid, 2, ACTOR))
    original_file = tmp_path / "volcengine-projects" / (store._row(cid)["active_ref"] + ".sealed")
    app = create_app(settings)
    with TestClient(app) as c:
        enroll_super(c, app)
        app.state.volcengine.transport = httpx.MockTransport(cloud)
        manager = app.state.backup
        backup_id = manager.run_backup()["lastRun"]["backupId"]
        asyncio.run(store.stage("drama", pair("a2")))
        asyncio.run(store.change(cid, 4, "activate", ACTOR))
        original_data = original_file.read_bytes()
        original_file.unlink()
        with pytest.raises(ApiError) as missing:
            asyncio.run(manager.restore_backup(backup_id, actor="owner", source_ip=None))
        assert missing.value.code == "admin_backup_project_key_mismatch"
        assert store.client.asset_binding("drama")[1].access == pair("a2").access
        original_file.write_bytes(original_data)
        result = asyncio.run(manager.restore_backup(backup_id, actor="owner", source_ip=None))
        assert result["restored"] and result["rollbackBackupId"]
        assert store.client.asset_binding("drama")[1].access == pair("a").access
        assert c.get(ADMIN).status_code == 401


def test_blocked_success_response_preserves_upload_and_disabled_project_fails_closed(tmp_path):
    settings, db, cloud, store = setup(tmp_path)
    cid = asyncio.run(active(store))
    asyncio.run(store.bind(cid, 2, ACTOR))
    app = create_app(settings)
    with TestClient(app) as c:
        app.state.volcengine.transport = httpx.MockTransport(cloud)
        key_id, key = create_key(c, "drama")
        auth = {"Authorization": "Bearer " + key}
        url = "https://cdn.example.com/test.png"
        db.create_asset_record("assetrec_test", "drama", key_id, "tos", url, object_key="test.png", size_bytes=32)
        cloud.fault = "escaped"
        body = {"groupId": "group-1", "url": url, "uploadId": "assetrec_test"}
        result = c.post("/api/asset/create", headers=auth, json=body)
        assert result.status_code == 502 and result.json()["error"]["code"] == "volc_response_rejected"
        assert pair("a").access not in result.text
        record = db.get_asset_record("assetrec_test")
        assert record["status"] == "active" and record["asset_id"] is None
        assert not db.cleanup_candidates(hours=0)
        assert c.post("/api/asset/create", headers=auth, json=body).status_code == 404
        cloud.fault = ""
        asyncio.run(store.change(cid, 3, "disable", ACTOR))
        cloud.calls.clear()
        result = c.get("/api/asset-group/list", headers=auth)
        assert result.status_code == 503 and result.json()["error"]["code"] == "volc_project_credentials_unavailable"
        assert not cloud.calls
        c.cookies.clear()
        assert c.post("/api/internal/project/create", headers=auth, json={"name": "bad"}).status_code == 401


@pytest.mark.asyncio
async def test_late_forbidden_does_not_mark_replacement_unhealthy(tmp_path):
    settings, db, _, store = setup(tmp_path)
    cid = await active(store)
    await store.bind(cid, 2, ACTOR)
    with TestClient(create_app(settings)) as c:
        key_id, _ = create_key(c, "drama")
    await store.stage("drama", pair("a2"))

    async def delayed(request: httpx.Request):
        assert pair("a").access in request.headers["authorization"]
        await store.change(cid, 4, "activate", ACTOR)
        return httpx.Response(403, json={"message": "permission denied"})

    client = VolcengineClient(settings, db, httpx.MockTransport(delayed))
    result = await client.call("ListAssetGroups", {}, ApiPrincipal(key_id, "drama"))
    assert result.status_code == 403
    assert store._row(cid)["check_error"] is None and store._row(cid)["version"] == 2
    assert client.asset_binding("drama")[1].access == pair("a2").access
    await client.aclose()
    await store.client.aclose()


@pytest.mark.asyncio
async def test_discarding_a_rotation_does_not_replace_current_user(tmp_path):
    settings, _, _, store = setup(tmp_path)
    cid = await active(store)
    await store.stage("drama", pair("a2"))
    await store.change(cid, 3, "discard", ACTOR)
    event = store.history(cid)[0]
    assert event["version"] == 2 and event["action"] == "volc.discard"
    current = store._row(cid)
    assert current["enabled"] and current["version"] == 1 and not current["pending_ref"]
    settings.volcengine_project_encryption_key = None
    assert store.required() and store.list_credentials(admin=False)[0]["checkError"]
    with pytest.raises(ApiError):
        await store.bind(cid, 4, ACTOR)
    await store.client.aclose()
