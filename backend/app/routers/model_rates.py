"""Business-administrator controls for model rate limits."""
from typing import Any

from fastapi import APIRouter, Body, Request
from pydantic import BaseModel, ConfigDict, Field

from ..errors import ApiError
from ..model_rate_limit import canonical_model, rate_policy
from ..security import BusinessAdminDependency

router = APIRouter(prefix='/api/internal/model-rate', tags=['模型限流'])


def audit_context(request, admin):
    return {'actor_id': admin.id, 'source_ip': request.client.host if request.client else None,
            'user_agent': request.headers.get('user-agent')}


@router.get('/settings')
def get_settings(request: Request, admin: BusinessAdminDependency):
    with request.app.state.database.connect() as c:
        minutes = c.execute(
            "SELECT project_name AS projectName,api_key_id AS keyId,model_alias AS model,rpm,tpm "
            "FROM model_minute_limits ORDER BY project_name,model_alias,api_key_id"
        ).fetchall()
        rows = c.execute('SELECT o.api_key_id AS keyId,k.project_name AS projectName,o.model_alias AS model,'
                         'o.operation,o.qps FROM model_rate_overrides o JOIN api_keys k ON k.id=o.api_key_id '
                         'ORDER BY k.project_name,o.api_key_id,o.model_alias,o.operation').fetchall()
    with request.app.state.database.connect() as c:
        keys = c.execute("SELECT id,key_prefix AS keyPrefix,name,project_name AS projectName,status FROM api_keys "
                         "WHERE deleted_at IS NULL ORDER BY project_name,name").fetchall()
        models = c.execute("SELECT alias AS model,display_name AS displayName,modality FROM model_catalog "
                           "WHERE enabled=1 ORDER BY modality,alias").fetchall()
    model_items = [dict(row) for row in models]
    for item in model_items:
        item['limits'] = {
            'inference': dict(zip(('defaultQps', 'maxQps'), rate_policy(item['model'], item['modality'], 'inference'))),
            'query': {'defaultQps': 5, 'maxQps': 20},
            'cancel': {'defaultQps': 2, 'maxQps': 20},
        }
    config = request.app.state.settings
    return {'minuteLimits': [dict(row) for row in minutes],
            'volumeLimits': {row['id']: config.key_risk_volume_overrides.get(row['id'], config.key_risk_volume_calls)
                             for row in keys},
            'enabled': request.app.state.model_rate.settings.enabled(), 'overrides': [dict(row) for row in rows],
            'keys': [dict(row) for row in keys], 'models': model_items}


class MinuteLimits(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    projectName: str = Field(min_length=1, max_length=64)
    keyId: str | None = Field(min_length=1, max_length=128)
    model: str = Field(min_length=1, max_length=128)
    rpm: int | None = Field(ge=1, le=2**53 - 1)
    tpm: int | None = Field(ge=1, le=2**53 - 1)


@router.put('/minutes')
def update_minutes(request: Request, admin: BusinessAdminDependency, body: MinuteLimits):
    database = request.app.state.database
    alias = canonical_model(body.model)
    target = (body.projectName, alias, body.keyId)
    where = "project_name=? AND model_alias=? AND api_key_id IS ?"
    with database.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        model = db.execute(
            "SELECT m.modality FROM model_catalog m JOIN project_model_bindings b ON m.alias=b.model_alias "
            "WHERE b.project_name=? AND b.model_alias=? AND b.enabled=1 AND m.enabled=1", target[:2],
        ).fetchone()
        if not model or (body.keyId and not db.execute(
            "SELECT 1 FROM api_keys WHERE project_name=? AND id=? AND deleted_at IS NULL",
            (body.projectName, body.keyId),
        ).fetchone()):
            raise ApiError("项目未启用该模型或 Key 不属于该项目", 404, "model_rate_target_not_found")
        if body.tpm is not None and model[0] not in ("text", "embedding"):
            raise ApiError("仅文本和向量模型支持 TPM", 422, "model_rate_invalid")
        if body.keyId:
            parent = db.execute("SELECT rpm,tpm FROM model_minute_limits WHERE " + where, (*target[:2], None)).fetchone()
            if parent and any(v is not None and cap is not None and v > cap
                              for v, cap in zip((body.rpm, body.tpm), parent)):
                raise ApiError("Key 模型限额不能超过项目模型上限", 422, "model_rate_invalid")
        old = db.execute("SELECT rpm,tpm FROM model_minute_limits WHERE " + where, target).fetchone()
        db.execute("DELETE FROM model_minute_limits WHERE " + where, target)
        if body.rpm is not None or body.tpm is not None:
            db.execute("INSERT INTO model_minute_limits(project_name,model_alias,api_key_id,rpm,tpm) "
                       "VALUES(?,?,?,?,?)", (*target, body.rpm, body.tpm))
        result = {**body.model_dump(), "model": alias}
        database.write_admin_audit(
            **audit_context(request, admin), actor=admin.username, action="model_rate.minutes",
            target_type="model_rate", target_id=body.keyId or body.projectName,
            before=dict(old) if old else None, after=result, connection=db,
        )
    return result


@router.get('/runtime')
def runtime(request: Request, _: BusinessAdminDependency):
    return request.app.state.database.metrics.snapshot()


@router.get('/monitor')
def get_monitor(request: Request, _: BusinessAdminDependency, project: str | None = None,
                key: str | None = None, model: str | None = None):
    if any(value is not None and (not value or len(value) > 128) for value in (project, key, model)):
        raise ApiError('监控筛选值无效', 422, 'model_rate_invalid')
    return request.app.state.model_rate.monitor.query(project=project, key=key, model=model)


@router.put('/settings')
def update_settings(request: Request, admin: BusinessAdminDependency, body: dict[str, Any] = Body(...)):
    enabled = body.get('enabled')
    if set(body) != {'enabled'} or type(enabled) is not bool:
        raise ApiError('enabled必须为布尔值', 422, 'model_rate_invalid')
    request.app.state.model_rate.set_enabled(enabled, actor=admin.username, audit_context=audit_context(request, admin))
    return {'enabled': enabled}


@router.put('/override')
def update_override(request: Request, admin: BusinessAdminDependency, body: dict[str, Any] = Body(...)):
    if set(body) != {'keyId', 'model', 'operation', 'qps'}:
        raise ApiError('限流配置字段无效', 422, 'model_rate_invalid')
    key_id, alias, operation, qps = (body[name] for name in ('keyId', 'model', 'operation', 'qps'))
    if not all(isinstance(x, str) and x for x in (key_id, alias, operation)):
        raise ApiError('限流配置字段无效', 422, 'model_rate_invalid')
    alias = canonical_model(alias)
    with request.app.state.database.connect() as c:
        key = c.execute('SELECT id FROM api_keys WHERE id=? AND deleted_at IS NULL', (key_id,)).fetchone()
        model = c.execute('SELECT modality FROM model_catalog WHERE alias=?', (alias,)).fetchone()
    if not key or not model:
        raise ApiError('Key或模型不存在', 404, 'model_rate_target_not_found')
    try:
        request.app.state.model_rate.set_override(key_id, alias, model['modality'], operation, qps,
                                                  actor=admin.username, audit_context=audit_context(request, admin))
    except ValueError as error:
        raise ApiError('限流值或操作超出允许范围', 422, 'model_rate_invalid') from error
    return {'keyId': key_id, 'model': alias, 'operation': operation, 'qps': qps}
