"""Scoped customer reporting. Never query an admin export or trust a caller-selected project."""
import sqlite3
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import enterprise
from ..billing import micros_to_yuan
from ..customer_bills import STATES, BillQuery, bill_response
from ..customer_usage import EnterpriseProject, PersonalAccount, read_usage
from ..errors import ApiError
from ..quota import KEY_METRICS, PROJECT_METRICS, SHANGHAI, _quota_row
from .access import Connection, audit, can_bill, digest, live, origin, throttle, token
from .catalog import generation_info

router = APIRouter(prefix="/api/customer/mcp", include_in_schema=False)


def checked(request, db, connection_id, permission, account):
    grant = db.execute("SELECT * FROM mcp_connections WHERE id=? AND account_id=?",
                       (connection_id, account)).fetchone()
    row = live(request, db, grant)
    if (not row or permission not in grant["scopes"].split()
            or (permission == "bill_export" and not can_bill(db, row))):
        raise ApiError("当前连接不可用或无此权限", 403, "mcp_scope_denied")
    return row


def receipt(request, conn, task_id):
    """Only return the posted wallet amount or a customer-visible statement item."""
    if "usage_read" not in conn.scopes:
        return None
    try:
        with request.app.state.database.connect() as db:
            db.execute("BEGIN")
            row = checked(request, db, conn.id, "usage_read", conn.account)
            if not can_bill(db, row):
                return None
            field = "task_id" if task_id else "request_id"
            record = db.execute(f"""SELECT id FROM inference_usage
                    WHERE {field}=? AND api_key_id=? AND project_name=? AND status='succeeded'""",
                                (task_id or request.state.request_id, conn.key.id, conn.key.project_name)).fetchone()
            if not record:
                return None
            if conn.enterprise:
                item = db.execute("""SELECT net_amount_micros,billing_month,statement_id FROM billing_usage_items
                          WHERE source_type='relay' AND source_id=? AND api_key_id=? AND project_name=? AND status='rated'""",
                                  (record["id"], conn.key.id, conn.key.project_name)).fetchone()
                if item:
                    statement = enterprise.visible_statement(db, conn.key.project_name, item["billing_month"])
                    if statement and statement["id"] == item["statement_id"] and item[0] is not None:
                        return {"amount_yuan": micros_to_yuan(item[0]), "state": statement["status"]}
            else:
                item = db.execute("""SELECT actual_micro FROM toc_usage_reservations
                          WHERE usage_id=? AND api_key_id=? AND account_id=? AND status='settled'""",
                                  (record["id"], conn.key.id, conn.account)).fetchone()
                if item and item[0] is not None:
                    return {"amount_yuan": micros_to_yuan(item[0]), "state": "settled"}
    except (sqlite3.Error, ApiError):
        # A failed balance lookup must never turn a completed generation into a failed submission.
        return None
    return None


def status(request: Request, conn: Connection, models, names):
    key = conn.key
    generation = generation_info(request, key, models)
    authorized = "generate" in conn.scopes
    ready = authorized and any(generation["model_counts"].values())
    if not authorized:
        action = ("请从应用重新发起 OAuth 授权，选择「生成与任务」。" if conn.oauth else
                  "请在工作台「连接豆包」找到对应的专用 Key，点击「开启生成」。")
    elif not ready:
        action = "已授权生成，但当前 Key 没有可用的生成模型。请按 unavailable 中的提示开通所需能力。"
    else:
        action = "用 generate 传 kind 和 prompt 选型询价，展示费用并等待用户确认。"
    generation.update(authorized=authorized, ready=ready, next_action=action,
                      workspace_url=origin(request) + "/workspace/app/?view=mcp")
    if generation["video_approval_required"]:
        generation["approval_url"] = origin(request) + "/workspace/app/?view=security"
    result = {"account_type": "enterprise" if conn.enterprise else "personal", "currency": "CNY",
              "enabled_modalities": sorted({m["modality"] for m in models}), "model_count": len(models),
              "generation": generation, "tools": sorted(names), "connection_suffix": conn.id[-6:],
              "scopes": sorted(conn.scopes),
              "balance_available_yuan": None, "reserved_yuan": None, "warnings": [],
              "workspace_url": origin(request) + "/workspace/app/?view=usage",
              "note": "当前授权及限额不保证余额充足，空值表示未提供。"}
    identity = request.state.api_key_identity
    expire = min((t for t in (identity["operator_expiry"], identity["owner_expiry"]) if t), default=None)
    result["key_expires_at"] = datetime.fromtimestamp(expire, timezone.utc).isoformat() if expire else None
    if "usage_read" not in conn.scopes:
        return result
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        row = checked(request, db, conn.id, "usage_read", conn.account)
        quota, sub = request.app.state.quota._configs(db, key.project_name, key.id)
        result["key_limits"] = _quota_row(sub, KEY_METRICS) if quota else None
        if not conn.enterprise:
            wallet = db.execute("""SELECT available_micro,reserved_micro FROM toc_wallet_accounts
                                 WHERE account_id=?""", (conn.account,)).fetchone()
            if wallet:
                result.update(balance_available_yuan=micros_to_yuan(wallet[0]), reserved_yuan=micros_to_yuan(wallet[1]))
                if wallet[0] <= 0:
                    result["warnings"].append("余额不足，请在工作台核对并联系管理员。")
            if db.execute("SELECT 1 FROM toc_wallet_freezes WHERE account_id=?", (conn.account,)).fetchone():
                result["warnings"].append("钱包冻结，存在待核对用量。")
        elif can_bill(db, row):
            result["project_limits"] = _quota_row(quota, PROJECT_METRICS) if quota else None
            result["credit_enabled"] = bool(db.execute("""
                SELECT 1 FROM enterprise_credit_accounts a JOIN enterprise_credit_scopes s ON s.account_id=a.id
                WHERE a.enabled=1 AND s.project_name=? AND (s.customer_ref='' OR s.customer_ref=?)
            """, (key.project_name, key.customer_ref)).fetchone())
    return result


def bill(db, row, month, **options):
    filters = BillQuery(month=month, keyId=[row["id"]], **options)
    if row["toc_account_id"]:
        return bill_response(db, filters, account=row["toc_account_id"], include_options=False)
    statement = enterprise.visible_statement(db, row["projectName"], month)
    if not statement:
        return None
    filters.projectName = [row["projectName"]]
    return bill_response(db, filters, statements=[statement], include_options=False)


def dates(period: str) -> tuple[date, date]:
    today = datetime.now(SHANGHAI).date()
    if period in ("today", "7d", "30d"):
        return today - timedelta(days={"today": 0, "7d": 6, "30d": 29}[period]), today
    enterprise.period(period)
    start = date.fromisoformat(period + "-01")
    return start, start.replace(day=monthrange(start.year, start.month)[1])


def usage(request, conn, args):
    start, end = dates(args.period)
    group = args.group_by
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        row = checked(request, db, conn.id, "usage_read", conn.account)
        scope = (EnterpriseProject(conn.enterprise, conn.key.project_name) if conn.enterprise
                 else PersonalAccount(conn.account))
        report = read_usage(db, scope, key_id=conn.key.id, start_date=start, end_date=end,
                            model=args.model, limit=args.limit, billing_time=True)
        stats = report["statistics"] or {}
        series = stats.get("series", [])
        result = {"scope": "current_key", "timezone": "Asia/Shanghai", "start_date": start.isoformat(),
                  "end_date": end.isoformat(), "request_count": sum(x["requests"] for x in series),
                  "succeeded": sum(x["calls"] for x in series), "failed": sum(x["failed"] for x in series),
                  "billing": [], "group_by": group,
                  "note": "仅当前 Key。账期与调用时间可能不同，缺失金额、待核对记录或不可见账单不代表免费。"}
        if args.detail or group == "detail":
            result["records"] = [{k: v for k, v in r.items() if k not in {"apiKeyName", "apiKeyId", "id"}}
                                 for r in report["usage"]]
        if group == "model":
            result["models"] = stats.get("models", [])[:args.limit]
            result["truncated"] = len(stats.get("models", [])) > args.limit
        elif group in ("day", "key"):
            result.update(series=series, interval_hours=stats.get("intervalHours"))
        complete = can_bill(db, row)
        if complete:
            cursor = start
            while cursor <= end:
                month = cursor.isoformat()[:7]
                following = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
                stop = min(end, following - timedelta(days=1))
                grouped = group in ("model", "day")
                summary = bill(db, row, month, format="json" if grouped else "preview", groupBy=group,
                               pageSize=args.limit, startDate=cursor if cursor.day != 1 else None,
                               endDate=stop, model=[args.model] if args.model else [])
                if summary:
                    entry = {k: summary[k] for k in ("state", "count", "totalYuan", "pending")}
                    entry["month"] = month
                    if grouped:
                        entry["groups"] = [{k: item[k] for k in (group, "records", "pending", "amountYuan")}
                                           for item in summary["items"]]
                        entry["truncated"] = summary["rowCount"] > len(entry["groups"])
                    result["billing"].append(entry)
                else:
                    complete = False
                cursor = following
        result["unknown"] = result["request_count"] - result["succeeded"] - result["failed"]
        if args.detail or group == "detail":
            result["records_truncated"] = result["request_count"] > len(result["records"])
        complete = complete and all(not entry["pending"] and entry["totalYuan"] is not None
                                    for entry in result["billing"])
        result["total_cost_yuan"] = (format(sum(Decimal(e["totalYuan"]) for e in result["billing"]), ".6f")
                                     if complete else None)
        result["billing_status"] = ("partial" if not complete else "estimated" if any(
            e["state"] == STATES["draft"] for e in result["billing"]) else "confirmed")
    return result


def export(request, conn, month):
    enterprise.period(month)
    throttle(request, "export:" + conn.id, 30)
    db_service = request.app.state.database
    with db_service.connect() as db:
        db.execute("BEGIN")
        row = checked(request, db, conn.id, "bill_export", conn.account)
        info = bill(db, row, month, format="preview")
        if info is None:
            raise ApiError("该账期暂无可见账单", 404, "mcp_bill_unavailable")
    raw = token("mcpb_")
    ttl = request.app.state.settings.mcp_export_ttl_seconds
    expires = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(seconds=ttl)
    with db_service.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        checked(request, db, conn.id, "bill_export", conn.account)
        db.execute("DELETE FROM mcp_exports WHERE expires<=unixepoch()")
        db.execute("INSERT INTO mcp_exports(token_hash,connection_id,month,expires) VALUES (?,?,?,?)",
                   (digest(raw), conn.id, month, int(expires.timestamp())))
        audit(request, db, conn.account, "export", conn.key.id)
    return {"statement": {"month": month, "state": info["state"], "total_yuan": info["totalYuan"],
                          "item_count": info["count"], "pending": info["pending"]},
            "download": {"url": origin(request) + "/workspace/app/?view=mcp#bill=" + raw,
                         "expires_at": expires.isoformat(), "file_name": f"bill-{month}.csv"},
            "note": "仅当前 Key。请授权人登录工作台后确认下载，链接仅可用一次。预估可能变化，迟到用量按账期补记。"}


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(pattern=r"^mcpb_[a-zA-Z0-9_-]{43}$")


@router.post("/download")
def download(request: Request, payload: Ticket):
    origin(request)
    throttle(request, "download", 60)
    account = request.state.toc_principal.account_id
    database = request.app.state.database
    with database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        item = db.execute("""UPDATE mcp_exports SET downloaded=unixepoch()
            WHERE token_hash=? AND downloaded IS NULL AND expires>unixepoch()
            AND connection_id IN (SELECT id FROM mcp_connections WHERE account_id=?)
            RETURNING connection_id,month""", (digest(payload.ticket), account)).fetchone()
        if not item:
            raise ApiError("下载链接已失效或不属于当前账号", 404, "mcp_export_invalid")
        row = checked(request, db, item["connection_id"], "bill_export", account)
        audit(request, db, account, "download", row["id"])
    # Do not hold the write lock while materializing the CSV.
    with database.connect() as db:
        db.execute("BEGIN")
        row = checked(request, db, item["connection_id"], "bill_export", account)
        response = bill(db, row, item["month"], format="csv")
        if response is None:
            raise ApiError("该账期暂无可见账单", 404, "mcp_bill_unavailable")
        return response
