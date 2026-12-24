from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from ..admin_auth import AdminPrincipal
from ..billing import current_month
from ..errors import ApiError
from ..schemas import (
    BillingAdjustmentCreate,
    BillingPaymentCreate,
    BillingRateUpdate,
    BillingUsageResolution,
    BillingSensitiveAction,
    PlatformMeterCutover,
    PlatformMeterOperationControl,
    ProjectBillingUpdate,
    TocWalletAdjustment,
    TocWalletGrant,
    TocWalletSensitiveOperation,
)
from ..security import AdminDependency, BusinessAdminDependency
from ..toc_wallet import WalletAuditContext


router = APIRouter(prefix="/api/internal/billing", tags=["项目计费账单"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ua(request: Request) -> str | None:
    return request.headers.get("user-agent")


def _reauth(request: Request, principal: AdminPrincipal, password: str, action: str) -> None:
    request.app.state.admin_auth.verify_current_password(
        principal, password, _ip(request), _ua(request), action
    )


def _audit(
    request: Request,
    principal: AdminPrincipal,
    action: str,
    target_type: str,
    target_id: str,
    *,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    request.app.state.database.write_admin_audit(
        actor=principal.username,
        actor_id=principal.id,
        source_ip=_ip(request),
        user_agent=_ua(request),
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=before,
        after=after,
    )


def _wallet_audit(request: Request, principal: AdminPrincipal, action: str) -> WalletAuditContext:
    return WalletAuditContext(
        actor=principal.username,
        actor_id=principal.id,
        source_ip=_ip(request),
        user_agent=_ua(request),
        action=action,
    )


@router.get("/toc/accounts")
def list_toc_wallet_accounts(
    request: Request,
    _: BusinessAdminDependency,
) -> dict:
    return {"accounts": request.app.state.toc_wallet.list_accounts()}


@router.get("/toc/accounts/{account_id}/ledger")
def list_toc_wallet_entries(
    account_id: str,
    request: Request,
    _: BusinessAdminDependency,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    return {"entries": request.app.state.toc_wallet.list_entries(account_id, limit=limit)}


@router.get("/toc/accounts/{account_id}/wallet/reviews")
def list_toc_wallet_reviews(
    account_id: str,
    request: Request,
    _: BusinessAdminDependency,
) -> dict:
    return {"reviews": request.app.state.toc_wallet.list_pending_reviews(account_id)}


@router.post("/toc/accounts/{account_id}/wallet/reviews/{reservation_id}/settle")
def settle_toc_wallet_review(
    account_id: str,
    reservation_id: str,
    payload: TocWalletSensitiveOperation,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(
        request,
        principal,
        payload.current_password.get_secret_value(),
        "toc.wallet.review.settle",
    )
    result = request.app.state.toc_wallet.settle_pending_review(
        account_id,
        reservation_id,
        reason=payload.reason,
        actor_admin_id=principal.id,
        audit=_wallet_audit(request, principal, "toc.wallet.review.settle"),
    )
    return {"review": result}


@router.post("/toc/accounts/{account_id}/wallet/grants")
def grant_toc_wallet_credit(
    account_id: str,
    payload: TocWalletGrant,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(
        request,
        principal,
        payload.current_password.get_secret_value(),
        "toc.wallet.grant",
    )
    return request.app.state.toc_wallet.grant(
        account_id,
        payload.amount_yuan,
        source_id=payload.source_id,
        reason=payload.reason,
        actor_admin_id=principal.id,
        audit=_wallet_audit(request, principal, "toc.wallet.grant"),
    )


@router.post("/toc/accounts/{account_id}/wallet/adjustments")
def adjust_toc_wallet_credit(
    account_id: str,
    payload: TocWalletAdjustment,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(
        request,
        principal,
        payload.current_password.get_secret_value(),
        "toc.wallet.adjust",
    )
    return request.app.state.toc_wallet.adjust(
        account_id,
        payload.delta_yuan,
        source_id=payload.source_id,
        reason=payload.reason,
        actor_admin_id=principal.id,
        audit=_wallet_audit(request, principal, "toc.wallet.adjust"),
    )


@router.post("/toc/accounts/{account_id}/wallet/ledger/{entry_id}/reverse")
def reverse_toc_wallet_entry(
    account_id: str,
    entry_id: str,
    payload: TocWalletSensitiveOperation,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(
        request,
        principal,
        payload.current_password.get_secret_value(),
        "toc.wallet.reverse",
    )
    return request.app.state.toc_wallet.reverse_entry(
        account_id,
        entry_id,
        reason=payload.reason,
        actor_admin_id=principal.id,
        audit=_wallet_audit(request, principal, "toc.wallet.reverse"),
    )


@router.get("/ark-reconciliation")
def ark_reconciliation(request: Request, _: BusinessAdminDependency, day: date | None = None) -> dict:
    return request.app.state.ark_bills.report(day)


@router.post("/ark-reconciliation")
def queue_ark_reconciliation(
    request: Request, day: date, payload: BillingSensitiveAction, principal: BusinessAdminDependency,
) -> dict:
    action = "billing.ark.sync"
    _reauth(request, principal, payload.current_password, action)
    result = request.app.state.ark_bills.enqueue(day)
    _audit(request, principal, action, "ark_bill_day", day.isoformat(), after={"state": result["state"]})
    return result


@router.get("/rates")
def list_rates(
    request: Request,
    _: AdminDependency,
    month: str = Query(default_factory=current_month, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    order: Literal["catalog", "recent"] = "catalog",
) -> dict:
    return {"month": month, "rates": request.app.state.billing.rates(month, recent_first=order == "recent")}


@router.put("/rates/{model_alias}")
def update_rate(
    model_alias: str,
    payload: BillingRateUpdate,
    request: Request,
    principal: AdminDependency,
) -> dict:
    if principal.role != "super_admin":
        raise ApiError("只有超级管理员可以维护全局模型价目", 403, "super_admin_required")
    _reauth(request, principal, payload.current_password, "billing.rate.update")
    before = request.app.state.billing.get_rate(model_alias, payload.effective_month)
    rate = request.app.state.billing.set_rate(
        model_alias, payload.effective_month, payload.prices, principal
    )
    _audit(
        request,
        principal,
        "billing.rate.update",
        "billing_model_rate",
        f"{model_alias}:{payload.effective_month}",
        before={"rules": before["rules"]},
        after={"rules": rate["rules"]},
    )
    return {"rate": rate}


@router.get("/projects/{project_name}")
def get_project_billing(
    project_name: str,
    request: Request,
    _: BusinessAdminDependency,
    month: str = Query(default_factory=current_month, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
) -> dict:
    return {"billing": request.app.state.billing.project_terms(project_name, month)}


@router.get("/platform-rates/cutover")
def get_platform_cutover_readiness(
    request: Request,
    _: BusinessAdminDependency,
    month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
) -> dict:
    return {"readiness": request.app.state.billing.platform_cutover_readiness(month)}


@router.get("/platform-rates/{model_alias}")
def get_platform_rate_draft(
    model_alias: str,
    request: Request,
    _: BusinessAdminDependency,
    month: str = Query(default_factory=current_month, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
) -> dict:
    return {"draft": request.app.state.billing.platform_rate_draft(model_alias, month)}


@router.put("/platform-rates/{model_alias}")
def update_platform_rate_draft(
    model_alias: str,
    payload: BillingRateUpdate,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.platform_rate_draft.update")
    draft = request.app.state.billing.set_platform_rate_draft(
        model_alias, payload.effective_month, payload.prices, principal,
        source_ip=_ip(request), user_agent=_ua(request),
    )
    return {"draft": draft}


@router.post("/platform-rates/cutover")
def schedule_platform_cutover(
    payload: PlatformMeterCutover,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.platform_meter.cutover")
    cutover = request.app.state.billing.activate_platform_cutover(
        payload.effective_month, principal, source_ip=_ip(request), user_agent=_ua(request),
    )
    return {"cutover": cutover}


@router.post("/platform-rates/operations/{model_alias}/{operation}/pause")
def pause_platform_operation(
    model_alias: str,
    operation: str,
    payload: PlatformMeterOperationControl,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.platform_meter.operation.pause")
    result = request.app.state.billing.set_platform_operation_status(
        model_alias, operation, "paused", payload.reason, principal,
        source_ip=_ip(request), user_agent=_ua(request),
    )
    return {"operation": result}


@router.post("/platform-rates/operations/{model_alias}/{operation}/resume")
def resume_platform_operation(
    model_alias: str,
    operation: str,
    payload: PlatformMeterOperationControl,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.platform_meter.operation.resume")
    result = request.app.state.billing.set_platform_operation_status(
        model_alias, operation, "active", payload.reason, principal,
        source_ip=_ip(request), user_agent=_ua(request),
    )
    return {"operation": result}


@router.put("/projects/{project_name}")
def update_project_billing(
    project_name: str,
    payload: ProjectBillingUpdate,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.project.update")
    before = request.app.state.billing.project_terms(project_name, payload.effective_month)
    billing = request.app.state.billing.set_project_terms(
        project_name, payload.effective_month, payload.enabled, payload.discount_bps, principal
    )
    _audit(
        request,
        principal,
        "billing.project.update",
        "project",
        project_name,
        before=before,
        after=billing,
    )
    return {"billing": billing}


@router.get("/usage-trend")
def billing_usage_trend(
    request: Request,
    _: BusinessAdminDependency,
    project_name: str = Query(alias="projectName", min_length=1, max_length=64),
    month: str = Query(default_factory=current_month),
) -> dict:
    return request.app.state.billing.usage_trend(project_name, month)


@router.get("/usage.csv")
def billing_usage_export(
    request: Request,
    _: BusinessAdminDependency,
    project_name: str = Query(alias="projectName", min_length=1, max_length=64),
    month: str = Query(default_factory=current_month),
) -> Response:
    content = request.app.state.billing.usage_csv(project_name, month)
    return Response(content=content, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="usage-{month}.csv"', "Cache-Control": "no-store",
    })


@router.get("/calls")
def billing_calls(
    request: Request,
    _: BusinessAdminDependency,
    project_name: str = Query(alias="projectName", min_length=1, max_length=64),
    month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    day: date | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000000),
) -> dict:
    return request.app.state.billing.calls(project_name, month, limit, offset, day)


@router.get("/preview")
async def billing_preview(
    request: Request,
    _: BusinessAdminDependency,
    project_name: str = Query(alias="projectName", min_length=1, max_length=64),
    month: str = Query(default_factory=current_month, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
) -> dict:
    return await request.app.state.billing.preview(project_name, month)


@router.get("/statements")
def list_statements(
    request: Request,
    _: BusinessAdminDependency,
    project_name: str | None = Query(default=None, alias="projectName", max_length=64),
    month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    status: str | None = Query(default=None, pattern=r"^(draft|confirmed|paid)$"),
) -> dict:
    return {
        "statements": request.app.state.billing.statements(project_name, month, status)
    }


@router.get("/statements/{statement_id}")
def get_statement(
    statement_id: str, request: Request, _: BusinessAdminDependency
) -> dict:
    return {"statement": request.app.state.billing.statement(statement_id)}


@router.post("/statements/{statement_id}/recalculate")
async def recalculate_statement(
    statement_id: str, request: Request, principal: BusinessAdminDependency
) -> dict:
    before = request.app.state.billing.statement(statement_id)
    await request.app.state.billing.reconcile(before["projectName"], before["month"])
    statement = request.app.state.billing.statement(statement_id)
    _audit(
        request,
        principal,
        "billing.statement.recalculate",
        "billing_statement",
        statement_id,
        before={"totalYuan": before["totalYuan"], "pendingCount": before["pendingCount"]},
        after={"totalYuan": statement["totalYuan"], "pendingCount": statement["pendingCount"]},
    )
    return {"statement": statement}


@router.post("/statements/{statement_id}/pending/{item_id}/resolve")
async def resolve_pending_usage(statement_id: str, item_id: str, payload: BillingUsageResolution,
                                request: Request, principal: BusinessAdminDependency) -> dict:
    _reauth(request, principal, payload.current_password, "billing.usage.resolve")
    billing = request.app.state.billing
    before = billing.statement(statement_id)
    billing.resolve_usage(statement_id, item_id, payload.measurements, payload.evidence, principal, _ip(request), _ua(request))
    await billing.reconcile(before["projectName"], before["month"])
    return {"statement": billing.statement(statement_id)}


@router.post("/statements/{statement_id}/adjustments")
def add_adjustment(
    statement_id: str,
    payload: BillingAdjustmentCreate,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.adjustment.create")
    statement = request.app.state.billing.add_adjustment(
        statement_id, payload.amount_yuan, payload.reason, principal
    )
    _audit(
        request,
        principal,
        "billing.adjustment.create",
        "billing_statement",
        statement_id,
        after={"amountYuan": payload.amount_yuan, "reason": payload.reason, "totalYuan": statement["totalYuan"]},
    )
    return {"statement": statement}


@router.delete("/statements/{statement_id}/adjustments/{adjustment_id}")
def delete_adjustment(
    statement_id: str,
    adjustment_id: str,
    payload: BillingSensitiveAction,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.adjustment.delete")
    statement = request.app.state.billing.delete_adjustment(statement_id, adjustment_id)
    _audit(
        request,
        principal,
        "billing.adjustment.delete",
        "billing_adjustment",
        adjustment_id,
        after={"deleted": True, "statementId": statement_id},
    )
    return {"statement": statement}


@router.post("/statements/{statement_id}/confirm")
def confirm_statement(
    statement_id: str,
    payload: BillingSensitiveAction,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.statement.confirm")
    statement = request.app.state.billing.confirm(statement_id, principal)
    _audit(
        request,
        principal,
        "billing.statement.confirm",
        "billing_statement",
        statement_id,
        after={"status": "confirmed", "totalYuan": statement["totalYuan"]},
    )
    return {"statement": statement}


@router.post("/statements/{statement_id}/mark-paid")
def mark_statement_paid(
    statement_id: str,
    payload: BillingPaymentCreate,
    request: Request,
    principal: BusinessAdminDependency,
) -> dict:
    _reauth(request, principal, payload.current_password, "billing.statement.mark_paid")
    statement = request.app.state.billing.mark_paid(
        statement_id, payload.paid_at, payload.reference, payload.note, principal
    )
    _audit(
        request,
        principal,
        "billing.statement.mark_paid",
        "billing_statement",
        statement_id,
        after={"status": "paid", "paidAt": statement["paidAt"], "paymentReference": statement["paymentReference"]},
    )
    return {"statement": statement}


@router.get("/statements/{statement_id}/export.csv")
def export_statement(
    statement_id: str, request: Request, _: BusinessAdminDependency
) -> Response:
    statement = request.app.state.billing.statement(statement_id)
    content = request.app.state.billing.csv_bytes(statement_id)
    filename = f"billing-{statement['month']}-{statement['projectName']}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )
