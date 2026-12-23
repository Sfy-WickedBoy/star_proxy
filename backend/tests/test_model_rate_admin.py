from conftest import ADMIN_HEADERS
from test_provider_relay import provision, relay_client
from conftest import build_settings
from test_admin_security_deep import enroll_super
from app.main import create_app
from fastapi.testclient import TestClient


def test_admin_can_change_bounded_rate_and_global_switch(tmp_path):
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        key_id, _, _ = provision(client, provider='volcengine_ark', alias='glm-5.2', upstream_model='ignored')
        data = {'keyId': key_id, 'model': 'glm-5.2', 'operation': 'inference', 'qps': 201}
        assert client.put('/api/internal/model-rate/override', headers=ADMIN_HEADERS, json=data).status_code == 422
        data['qps'] = 200
        assert client.put('/api/internal/model-rate/override', headers=ADMIN_HEADERS, json=data).status_code == 200
        assert client.put('/api/internal/model-rate/settings', headers=ADMIN_HEADERS, json={'enabled': False}).status_code == 200
        response = client.get('/api/internal/model-rate/settings', headers=ADMIN_HEADERS)
        assert response.json()['enabled'] is False
        assert any(row['keyId'] == key_id and row['qps'] == 200 for row in response.json()['overrides'])
        with client.app.state.database.connect() as c:
            assert c.execute("SELECT COUNT(*) FROM admin_audit_logs WHERE action LIKE 'model_rate.%'").fetchone()[0] == 2


def test_admin_rate_settings_require_session_and_csrf(tmp_path):
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        assert client.get('/api/internal/model-rate/settings').status_code == 401
        client.get('/api/internal/model-rate/settings', headers=ADMIN_HEADERS)
        assert client.put('/api/internal/model-rate/settings', json={'enabled': False}).status_code == 403


def test_super_admin_cannot_access_business_model_rate_settings(tmp_path):
    app = create_app(build_settings(tmp_path / 'super-admin-rate.db'))
    with TestClient(app) as client:
        enroll_super(client, app)
        response = client.get('/api/internal/model-rate/settings')
        assert response.status_code == 403
        assert response.json()['error']['code'] == 'super_admin_security_only'
