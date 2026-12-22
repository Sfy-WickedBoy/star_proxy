from fastapi import APIRouter, Request

from ..model_rate_limit import check_account_risk
from ..security import PrincipalDependency


router = APIRouter(prefix="/api/auth", tags=["API Key 登录"])


@router.get("/me")
def current_session(request: Request, principal: PrincipalDependency) -> dict[str, str | bool]:
    with request.app.state.database.connect() as db:
        check_account_risk(db, principal, request.scope["state"], report_only=True)
    return {
        "authenticated": True,
        "apiKeyId": principal.id,
        **({"arkVideoSafetyRequired": True} if principal.ark_video_safety_required else {}),
    }
