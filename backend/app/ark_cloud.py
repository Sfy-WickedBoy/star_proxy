"""Single-instance IAM provisioning. A database backup is never permission to replay a cloud write."""
import asyncio
import json
import logging
import re
import threading
import time
from collections import OrderedDict
from copy import deepcopy
from uuid import uuid4

import httpx

from .ark_bill_config import _unique
from .ark_cloud_api import ArkControl, CloudIssue
from .ark_key_bills import SECRET_LIKE
from .errors import ApiError
from .project_secrets import ProjectKeys

log = logging.getLogger(__name__)
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
PREVIEW_TTL = 600


def _accounts(secret):
    entries = json.loads(secret.get_secret_value(), object_pairs_hook=_unique)
    if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
        raise ValueError
    accounts = {}
    for item in entries:
        if not isinstance(item, dict) or set(item) != {"owner_id", "ak", "sk", "templates"}:
            raise ValueError
        owner = item["owner_id"]
        if not re.fullmatch("[1-9][0-9]{0,18}", owner) or owner in accounts:
            raise ValueError
        keys = ProjectKeys(item["ak"], item["sk"])
        templates = item["templates"]
        if not isinstance(templates, dict) or not 1 <= len(templates) <= 50:
            raise ValueError
        for name, spec in templates.items():
            if (not IDENT.fullmatch(name) or not isinstance(spec, dict)
                    or set(spec) != {"policy", "models", "activate"}
                    or not IDENT.fullmatch(spec["policy"])
                    or type(spec["activate"]) is not bool
                    or not isinstance(spec["models"], dict) or not 1 <= len(spec["models"]) <= 20
                    or not all(MODEL.fullmatch(k) and MODEL.fullmatch(v) for k, v in spec["models"].items())):
                raise ValueError
            public = [name, spec["policy"], *spec["models"], *spec["models"].values()]
            if any(SECRET_LIKE.search(field) or field in (keys.access, keys.secret) for field in public):
                raise ValueError
        accounts[owner] = (keys, templates)
    return accounts


def _models(db):
    return {r[0] for r in db.execute(
        "SELECT alias FROM model_catalog WHERE provider='volcengine_ark' AND enabled=1")}


def _conflict():
    return ApiError("批次、模板或任务状态已经变化，请刷新并重新预览", 409, "cloud_conflict")


class ArkCloud:
    def __init__(self, signer, gate, *, transport=None):
        self.signer = signer
        self.database = signer.database
        self.gate = gate
        self.transport = transport
        self.accounts = {}
        self.previews = OrderedDict()
        self.lock = threading.Lock()
        self.configuration = "disabled"
        raw = signer.settings.volcengine_provision_accounts_json
        if raw:
            try:
                self.accounts = _accounts(raw)
                self.configuration = "ready"
            except (ValueError, TypeError, ApiError, RecursionError):
                self.configuration = "invalid"

    def recover(self):
        with self.database.connect() as db:
            db.execute("""UPDATE ark_cloud_jobs SET state='review',error_code='interrupted',revision=revision+1,
                          updated_at=CURRENT_TIMESTAMP WHERE state IN ('queued','running')""")

    def inventory(self):
        with self.database.connect() as db:
            db.execute("BEGIN")
            allowed = _models(db)
            accounts = [{"ownerId": owner, "templates": [
                {"name": name, **spec, "available": spec["models"].keys() <= allowed}
                for name, spec in templates.items()]} for owner, (_, templates) in self.accounts.items()]
            jobs = [{
                "id": r["id"], "batchId": r["batch_id"], "ownerId": r["owner_id"], "project": r["project"],
                "username": r["username"], "state": r["state"], "step": r["step"], "operation": r["operation"],
                "error": r["error_code"], "revision": r["revision"], "updatedAt": r["updated_at"],
                "canSuspend": bool(r["user_id"]), **json.loads(r["spec_json"]),
            } for r in db.execute("""
                SELECT * FROM ark_cloud_jobs ORDER BY created_at DESC,rowid DESC
            """)]
        return {"configuration": self.configuration, "accounts": accounts, "jobs": jobs}

    def _plan(self, db, targets):
        allowed = _models(db)
        projects, users, rows = set(), set(), []
        reserved = self.signer.settings.toc_shared_project_name.strip().lower()
        for target in targets:
            owner, name = target.ownerId, target.template
            if owner not in self.accounts or name not in self.accounts[owner][1]:
                raise ApiError("请选择已配置的主账号与项目模板", 422, "cloud_template")
            keys, templates = self.accounts[owner]
            spec = templates[name]
            if not spec["models"].keys() <= allowed:
                raise ApiError("模板含当前目录不可用的方舟型号，请先更新模板", 409, "cloud_catalog")
            project, user = target.project, target.username
            if (project.lower() in {"default", reserved} or user.lower() in {"admin", "root"}
                    or any(SECRET_LIKE.search(n) or n in (keys.access, keys.secret) for n in (project, user))):
                raise ApiError("请使用新的业务项目名和 IAM 用户名，禁止填写密钥或保留名称", 422, "cloud_reserved")
            if ((owner, project.lower()) in projects or (owner, user.lower()) in users or db.execute("""
                SELECT 1 FROM ark_cloud_jobs WHERE owner_id=? AND (project=? OR username=?) AND state!='cancelled'
                UNION ALL SELECT 1 FROM volcengine_credentials WHERE account_id=? AND
                    (upstream_name=? COLLATE NOCASE OR user_name=? COLLATE NOCASE)
                UNION ALL SELECT 1 FROM ark_official_keys WHERE owner_id=? AND cloud_project=? COLLATE NOCASE
                LIMIT 1
            """, (owner, project, user, owner, project, user, owner, project)).fetchone()):
                raise ApiError("批次或台账内已有同一主账号的项目或用户名，请更换名称", 409, "cloud_duplicate")
            projects.add((owner, project.lower()))
            users.add((owner, user.lower()))
            rows.append({**target.model_dump(), **spec})
        return rows

    def preview(self, actor, targets):
        with self.database.connect() as db:
            db.execute("BEGIN")
            plan = self._plan(db, targets)
        token = uuid4().hex
        with self.lock:
            # Keep the confirmation independent of any in-memory template or UI changes.
            self.previews[actor.session_id] = (token, time.monotonic() + PREVIEW_TTL, targets, deepcopy(plan))
            self.previews.move_to_end(actor.session_id)
            while len(self.previews) > 100:
                self.previews.popitem(last=False)
        return {"batchId": token, "plan": plan, "expiresIn": PREVIEW_TTL}

    def submit(self, actor, batch_id, audit):
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT COUNT(*) FROM ark_cloud_jobs WHERE batch_id=?", (batch_id,)).fetchone()[0]
            if existing:
                return {"batchId": batch_id, "count": existing, "duplicate": True}
            with self.lock:
                preview = self.previews.get(actor.session_id)
            if not preview or preview[0] != batch_id or time.monotonic() >= preview[1]:
                raise _conflict()
            plan = self._plan(db, preview[2])
            if plan != preview[3]:
                raise _conflict()
            for row in plan:
                spec = {field: row[field] for field in ("template", "policy", "models", "activate")}
                job_id = uuid4().hex
                db.execute("""
                    INSERT INTO ark_cloud_jobs(id,batch_id,owner_id,project,username,spec_json,actor_id,
                                               operation,state,step) VALUES (?,?,?,?,?,?,?,'create','queued','preflight')
                """, (job_id, batch_id, row["ownerId"], row["project"], row["username"], json.dumps(spec), actor.id))
                audit(db, job_id, {"batch": batch_id, "template": row["template"], "models": list(row["models"])})
        return {"batchId": batch_id, "count": len(plan), "duplicate": False}

    def manage(self, actor, action, jobs, audit):
        if len({item.id for item in jobs}) != len(jobs):
            raise _conflict()
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for item in jobs:
                row = db.execute("SELECT * FROM ark_cloud_jobs WHERE id=? AND revision=?",
                                 (item.id, item.revision)).fetchone()
                if row is None:
                    raise _conflict()
                state, operation, step = row["state"], row["operation"], row["step"]
                valid = {
                    "cancel": state in ("queued", "failed") and step == "preflight" and operation == "create",
                    "retry": state == "failed",
                    "inspect": state in ("review", "failed", "active", "suspended"),
                    "suspend": state in ("active", "failed", "review") and bool(row["user_id"]),
                    "resume": state == "suspended",
                }
                if not valid[action]:
                    raise _conflict()
                if action != "cancel" and row["owner_id"] not in self.accounts:
                    raise ApiError("请先恢复该主账号的服务端开户配置", 409, "cloud_configuration")
                if action in ("suspend", "resume"):
                    operation, step = action, "permissions"
                target = "cancelled" if action == "cancel" else "queued"
                db.execute("""
                    UPDATE ark_cloud_jobs SET state=?,operation=?,step=?,actor_id=?,inspect_only=?,error_code=NULL,
                    updated_at=CURRENT_TIMESTAMP,revision=revision+1 WHERE id=?
                """, (target, operation, step, actor.id, action == "inspect", item.id))
                audit(db, item.id, {"from": state, "action": action, "revision": item.revision + 1})
        return {"count": len(jobs)}

    def _claim(self):
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM ark_cloud_jobs WHERE state='queued' ORDER BY updated_at,rowid LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE ark_cloud_jobs SET state='running',revision=revision+1,updated_at=CURRENT_TIMESTAMP "
                       "WHERE id=?", (row["id"],))
        return dict(row)

    def _record(self, job, state, step, code=None, user_id=None):
        with self.database.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute("""
                UPDATE ark_cloud_jobs SET state=?,step=?,error_code=?,user_id=COALESCE(?,user_id),
                revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=? AND state='running'
            """, (state, step, code, user_id, job["id"]))
            if updated.rowcount != 1:
                raise CloudIssue("interrupted", True)
            self.database.write_admin_audit(
                actor="ark-worker", actor_id=job["actor_id"], source_ip=None, user_agent=None,
                action="ark.cloud.step", target_type="ark_cloud_job", target_id=job["id"], connection=db,
                outcome="failure" if state in ("failed", "review") else "success",
                after={"step": step, "operation": job["operation"], "state": state, "error": code},
            )
        job["step"] = step

    def _check(self, job, spec, inspect):
        account = self.accounts.get(job["owner_id"])
        if account is None:
            raise CloudIssue("configuration")
        with self.database.connect() as db:
            if not db.execute("SELECT 1 FROM admin_users WHERE id=? AND role='super_admin' AND status='active'"
                              " AND totp_enabled_at IS NOT NULL AND must_change_password=0", (job["actor_id"],)).fetchone():
                raise CloudIssue("actor")
            if not inspect and job["operation"] != "suspend":
                expected = {k: v for k, v in spec.items() if k != "template"}
                if (account[1].get(spec["template"]) != expected or not spec["models"].keys() <= _models(db)):
                    raise CloudIssue("configuration")
        return account[0]

    async def execute(self, job):
        inspect = bool(job["inspect_only"])

        def checkpoint(step, uid=None):
            if step in ("project", "user", "base", "policy", "activate"):
                # The account could have been revoked while an earlier read was in flight.
                self._check(job, spec, inspect)
            self._record(job, "running", step, user_id=uid)

        try:
            spec = json.loads(job["spec_json"])
            keys = self._check(job, spec, inspect)
            async with asyncio.timeout(300), httpx.AsyncClient(
                transport=self.transport, timeout=20, trust_env=False, follow_redirects=False
            ) as client:
                api = ArkControl(self.signer, client, keys)
                state = await api.apply(job, spec, checkpoint, inspect_only=inspect)
            self._record(job, state, "done")
        except CloudIssue as exc:
            # A failed readback following an accepted write must go through a read-only inspection.
            uncertain = exc.uncertain or (inspect and exc.code not in ("incomplete", "inactive")) or (
                not inspect and job["step"] in ("project", "user", "base", "policy", "verify", "activate", "verify_models")
                and exc.code not in ("rejected", "limited")
            )
            self._record(job, "review" if uncertain else "failed", job["step"], exc.code)
        except Exception:
            self._record(job, "review", job["step"], "unexpected")

    async def run(self):
        if self.configuration != "ready":
            return
        while True:
            try:
                async with self.gate.background_activity():
                    job = self._claim()
                    if job:
                        await self.execute(job)
                await asyncio.sleep(0.25 if job else 2)
            except Exception:
                # Never log a remote exception or its request. Avoid replaying any interrupted write.
                log.warning("Ark provisioning paused after a local failure")
                await asyncio.sleep(5)
                async with self.gate.background_activity():
                    self.recover()
