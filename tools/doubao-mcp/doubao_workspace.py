"""Use delegated finance reads when granted, otherwise link to the customer workspace."""
import asyncio
import ctypes
from pathlib import Path
from uuid import uuid4
import calendar
import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from urllib.parse import urlencode
from uuid import UUID

import httpx
from pydantic import Field

Month = Annotated[str, Field(pattern=r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$")]
Project = Annotated[str, Field(min_length=1, max_length=64)]
Group = Literal["day", "model", "key", "detail"]


def dates(period):
    today = datetime.now(timezone(timedelta(hours=8))).date()
    if period in ("today", "7d", "30d"):
        days = {"today": 1, "7d": 7, "30d": 30}[period]
        return today - timedelta(days=days - 1), today
    if not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", period):
        raise ValueError("请选择 today、7d、30d 或 YYYY-MM。")
    start = date.fromisoformat(period + "-01")
    return start, start.replace(day=calendar.monthrange(start.year, start.month)[1])


def save_bill(month, body):
    folder = Path.home() / "Downloads"
    name = f"star-bill-{month}-{uuid4().hex[:12]}.csv"
    message = f"确认保存当前 Key 的 {month} 账单至下载文件夹？文件包含财务信息。"
    if ctypes.windll.user32.MessageBoxW(None, message, "星辰账单导出", 0x10124) != 6:
        return {"status": "cancelled"}
    try:
        folder.mkdir(exist_ok=True)
        with (folder / name).open("xb") as output:
            output.write(body)
    except OSError:
        raise ValueError("账单保存失败，请检查本机下载文件夹权限与空间。") from None
    return {"status": "saved", "file_name": name, "month": month, "note": "已保存至当前 Windows 用户的 Downloads 文件夹。"}


def register(server, query, authorization, origin):
    workspace = origin + "/workspace/app/"

    async def finance(path, **params):
        async with httpx.AsyncClient(base_url=origin, trust_env=False, timeout=30) as client:
            try:
                response = await client.get(path, headers={"Authorization": authorization.get()},
                                            params={k: v for k, v in params.items() if v is not None})
                if response.status_code in (403, 404):
                    try:
                        code = response.json().get("error", {}).get("code")
                    except (AttributeError, ValueError):
                        code = None
                    if code == "finance_bill_unavailable":
                        raise ValueError("该账期暂无可见账单。")
                    if code == "finance_access_denied" or response.status_code == 404:
                        return None
                response.raise_for_status()
            except httpx.HTTPError:
                raise ValueError("财务查询失败，请检查权限、查询参数和连接状态。") from None
            if path.endswith("/export"):
                if response.headers.get("content-type", "").startswith("text/csv") and response.content.startswith(b"\xef\xbb\xbf"):
                    return response.content
                raise ValueError("账单格式异常，未保存。")
            try:
                data = response.json()
                if isinstance(data, dict):
                    return data
            except ValueError:
                pass
            raise ValueError("财务响应格式异常。")

    async def identity():
        async with httpx.AsyncClient(base_url=origin, trust_env=False, timeout=10) as client:
            try:
                response = await client.get("/api/auth/me", headers={"Authorization": authorization.get()})
                response.raise_for_status()
                data = response.json()
                if data["authenticated"] is True:
                    return str(UUID(data["apiKeyId"])), data.get("videoAccess") is True
            except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
                pass
        raise ValueError("无法验证当前 Key，请核对连接、Key 状态和出口 IP。")

    @server.tool()
    async def get_account_status() -> dict[str, object]:
        """查询星辰业务 Key 状态、计费开关、可用模型数和视频授权。获单独授权后可查个人余额或企业限额。"""
        _, video = await identity()
        result = await query("available", "all", "", False, True, "name", 0, 1)
        account = await finance("/v1/account/status")
        status = {"authenticated": True, "video_access": video, "models": result["summary"],
                "billing_enabled": result["billing_enabled"], "month": result["month"],
                "balance_available_yuan": None, "reserved_yuan": None,
                "workspace_url": workspace, "personal_wallet_url": origin + "/api/customer/wallet?limit=1",
                "note": "余额和授信须登录对应客户工作台查看。计费开关和授权数量不能证明余额充足。"}

        if account:
            visible = {"account_type", "currency", "balance_available_yuan", "reserved_yuan",
                       "credit_available_yuan", "window_quota", "key_limits", "project_limits", "credit_enabled"}
            status.update({k: v for k, v in account.items() if k in visible})
            status["note"] = "个人余额与企业限额分开，null 表示未提供；授信开关不代表剩余金额。"
        return status

    async def filters(project_name):
        key_id, _ = await identity()
        params = {"keyId": key_id}
        if project_name is not None:
            if not project_name.strip() or "vap_live_" in project_name:
                raise ValueError("请提供项目名称，不要输入业务 Key。")
            params["projectName"] = project_name
        return params

    @server.tool()
    async def get_usage(period: str = "7d", project_name: Project | None = None,
                        model: Annotated[str, Field(max_length=120)] | None = None,
                        group_by: Group = "model",
                        limit: Annotated[int, Field(ge=1, le=100)] = 50) -> dict[str, object]:
        """查询当前 Key 实际用量及可见账期费用。无财务授权时仅提供登录链接，企业链接需项目名。
        period 为 today、7d、30d 或 YYYY-MM。仅 status=ok 表示已读取。
        """
        start, end = dates(period)
        params = await filters(project_name)
        if model:
            if not re.fullmatch(r"[a-zA-Z0-9_.:-]+", model) or "vap_live_" in model:
                raise ValueError("请使用完整模型 ID。")
            params["model"] = model
        report = await finance("/v1/usage", start_date=start, end_date=end, limit=limit,
                               project_name=project_name, model=model, group_by=group_by)
        if report is not None:
            stats = report.get("statistics") or {}
            series = stats.get("series", [])
            result = {"status": "ok", "scope": "current_key", "start_date": str(start), "end_date": str(end),
                      "requests": sum(row["requests"] for row in series),
                      "succeeded": sum(row["calls"] for row in series),
                      "failed": sum(row["failed"] for row in series),
                      "billing": report["billing"], "group_by": group_by,
                      "note": "调用记录和账期均按北京时间。缺失金额、空账单及待计费记录不代表免费。"}
            if group_by == "detail":
                result["records"] = report["usage"]
            elif group_by == "model":
                result["models"] = stats.get("models", [])
            else:
                if group_by == "key":
                    result["key_id"] = params["keyId"]
                result.update(series=series, interval_hours=stats.get("intervalHours"))
            return result
        base = origin + "/api/customer/"
        route = "enterprise/usage" if project_name else "usage"
        usage = dict(params, startDate=start, endDate=end, limit=limit)
        reports = []
        cursor = start
        while cursor <= end:
            stop = min(end, cursor.replace(day=calendar.monthrange(cursor.year, cursor.month)[1]))
            bill = dict(params, month=cursor.strftime("%Y-%m"), startDate=cursor, endDate=stop,
                        groupBy=group_by, pageSize=limit)
            reports.append(base + "bill-details?" + urlencode(bill))
            if stop == end:
                break
            cursor = stop + timedelta(days=1)
        return {"status": "customer_login_required", "workspace_url": workspace,
                "usage_url": base + route + "?" + urlencode(usage), "monthly_bill_urls": reports,
                "note": "请用登录客户工作台的同一浏览器打开。仅筛选当前 Key；调用历史和账期归集口径可能不同。"}

    @server.tool()
    async def export_bill(month: Month, project_name: Project | None = None,
                          group_by: Group = "detail") -> dict[str, object]:
        """导出当前 Key 的 CSV 账单至本机下载目录，保存前弹窗确认。未授权时提供工作台下载链接，企业链接需项目名。"""
        params = await filters(project_name)
        body = await finance("/v1/billing/export", month=month, group_by=group_by, project_name=project_name)
        if body is not None:
            return await asyncio.to_thread(save_bill, month, body)
        params.update(month=month, groupBy=group_by, format="csv")
        return {"status": "customer_login_required", "workspace_url": workspace, "month": month,
                "download_url": origin + "/api/customer/bill-details?" + urlencode(params),
                "note": "该链接不包含登录凭证。请在已登录的客户浏览器下载，企业需有账单权限。仅含当前 Key 明细，不代表完整项目账单。"}
