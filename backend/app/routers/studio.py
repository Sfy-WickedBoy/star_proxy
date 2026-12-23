"""Same-origin studio tools. A key ID selects a grant, never authenticates it."""
from fastapi import APIRouter, Depends, Request
from fastapi.routing import APIRoute

from .. import enterprise
from ..billing import micros_to_yuan
from ..errors import ApiError
from ..security import check_key_access
from . import ark_compat, assets, auth, openai_compat

router = APIRouter(prefix="/api/customer/studio", tags=["创作空间"])


def _keys(request: Request, key_id: str | None = None) -> list[dict]:
    state = request.app.state
    user = request.state.toc_principal
    # Membership, grant, project binding, key status and access policy must come
    # from the same snapshot. Do not read the secret hash or infer ownership from
    # the entire project, billing scope or a shared customer reference.
    with state.database.connect() as db:
        db.execute("BEGIN")
        company = enterprise.workspace_membership(db, user.account_id, user.session_id)
        sql = """
            SELECT k.id,k.name,k.key_prefix,k.generation,k.status,k.customer_ref,k.toc_account_id,
                   k.bound_ip,COALESCE(policy.revision,0) AS access_revision,
                   k.project_name AS projectName,p.display_name,p.ark_video_safety_required,
                   ob.credential_ref AS onboarding_ref,
                   policy.operator_networks,policy.operator_expiry,policy.owner_networks,policy.owner_expiry,
                   w.available_micro,f.account_id IS NOT NULL AS frozen
              FROM api_keys k JOIN projects p ON p.name=k.project_name
              JOIN toc_sessions s ON s.id=:session AND s.account_id=:account AND s.revoked_at IS NULL
              JOIN toc_account_profiles a ON a.id=s.account_id AND a.status='active' AND a.identity_at IS NOT NULL
              LEFT JOIN api_key_access policy ON policy.key_id=k.id
              LEFT JOIN customer_onboardings ob ON ob.linked_project=k.project_name
              LEFT JOIN toc_wallet_accounts w ON w.account_id=k.toc_account_id
              LEFT JOIN toc_wallet_freezes f ON f.account_id=k.toc_account_id
             WHERE k.status!='deleted' AND (
                (k.toc_account_id=:account AND NOT :member) OR
                (k.toc_account_id IS NULL AND k.project_name!=:shared COLLATE NOCASE AND EXISTS (
                    SELECT 1 FROM enterprise_key_grants g
                    JOIN enterprise_projects ep USING(enterprise_id,project_name)
                     WHERE g.enterprise_id=:enterprise AND g.project_name=k.project_name AND g.key_id=k.id
                       AND (NOT :member OR EXISTS (
                          SELECT 1 FROM enterprise_member_projects m JOIN toc_accounts t ON t.email_normalized=m.email_normalized
                          WHERE t.id=:account AND m.enterprise_id=g.enterprise_id AND m.project_name=g.project_name
                       ))
                )))
        """
        if key_id is not None:
            sql += " AND k.id=:key"
        else:
            sql += " ORDER BY k.toc_account_id IS NULL,p.display_name,k.name,k.id"
        return [dict(row) for row in db.execute(sql, {
            "account": user.account_id, "member": user.project_member, "session": user.session_id, "key": key_id,
            "enterprise": company["id"] if company else None, "shared": state.settings.toc_shared_project_name.strip(),
        })]


@router.get("/keys")
def choices(request: Request) -> dict:
    host = request.client.host if request.client else None
    options = []
    for row in _keys(request):
        reason = None
        if row["status"] != "active":
            reason = "已停用"
        else:
            try:
                check_key_access(row, host)
            except ApiError as exc:
                reason = exc.message
        personal = row["toc_account_id"] is not None
        item = {
            "id": row["id"], "name": row["name"], "keyPrefix": row["key_prefix"][:16].rstrip("…") + "…",
            "scope": "personal" if personal else "enterprise", "unavailableReason": reason,
        }
        if personal:
            # A depleted wallet must not strand already-created tasks. The
            # normal reservation path checks the actual cost of every new call.
            if row["available_micro"] is not None:
                item["availableYuan"] = micros_to_yuan(row["available_micro"])
            item["reviewRequired"] = bool(row["frozen"])
        else:
            item["project"] = row["display_name"] or row["projectName"]
        options.append(item)
    return {"accountId": request.state.toc_principal.account_id, "keys": options}


def _select_key(request: Request) -> None:
    # The customer middleware has checked the session and, on writes, Origin
    # and CSRF. Bind reads to the same session too, including after an account
    # switch in a different tab. Mixed authentication is intentionally rejected.
    if "authorization" in request.headers:
        raise ApiError("创作空间仅接受账号内选择的 Key", 400, "studio_mixed_auth")
    user = request.state.toc_principal
    if not request.app.state.toc_auth.csrf_token_matches(
        user, request.cookies.get("toc_csrf"), request.headers.get("x-csrf-token"),
    ):
        raise ApiError("工作台会话已变更，请重新选择 Key", 403, "customer_csrf_failed")
    ids = request.headers.getlist("x-studio-key-id")
    if len(ids) != 1 or not 1 <= len(ids[0]) <= 120:
        raise ApiError("请选择一把业务 Key", 400, "studio_key_required")
    rows = _keys(request, ids[0])
    if not rows or rows[0]["status"] != "active":
        raise ApiError("所选 Key 不可用，请重新选择", 404, "studio_key_unavailable")
    request.state.authorized_studio_key = rows[0]


# Reuse the authenticated business handlers, including quota, rate limits,
# idempotency, upstream routing, wallet settlement and task ownership. Opt in
# individual handlers so future business endpoints never become implicit grants.
_TOOLS = {
    auth.current_session,
    assets.create_asset_group, assets.list_asset_groups, assets.update_asset_group, assets.delete_asset_group,
    assets.create_asset, assets.list_assets, assets.upload_asset_file, assets.update_asset, assets.delete_asset,
    ark_compat.create_video_task, ark_compat.get_video_task, ark_compat.delete_video_task,
    openai_compat.models, openai_compat.chat_completions, openai_compat.responses,
    openai_compat.images_generations, openai_compat.embeddings, openai_compat.audio_speech,
    openai_compat.audio_transcriptions, openai_compat.audio_transcription_status, openai_compat.audio_generations,
}
for source in (auth, assets, ark_compat, openai_compat):
    for route in source.router.routes:
        if isinstance(route, APIRoute) and route.endpoint in _TOOLS:
            router.add_api_route(
                route.path, route.endpoint, methods=route.methods, dependencies=[Depends(_select_key)],
                include_in_schema=False,
            )
