"""Customer video rights always require a live enterprise grant."""
import time

from .errors import ApiError


def allowed(db, project, shared, *, company=None, key=None):
    if project.casefold() == shared.strip().casefold() or not (company or key):
        return False
    now = int(time.time())
    return db.execute("""
        SELECT 1 FROM enterprise_video_requests v
        JOIN enterprise_workspaces e ON e.id=v.enterprise_id AND e.enabled=1 AND e.name=v.company
        JOIN enterprise_projects p USING(enterprise_id,project_name)
        JOIN enterprise_key_grants g USING(enterprise_id,project_name)
        JOIN api_keys k ON k.id=g.key_id AND k.project_name=v.project_name
        JOIN toc_accounts a ON a.id=v.applicant AND a.email_normalized=e.email_normalized
        LEFT JOIN api_key_access policy ON policy.key_id=k.id
        WHERE v.status='approved' AND v.expires>? AND v.permission_ref!=''
          AND (policy.operator_expiry IS NULL OR policy.operator_expiry>?)
          AND (policy.owner_expiry IS NULL OR policy.owner_expiry>?)
          AND lower(a.email)=e.email_normalized
          AND v.project_name=? AND (? IS NULL OR v.enterprise_id=?)
          AND (? IS NULL OR g.key_id=?) AND k.toc_account_id IS NULL AND k.status='active'
          AND a.status='active' AND a.email_verified_at IS NOT NULL
        LIMIT 1
    """, (now, now, now, project, company, company, key, key)).fetchone() is not None


def key_allowed(request, principal):
    state = request.app.state
    with state.database.connect() as db:
        return allowed(db, principal.project_name, state.settings.toc_shared_project_name, key=principal.id)


def require_access(request, principal):
    if not key_allowed(request, principal):
        raise ApiError("当前 Key 未获授权", 403, "model_not_allowed")


def visible(models, enabled):
    return [m for m in models if enabled or m["modality"] != "video"]
