from fastapi import APIRouter, Request

from ..model_rate_limit import check_account_risk
from ..video_access import key_allowed
from ..security import PrincipalDependency


router = APIRouter(prefix="/api/auth", tags=["API Key 登录"])


@router.get("/me")
def current_session(request: Request, principal: PrincipalDependency) -> dict[str, str | bool]:
    with request.app.state.database.connect() as db:
        check_account_risk(db, principal, request.scope["state"], report_only=True)
    enabled = key_allowed(request, principal)
    return {
        "authenticated": True,
        **({"videoAccess": True} if enabled else {}),
        "apiKeyId": principal.id,
        **({"arkVideoSafetyRequired": True} if enabled and principal.ark_video_safety_required else {}),
    }
