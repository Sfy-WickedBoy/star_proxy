import asyncio
import json
import secrets
import time

import httpx
import pytest
from cryptography.fernet import Fernet

from app.credential_checks import verify_provider_key
from app.errors import ApiError
from app.schemas import ArkBillAction
from conftest import build_settings
from test_ark_bills import DAY, NOW, RID, line, response, rig
from test_onboarding import center

URL = "/api/internal/volcengine/bill-accounts"
REPORT = "/api/internal/billing/ark-reconciliation"


@pytest.fixture
def account(center, monkeypatch):
    center.prepare()
    service = center.state.ark_bills
    service.transport = httpx.MockTransport(lambda _: response([]))
    claim = service._claim
    monkeypatch.setattr(service, "_claim", lambda _: claim(NOW.replace(hour=8)))
    data = center.owner.get(URL).json()
    assert data["origin"] == "none" and not data["accounts"]
    return {
        "action": "create", "ownerId": "123456", "revision": data["revision"], "enabled": True,
        "ak": secrets.token_hex(), "sk": secrets.token_hex(),
        "mappings": [{"channelId": data["channels"][0]["id"], "resourceIds": [RID, "old-id"]}],
    }


def post(center, data, **changes):
    return center.owner.post(URL, json={**data, **changes, **center.auth()})


def test_admin_security_and_validation(center, account):
    owner, worker = center.owner, center.worker
    auth = center.auth()
    body = {**account, **auth}
    assert worker.get(URL).status_code == 403
    assert worker.post(URL, json=body).status_code == 403
    assert owner.post(URL, json=body, headers={"X-CSRF-Token": "bad"}).status_code == 403
    assert owner.post(URL, json={**body, "currentPassword": "bad"}).status_code == 401
    assert owner.post(URL, json={**body, "totpCode": "nototp"}).status_code == 401
    for changes in [
        {"ak": None}, {"sk": "bad key"}, {"enabled": None}, {"mappings": None},
        {"mappings": [{"channelId": "foreign", "resourceIds": [RID]}]},
        {"mappings": account["mappings"] * 2},
        {"mappings": [{**account["mappings"][0], "resourceIds": [RID, RID]}]},
        {"ownerId": "abc"}, {"action": "test"}, {"unknown": account["sk"]},
    ]:
        result = post(center, account, **changes)
        assert result.status_code == 422
        assert account["sk"] not in result.text
    assert not owner.get(URL).json()["accounts"]


def test_lifecycle_and_live_worker(center, account):
    owner, worker = center.owner, center.worker
    service = center.state.ark_bills
    saved = post(center, account)
    assert saved.status_code == 200
    data = saved.json()
    assert data["origin"] == "console" and data["configuration"] == "ready"
    assert data["accounts"] == [{"ownerId": "123456", "enabled": True, "mappings": account["mappings"]}]
    assert post(center, account).status_code == 409
    assert post(center, account, revision=data["revision"]).status_code == 409
    assert post(center, account, revision=data["revision"], ownerId="234567").status_code == 422
    assert worker.get(REPORT).json()["configuration"] == "ready"
    with center.db.connect() as db:
        token = db.execute("SELECT ciphertext FROM ark_bill_config").fetchone()[0]
        verify_provider_key(db, center.state.settings)
        with pytest.raises(ValueError):
            verify_provider_key(db, build_settings(center.db.path, provider_credential_encryption_key=Fernet.generate_key()))
    for key in ("ak", "sk"):
        assert account[key] not in token + saved.text + owner.get(URL).text + owner.get("/api/internal/admin/audits").text
    assert RID not in owner.get("/api/internal/admin/audits").text
    seen = []

    def handler(request):
        seen.append(account["ak"] in request.headers["Authorization"])
        return response([line()])

    service.transport = httpx.MockTransport(handler)
    service.enqueue(service.latest())
    end = time.monotonic() + 6
    while time.monotonic() < end and service.report()["state"] != "done":
        time.sleep(0.04)
    assert seen == [True] and service.report()["rows"][0]["lines"] == 1
    assert RID not in worker.get(REPORT).text
    center.db.initialize()
    center.db.initialize()
    assert owner.get(URL).json() == data
    base = {"ownerId": "123456", "revision": data["revision"]}
    edited = post(center, base, action="update", enabled=True, mappings=[
        {**account["mappings"][0], "resourceIds": ["new-id"]},
    ]).json()
    assert service.report()["mappingChanged"]
    assert post(center, base, revision=edited["revision"], action="test").json()["hasData"]
    assert seen == [True, True]
    rotated = post(center, base, revision=edited["revision"], action="update", enabled=True,
                   mappings=account["mappings"], ak=secrets.token_hex(), sk=secrets.token_hex()).json()
    assert post(center, base, revision=rotated["revision"], action="test").is_success
    assert seen[-1] is False
    for action, status in (("disable", "disabled"), ("enable", "ready"), ("delete", "disabled")):
        result = post(center, base, revision=owner.get(URL).json()["revision"], action=action)
        assert result.json()["configuration"] == status
        assert service.report()["configuration"] == status
    assert service.report()["rows"] and not owner.get(URL).json()["accounts"]


def test_probe_is_read_only_and_redacted(center, account, caplog):
    draft = {k: account[k] for k in ("revision", "ownerId", "ak", "sk")}
    calls = []
    answers = [response([]), httpx.Response(403, text=account["sk"]),
               response([line(OwnerID="999")]), httpx.ConnectTimeout(account["ak"])]

    def handler(request):
        calls.append((request.url.host, request.url.params["Action"], json.loads(request.content)["Limit"]))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    center.state.ark_bills.transport = httpx.MockTransport(handler)
    assert post(center, draft, action="test").json() == {"hasData": False}
    for code in ("ark_bill_probe_failed", "ark_bill_probe_failed", "ark_bill_network"):
        result = post(center, draft, action="test")
        assert result.status_code == 502 and result.json()["error"]["code"] == code
        assert account["ak"] not in result.text + caplog.text and account["sk"] not in result.text + caplog.text
    assert calls == [("open.volcengineapi.com", "ListSplitBillDetail", 1)] * 4
    audit = center.owner.get("/api/internal/admin/audits").json()["audits"]
    assert any(a["action"] == "ark.bill.test" and a["outcome"] == "failure" for a in audit)
    assert not center.owner.get(URL).json()["accounts"]
    assert not center.state.ark_bills.report()["history"]


def test_env_takeover_old_db_and_unreadable_backup(rig):
    _, service, _ = rig
    with service.database.connect() as db:
        db.execute("DROP TABLE ark_bill_config")
    service.database.initialize()
    service.database.initialize()
    with service.database.connect() as db:
        legacy = service.config.load(db)
        assert legacy.origin == "environment"
        payload = ArkBillAction(action="disable", revision=legacy.revision, ownerId="123456",
                                currentPassword=secrets.token_hex(), totpCode="unused")
        service.config.prepare(db, payload)
    assert service.report()["configuration"] == "disabled"
    with service.database.connect() as db:
        db.execute("UPDATE ark_bill_config SET revision='broken'")
        with pytest.raises(ValueError):
            verify_provider_key(db, service.config.vault.settings.model_copy(update={"database_path": service.database.path}))
    assert service.report()["configuration"] == "invalid"
    with service.database.connect() as db:
        with pytest.raises(ApiError, match="无法解密"):
            service.config.prepare(db, payload)


def test_concurrent_change_requeues_without_publishing(rig):
    _, service, _ = rig

    def change_during_pull(_):
        with service.database.connect() as db:
            service.config.prepare(db, ArkBillAction(
                action="disable", revision=service.config.initial_revision, ownerId="123456",
                currentPassword=secrets.token_hex(), totpCode="unused"))
        return response([line()])

    service.transport = httpx.MockTransport(change_during_pull)
    service.enqueue(service.latest())
    assert service._claim(NOW.replace(hour=8)) == DAY
    asyncio.run(service.sync(DAY))
    report = service.report()
    assert report["configuration"] == "disabled" and report["state"] == "queued" and not report["rows"]


def test_direct_only_and_legacy_preflight(center, account):
    from scripts.platform_setup import check_ark

    saved = post(center, account, mappings=[])
    assert saved.status_code == 200
    assert saved.json()["accounts"][0]["mappings"] == []
    with center.db.connect() as db:
        report = check_ark(db, center.state.settings)
        assert report["billing"] == "ready" and report["billingAccounts"] == 1
    assert center.worker.get("/api/internal/ark-keys", params={"month": DAY[:7]}).json()["accounts"] == ["123456"]


def test_mapping_must_match_registered_official_key(center, account, monkeypatch):
    from app import ark_key_bills

    def conflict(db, source, bindings):
        assert source["owner_id"] == "123456"
        return iter(["resource"])

    monkeypatch.setattr(ark_key_bills, "conflicting_channels", conflict)
    denied = post(center, account)
    assert denied.status_code == 409 and denied.json()["error"]["code"] == "ark_key_channel_conflict"
    assert not center.owner.get(URL).json()["accounts"]
