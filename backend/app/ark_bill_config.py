"""Super-admin split bill configuration. One authenticated snapshot per SQLite database."""

import hashlib
import json
import re
import secrets
from dataclasses import dataclass, field

from . import ark_key_bills
from .errors import ApiError
from .schemas import ArkBillAction


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError
        result[k] = v
    return result


def _valid_key(value):
    return isinstance(value, str) and re.fullmatch(r"[!-~]{1,256}", value) and not value.startswith("vap_live_")


def _validate(sources):
    channels, owners = set(), set()
    for source in sources:
        if not isinstance(source, dict) or set(source) != {"owner_id", "ak", "sk", "channels", "enabled"}:
            raise ValueError
        owner = source["owner_id"]
        if not re.fullmatch(r"[1-9][0-9]{0,18}", owner) or owner in owners or type(source["enabled"]) is not bool:
            raise ValueError
        if not _valid_key(source["ak"]) or not _valid_key(source["sk"]):
            raise ValueError
        owners.add(owner)
        resources = set()
        if not isinstance(source["channels"], dict):
            raise ValueError
        for channel, ids in source["channels"].items():
            if channel in channels or not channel or not isinstance(ids, list) or not ids:
                raise ValueError
            channels.add(channel)
            for rid in ids:
                if (not isinstance(rid, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", rid)
                        or rid in resources or ark_key_bills.SECRET_LIKE.search(rid) or rid.startswith("ark-") or rid in (source["ak"], source["sk"])):
                    raise ValueError
                resources.add(rid)


@dataclass
class BillConfig:
    revision: str
    accounts: list = field(repr=False)
    origin: str = "console"
    invalid: bool = False

    @property
    def active(self):
        return [a for a in self.accounts if a["enabled"]]

    @property
    def status(self):
        return "invalid" if self.invalid else "ready" if self.active else "disabled"

    @property
    def mapping_hash(self):
        mapping = {s["owner_id"]: s["channels"] for s in self.active}
        return hashlib.sha256(json.dumps(mapping, sort_keys=True).encode()).hexdigest() if mapping else ""

    def public(self, db):
        channels = [dict(row) for row in db.execute("""
            SELECT id,project_name AS projectName,name FROM provider_channels
            WHERE provider='volcengine_ark' ORDER BY project_name,name,id
        """)]
        return {
            "revision": self.revision, "origin": self.origin, "configuration": self.status,
            "channels": channels,
            "accounts": [{
                "ownerId": a["owner_id"], "enabled": a["enabled"],
                "mappings": [{"channelId": ch, "resourceIds": ids} for ch, ids in a["channels"].items()],
            } for a in self.accounts],
        }


class BillConfigStore:
    def __init__(self, settings, vault):
        self.vault = vault
        self.initial_revision = secrets.token_hex(16)
        self.legacy = settings.volcengine_bill_accounts_json

    def load(self, db):
        row = db.execute("SELECT revision,ciphertext FROM ark_bill_config WHERE id=1").fetchone()
        if row:
            revision, ciphertext = row
            try:
                sources = json.loads(self.vault.open_record(f"ark-bills:{revision}", ciphertext))
                if not isinstance(sources, list):
                    raise ValueError
                _validate(sources)
                return BillConfig(revision, sources)
            except (ApiError, ValueError, TypeError, RecursionError):
                # Never silently replace an unreadable configuration with legacy credentials.
                return BillConfig(revision, [], invalid=True)
        return self.legacy_config()

    def legacy_config(self):
        if not self.legacy:
            return BillConfig(self.initial_revision, [], "none")
        try:
            sources = json.loads(self.legacy.get_secret_value(), object_pairs_hook=_unique)
            if not isinstance(sources, list) or not sources:
                raise ValueError
            for item in sources:
                if not isinstance(item, dict) or "enabled" in item:
                    raise ValueError
                item["enabled"] = True
            _validate(sources)
            return BillConfig(self.initial_revision, sources, "environment")
        except (ValueError, TypeError, RecursionError):
            return BillConfig(self.initial_revision, [], "environment", True)

    def current(self, db, revision):
        row = db.execute("SELECT revision FROM ark_bill_config WHERE id=1").fetchone()
        return revision == (row[0] if row else self.initial_revision)

    def prepare(self, db, payload: ArkBillAction):
        config = self.load(db)
        if config.invalid and config.origin == "console":
            raise ApiError("分账配置无法解密，请核对供应商加密密钥和备份", 503, "ark_bill_config_locked")
        if config.revision != payload.revision:
            raise ApiError("配置已更新，请刷新后重新核对", 409, "ark_bill_conflict")
        owner = payload.owner_id
        old = next((s for s in config.accounts if s["owner_id"] == owner), None)
        action = payload.action
        if action == "create" and old:
            raise ApiError("该归属账号已存在，请编辑原账号", 409, "ark_bill_duplicate")
        if action not in ("create", "test") and not old:
            raise ApiError("分账账号不存在，请刷新", 404, "ark_bill_missing")
        source = dict(old or {"owner_id": owner})
        editing = action in ("create", "update")
        if not editing and (payload.mappings is not None or payload.enabled is not None):
            raise ApiError("请单独保存账号修改", 422, "ark_bill_action_invalid")
        if payload.ak is not None or payload.sk is not None:
            if not (editing or action == "test") or not payload.ak or not payload.sk:
                raise ApiError("请同时填写只读 AK 和 SK", 422, "ark_bill_keys_invalid")
            source.update(ak=payload.ak.get_secret_value(), sk=payload.sk.get_secret_value())
        if not _valid_key(source.get("ak")) or not _valid_key(source.get("sk")):
            raise ApiError("请填写有效的只读 AK 和 SK", 422, "ark_bill_keys_invalid")
        if action == "test":
            return source
        if editing:
            if payload.mappings is None or payload.enabled is None:
                raise ApiError("请设置启用状态和渠道映射", 422, "ark_bill_incomplete")
            source["channels"] = {m.channel_id: m.resource_ids for m in payload.mappings}
            source["enabled"] = payload.enabled
            if len(source["channels"]) != len(payload.mappings):
                raise ApiError("同一渠道的资源 ID 请填在同一行", 422, "ark_bill_duplicate_channel")
        elif action != "delete":
            source["enabled"] = action == "enable"
        if editing or action == "enable":
            available = {r[0] for r in db.execute("SELECT id FROM provider_channels WHERE provider='volcengine_ark'")}
            if not source["channels"].keys() <= available:
                raise ApiError("只能选择现有国内方舟渠道", 422, "ark_bill_channel_invalid")
            bindings = dict(db.execute("SELECT resource_hash,project_name FROM ark_official_keys WHERE owner_id=?", (owner,)))
            if any(ark_key_bills.conflicting_channels(db, source, bindings)):
                raise ApiError("已登记官 Key 的资源只能映射到原项目渠道", 409, "ark_key_channel_conflict")
        sources = [s for s in config.accounts if s != old]
        if action != "delete":
            sources.append(source)
        try:
            _validate(sources)
        except ValueError:
            raise ApiError("请检查资源 ID 格式、账号内重复资源或其他账号已绑定的渠道", 422,
                           "ark_bill_mapping_invalid") from None
        revision = secrets.token_hex(16)
        token = self.vault.seal_record(f"ark-bills:{revision}", json.dumps(sources).encode())
        db.execute("""INSERT INTO ark_bill_config(id,revision,ciphertext) VALUES (1,?,?)
                      ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,ciphertext=excluded.ciphertext""",
                   (revision, token))
        return BillConfig(revision, sources).public(db)
