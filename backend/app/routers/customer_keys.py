from fastapi import APIRouter, Request, status

from ..errors import ApiError
from ..schemas import TocApiKeyCreate
from ..security import generate_api_key, generate_key_id, hash_api_key
from ..toc_readiness import evaluate_toc_readiness


router = APIRouter(prefix="/api/customer/keys", tags=["ToC API Key"])


def _ready_project_name(request: Request) -> str:
    readiness = evaluate_toc_readiness(request.app.state.toc_login.effective(), request.app.state.database)
    if not readiness.ready or readiness.project_name is None:
        raise ApiError("ToC 工作台暂不可用", 503, "toc_workbench_unavailable")
    return readiness.project_name


@router.get("")
def list_customer_api_keys(request: Request) -> dict:
    account_id = request.state.toc_principal.account_id
    return {"apiKeys": request.app.state.database.list_toc_api_keys(account_id)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_customer_api_key(payload: TocApiKeyCreate, request: Request) -> dict:
    account_id = request.state.toc_principal.account_id
    project_name = _ready_project_name(request)
    if request.app.state.settings.toc_key_creation_mode == "approval":
        raise ApiError("请在工作台提交个人 Key 申请", 403, "key_approval_required")
    secret = generate_api_key()
    key_id = generate_key_id()
    prefix = f"{secret[:16]}…"
    api_key = request.app.state.database.create_toc_api_key(
        account_id=account_id,
        key_id=key_id,
        name=payload.name,
        prefix=prefix,
        key_hash=hash_api_key(secret),
        configured_project_name=project_name,
        source_ip=request.client.host if request.client else None,
    )
    if api_key is None:
        raise ApiError("ToC 工作台暂不可用", 503, "toc_workbench_unavailable")
    return {"apiKey": api_key, "secret": secret}


@router.put("/{key_id}/disable")
def disable_customer_api_key(key_id: str, request: Request) -> dict[str, bool]:
    account_id = request.state.toc_principal.account_id
    source_ip = request.client.host if request.client else None
    if not request.app.state.database.disable_toc_api_key(account_id, key_id, source_ip):
        raise ApiError("API Key 不存在", 404, "toc_api_key_not_found")
    return {"disabled": True}
