"""Offline SQLite preflight. Never starts a server or contacts a delivery service."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from app.ark_bill_config import BillConfigStore
from app.provider_relay import CredentialVault
from app.ark_cloud import _accounts as provisioning_accounts, _models as ark_models
from app.config import Settings
from app.credential_checks import verify_deployment_keys
from app.database import Database
from app.errors import ApiError
from app.risk_countries import country_index
from app.toc_login_settings import LoginSettingsStore
from app.toc_phone import sms_key_matches
from app.toc_readiness import evaluate_toc_readiness
from app.toc_wechat import wechat_key_matches

CORE = {"projects", "api_keys", "admin_users", "admin_audit_logs"}
REQUIRED = CORE | {"api_key_access", "toc_accounts", "toc_wallet_accounts", "toc_sessions",
                   "enterprise_workspaces", "enterprise_projects", "enterprise_key_grants",
                   "key_requests", "key_request_events", "toc_application_sessions",
                   "toc_phone_identities", "toc_phone_key_check", "toc_sms_challenges", "toc_security_events",
                   "toc_login_settings", "toc_username_identities", "toc_auth_requests",
                   "toc_wechat_identities", "toc_wechat_openids", "toc_wechat_states",
                   "request_logs", "inference_usage", "key_risk_state", "key_risk_checks", "key_risk_minutes",
                   "key_risk_networks", "key_risk_incidents", "key_risk_retired",
                   "enterprise_credit_accounts", "enterprise_credit_scopes", "enterprise_credit_entries"}


class ReadOnlyDatabase(Database):
    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            yield db


def check(db: sqlite3.Connection, required: set[str]) -> None:
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ValueError("SQLite 完整性检查失败，请保留现场并检查备份")
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not required <= tables:
        raise ValueError("数据库缺少预期表，请检查文件路径与版本")


def check_mcp(db: sqlite3.Connection, settings: Settings) -> dict:
    """Distinguish an intact previous release from a partial MCP migration."""
    required = {"table": {"mcp_clients", "mcp_connections", "mcp_consents", "mcp_quotes", "mcp_tokens", "mcp_exports"},
                "trigger": {"mcp_disable_key", "mcp_disable_account", "mcp_remove_grant"}}
    objects = set(map(tuple, db.execute("SELECT type,name FROM sqlite_master WHERE name GLOB 'mcp_*'")))
    ready = all((kind, name) in objects for kind, names in required.items() for name in names)
    assistant = {("table", "mcp_assistant_memory"), ("table", "mcp_assistant_turns"),
                 ("trigger", "mcp_forget_assistant")}
    if (objects and not ready) or (objects & assistant and not assistant <= objects):
        raise ValueError("MCP 授权表或撤销触发器不完整，请检查迁移")
    ready = ready and assistant <= objects
    enabled = settings.mcp_enabled and settings.toc_public_base_url.startswith("https://")
    return {"schemaReady": ready, "enabled": enabled, "oauthEnabled": enabled and settings.mcp_oauth_enabled,
            "exportTtlSeconds": settings.mcp_export_ttl_seconds}


def check_ark(db: sqlite3.Connection, settings: Settings) -> dict:
    """Only report aggregate readiness. No cloud credentials, customer identity, fees or network calls."""
    tables = {"ark_official_keys", "ark_key_days", "ark_key_reviews", "ark_cloud_jobs"}
    existing = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    ready = tables <= existing
    if tables & existing and not ready:
        raise ValueError("方舟台账或开户表不完整，请检查迁移")
    if ready:
        indexes = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        if not {"idx_ark_job_project", "idx_ark_job_username", "idx_ark_job_queue"} <= indexes:
            raise ValueError("缺少方舟开户任务索引，请检查迁移")
    cloud = settings.volcengine_provision_accounts_json
    result = {"schema": "ready" if ready else "pending",
              "billing": "disabled", "billingAccounts": 0, "provision": "disabled", "provisionAccounts": 0,
              "availableTemplates": 0, "registeredKeys": 0, "sharedKeys": 0, "jobsNeedingReview": 0}
    store = BillConfigStore(settings, CredentialVault(settings))
    config = store.load(db) if "ark_bill_config" in existing else store.legacy_config()
    result.update(billing=config.status, billingAccounts=len(config.active))
    if cloud:
        try:
            accounts = provisioning_accounts(cloud)
            available = ark_models(db) if "model_catalog" in existing else set()
            count = sum(template["models"].keys() <= available for _, templates in accounts.values()
                        for template in templates.values())
            result.update(provision="ready", provisionAccounts=len(accounts), availableTemplates=count)
        except (ValueError, TypeError, ApiError, RecursionError):
            result["provision"] = "invalid"
    if ready:
        result["registeredKeys"], result["sharedKeys"] = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(shared),0) FROM ark_official_keys").fetchone()
        result["jobsNeedingReview"] = db.execute(
            "SELECT COUNT(*) FROM ark_cloud_jobs WHERE state='review'").fetchone()[0]
    return result


def check_key_risk(db: sqlite3.Connection, settings: Settings) -> dict:
    """Offline readiness only. Do not advance the monitor or send notifications."""
    columns = {
        "api_keys": {"generation", "customer_ref", "toc_account_id"},
        "request_logs": {"key_generation", "key_prefix", "subject", "single_turn"},
        "key_risk_incidents": {"closed_reason", "closed_through", "delivery", "next_attempt",
                               "warned_through", "limited_at"},
    }
    for table, expected in columns.items():
        if not expected <= {row[1] for row in db.execute(f"PRAGMA table_info({table})")}:
            raise ValueError("密钥风险排查数据结构未就绪，请核对迁移版本")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='api_key_generation' "
                      "AND tbl_name='api_keys'").fetchone():
        raise ValueError("缺少 Key 版本变更触发器，请检查迁移")
    if not db.execute("SELECT 1 FROM key_risk_state WHERE id=1 AND cursor>=0").fetchone():
        raise ValueError("缺少有效的密钥风险处理进度，请检查数据库")
    countries = country_index()
    return {
        "scanSeconds": settings.key_risk_scan_seconds,
        "countryDatabaseVersion": countries.version if countries else None,
        "webhookConfigured": bool(settings.key_risk_webhook_url),
        "unassignedEnterpriseKeys": db.execute(
            "SELECT COUNT(*) FROM api_keys WHERE status='active' AND toc_account_id IS NULL AND customer_ref IS NULL"
        ).fetchone()[0],
        "openIncidents": db.execute("SELECT COUNT(*) FROM key_risk_incidents WHERE status='open'").fetchone()[0],
    }


def check_enterprise_credit(db: sqlite3.Connection) -> dict:
    """Read-only reconciliation of account counters against the durable ledger."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND "
                      "name='enterprise_credit_transition' AND tbl_name='enterprise_credit_entries'").fetchone():
        raise ValueError("缺少企业授信结算触发器，请检查迁移")
    if db.execute("""
        SELECT 1 FROM enterprise_credit_accounts a
        LEFT JOIN enterprise_credit_entries e ON e.account_id=a.id
        GROUP BY a.id
        HAVING a.reserved_micros!=SUM(CASE WHEN e.state IN ('reserved','review') THEN e.reserved_micros ELSE 0 END)
            OR a.unpaid_micros!=SUM(CASE WHEN e.state='unpaid' THEN e.cost_micros ELSE 0 END)
        LIMIT 1
    """).fetchone():
        raise ValueError("企业授信占用与明细不一致，请暂停新增调用并核对账本")
    return {
        "enabledAccounts": db.execute(
            "SELECT COUNT(*) FROM enterprise_credit_accounts WHERE enabled=1"
        ).fetchone()[0],
        "pendingReviews": db.execute(
            "SELECT COUNT(*) FROM enterprise_credit_entries WHERE state='review'"
        ).fetchone()[0],
        "unprotectedMonthlyKeys": db.execute("""
            SELECT COUNT(*) FROM api_keys k WHERE k.status='active' AND k.toc_account_id IS NULL
            AND (SELECT enabled FROM project_billing_terms WHERE project_name=k.project_name
                 AND effective_month<=strftime('%Y-%m','now','+8 hours')
                 ORDER BY effective_month DESC LIMIT 1)=1
            AND NOT EXISTS (
                SELECT 1 FROM enterprise_credit_scopes s JOIN enterprise_credit_accounts a ON a.id=s.account_id
                WHERE s.project_name=k.project_name AND a.enabled=1
                  AND (s.customer_ref='' OR s.customer_ref=k.customer_ref)
            )
        """).fetchone()[0],
    }


def snapshot(source: sqlite3.Connection, directory: Path) -> Path:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = directory / datetime.now(UTC).strftime("before-migration-%Y%m%dT%H%M%S%fZ.db")
    # The SQLite online backup API also copies committed pages from the WAL.
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(target)) as backup:
        source.backup(backup)
        check(backup, CORE)
    return target


def _login_settings(db: sqlite3.Connection, settings: Settings) -> Settings:
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "toc_login_settings" in tables:
        try:
            settings = LoginSettingsStore(ReadOnlyDatabase(settings.database_path), settings).effective(db)
        except ApiError as error:
            raise ValueError(error.message) from None
    if "toc_phone_key_check" in tables and not sms_key_matches(db, settings):
        raise ValueError("手机身份与当前 HMAC 密钥不匹配，请核对配套配置")
    if "toc_wechat_identities" in tables and not wechat_key_matches(db, settings):
        raise ValueError("微信身份与当前站点或 HMAC 密钥不匹配，请核对配套配置")
    return settings


def _check_login_configuration(settings: Settings) -> None:
    if settings.toc_sms_enabled and not settings.toc_sms_configured:
        raise ValueError("短信登录已开启，请补全专用凭据和模板配置")
    if settings.toc_wechat_enabled and not settings.toc_wechat_configured:
        raise ValueError("微信登录已开启，请核对站点凭据、身份密钥、HTTPS 和安全 Cookie")


def prepare(settings: Settings, migrate: bool, backup_directory: Path | None = None,
            *, production: bool = False) -> dict:
    path = settings.database_path
    if path.is_symlink():
        raise ValueError("请直接指定数据库文件，拒绝通过符号链接执行迁移")
    reader = ReadOnlyDatabase(path)
    operation = "check"
    backup = None
    if production:
        verify_deployment_keys(settings)
    if migrate:
        if path.exists():
            with reader.connect() as db:
                check(db, CORE)
                if production:
                    verify_deployment_keys(settings, db)
                login = _login_settings(db, settings)
                if production:
                    _check_login_configuration(login)
                backup = snapshot(db, backup_directory or path.parent / "preflight")
                operation = "migrate"
        else:
            if production:
                _check_login_configuration(settings)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
            operation = "initialize"
        Database(path).initialize()
    elif not path.is_file():
        raise ValueError("找不到数据库，首次初始化请使用 --prepare")
    with reader.connect() as db:
        check(db, REQUIRED)
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND tbl_name='api_keys' "
                          "AND name='revoke_reassigned_enterprise_key'").fetchone():
            raise ValueError("缺少企业 Key 归属变更撤权触发器，请检查迁移")
        guards = {
            "record_request_closure", "invalidate_invited_first_requests", "invalidate_changed_enterprise_requests",
            "invalidate_disabled_account_requests", "invalidate_deleted_project_requests",
            "idx_key_requests_active", "idx_key_requests_first_project",
        }
        if not guards <= {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('index','trigger')")}:
            raise ValueError("缺少开通申请状态触发器或唯一索引，请检查迁移")
        mcp = check_mcp(db, settings)
        if migrate and not mcp["schemaReady"]:
            raise ValueError("MCP 数据库迁移未完成")
        key_risk = check_key_risk(db, settings)
        credit = check_enterprise_credit(db)
        ark = check_ark(db, settings)
        if production:
            verify_deployment_keys(settings, db)
        settings = _login_settings(db, settings)
        if production:
            _check_login_configuration(settings)
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("数据库存在外键异常，请核对备份与应用版本")
        counts = {
            table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in sorted(CORE | {"toc_accounts", "toc_security_events", "enterprise_workspaces",
                                        "key_requests", "key_request_events"})
        }
        invitations = db.execute("SELECT COUNT(*) FROM enterprise_workspaces WHERE enabled=1").fetchone()[0]
        super_admin = db.execute(
            "SELECT COUNT(*) FROM admin_users WHERE role='super_admin' AND status='active'"
        ).fetchone()[0]
    readiness = evaluate_toc_readiness(settings, reader)
    return {
        "action": operation, "integrity": "ok", "foreignKeys": "ok", "tables": counts, "keyRisk": key_risk,
        "enterpriseCredit": credit, "mcp": mcp, "ark": ark,
        "rollbackFile": str(backup) if backup else None, "activeSuperAdmins": super_admin,
        "personalWorkspace": readiness.ready, "workspaceIssue": readiness.reason,
        "enterpriseInvitations": invitations,
        "personalKeyCreationMode": settings.toc_key_creation_mode,
        "enterpriseApplications": settings.toc_email_delivery_configured,
        "enterpriseEmailLogin": bool(invitations and settings.toc_email_delivery_configured),
        "smsConfigured": settings.toc_sms_configured, "emailConfigured": settings.toc_email_delivery_configured,
        "usernameConfigured": settings.toc_username_configured, "wechatConfigured": settings.toc_wechat_configured,
        "adminIpRestricted": bool(settings.admin_ip_allowlist), "trustedProxyConfigured": bool(settings.trusted_proxy_cidrs),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="离线核验 SQLite、管理账号和工作台配置，默认只读")
    parser.add_argument("--database", type=Path, help="指定数据库文件，默认使用 DATABASE_PATH")
    parser.add_argument("--prepare", action="store_true", help="初始化新库，或在已停止 API 后备份并升级旧库")
    parser.add_argument("--backup-directory", type=Path, help="迁移前回滚点，默认放在数据库同目录的 preflight 下")
    parser.add_argument("--require-workspace", action="store_true", help="个人工作台或初始管理员未就绪时返回非零状态")
    parser.add_argument("--production", action="store_true", help="检查火山引擎 HTTPS 网关的生产配置")
    options = parser.parse_args(argv)
    try:
        settings = Settings(**({"database_path": options.database} if options.database else {}))
        if options.production:
            if not settings.admin_cookie_secure or not settings.toc_cookie_secure or settings.enable_api_docs:
                raise ValueError("生产须开启安全 Cookie 并关闭内部 API 文档")
            if settings.toc_public_base_url != "https://api.richbest.cn" or not settings.trusted_proxy_cidrs:
                raise ValueError("请核对工作台域名及受信网关配置")
        report = prepare(settings, options.prepare, options.backup_directory, production=options.production)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if options.require_workspace and (not report["personalWorkspace"] or report["activeSuperAdmins"] != 1):
            return 1
    except ValidationError as error:
        fields = sorted({str(item["loc"][0]) for item in error.errors() if item["loc"]})
        print("配置无效，请检查 " + ", ".join(fields), file=sys.stderr)
        return 2
    except (sqlite3.Error, OSError):
        print("SQLite 检查失败，请核对路径、权限、磁盘空间和备份", file=sys.stderr)
        return 2
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
