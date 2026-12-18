from fastapi import APIRouter, Request, Response

from ..errors import ApiError
from ..toc_readiness import account_only, evaluate_toc_readiness


router = APIRouter(prefix="/api/customer/models", tags=["ToC 模型广场"])
public_router = APIRouter(prefix="/api/public", tags=["公开模型目录"])


@public_router.get("/models")
def guest_models(request: Request, response: Response) -> dict:
    response.headers["Cache-Control"] = "public, max-age=60"
    response.headers["X-Robots-Tag"] = "noindex"
    return request.app.state.toc_model_catalog.guest_catalog()


def _shared_project_name(request: Request) -> str | None:
    settings = request.app.state.toc_login.effective()
    if account_only(settings):
        return None
    readiness = evaluate_toc_readiness(settings, request.app.state.database)
    if not readiness.ready or readiness.project_name is None:
        raise ApiError("ToC 工作台暂不可用", 503, "toc_workbench_unavailable")
    return readiness.project_name


@router.get("")
def list_customer_models(request: Request) -> dict:
    project_name = _shared_project_name(request)
    if project_name is None:
        return {**request.app.state.toc_model_catalog.guest_catalog(), "accountOnly": True}
    return request.app.state.toc_model_catalog.list_models(project_name)


@router.get("/{model_id}")
def get_customer_model(model_id: str, request: Request) -> dict:
    project_name = _shared_project_name(request)
    model = request.app.state.toc_model_catalog.get_model(project_name, model_id)
    if model is None:
        raise ApiError("模型不存在或当前不可用", 404, "toc_model_not_found")
    return {"model": model}
