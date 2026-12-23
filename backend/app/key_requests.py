"""Customer applications contain proposals and approvals, never usable secrets."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator

from . import enterprise
from .billing import micros_to_yuan, yuan_to_micros
from .errors import ApiError
from .network_policy import covers_all_addresses, normalize_networks
from .onboarding import StrictForm
from .schemas import PROJECT_NAME_PATTERN
from .toc_auth import TocPrincipal

ACTIVE = "('pending','needs_info','preparing','approved')"
CLAIM_SECONDS = 24 * 60 * 60
Kind = Literal["personal_key", "enterprise_key", "enterprise_first", "credit"]
Money = Annotated[str, Field(pattern=r"^(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,6})?$", max_length=16)]
Days = Annotated[int, Field(ge=1, le=365, strict=True)]
Project = Annotated[str, Field(min_length=1, max_length=64, pattern=PROJECT_NAME_PATTERN)]


def public_label(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    # These labels and explanations are shown to both parties. No pasted credentials or URLs.
    if (
        not text
        or not text.isprintable()
        or re.search(
            r"(?i)vap_live_|aklt|(?<![a-z0-9])sk[-_]|bearer\s|https?://|-----BEGIN|password|密码|授权码|"
            r"(?:api[_ -]?key|secret|token)\s*[:=：]|[a-z0-9_+/=-]{32,}",
            text,
        )
    ):
        raise ValueError("请填写简短的非敏感文字，不要包含凭据或链接")
    return text


def positive_amount(value: str) -> int:
    micros = yuan_to_micros(value)
    if micros <= 0:
        raise ApiError("申请额度必须大于零", 422, "request_amount_invalid")
    return micros


class Contents(StrictForm):
    name: str = Field(min_length=1, max_length=64)
    purpose: str = Field(min_length=1, max_length=160)
    company: str | None = Field(default=None, min_length=1, max_length=100)
    allowedIps: list[str] = Field(default_factory=list, max_length=64)
    days: Days | None = None
    amountYuan: Money | None = None

    _text = field_validator("name", "purpose", "company")(public_label)

    @field_validator("allowedIps")
    @classmethod
    def check_ips(cls, values: list[str]) -> list[str]:
        result = normalize_networks(values)
        if covers_all_addresses(result):
            raise ValueError("不能允许所有来源")
        return result

    def validate_kind(self, kind: str, *, combined: bool = False) -> None:
        if (
            (kind == "enterprise_first") != bool(self.company)
            or (kind == "credit") != (self.days is None)
            or (kind == "credit" and (self.allowedIps or not self.amountYuan))
            or (self.amountYuan and kind != "credit" and not (combined and kind == "personal_key"))
        ):
            raise ApiError("请核对企业、使用期限与额度字段", 422, "key_request_invalid")
        if self.amountYuan:
            positive_amount(self.amountYuan)


class Submit(Contents):
    kind: Kind
    newProject: bool = Field(default=False, strict=True)
    projectName: Project | None = None
    nonce: str = Field(pattern=r"^[a-zA-Z0-9_-]{16,64}$")

    @model_validator(mode="after")
    def check(self):
        if self.newProject and self.kind != "enterprise_first":
            raise ValueError("新项目必须申请独立项目的首把 Key")
        self.validate_kind(self.kind, combined=True)
        if (self.kind == "enterprise_key") != bool(self.projectName):
            raise ValueError("仅企业增发可以选择已授权项目")
        return self


class Version(StrictForm):
    revision: int = Field(strict=True, ge=1, le=2**53 - 1)


class Supplement(Contents, Version):
    pass


class Decision(Version):
    action: Literal["prepare", "return", "reject", "approve", "revoke"]
    currentPassword: SecretStr = Field(min_length=1, max_length=256)
    message: str | None = Field(default=None, min_length=1, max_length=160)
    projectName: Project | None = None
    days: Days | None = None
    qps: int | None = Field(default=None, ge=1, le=200, strict=True)
    amountYuan: Money | None = None
    scopeVersion: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    confirmed: bool = Field(default=False, strict=True)

    _text = field_validator("message")(public_label)

    @model_validator(mode="after")
    def check(self):
        if self.action in {"return", "reject", "revoke"} and not self.message:
            raise ValueError("请填写一条可向申请人展示的原因")
        if self.action == "approve" and (not self.confirmed or not self.scopeVersion):
            raise ValueError("请先核对当前身份、授权范围和限额")
        return self


class Claim(Version):
    currentPassword: SecretStr | None = Field(default=None, min_length=1, max_length=128)


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def conflict() -> ApiError:
    return ApiError("申请状态或授权范围已变更，请刷新核对", 409, "key_request_conflict")


def not_found() -> ApiError:
    return ApiError("找不到该申请", 404, "key_request_not_found")


def require_session(db: sqlite3.Connection, principal: TocPrincipal, now: int) -> sqlite3.Row:
    # Repeat inside the write transaction, after any password check.
    account = db.execute(
        """
        SELECT a.id,a.email_normalized,a.email_verified_at,a.password_hash,s.created_at AS signed_in
        FROM toc_sessions s JOIN toc_accounts a ON a.id=s.account_id
        WHERE s.id=? AND s.account_id=? AND s.revoked_at IS NULL AND a.status='active'
          AND CAST(s.idle_expires_at AS INTEGER)>? AND CAST(s.absolute_expires_at AS INTEGER)>?
    """,
        (principal.session_id, principal.account_id, now, now),
    ).fetchone()
    if not account:
        raise ApiError("请重新登录工作台", 401, "customer_session_required")
    return account


def record(db: sqlite3.Connection, row: sqlite3.Row, actor: str, actor_id: str) -> None:
    db.execute(
        """
        INSERT INTO key_request_events(request_id,revision,actor_type,actor_id,status,message,created_at)
        VALUES(?,?,?,?,?,?,?)
    """,
        (row["id"], row["revision"], actor, actor_id, row["status"], row["message"], row["updated_at"]),
    )


def get(db: sqlite3.Connection, request_id: str, owner: TocPrincipal | None = None) -> sqlite3.Row:
    row = db.execute("SELECT * FROM key_requests WHERE id=?", (request_id,)).fetchone()
    if not row or (
        owner
        and (
            row["account_id"] != owner.account_id
            or (owner.application_only and (row["kind"] != "enterprise_first" or row["scope"] == "new_project"))
        )
    ):
        raise not_found()
    return row


def current(row: sqlite3.Row, now: int) -> str:
    if row["status"] == "approved" and row["claim_deadline"] <= now:
        return "expired"
    return row["status"]


def expire(db: sqlite3.Connection, now: int) -> None:
    # Deadlines are authoritative even if no worker has run since a restart.
    db.execute(
        "UPDATE key_requests SET status='expired',updated_at=?,unread=1,revision=revision+1 "
        "WHERE status='approved' AND claim_deadline<=?",
        (now, now),
    )


def advance(
    db: sqlite3.Connection,
    row: sqlite3.Row,
    status: str,
    now: int,
    actor: str,
    actor_id: str,
    *,
    message: str | None = None,
    **fields,
) -> sqlite3.Row:
    # Field names are internal constants, never supplied by a client.
    changes = {
        **fields,
        "status": status,
        "updated_at": now,
        "message": message,
        "unread": int(actor != "customer"),
    }
    sql = ",".join(key + "=?" for key in changes)
    result = db.execute(
        f"UPDATE key_requests SET {sql},revision=revision+1 WHERE id=? AND revision=?",
        (*changes.values(), row["id"], row["revision"]),
    )
    if result.rowcount != 1:
        raise conflict()
    updated = get(db, row["id"])
    if status not in ("expired", "invalidated"):
        record(db, updated, actor, actor_id)
    return updated


def authorize_submission(
    db: sqlite3.Connection,
    principal: TocPrincipal,
    kind: str,
    project: str | None,
    shared: str,
    expected_enterprise: str | None = None,
) -> dict | None:
    if principal.application_only and kind != "enterprise_first":
        raise ApiError("首次接入会话只能提交企业接入申请", 403, "application_session_limited")
    if kind == "enterprise_first" and expected_enterprise:
        company = enterprise.membership(db, principal.account_id, principal.session_id)
        if principal.application_only or not company or company["id"] != expected_enterprise:
            raise not_found()
        return company
    if kind == "enterprise_first":
        if (
            not principal.email
            or not principal.email.isascii()
            or not db.execute(
                "SELECT 1 FROM toc_accounts WHERE id=? AND email_verified_at IS NOT NULL "
                "AND lower(email)=email_normalized",
                (principal.account_id,),
            ).fetchone()
        ):
            raise ApiError("请使用验证过的企业邮箱申请", 403, "verified_email_required")
        if db.execute(
            "SELECT 1 FROM enterprise_workspaces WHERE email_normalized=?",
            (principal.email.strip().casefold(),),
        ).fetchone():
            raise ApiError("请使用原有企业入口或联系管理员核对授权", 409, "enterprise_contact_registered")
    elif kind == "enterprise_key":
        company = enterprise.membership(db, principal.account_id, principal.session_id)
        if (
            not company
            or not project
            or (expected_enterprise and expected_enterprise != company["id"])
            or project not in enterprise.grants(db, company["id"], shared, project)
        ):
            raise not_found()
        return company
    return None


def submit(
    db: sqlite3.Connection,
    principal: TocPrincipal,
    form: Submit,
    shared: str,
    personal_enabled: bool,
    now: int,
) -> list[sqlite3.Row]:
    nonce = digest(form.nonce)
    prior = db.execute(
        "SELECT * FROM key_requests WHERE account_id=? AND nonce=? ORDER BY kind DESC",
        (principal.account_id, nonce),
    ).fetchall()
    payload_hash = digest(form.model_dump(exclude={"newProject"} if not form.newProject else set()))
    if prior:
        if prior[0]["payload_hash"] != payload_hash or (
            principal.application_only and (form.kind != "enterprise_first" or form.newProject)
        ):
            raise conflict()
        return prior
    if form.newProject:
        company = enterprise.membership(db, principal.account_id, principal.session_id)
        if principal.application_only or not company or company["name"] != form.company:
            raise not_found()
    else:
        company = authorize_submission(db, principal, form.kind, form.projectName, shared)
    if form.kind in ("personal_key", "credit") and not personal_enabled:
        raise ApiError("个人工作台暂不可用", 503, "toc_workbench_unavailable")
    kinds = [form.kind]
    if form.kind == "personal_key" and form.amountYuan:
        kinds.append("credit")
    expire(db, now)
    rows = []
    for kind in kinds:
        scope = "new_project" if form.newProject else form.projectName or ""
        if db.execute(
            f"SELECT 1 FROM key_requests WHERE account_id=? AND kind=? AND scope=? AND status IN {ACTIVE}",
            (principal.account_id, kind, scope),
        ).fetchone():
            raise ApiError("已有同类申请，请在我的申请中查看进度", 409, "key_request_pending")
        request_id = "kr_" + uuid.uuid4().hex
        db.execute(
            """
            INSERT INTO key_requests(id,account_id,nonce,payload_hash,kind,scope,enterprise_id,company,
                project_name,name,purpose,networks,days,amount_micros,status,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',?,?)
        """,
            (
                request_id,
                principal.account_id,
                nonce,
                payload_hash,
                kind,
                scope,
                company["id"] if company else None,
                company["name"] if company else form.company,
                form.projectName,
                form.name,
                form.purpose,
                "" if kind == "credit" else ",".join(form.allowedIps),
                None if kind == "credit" else form.days,
                positive_amount(form.amountYuan) if kind == "credit" else None,
                now,
                now,
            ),
        )
        row = get(db, request_id)
        record(db, row, "customer", principal.account_id)
        rows.append(row)
    return rows


def view(row: sqlite3.Row, now: int) -> dict:
    status = current(row, now)
    return {
        "id": row["id"],
        "kind": row["kind"],
        "newProject": row["kind"] == "enterprise_first" and row["scope"] == "new_project",
        "status": status,
        "revision": row["revision"],
        "name": row["name"],
        "purpose": row["purpose"],
        "company": row["company"],
        # A customer's first request is not a grant to discover internal project names.
        "projectName": row["project_name"]
        if row["kind"] == "enterprise_key" or (row["kind"] == "enterprise_first" and status == "issued")
        else None,
        "allowedIps": row["networks"].split(",") if row["networks"] else [],
        "days": row["days"],
        "approvedDays": row["approved_days"],
        "approvedQps": row["approved_qps"],
        "amountYuan": micros_to_yuan(row["amount_micros"]) if row["amount_micros"] else None,
        "approvedYuan": micros_to_yuan(row["approved_micros"]) if row["approved_micros"] else None,
        "message": row["message"],
        "claimDeadline": row["claim_deadline"] if status == "approved" else None,
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "unread": bool(row["unread"]) or status != row["status"],
    }


def fingerprint_rows(db: sqlite3.Connection, sql: str, *params) -> list[tuple]:
    return [tuple(r) for r in db.execute(sql, params)]
