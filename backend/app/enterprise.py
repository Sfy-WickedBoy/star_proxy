"""Enterprise queries and membership. Every grant names an existing project and Key."""
from __future__ import annotations

import sqlite3
from calendar import monthrange
from typing import Any

from .billing import current_month, micros_to_yuan, month_bounds_utc, previous_month
from .customer_usage import usage_breakdown
from .errors import ApiError
from .quota import KEY_METRICS, PROJECT_METRICS, _quota_row


def invited(db: sqlite3.Connection, normalized: str) -> bool:
    return db.execute(
        """SELECT 1 FROM enterprise_workspaces WHERE enabled=1 AND email_normalized=?
           UNION ALL SELECT 1 FROM enterprise_member_projects r JOIN enterprise_workspaces e ON e.id=r.enterprise_id
           WHERE e.enabled=1 AND r.email_normalized=? LIMIT 1""", (normalized, normalized)
    ).fetchone() is not None


def has_invitations(database) -> bool:
    with database.connect() as db:
        return db.execute("SELECT 1 FROM enterprise_workspaces WHERE enabled=1 LIMIT 1").fetchone() is not None


def membership(db: sqlite3.Connection, account_id: str, session_id: str) -> dict | None:
    row = db.execute("""
        SELECT e.id,e.name FROM enterprise_workspaces e
        JOIN toc_accounts a ON a.email_normalized=e.email_normalized
        JOIN toc_sessions s ON s.account_id=a.id
        WHERE a.id=? AND s.id=? AND s.revoked_at IS NULL AND e.enabled=1
          AND a.status='active' AND a.email_verified_at IS NOT NULL AND lower(a.email)=e.email_normalized
    """, (account_id, session_id)).fetchone()
    return dict(row) if row else None


def workspace_membership(db: sqlite3.Connection, account_id: str, session_id: str) -> dict | None:
    # Key issuance and member management use owner-only membership().
    rows = db.execute("""
        SELECT e.id,e.name,r.project_name FROM enterprise_member_projects r
        JOIN enterprise_workspaces e ON e.id=r.enterprise_id
        JOIN toc_accounts a ON a.email_normalized=r.email_normalized
        JOIN toc_sessions s ON s.account_id=a.id
        WHERE a.id=? AND s.id=? AND s.revoked_at IS NULL AND e.enabled=1
          AND a.status='active' AND a.email_verified_at IS NOT NULL AND lower(a.email)=r.email_normalized
        ORDER BY r.project_name
    """, (account_id, session_id)).fetchall()
    if not rows:
        return membership(db, account_id, session_id)
    return {"id": rows[0]["id"], "name": rows[0]["name"], "isMember": True,
            "projectNames": [r["project_name"] for r in rows if r["id"] == rows[0]["id"]]}


def whole_project(db: sqlite3.Connection, enterprise: str, project: str) -> bool:
    # Recheck the entire scope in the same snapshot as the bill. A newly issued
    # Key, transfer, tombstone or previously billed Key can change eligibility.
    row = db.execute("""
        SELECT COUNT(*) AS total, COUNT(g.key_id) AS granted,
               COUNT(DISTINCT COALESCE(k.customer_ref,'')) AS owners
        FROM api_keys k LEFT JOIN enterprise_key_grants g
          ON g.key_id=k.id AND g.enterprise_id=? AND g.project_name=k.project_name AND k.toc_account_id IS NULL
        WHERE k.project_name=?
    """, (enterprise, project)).fetchone()
    if not row["total"] or row["total"] != row["granted"] or row["owners"] != 1:
        return False
    return db.execute("""
        SELECT 1 FROM billing_usage_items i WHERE i.project_name=? AND NOT EXISTS (
            SELECT 1 FROM enterprise_key_grants g WHERE g.key_id=i.api_key_id
              AND g.project_name=i.project_name AND g.enterprise_id=?
        ) LIMIT 1
    """, (project, enterprise)).fetchone() is None


def grants(db: sqlite3.Connection, enterprise: str, shared: str, project: str | None = None,
           *, allowed: list[str] | None = None) -> dict[str, dict]:
    rows = db.execute("""
        SELECT p.name,p.display_name,ep.full_project,k.id,k.name AS key_name,k.key_prefix,k.status,
               k.created_at,k.last_used_at,
               strftime('%Y-%m-%dT%H:%M:%SZ',COALESCE(MIN(a.operator_expiry,a.owner_expiry),
                   a.operator_expiry,a.owner_expiry),'unixepoch') AS expiry,
               (COALESCE(a.operator_networks,'')!='' OR COALESCE(a.owner_networks,'')!='') AS restricted
        FROM enterprise_projects ep JOIN projects p ON p.name=ep.project_name
        JOIN enterprise_key_grants g ON g.enterprise_id=ep.enterprise_id AND g.project_name=p.name
        JOIN api_keys k ON k.id=g.key_id AND k.project_name=p.name AND k.toc_account_id IS NULL
        LEFT JOIN api_key_access a ON a.key_id=k.id
        WHERE ep.enterprise_id=? AND p.name!=? COLLATE NOCASE AND (? IS NULL OR ep.project_name=?)
        ORDER BY p.display_name,p.name,k.created_at DESC,k.id
    """, (enterprise, shared.strip(), project, project))
    projects: dict[str, dict] = {}
    for row in rows:
        name = row["name"]
        if allowed is not None and name not in allowed:
            continue
        if name not in projects:
            projects[name] = {
                "name": name, "displayName": row["display_name"],
                "fullProject": bool(row["full_project"]) and whole_project(db, enterprise, name),
                "keys": [],
            }
        projects[name]["keys"].append({
            "id": row["id"], "name": row["key_name"], "keyPrefix": row["key_prefix"],
            "status": row["status"], "createdAt": row["created_at"], "lastUsedAt": row["last_used_at"],
            "effectiveExpiresAt": row["expiry"], "hasIpLimits": bool(row["restricted"]),
        })
    return projects


def period(month: str | None) -> tuple[str, str, str]:
    month = month or current_month()
    if not "2000-01" <= month <= current_month():
        raise ApiError("请选择有效的历史月份或本月", 422, "billing_month_invalid")
    return month, *month_bounds_utc(month)


# Keep only successful provider measurements. NULL means that no value was
# reported for that metric. Legacy video completions live in a separate table.
_USAGE = """
    SELECT u.model_alias AS model,u.total_tokens AS tokens,u.generated_images AS images,
           u.video_seconds AS videoSeconds,u.audio_seconds AS audioSeconds,u.input_characters AS characters,
           u.created_at AS occurred
      FROM inference_usage u JOIN enterprise_key_grants g
        ON g.key_id=u.api_key_id AND g.project_name=u.project_name
      JOIN api_keys k ON k.id=g.key_id AND k.project_name=g.project_name AND k.toc_account_id IS NULL
     WHERE g.enterprise_id=:enterprise AND g.project_name=:project AND u.status='succeeded'
       AND u.created_at>=:start AND u.created_at<:end AND (:key IS NULL OR g.key_id=:key)
    UNION ALL
    SELECT COALESCE(m.alias,'视频'),v.total_tokens,NULL,NULL,NULL,NULL,v.created_at
      FROM video_usage v JOIN enterprise_key_grants g
        ON g.key_id=v.api_key_id AND g.project_name=v.project_name
      JOIN api_keys k ON k.id=g.key_id AND k.project_name=g.project_name AND k.toc_account_id IS NULL
      JOIN video_tasks t ON t.api_key_id=v.api_key_id AND t.task_id=v.task_id AND t.project_name=v.project_name
      LEFT JOIN model_catalog m ON m.alias=v.model
     WHERE g.enterprise_id=:enterprise AND g.project_name=:project AND t.status IN ('succeeded','success')
       AND v.created_at>=:start AND v.created_at<:end AND (:key IS NULL OR g.key_id=:key)
"""


def _monthly_usage(db: sqlite3.Connection, enterprise: str, project: str, start: str, end: str,
                   key: str | None = None, *, days: int = 0) -> dict:
    # Only the project detail needs a daily series. Both views use the same
    # Beijing month, successful calls, legacy videos and current grants.
    slot = "CAST(strftime('%d',occurred,'+8 hours') AS INTEGER)-1" if days else "0"
    rows = db.execute(f"""
        SELECT {slot} AS slot,model,COUNT(*) AS calls,SUM(tokens) AS tokens,SUM(images) AS images,
               SUM(videoSeconds) AS videoSeconds,SUM(audioSeconds) AS audioSeconds,
               SUM(characters) AS characters FROM ({_USAGE}) GROUP BY slot,model
    """, dict(enterprise=enterprise, project=project, start=start, end=end, key=key))
    series, models = usage_breakdown(rows, days or 1)
    models.sort(key=lambda row: (-row["calls"], row["model"]))
    return {"usage": models, "dailyUsage": series} if days else {"usage": models}


def visible_statement(db: sqlite3.Connection, name: str, month: str) -> sqlite3.Row | None:
    # The last day of the month must stay visible on the first of the next,
    # even while the operator is still closing that statement.
    today = current_month()
    estimated = month in (today, previous_month(today))
    return db.execute("""
        SELECT id,statement_number,status,subtotal_micros,discount_micros,adjustment_micros,
               total_micros,pending_count,updated_at
          FROM billing_statements WHERE project_name=? AND billing_month=?
           AND (status IN ('confirmed','paid') OR (status='draft' AND ? AND
            (SELECT enabled FROM project_billing_terms WHERE project_name=?
             AND effective_month<=? ORDER BY effective_month DESC LIMIT 1)=1))
    """, (name, month, estimated, name, month)).fetchone()


def overview(db: sqlite3.Connection, enterprise: str, projects: dict[str, dict], month: str | None) -> dict:
    month, start, end = period(month)
    current = month == current_month()
    billed = paid = unpaid = pending = count = 0
    result = []
    for name, project in projects.items():
        keys = project["keys"]
        item = {
            "name": name, "displayName": project["displayName"], "fullProject": project["fullProject"],
            "keyCount": sum(key["status"] != "deleted" for key in keys),
            **_monthly_usage(db, enterprise, name, start, end), "statement": None,
        }
        if project["fullProject"]:
            # Read the last completed reconciliation without triggering writes.
            bill = visible_statement(db, name, month)
            if bill:
                count += 1
                billed += bill["total_micros"]
                paid += bill["total_micros"] if bill["status"] == "paid" else 0
                unpaid += bill["total_micros"] if bill["status"] == "confirmed" else 0
                pending += bill["pending_count"]
                item["statement"] = {
                    "number": bill["statement_number"] if bill["status"] != "draft" else None,
                    "status": "estimated" if bill["status"] == "draft" else bill["status"],
                    "pendingCount": bill["pending_count"], "updatedAt": bill["updated_at"],
                    **{field + "Yuan": micros_to_yuan(bill[field + "_micros"])
                       for field in ("subtotal", "discount", "adjustment", "total")},
                }
        result.append(item)
    return {
        "month": month, "currentMonth": current_month(), "projects": result,
        "billing": {"count": count, "pendingCount": pending,
                    "totalYuan": micros_to_yuan(billed) if count else None,
                    "paidYuan": micros_to_yuan(paid) if count and not current else None,
                    "unpaidYuan": micros_to_yuan(unpaid) if count and not current else None},
    }


def check_key(project: dict, key_id: str | None) -> None:
    if key_id is not None and not any(key["id"] == key_id for key in project["keys"]):
        raise ApiError("找不到已授权的 Key", 404, "enterprise_key_not_found")


def project_detail(db: sqlite3.Connection, enterprise: str, project: dict, month: str | None,
                   key_id: str | None, before: int | None, limit: int) -> dict[str, Any]:
    name = project["name"]
    month, start, end = period(month)
    keys = project["keys"]
    check_key(project, key_id)
    quota = db.execute("SELECT * FROM project_quotas WHERE project_name=? AND enabled=1", (name,)).fetchone()
    key_quotas = {row["api_key_id"]: row for row in db.execute("""
        SELECT q.* FROM api_key_quotas q JOIN enterprise_key_grants g ON g.key_id=q.api_key_id
        WHERE g.enterprise_id=? AND g.project_name=?
    """, (enterprise, name))}
    for key in keys:
        key["quota"] = _quota_row(key_quotas.get(key["id"]), KEY_METRICS) if quota else None
    logs = db.execute("""
        SELECT l.id,l.api_key_id AS keyId,l.request_id AS requestId,l.created_at AS createdAt,
               l.action,l.model_alias AS model,l.status_code AS statusCode,l.duration_ms AS durationMs
          FROM request_logs l JOIN enterprise_key_grants g
            ON g.key_id=l.api_key_id AND g.project_name=l.project_name
          JOIN api_keys k ON k.id=g.key_id AND k.project_name=g.project_name AND k.toc_account_id IS NULL
         WHERE g.enterprise_id=? AND g.project_name=? AND l.log_type='http'
           AND l.created_at>=? AND l.created_at<? AND (? IS NULL OR l.api_key_id=?)
           AND (? IS NULL OR l.id<?)
         ORDER BY l.id DESC LIMIT ?
    """, (enterprise, name, start, end, key_id, key_id, before, before, limit + 1)).fetchall()
    return {
        **project, "month": month, "quota": _quota_row(quota, PROJECT_METRICS) if quota and project["fullProject"] else None,
        **_monthly_usage(db, enterprise, name, start, end, key_id, days=monthrange(*map(int, month.split("-")))[1]),
        "logs": [dict(row) for row in logs[:limit]],
        "nextBefore": logs[limit - 1]["id"] if len(logs) > limit else None,
    }
