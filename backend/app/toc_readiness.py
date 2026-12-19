from __future__ import annotations

import sqlite3
from contextlib import nullcontext
from dataclasses import dataclass

from .billing import current_month
from .config import Settings
from .database import Database


@dataclass(frozen=True)
class TocReadiness:
    ready: bool
    reason: str | None
    project_name: str | None


def account_only(settings: Settings) -> bool:
    return (settings.toc_account_only_enabled and settings.toc_username_configured
            and not settings.toc_shared_project_name.strip())


def evaluate_toc_readiness(settings: Settings, database: Database,
                           db: sqlite3.Connection | None = None) -> TocReadiness:
    configured_name = settings.toc_shared_project_name.strip()
    if not configured_name:
        return TocReadiness(False, "shared_project_not_configured", None)

    with (nullcontext(db) if db is not None else database.connect()) as connection:
        project = connection.execute("SELECT name FROM projects WHERE name=? COLLATE NOCASE",
                                     (configured_name,)).fetchone()
        if not project:
            return TocReadiness(False, "shared_project_not_found", None)
        project_name = project["name"]
        b2b_key = connection.execute(
            "SELECT 1 FROM api_keys WHERE project_name=? AND toc_account_id IS NULL LIMIT 1",
            (project_name,),
        ).fetchone()
        if b2b_key:
            return TocReadiness(False, "shared_project_has_business_keys", project_name)

        month = current_month()
        current_terms = connection.execute(
            "SELECT enabled FROM project_billing_terms "
            "WHERE project_name=? AND effective_month<=? ORDER BY effective_month DESC LIMIT 1",
            (project_name, month),
        ).fetchone()
        future_enabled_term = connection.execute(
            "SELECT 1 FROM project_billing_terms "
            "WHERE project_name=? AND effective_month>? AND enabled=1 LIMIT 1",
            (project_name, month),
        ).fetchone()
        if (current_terms and bool(current_terms["enabled"])) or future_enabled_term:
            return TocReadiness(False, "shared_project_billing_enabled", project_name)

    if not (settings.toc_email_delivery_configured or settings.toc_sms_configured
            or settings.toc_username_configured or settings.toc_wechat_configured):
        return TocReadiness(False, "transactional_email_not_configured", project_name)

    return TocReadiness(True, None, project_name)
