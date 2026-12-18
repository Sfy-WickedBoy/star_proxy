"""Project-specific IAM identities. Network calls always precede the short write transaction."""
import hmac
import json
import re
import sqlite3
import uuid
from typing import Any

from .errors import ApiError
from .project_secrets import ProjectKeys, seal, unseal
from .volcengine import VolcengineClient


def conflict() -> ApiError:
    return ApiError("项目绑定或凭证版本已变化，请刷新后重试", 409, "volc_credential_conflict")


def _same_identity(row, identity: dict) -> bool:
    return all(row[k] == identity[k] for k in ("account_id", "user_id", "upstream_name"))


class ProjectCredentials:
    def __init__(self, client: VolcengineClient):
        self.client = client
        self.db = client.database
        self.settings = client.settings

    def required(self) -> bool:
        if self.settings.volcengine_project_encryption_key:
            return True
        with self.db.connect() as db:
            return bool(db.execute("SELECT 1 FROM volcengine_credentials LIMIT 1").fetchone())

    async def stage(self, name: str, keys: ProjectKeys) -> str:
        """Only called from a server TTY. Neither registration nor rotation activates a key."""
        if not re.fullmatch("[A-Za-z0-9._-]{1,64}", name) or name in (".", ".."):
            raise ApiError("火山 ProjectName 格式无效", 422, "volc_project_name_invalid")
        identity = await self.client.verify_binding(name, keys)
        with self.db.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM volcengine_credentials WHERE account_id=? AND "
                "(upstream_name=? COLLATE NOCASE OR user_id=?)",
                (identity["account_id"], name, identity["user_id"]),
            ).fetchone()
            if existing and not _same_identity(existing, identity):
                raise ApiError("该账号的项目或 IAM 用户已登记到其他绑定", 409, "volc_identity_conflict")
            if existing and existing["pending_ref"]:
                raise ApiError("已有待确认版本，请先在控制台确认或撤回", 409, "volc_pending_exists")
            cid = existing["id"] if existing else uuid.uuid4().hex
            ref = seal(self.settings, {**identity, "id": cid}, keys)
            if existing:
                db.execute("UPDATE volcengine_credentials SET pending_ref=?,revision=revision+1 WHERE id=?", (ref, cid))
            else:
                db.execute(
                    "INSERT INTO volcengine_credentials(id,account_id,user_id,user_name,upstream_name,pending_ref) "
                    "VALUES (:id,:account_id,:user_id,:user_name,:upstream_name,:ref)",
                    {**identity, "id": cid, "ref": ref},
                )
            self.db.write_admin_audit(
                connection=db, actor="server-cli", actor_id=None, source_ip=None, user_agent=None,
                action="volc.stage", target_type="volc_credential", target_id=cid,
                after={"projectName": name, "rotation": bool(existing), "version": existing["version"] + 1 if existing else 1},
            )
        return cid

    def list_credentials(self, *, admin: bool) -> list[dict]:
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT v.*,p.name AS local_name FROM volcengine_credentials v "
                "LEFT JOIN projects p ON p.volc_credential_id=v.id ORDER BY v.created_at DESC,v.id"
            ).fetchall()
        result = []
        for row in rows:
            if not admin and (row["local_name"] or not row["enabled"]):
                continue
            item = {
                "id": row["id"], "revision": row["revision"], "accountSuffix": row["account_id"][-4:],
                "projectName": row["upstream_name"], "userName": row["user_name"],
                "checkError": row["check_error"], "checkedAt": row["checked_at"],
            }
            if not self.settings.volcengine_project_encryption_key:
                item["checkError"] = "服务器缺少火山项目加密密钥"
            if admin:
                item.update(localName=row["local_name"], enabled=bool(row["enabled"]),
                            pending=bool(row["pending_ref"]), version=row["version"])
            result.append(item)
        return result

    def history(self, cid: str) -> list[dict]:
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT action,actor,created_at AS createdAt,outcome,after_json FROM admin_audit_logs "
                "WHERE target_type='volc_credential' AND target_id=? ORDER BY id DESC LIMIT 30", (cid,)
            ).fetchall()
        events = []
        for row in rows:
            event = dict(row)
            details = json.loads(event.pop("after_json") or "{}")
            event["version"] = details.get("version")
            events.append(event)
        return events

    def _row(self, cid: str, revision: int | None = None) -> sqlite3.Row:
        with self.db.connect() as db:
            row = db.execute("SELECT * FROM volcengine_credentials WHERE id=?", (cid,)).fetchone()
        if row is None:
            raise ApiError("火山项目凭证不存在", 404, "volc_credential_missing")
        if revision is not None and row["revision"] != revision:
            raise conflict()
        return row

    async def _validate(self, row: sqlite3.Row, *, pending: bool, actor: dict) -> str:
        ref = row["pending_ref" if pending else "active_ref"]
        if not ref:
            raise conflict()
        try:
            keys = unseal(self.settings, row, ref)
            identity = await self.client.verify_binding(row["upstream_name"], keys)
            if not _same_identity(row, identity):
                raise ApiError("火山凭证所属账号、用户或项目已变化", 409, "volc_identity_changed")
            return identity["user_name"]
        except ApiError as error:
            with self.db.connect() as db:
                if not pending:
                    db.execute(
                        "UPDATE volcengine_credentials SET checked_at=CURRENT_TIMESTAMP,check_error=? "
                        "WHERE id=? AND revision=?", (error.message, row["id"], row["revision"]),
                    )
                self.db.write_admin_audit(
                    **actor, connection=db, action="volc.check", target_type="volc_credential",
                    target_id=row["id"], outcome="failure",
                    after={"code": error.code, "pending": pending, "version": row["version"] + int(pending)},
                )
            raise

    async def change(self, cid: str, revision: int, operation: str, actor: dict) -> None:
        row = self._row(cid, revision)
        version = row["version"]
        if operation == "activate":
            user = await self._validate(row, pending=True, actor=actor)
            # Rotation never re-enables a deliberately disabled project.
            updates = ("active_ref=pending_ref,pending_ref=NULL,version=version+1,"
                       "enabled=CASE WHEN active_ref IS NULL THEN 1 ELSE enabled END")
            version += 1
        elif operation in ("enable", "check"):
            user = await self._validate(row, pending=False, actor=actor)
            updates = "enabled=1" if operation == "enable" else "enabled=enabled"
        elif operation == "disable" and row["enabled"]:
            updates = "enabled=0"
        elif operation == "discard" and row["pending_ref"]:
            updates = "pending_ref=NULL"
            version += 1
        else:
            raise conflict()
        with self.db.connect() as db:
            args: list[Any] = []
            sql = "DELETE FROM volcengine_credentials"
            if operation != "discard" or row["active_ref"]:
                if operation in ("activate", "enable", "check"):
                    updates += ",user_name=?,checked_at=CURRENT_TIMESTAMP,check_error=NULL"
                    args.append(user)
                sql = f"UPDATE volcengine_credentials SET {updates},revision=revision+1"
            if not db.execute(sql + " WHERE id=? AND revision=?", (*args, cid, revision)).rowcount:
                raise conflict()
            action = "rotate" if operation == "activate" and row["active_ref"] else operation
            self.db.write_admin_audit(
                **actor, connection=db, action=f"volc.{action}", target_type="volc_credential",
                target_id=cid, after={"version": version, "projectName": row["upstream_name"]},
            )

    def match_for_order(self, project: str, keys: ProjectKeys) -> sqlite3.Row:
        """A TXT upload cannot create or rotate a registered identity."""
        with self.db.connect() as db:
            candidates = db.execute(
                "SELECT * FROM volcengine_credentials WHERE upstream_name=? AND enabled=1",
                (project,),
            ).fetchall()
        for row in candidates:
            active = unseal(self.settings, row, row["active_ref"])
            if hmac.compare_digest(active.access, keys.access) and hmac.compare_digest(active.secret, keys.secret):
                return row
        raise ApiError("请先登记并启用与 TXT 一致的火山项目专属凭证", 422, "volc_credential_required")

    async def verify_for_order(self, cid: str, project: str, actor: dict) -> sqlite3.Row:
        row = self._row(cid)
        if not row["enabled"] or row["upstream_name"] != project:
            raise conflict()
        await self._validate(row, pending=False, actor=actor)
        return row

    @staticmethod
    def attach_to_order(db: sqlite3.Connection, project: str, verified: sqlite3.Row) -> None:
        # Only attach the exact version verified outside this write transaction.
        if not db.execute(
            "UPDATE volcengine_credentials SET checked_at=CURRENT_TIMESTAMP,check_error=NULL,revision=revision+1 "
            "WHERE id=? AND revision=? AND enabled=1 AND upstream_name=? "
            "AND NOT EXISTS(SELECT 1 FROM projects WHERE volc_credential_id=?)",
            (verified["id"], verified["revision"], project, verified["id"]),
        ).rowcount:
            raise conflict()
        if not db.execute("UPDATE projects SET volc_credential_id=? WHERE name=? AND volc_credential_id IS NULL",
                          (verified["id"], project)).rowcount:
            raise conflict()

    async def bind(self, cid: str, revision: int, actor: dict, *, display: str | None = None,
                   description: str = "", migrate: str | None = None) -> dict:
        row = self._row(cid, revision)
        if not row["enabled"]:
            raise conflict()
        name = row["upstream_name"]
        if migrate is not None and self.settings.has_asset_mapping(migrate):
            raise ApiError("请先核对并移除该项目的旧 Key 账号映射", 409, "volc_legacy_mapping_active")
        if migrate is not None and migrate != name:
            raise ApiError("旧项目名必须与火山项目名完全一致", 409, "volc_migration_mismatch")
        with self.db.connect() as db:
            if db.execute("SELECT 1 FROM projects WHERE volc_credential_id=?", (cid,)).fetchone():
                raise conflict()
            legacy = db.execute(
                "SELECT name FROM projects WHERE name=? AND volc_credential_id IS NULL", (name,)
            ).fetchone()
        if legacy:
            # Prove ownership using the ORIGINAL credential before touching historical records.
            with self.db.connect() as db:
                order = db.execute("SELECT credential_ref FROM customer_onboardings WHERE linked_project=?",
                                   (name,)).fetchone()
            if order:
                profile = self.client.onboarding_identity(order["credential_ref"], name)
                if "credential_id" in profile:
                    raise conflict()
                old = await self.client.get_project(
                    name, credentials=(profile["access_key_id"], profile["secret_access_key"])
                )
            else:
                old = await self.client.get_project(name)
            if not old or old["ProjectName"] != name or not old.get("AccountID"):
                raise ApiError("无法核实旧项目主账号，请检查原全局凭证", 409, "volc_migration_unverified")
            if str(old["AccountID"]) == row["account_id"]:
                if migrate is None:
                    raise ApiError("该火山项目已经存在，请在原项目上绑定专属凭证", 409, "volc_migration_required")
            elif migrate is not None:
                raise ApiError("不能把旧项目迁移到其他火山主账号", 409, "volc_migration_mismatch")
        elif migrate is not None:
            raise conflict()
        user = await self._validate(row, pending=False, actor=actor)
        try:
            with self.db.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute(
                    "SELECT 1 FROM customer_onboardings WHERE stage='project' "
                    "AND (project_name=? OR iam_credential_id=?)", (name, cid),
                ).fetchone():
                    raise ApiError("请在客户开通中心确认此项目", 409, "onboarding_pending")
                if migrate is not None:
                    self.db.check_project_ready(db, migrate)
                if not db.execute(
                    "UPDATE volcengine_credentials SET checked_at=CURRENT_TIMESTAMP,check_error=NULL,user_name=?,"
                    "revision=revision+1 WHERE id=? AND revision=? AND enabled=1", (user, cid, revision)
                ).rowcount:
                    raise conflict()
                if migrate is not None:
                    if not db.execute("UPDATE projects SET volc_credential_id=? WHERE name=? AND volc_credential_id IS NULL",
                                      (cid, migrate)).rowcount:
                        raise conflict()
                    local = migrate
                else:
                    collision = db.execute("SELECT 1 FROM projects WHERE name=? COLLATE NOCASE", (name,)).fetchone()
                    local = f"{name[:51]}-{cid[:12]}" if collision else name
                    db.execute(
                        "INSERT INTO projects(name,display_name,description,volc_credential_id) VALUES (?,?,?,?)",
                        (local, display or local, description, cid),
                    )
                project = dict(db.execute(
                    "SELECT name,display_name AS displayName,description FROM projects WHERE name=?", (local,)
                ).fetchone())
                self.db.write_admin_audit(
                    **actor, connection=db, action="project.migrate" if migrate else "project.create",
                    target_type="project", target_id=local, after={**project, "credentialId": cid},
                )
                self.db.write_admin_audit(
                    **actor, connection=db, action="volc.bind", target_type="volc_credential",
                    target_id=cid, after={"localName": local, "version": row["version"]},
                )
                return project
        except sqlite3.IntegrityError:
            raise conflict() from None
