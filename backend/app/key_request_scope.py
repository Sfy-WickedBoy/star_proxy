"""Calculate the scope a new Key would really receive, both at review and at claim."""

from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass

from . import enterprise
from .billing import micros_to_yuan
from .errors import ApiError
from .key_requests import digest, fingerprint_rows
from .model_rate_limit import canonical_model, rate_policy
from .network_policy import require_business_ip_policy
from .onboarding import OnboardingSpec, check_spec
from .quota import PROJECT_METRICS, _quota_row
from .toc_readiness import evaluate_toc_readiness


@dataclass
class Review:
    project: str | None
    customer_ref: str | None
    order: sqlite3.Row | None
    models: list[dict]
    version: str
    rate_enabled: bool
    fixed_qps: int | None
    max_expiry: int | None
    key_count: int
    billing: list[tuple]
    quotas: dict

    def public(self) -> dict:
        return {
            "projectName": self.project,
            "models": self.models,
            "scopeVersion": self.version,
            "activeKeyCount": self.key_count,
            "rateEnabled": self.rate_enabled,
            "fixedQps": self.fixed_qps,
            "maxExpiry": self.max_expiry,
            "billingTerms": [
                {"month": month, "enabled": bool(enabled)} for month, enabled, _ in self.billing
            ],
            "quotas": self.quotas,
            "usesOnboarding": self.order is not None,
            "customerRef": self.customer_ref,
            "onboardingCustomer": OnboardingSpec.model_validate_json(self.order["spec_json"]).customerName
            if self.order
            else None,
        }


def blocked(message: str) -> ApiError:
    return ApiError(message, 409, "key_request_blocked")


def _owner(db: sqlite3.Connection, row: sqlite3.Row, shared: str) -> tuple[sqlite3.Row, sqlite3.Row | None]:
    account = db.execute(
        "SELECT id,email_normalized,email_verified_at,status,lower(email) AS actual "
        "FROM toc_accounts WHERE id=?",
        (row["account_id"],),
    ).fetchone()
    if not account or account["status"] != "active":
        raise blocked("账户已失效，请重新核对申请")
    if db.execute("SELECT 1 FROM enterprise_member_projects WHERE email_normalized=?", (account["email_normalized"],)).fetchone():
        raise blocked("项目子用户不能领取 Key 或申请额度")
    company = None
    if row["kind"].startswith("enterprise"):
        if not account["email_verified_at"] or account["actual"] != account["email_normalized"]:
            raise blocked("企业联系人未完成邮箱验证")
        company = db.execute(
            "SELECT id,enabled,revision,name FROM enterprise_workspaces WHERE email_normalized=?",
            (account["email_normalized"],),
        ).fetchone()
        if row["kind"] == "enterprise_first":
            if row["scope"] == "new_project":
                if (not company or not company["enabled"] or company["id"] != row["enterprise_id"]
                        or company["name"] != row["company"]):
                    raise blocked("企业授权已变更，请重新申请新项目")
            elif company:
                raise blocked("该邮箱已关联企业，请核对原有授权")
        elif (
            not company
            or not company["enabled"]
            or company["id"] != row["enterprise_id"]
            or company["name"] != row["company"]
            or row["project_name"].casefold() == shared.casefold()
            or not enterprise.whole_project(db, company["id"], row["project_name"])
        ):
            raise blocked("企业授权已变更或项目存在其他客户的 Key、账单。请先核对并隔离项目资源")
        elif db.execute(
            "SELECT 1 FROM asset_records a WHERE a.project_name=? AND NOT EXISTS ("
            "SELECT 1 FROM enterprise_key_grants g WHERE g.enterprise_id=? "
            "AND g.project_name=a.project_name AND g.key_id=a.api_key_id) LIMIT 1",
            (row["project_name"], company["id"]),
        ).fetchone():
            raise blocked("项目存在未归属本企业的素材记录，请核对并隔离项目资源")
        if not row["networks"]:
            raise blocked("请退回申请，补充应用服务器出口 IP 后再审批")
        require_business_ip_policy(row["networks"].split(","), confirm_unrestricted=False)
    return account, company


def _new_project(db: sqlite3.Connection, project: str, request_id: str, now: int) -> sqlite3.Row | None:
    # Never turn a historic or shared resource into a first-time enterprise grant.
    for table in (
        "api_keys",
        "enterprise_projects",
        "asset_records",
        "billing_usage_items",
        "billing_statements",
        "request_logs",
        "inference_usage",
        "video_usage",
        "video_tasks",
        "inference_tasks",
    ):
        if db.execute(f"SELECT 1 FROM {table} WHERE project_name=? LIMIT 1", (project,)).fetchone():
            raise blocked("首次接入须选择未分配、无历史业务数据的独立项目")
    if db.execute(
        "SELECT 1 FROM key_requests WHERE project_name=? AND kind='enterprise_first' "
        "AND id!=? AND status='approved' AND claim_deadline>?",
        (project, request_id, now),
    ).fetchone():
        raise blocked("该项目已有其他企业的待领取申请")
    order = db.execute("SELECT * FROM customer_onboardings WHERE linked_project=?", (project,)).fetchone()
    if order and order["stage"] != "issue":
        raise blocked("请先在客户开通中心完成项目和渠道准备，停在等待签发阶段")
    return order


def _models(
    db: sqlite3.Connection, project: str, account_id: str | None, now: int, spec: OnboardingSpec | None
) -> tuple[list[dict], list[tuple], list[tuple]]:
    keys = fingerprint_rows(
        db,
        """
        SELECT k.id,k.generation,k.status,k.customer_ref,a.operator_expiry,a.owner_expiry,a.revision
          FROM api_keys k LEFT JOIN api_key_access a ON a.key_id=k.id
         WHERE k.project_name=? AND k.toc_account_id IS ? AND k.status='active'
           AND (a.operator_expiry IS NULL OR a.operator_expiry>?) AND (a.owner_expiry IS NULL OR a.owner_expiry>?)
         ORDER BY k.id
    """,
        project,
        account_id,
        now,
        now,
    )
    active = {k[0] for k in keys}
    totals: Counter = Counter()
    overrides: Counter = Counter()
    for key, model, qps in db.execute(
        """
        SELECT r.api_key_id,r.model_alias,r.qps FROM model_rate_overrides r
        JOIN api_keys k ON k.id=r.api_key_id WHERE k.project_name=? AND k.toc_account_id IS ?
        AND r.operation='inference'
    """,
        (project, account_id),
    ):
        if key in active:
            totals[model] += qps
            overrides[model] += 1
    if spec:
        catalog = fingerprint_rows(
            db,
            "SELECT alias,modality,enabled FROM model_catalog WHERE alias IN ("
            + ",".join("?" for _ in spec.models)
            + ") ORDER BY alias",
            *spec.models,
        )
    else:
        catalog = fingerprint_rows(
            db,
            """
            SELECT m.alias,m.modality,b.version FROM project_model_bindings b
            JOIN model_catalog m ON m.alias=b.model_alias
            WHERE b.project_name=? AND b.enabled=1 AND m.enabled=1 ORDER BY m.alias
        """,
            project,
        )
    models = []
    for alias, modality, _ in catalog:
        canonical = canonical_model(alias)
        default, maximum = rate_policy(alias, modality, "inference")
        models.append(
            {
                "model": alias,
                "defaultQps": default,
                "maxQps": maximum,
                "existingQps": totals[canonical] + (len(active) - overrides[canonical]) * default,
            }
        )
    return models, keys, catalog


def review(db: sqlite3.Connection, state, row: sqlite3.Row, selection: str | None, now: int) -> Review:
    kind = row["kind"]
    settings = state.toc_login.effective(db)
    shared = settings.toc_shared_project_name.strip()
    account, company = _owner(db, row, shared)
    version = [row["id"], tuple(account), tuple(company) if company else None, row["networks"]]
    if kind == "credit":
        # A manual grant may have occurred while the operator was reviewing the wallet.
        version.append(fingerprint_rows(
            db,
            "SELECT available_micro,reserved_micro FROM toc_wallet_accounts WHERE account_id=?",
            account["id"],
        ))
        return Review(None, None, None, [], digest(version), False, None, None, 0, [], {})
    if kind == "personal_key":
        ready = evaluate_toc_readiness(settings, state.database, db)
        if not ready.ready or not ready.project_name:
            raise blocked("个人共享项目未就绪，可先标记待配置。请核对共享项目、登录方式和计费隔离")
        project = ready.project_name
    else:
        project = selection if kind == "enterprise_first" else row["project_name"]
        if not project or project.casefold() == shared.casefold():
            raise blocked("请指定独立的企业项目，不能使用个人共享项目")
    resource = db.execute(
        "SELECT p.name,p.volc_credential_id,v.version,v.enabled FROM projects p "
        "LEFT JOIN volcengine_credentials v ON v.id=p.volc_credential_id WHERE p.name=?",
        (project,),
    ).fetchone()
    if not resource or (resource["volc_credential_id"] and not resource["enabled"]):
        raise blocked("项目不存在或项目凭证已停用")
    order = _new_project(db, project, row["id"], now) if kind == "enterprise_first" else None
    spec = None
    expiry = None
    customer_ref = None
    quotas = db.execute("SELECT * FROM project_quotas WHERE project_name=?", (project,)).fetchone()
    limits = _quota_row(quotas, PROJECT_METRICS) if quotas and quotas["enabled"] else {}
    if order:
        spec = OnboardingSpec.model_validate_json(order["spec_json"])
        check_spec(db, spec, phase="issue")
        if (
            spec.projectName != project
            or quotas
            or db.execute("SELECT 1 FROM project_model_bindings WHERE project_name=?", (project,)).fetchone()
        ):
            raise blocked("项目已有模型或额度配置，请在客户开通中心核对冲突")
        if spec.access.mode == "allowlist" and set(spec.access.allowedIps) != set(row["networks"].split(",")):
            raise blocked("申请 IP 与开通单预设白名单不一致，请退回核对")
        if not db.execute(
            "SELECT 1 FROM provider_channels c JOIN provider_credentials p ON p.channel_id=c.id "
            "WHERE c.id=? AND c.project_name=? AND c.status='active' AND p.status='active' "
            "AND c.deleted_at IS NULL AND c.legacy_retired_at IS NULL",
            (order["channel_id"], project),
        ).fetchone():
            raise blocked("开通单渠道不可用，请先核对")
        limits = spec.quotas.model_dump(exclude_none=True)
        customer_ref = spec.customerRef
        expiry = int(spec.expiresAt.timestamp()) if spec.expiresAt else None
        version.append([order["id"], order["spec_json"], order["channel_id"]])
    elif kind == "enterprise_first":
        customer_ref = "C-" + row["id"][3:15].upper()
    elif kind == "enterprise_key":
        customer_ref = db.execute(
            "SELECT customer_ref FROM api_keys WHERE project_name=? LIMIT 1", (project,)
        ).fetchone()[0]
    if (
        not order
        and db.execute(
            "SELECT 1 FROM customer_onboardings WHERE linked_project=? AND stage IN ('channel','issue')",
            (project,),
        ).fetchone()
    ):
        raise blocked("请先完成客户开通中心的项目准备")
    rate_enabled = bool(db.execute("SELECT enabled FROM model_rate_settings WHERE id=1").fetchone()[0])
    billing = fingerprint_rows(
        db,
        "SELECT effective_month,enabled,discount_bps FROM project_billing_terms "
        "WHERE project_name=? ORDER BY effective_month DESC",
        project,
    )
    models, keys, catalog = _models(db, project, account["id"] if kind == "personal_key" else None, now, spec)
    # Review the assigned routes again at claim. Do not read any provider secret.
    routes = fingerprint_rows(
        db,
        """
        SELECT c.id,c.provider,c.status,c.deleted_at,c.legacy_retired_at,c.max_qps,c.max_concurrency,
               pc.id,m.model_alias,m.weight
          FROM provider_channels c
          LEFT JOIN provider_credentials pc ON pc.channel_id=c.id AND pc.status='active'
          LEFT JOIN project_model_channels m ON m.channel_id=c.id AND m.project_name=c.project_name
         WHERE c.project_name=? AND (m.model_alias IS NOT NULL OR c.id=?)
         ORDER BY c.id,pc.id,m.model_alias
    """,
        project,
        order["channel_id"] if order else None,
    )
    version.extend(
        [tuple(resource), customer_ref, billing, limits, rate_enabled, models, keys, catalog, routes]
    )
    return Review(
        project,
        customer_ref,
        order,
        models,
        digest(version),
        rate_enabled,
        spec.qps if spec else None,
        expiry,
        len(keys),
        billing,
        limits,
    )


def activity(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
    """Operator-only aggregates, scoped to the applicant, not the full shared project."""
    owner = row["enterprise_id"]
    if owner:
        scope, params = (
            "SELECT key_id FROM enterprise_key_grants WHERE enterprise_id=? AND project_name=?",
            (owner, row["project_name"]),
        )
    else:
        scope, params = "SELECT id FROM api_keys WHERE toc_account_id=?", (row["account_id"],)
    if row["kind"] == "enterprise_first":
        return {}
    keys = db.execute(
        f"SELECT COUNT(*) FROM api_keys WHERE id IN ({scope}) AND status!='deleted'", params
    ).fetchone()[0]
    risks = db.execute(
        f"SELECT COUNT(*) FROM key_risk_incidents WHERE api_key_id IN ({scope}) AND status='open'", params
    ).fetchone()[0]
    calls = db.execute(
        f"SELECT COUNT(*) FROM inference_usage WHERE api_key_id IN ({scope}) "
        "AND created_at>=datetime('now','-30 days') AND status='succeeded'",
        params,
    ).fetchone()[0]
    wallet = (
        None
        if owner
        else db.execute(
            "SELECT available_micro FROM toc_wallet_accounts WHERE account_id=?", params
        ).fetchone()
    )
    return {
        "keyCount": keys,
        "openRisks": risks,
        "successfulCalls30d": calls,
        "availableYuan": micros_to_yuan(wallet[0]) if wallet else None,
    }
