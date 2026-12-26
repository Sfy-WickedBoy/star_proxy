"""Super administrators manage upstream IAM only. No business Key or billing grants are issued here."""
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import Field, StrictBool

from ..errors import ApiError
from ..onboarding import Authorization, StrictForm
from ..security import AdminDependency
from .internal import audit_action
from .providers import _verify_sensitive

router = APIRouter(prefix="/api/internal/ark-cloud", tags=["火山批量开户"])


class Target(StrictForm):
    ownerId: str = Field(pattern=r"^[1-9][0-9]{0,18}$")
    template: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    project: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    username: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}$")


class Preview(StrictForm):
    targets: list[Target] = Field(min_length=1, max_length=20)


class Submit(Authorization):
    batchId: str = Field(pattern=r"^[0-9a-f]{32}$")
    confirmCloudChanges: StrictBool


class Task(StrictForm):
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    revision: int = Field(ge=1, strict=True)


class Manage(Authorization):
    action: Literal["inspect", "retry", "suspend", "resume", "cancel"]
    jobs: list[Task] = Field(min_length=1, max_length=20)
    confirmCloudChanges: StrictBool


def _confirm(request, admin, payload, action):
    if not payload.confirmCloudChanges:
        raise ApiError("请核对目标主账号、项目、模型及权限范围", 422, "cloud_confirmation")
    _verify_sensitive(request, admin, payload.currentPassword.get_secret_value(), payload.totpCode.get_secret_value(),
                      action)

    def audit(db, job_id, after):
        audit_action(request, admin, action, "ark_cloud_job", job_id, connection=db, after=after)
    return audit


@router.get("")
def inventory(request: Request, admin: AdminDependency):
    request.app.state.admin_auth.require_super_admin(admin)
    return request.app.state.ark_cloud.inventory()


@router.post("/preview")
def preview(payload: Preview, request: Request, admin: AdminDependency):
    request.app.state.admin_auth.require_super_admin(admin)
    return request.app.state.ark_cloud.preview(admin, payload.targets)


@router.post("/submit", status_code=202)
def submit(payload: Submit, request: Request, admin: AdminDependency):
    audit = _confirm(request, admin, payload, "ark.cloud.create")
    return request.app.state.ark_cloud.submit(admin, payload.batchId, audit)


@router.post("/manage", status_code=202)
def manage(payload: Manage, request: Request, admin: AdminDependency):
    audit = _confirm(request, admin, payload, "ark.cloud." + payload.action)
    return request.app.state.ark_cloud.manage(admin, payload.action, payload.jobs, audit)
