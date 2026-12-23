"""User-initiated access requests. Only a verified claim creates a bearer credential."""

from __future__ import annotations

import sqlite3
import time
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Query, Request

from .. import key_requests as forms
from ..admin_auth import AdminPrincipal
from ..billing import micros_to_yuan
from ..errors import ApiError
from ..key_request_scope import Review, activity, blocked, review
from ..model_rate_limit import canonical_model
from ..onboarding import AccessPolicy, IssueOptions, OnboardingSpec, issue_key
from ..security import (
    BusinessAdminDependency,
    generate_api_key,
    generate_key_id,
    hash_api_key,
)
from ..toc_readiness import account_only, evaluate_toc_readiness
from .billing import _wallet_audit
from .internal import audit_action
from .onboarding import _registered_account

router = APIRouter(tags=["开通申请"])
CUSTOMER = "/api/customer/key-requests"
ADMIN = "/api/internal/key-requests"


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _customer_filter(request: Request, space: str) -> tuple[str, tuple]:
    user = request.state.toc_principal
    if user.application_only:
        return "account_id=? AND kind='enterprise_first' AND scope=''", (user.account_id,)
    if space == "enterprise":
        return "account_id=? AND kind IN ('enterprise_key','enterprise_first')", (user.account_id,)
    if space == "personal":
        return "account_id=? AND kind IN ('personal_key','credit','enterprise_first') AND scope=''", (user.account_id,)
    return "account_id=?", (user.account_id,)


@router.get(CUSTOMER)
def mine(
    request: Request,
    space: Literal["personal", "enterprise", "all"] = "all",
    offset: int = Query(default=0, ge=0, le=2**31),
    summary: bool = False,
) -> dict:
    state = request.app.state
    user = request.state.toc_principal
    where, params = _customer_filter(request, space)
    now = int(time.time())
    with state.database.connect() as db:
        db.execute("BEGIN")
        forms.require_session(db, user, now)
        unread = db.execute(
            f"SELECT COUNT(*) FROM key_requests WHERE {where} AND (unread=1 OR "
            "(status='approved' AND claim_deadline<=?))",
            (*params, now),
        ).fetchone()[0]
        if summary:
            return {"unread": unread}
        rows = db.execute(
            f"SELECT * FROM key_requests WHERE {where} ORDER BY updated_at DESC,rowid DESC LIMIT 21 OFFSET ?",
            (*params, offset),
        ).fetchall()
        return {
            "requests": [forms.view(row, now) for row in rows[:20]],
            "hasMore": len(rows) > 20,
            "unread": unread,
            "passwordRequired": bool(user.username or user.email),
        }


@router.post(CUSTOMER, status_code=201)
def create(payload: forms.Submit, request: Request) -> dict:
    state = request.app.state
    user = request.state.toc_principal
    state.toc_auth.throttle("key-request", _ip(request), 60)
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        forms.require_session(db, user, now)
        settings = state.toc_login.effective(db)
        personal = (account_only(settings) and bool(user.username)) or evaluate_toc_readiness(
            settings, state.database, db
        ).ready
        rows = forms.submit(db, user, payload, settings.toc_shared_project_name, personal, now)
        return {"requests": [forms.view(row, now) for row in rows]}


def customer_change(
    request_id: str,
    operation: Literal["withdraw", "read", "supplement"],
    payload: forms.Supplement | forms.Version,
    request: Request,
) -> dict:
    state = request.app.state
    user = request.state.toc_principal
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        forms.require_session(db, user, now)
        row = forms.get(db, request_id, user)
        if payload.revision != row["revision"]:
            raise forms.conflict()
        if operation == "read":
            forms.expire(db, now)
            db.execute("UPDATE key_requests SET unread=0 WHERE id=?", (request_id,))
            result = forms.get(db, request_id)
        elif operation == "withdraw" and forms.current(row, now) in {
            "pending",
            "needs_info",
            "approved",
            "preparing",
        }:
            result = forms.advance(db, row, "withdrawn", now, "customer", user.account_id)
        elif (
            operation == "supplement"
            and row["status"] == "needs_info"
            and isinstance(payload, forms.Supplement)
        ):
            forms.authorize_submission(
                db,
                user,
                row["kind"],
                row["project_name"],
                state.settings.toc_shared_project_name,
                row["enterprise_id"],
            )
            payload.validate_kind(row["kind"])
            result = forms.advance(
                db,
                row,
                "pending",
                now,
                "customer",
                user.account_id,
                name=payload.name,
                purpose=payload.purpose,
                days=payload.days,
                company=payload.company if row["kind"] == "enterprise_first" and not row["enterprise_id"] else row["company"],
                networks=",".join(payload.allowedIps),
                amount_micros=forms.positive_amount(payload.amountYuan) if payload.amountYuan else None,
            )
        else:
            raise forms.conflict()
        return {"request": forms.view(result, now)}


@router.get(ADMIN)
def inbox(
    request: Request,
    _: BusinessAdminDependency,
    queue: Literal["inbox", "approved", "history", "all"] = "inbox",
    offset: int = Query(default=0, ge=0, le=2**31),
    summary: bool = False,
) -> dict:
    now = int(time.time())
    waiting = "r.status IN ('pending','preparing')"
    filters = {
        "inbox": waiting,
        "approved": "r.status='approved' AND r.claim_deadline>?",
        "history": "r.status NOT IN ('pending','preparing','approved') OR "
        "(r.status='approved' AND r.claim_deadline<=?)",
        "all": "1",
    }
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        count = db.execute(f"SELECT COUNT(*) FROM key_requests r WHERE {waiting}").fetchone()[0]
        if summary:
            return {"pending": count}
        params = (now, offset) if queue in ("approved", "history") else (offset,)
        rows = db.execute(
            f"""
            SELECT r.*,p.email,p.username,p.masked_number FROM key_requests r
            JOIN toc_account_profiles p ON p.id=r.account_id
            WHERE {filters[queue]} ORDER BY r.updated_at DESC,r.rowid DESC LIMIT 31 OFFSET ?
        """,
            params,
        ).fetchall()
        return {
            "pending": count,
            "hasMore": len(rows) > 30,
            "requests": [
                dict(
                    forms.view(row, now),
                    applicant=row["email"] or row["username"] or row["masked_number"] or row["account_id"],
                )
                for row in rows[:30]
            ],
        }


@router.get(ADMIN + "/{request_id}")
def inspect(
    request_id: str,
    request: Request,
    _: BusinessAdminDependency,
    project_name: str | None = Query(None, alias="projectName", min_length=1, max_length=64),
) -> dict:
    state = request.app.state
    now = int(time.time())
    with state.database.connect() as db:
        db.execute("BEGIN")
        row = forms.get(db, request_id)
        details = forms.view(row, now)
        options = []
        if row["kind"] == "enterprise_first" and row["status"] in ("pending", "preparing"):
            options = [
                dict(r)
                for r in db.execute(
                    """
                SELECT p.name,p.display_name AS displayName,o.stage FROM projects p
                LEFT JOIN customer_onboardings o ON o.linked_project=p.name
                WHERE p.name!=? COLLATE NOCASE AND NOT EXISTS(SELECT 1 FROM api_keys k WHERE k.project_name=p.name)
                ORDER BY p.display_name,p.name
            """,
                    (state.settings.toc_shared_project_name.strip(),),
                )
            ]
        snapshot, reason = None, None
        if details["status"] in ("pending", "preparing", "approved"):
            try:
                scope = review(db, state, row, row["project_name"] or project_name, now)
                if row["status"] == "approved" and scope.version != row["approved_scope"]:
                    raise blocked("审批后授权范围已变更，当前无法领取。请撤销授权并通知申请人重新申请")
                if scope.order:
                    _registered_account(request, db, scope.order, require_ark=False)
                snapshot = scope.public()
            except ApiError as exc:
                reason = exc.message
        person = db.execute(
            "SELECT email,username,masked_number FROM toc_account_profiles WHERE id=?", (row["account_id"],)
        ).fetchone()
        events = [
            dict(e)
            for e in db.execute(
                "SELECT status,revision,actor_type AS actorType,created_at AS createdAt,message "
                "FROM key_request_events WHERE request_id=? ORDER BY revision",
                (request_id,),
            )
        ]
        return {
            "request": details,
            "accountId": row["account_id"],
            "applicant": person["email"]
            or person["username"]
            or person["masked_number"]
            or row["account_id"],
            "projects": options,
            "activity": activity(db, row),
            "scope": snapshot,
            "blocked": reason,
            "events": events,
        }


def _approve(
    request: Request,
    admin: AdminPrincipal,
    db: sqlite3.Connection,
    row: sqlite3.Row,
    payload: forms.Decision,
    now: int,
) -> sqlite3.Row:
    state = request.app.state
    if (row["kind"] == "enterprise_first") != bool(payload.projectName):
        raise forms.conflict()
    scope = review(db, state, row, payload.projectName, now)
    if scope.version != payload.scopeVersion:
        raise forms.conflict()
    if scope.order:
        _registered_account(request, db, scope.order, require_ark=False)
    fields = dict(reviewer_id=admin.id, reviewed_at=now, approved_scope=scope.version)
    if row["kind"] == "credit":
        if not payload.amountYuan or payload.days or payload.qps:
            raise blocked("请单独核准本次额度金额")
        amount = forms.positive_amount(payload.amountYuan)
        if amount > row["amount_micros"]:
            raise blocked("核准金额不能超过申请金额")
        state.toc_wallet.grant(
            row["account_id"],
            micros_to_yuan(amount),
            source_id="request:" + row["id"],
            reason="工作台试用额度申请 " + row["id"],
            actor_admin_id=admin.id,
            audit=_wallet_audit(request, admin, "toc.wallet.grant"),
            connection=db,
        )
        return forms.advance(db, row, "granted", now, "admin", admin.id, approved_micros=amount, **fields)
    if not payload.days or payload.days > row["days"] or payload.amountYuan:
        raise blocked("请核对有效期，不能超过申请天数或同时批准额度")
    if scope.fixed_qps is not None and payload.qps not in (None, scope.fixed_qps):
        raise blocked("请沿用开通单已设置的速率")
    qps = scope.fixed_qps or payload.qps
    if qps and (not scope.models or not scope.rate_enabled or any(qps > m["maxQps"] for m in scope.models)):
        raise blocked("请核对模型限流开关和各模型支持的最大速率")
    deadline = now + forms.CLAIM_SECONDS
    if scope.max_expiry:
        deadline = min(deadline, scope.max_expiry)
    return forms.advance(
        db,
        row,
        "approved",
        now,
        "admin",
        admin.id,
        project_name=scope.project,
        approved_days=payload.days,
        approved_qps=qps,
        claim_deadline=deadline,
        **fields,
    )


@router.post(ADMIN + "/{request_id}/decision")
def decide(
    request_id: str, payload: forms.Decision, request: Request, admin: BusinessAdminDependency
) -> dict:
    state = request.app.state
    action = "key_request." + payload.action
    state.admin_auth.verify_current_password(
        admin,
        payload.currentPassword.get_secret_value(),
        _ip(request),
        request.headers.get("user-agent"),
        action,
    )
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        forms.expire(db, now)
        row = forms.get(db, request_id)
        if (
            row["revision"] != payload.revision
            or not db.execute(
                "SELECT 1 FROM admin_sessions s JOIN admin_users a ON s.admin_user_id=a.id "
                "WHERE s.id=? AND a.id=? AND s.revoked_at IS NULL AND a.status='active' AND a.role='admin'",
                (admin.session_id, admin.id),
            ).fetchone()
        ):
            raise forms.conflict()
        if payload.action == "revoke" and row["status"] == "approved":
            updated = forms.advance(db, row, "rejected", now, "admin", admin.id, message=payload.message)
        elif row["status"] not in {"pending", "preparing"}:
            raise forms.conflict()
        elif payload.action == "approve":
            updated = _approve(request, admin, db, row, payload, now)
        elif payload.action in ("return", "reject", "prepare") and not (
            payload.action == "prepare" and (row["status"] != "pending" or row["kind"] == "credit")
        ):
            status = {"return": "needs_info", "reject": "rejected", "prepare": "preparing"}[payload.action]
            updated = forms.advance(db, row, status, now, "admin", admin.id, message=payload.message)
        else:
            raise forms.conflict()
        audit_action(
            request,
            admin,
            action,
            "key_request",
            request_id,
            before={"status": row["status"]},
            after={
                k: updated[k]
                for k in (
                    "status",
                    "revision",
                    "project_name",
                    "approved_days",
                    "approved_micros",
                    "approved_qps",
                    "claim_deadline",
                )
            },
            connection=db,
        )
        return {"request": forms.view(updated, now)}


def _enterprise_grant(
    db: sqlite3.Connection,
    row: sqlite3.Row,
    account: sqlite3.Row,
    key_id: str,
    session_id: str,
    enterprise_id: str,
) -> None:
    if row["kind"] == "enterprise_first" and not row["enterprise_id"]:
        db.execute(
            "INSERT INTO enterprise_workspaces(id,name,email_normalized,enabled) VALUES (?,?,?,1)",
            (enterprise_id, row["company"], account["email_normalized"]),
        )
    else:
        db.execute(
            "UPDATE enterprise_workspaces SET revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (enterprise_id,),
        )
    if row["kind"] == "enterprise_first":
        # A new downstream project is empty and exclusive, checked again at claim.
        db.execute(
            "INSERT INTO enterprise_projects(enterprise_id,project_name,full_project) VALUES (?,?,?)",
            (enterprise_id, row["project_name"], row["scope"] == "new_project"),
        )
    db.execute(
        "INSERT INTO enterprise_key_grants(enterprise_id,project_name,key_id) VALUES (?,?,?)",
        (enterprise_id, row["project_name"], key_id),
    )
    # Only this freshly verified contact may keep a session after a grant.
    db.execute(
        "UPDATE toc_sessions SET revoked_at=CURRENT_TIMESTAMP WHERE account_id=? AND id!=? AND revoked_at IS NULL",
        (row["account_id"], session_id),
    )
    db.execute(
        "UPDATE toc_email_tokens SET consumed_at=CURRENT_TIMESTAMP WHERE account_id=? AND consumed_at IS NULL",
        (row["account_id"],),
    )


def _issue(
    request: Request, db: sqlite3.Connection, row: sqlite3.Row, scope: Review, account: sqlite3.Row, now: int
) -> dict:
    state = request.app.state
    user = request.state.toc_principal
    expiry = now + row["approved_days"] * 86400
    if scope.max_expiry:
        expiry = min(expiry, scope.max_expiry)
    if scope.order:
        spec = OnboardingSpec.model_validate_json(scope.order["spec_json"])
        spec.access = AccessPolicy(mode="allowlist", allowedIps=row["networks"].split(","))
        spec.expiresAt = datetime.fromtimestamp(expiry, UTC)
        spec.keyName, spec.qps = row["name"], row["approved_qps"]
        key_id, secret = issue_key(
            db, state.provider_relay, scope.order, spec, IssueOptions(), row["reviewer_id"]
        )
    else:
        key_id, secret = generate_key_id(), generate_api_key()
        db.execute(
            "INSERT INTO api_keys(id,name,key_prefix,key_hash,project_name,toc_account_id,customer_ref) "
            "VALUES(?,?,?,?,?,?,?)",
            (
                key_id,
                row["name"],
                secret[:16] + "…",
                hash_api_key(secret),
                scope.project,
                user.account_id if row["kind"] == "personal_key" else None,
                scope.customer_ref,
            ),
        )
        db.execute(
            "INSERT INTO api_key_access(key_id,operator_networks,operator_expiry,revision) VALUES(?,?,?,1)",
            (key_id, row["networks"], expiry),
        )
        if row["approved_qps"]:
            db.executemany(
                "INSERT INTO model_rate_overrides(api_key_id,model_alias,operation,qps) "
                "VALUES(?,?,'inference',?)",
                [
                    (key_id, alias, row["approved_qps"])
                    for alias in {canonical_model(m["model"]) for m in scope.models}
                ],
            )
    # Close this request before creating the enterprise. Creating an invitation
    # invalidates any other open first-time request for its email.
    enterprise_id = row["enterprise_id"]
    if row["kind"] == "enterprise_first" and not enterprise_id:
        enterprise_id = "ent_" + uuid4().hex
    issued = forms.advance(
        db, row, "issued", now, "customer", user.account_id, issued_key_id=key_id, enterprise_id=enterprise_id
    )
    if enterprise_id:
        _enterprise_grant(db, row, account, key_id, user.session_id, enterprise_id)
    state.database.record_customer_event(db, user.account_id, "key.claimed", _ip(request), key_id)
    state.database.write_admin_audit(
        actor="customer",
        actor_id=user.account_id,
        source_ip=_ip(request),
        user_agent=None,
        action="key_request.claim",
        target_type="key_request",
        target_id=row["id"],
        connection=db,
        after={
            "keyId": key_id,
            "reviewerId": row["reviewer_id"],
            "enterpriseId": enterprise_id,
            "projectName": scope.project,
            "orderId": scope.order["id"] if scope.order else None,
        },
    )
    return {"request": forms.view(issued, now), "keyId": key_id, "secret": secret}


@router.post(CUSTOMER + "/{request_id}/claim")
def claim(request_id: str, payload: forms.Claim, request: Request) -> dict:
    state = request.app.state
    user = request.state.toc_principal
    with state.database.connect() as db:
        initial = forms.get(db, request_id, user)
        if initial["revision"] != payload.revision or initial["status"] != "approved":
            raise forms.conflict()
    verified_hash = None
    if user.email or user.username:
        if not payload.currentPassword:
            raise ApiError("请验证当前登录密码", 403, "claim_password_required")
        verified_hash = state.toc_auth.verify_binding_password(
            user.account_id,
            payload.currentPassword.get_secret_value(),
            method="claim",
        )
    with state.database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        account = forms.require_session(db, user, now)
        row = forms.get(db, request_id, user)
        if row["revision"] != payload.revision or row["status"] != "approved":
            raise forms.conflict()
        if verified_hash is not None:
            if verified_hash != account["password_hash"]:
                raise forms.conflict()
        elif not (int(account["signed_in"]) > row["reviewed_at"] and now - int(account["signed_in"]) <= 300):
            raise ApiError("请退出并重新登录，在 5 分钟内领取", 403, "claim_fresh_login_required")
        if row["claim_deadline"] <= now:
            forms.expire(db, now)
        else:
            try:
                scope = review(db, state, row, row["project_name"], now)
                if scope.order:
                    _registered_account(request, db, scope.order, require_ark=False)
                if (
                    scope.version != row["approved_scope"]
                    or not db.execute(
                        "SELECT 1 FROM admin_users WHERE id=? AND role='admin' AND status='active'",
                        (row["reviewer_id"],),
                    ).fetchone()
                ):
                    raise forms.conflict()
            except ApiError:
                forms.advance(db, row, "invalidated", now, "system", "")
            else:
                return _issue(request, db, row, scope, account, now)
    # Commit the terminal state before returning the failure to the caller.
    raise ApiError("领取授权已失效或过期，请重新申请", 409, "claim_invalidated")


# Register the constrained operation route after the separate claim handler.
router.add_api_route(CUSTOMER + "/{request_id}/{operation}", customer_change, methods=["POST"])
