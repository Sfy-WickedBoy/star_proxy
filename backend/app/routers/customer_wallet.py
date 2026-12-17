from datetime import date

from fastapi import APIRouter, Query, Request

router = APIRouter(prefix="/api/customer", tags=["ToC 账户钱包和用量"])


@router.get("/wallet")
def customer_wallet(request: Request, limit: int = Query(default=100, ge=1, le=200)) -> dict:
    account_id = request.state.toc_principal.account_id
    return request.app.state.toc_wallet.customer_snapshot(account_id, limit=limit)


@router.get("/usage")
def customer_usage(
    request: Request,
    start_date: date | None = Query(default=None, alias="startDate"),
    end_date: date | None = Query(default=None, alias="endDate"),
    key_id: str | None = Query(default=None, alias="keyId", min_length=1, max_length=120),
    model: str | None = Query(default=None, min_length=1, max_length=120),
    limit: int = Query(default=100, ge=1, le=200),
) -> dict:
    account_id = request.state.toc_principal.account_id
    usage = request.app.state.toc_wallet.customer_usage(
        account_id,
        start_date=start_date,
        end_date=end_date,
        key_id=key_id,
        model=model.strip() if model else None,
        limit=limit,
    )
    return {"usage": usage, "limit": limit}
