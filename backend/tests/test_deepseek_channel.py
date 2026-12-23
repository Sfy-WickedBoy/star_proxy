import asyncio
import json
import sqlite3

import httpx
import pytest

from app.billing import current_month
from app.database import Database, SCHEMA
from app.errors import ApiError
from conftest import create_project
from test_billing import SUPER_ACTOR
from test_provider_relay import provision, relay_client


def test_deepseek_channel_migration_is_repeatable_and_preserves_credentials(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(SCHEMA.replace("'deepseek',", ""))
        connection.execute("INSERT INTO projects(name,display_name) VALUES ('legacy','Legacy')")
        connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('old','legacy','old','openai')")
        connection.execute("INSERT INTO provider_credentials(id,channel_id,secret_ciphertext,secret_hint) VALUES ('cred','old','ciphertext','hint')")
    Database(path).initialize()
    Database(path).initialize()
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT channel_id,secret_ciphertext FROM provider_credentials WHERE id='cred'").fetchone() == ('old', 'ciphertext')
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('new','legacy','new','deepseek')")


def test_deepseek_channel_encryption_fixed_address_and_config_rejection(tmp_path):
    with relay_client(tmp_path) as client:
        create_project(client, 'one')
        relay = client.app.state.provider_relay
        secret = 'deepseek-secret-example-123'
        channel = relay.create_channel(project_name='one', name='DeepSeek', provider='deepseek', config={}, secret=secret, actor_id='admin')
        with client.app.state.database.connect() as connection:
            stored = connection.execute('SELECT secret_ciphertext FROM provider_credentials WHERE channel_id=?', (channel['id'],)).fetchone()[0]
        assert secret not in stored and secret not in str(channel)
        with pytest.raises(ApiError):
            relay.create_channel(project_name='one', name='bad', provider='deepseek', config={'baseUrl': 'https://example.com'}, secret=secret, actor_id='admin')
        calls = []
        def handler(request):
            calls.append((str(request.url), request.headers.get('authorization')))
            return httpx.Response(200, json={'data': []})
        relay.transport = httpx.MockTransport(handler)
        assert asyncio.run(relay.test_channel(channel['id']))['status'] == 'success'
        assert calls == [('https://api.deepseek.com/models', 'Bearer ' + secret)]


def test_deepseek_official_chat_and_responses_stream_use_official_model_and_usage(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider='deepseek', alias='deepseek-v4-pro', upstream_model='ignored')
        requests = []
        def handler(request):
            payload = json.loads(request.content)
            requests.append((str(request.url), payload['model'], request.headers['authorization']))
            if payload['stream']:
                body = 'event: response.completed\ndata: ' + json.dumps({'type': 'response.completed', 'response': {'id': 'stream-id', 'model': 'deepseek-v4-pro', 'usage': {'input_tokens': 12, 'input_tokens_details': {'cached_tokens': 4}, 'output_tokens': 3, 'total_tokens': 15}}}) + '\n\n'
                return httpx.Response(200, text=body, headers={'content-type': 'text/event-stream'})
            return httpx.Response(200, json={'id': 'chat-id', 'model': 'deepseek-v4-pro', 'choices': [], 'usage': {'prompt_tokens': 9, 'prompt_cache_hit_tokens': 2, 'completion_tokens': 3, 'total_tokens': 12}})
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        headers = {'Authorization': 'Bearer ' + key}
        chat = client.post('/v1/chat/completions', headers=headers, json={"safety_identifier": "test-user", 'model': 'deepseek-v4-pro', 'messages': []})
        assert chat.status_code == 200
        stream = client.post('/v1/responses', headers=headers, json={"safety_identifier": "test-user", 'model': 'deepseek-v4-pro', 'input': 'hello', 'stream': True})
        assert stream.status_code == 200 and 'response.completed' in stream.text
        unsupported = client.post('/v1/responses', headers=headers, json={"safety_identifier": "test-user", 'model': 'deepseek-v4-pro', 'input': 'hello', 'stream': True, 'previous_response_id': 'old'})
        assert unsupported.status_code == 422 and unsupported.json()['error']['code'] == 'text_parameter_unsupported'
        assert requests == [('https://api.deepseek.com/chat/completions', 'deepseek-v4-pro', 'Bearer secret-deepseek-abcdefgh'), ('https://api.deepseek.com/responses', 'deepseek-v4-pro', 'Bearer secret-deepseek-abcdefgh')]
        with client.app.state.database.connect() as connection:
            usage = connection.execute('SELECT request_id,status,input_tokens,cached_input_tokens,output_tokens FROM inference_usage ORDER BY input_tokens').fetchall()
        assert [tuple(row)[1:] for row in usage] == [('succeeded', 9, 2, 3), ('succeeded', 12, 4, 3)]
        assert all(row['request_id'].startswith('req_') for row in usage)
        assert 'chat-id' not in {row['request_id'] for row in usage}
        assert 'stream-id' not in {row['request_id'] for row in usage}


def test_v41_flash_official_mapping_uses_builtin_catalog_and_mock_transport(tmp_path):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider='deepseek', alias='deepseek-v4.1-flash', upstream_model='ignored')
        def handler(request):
            assert request.url == 'https://api.deepseek.com/chat/completions'
            assert json.loads(request.content)['model'] == 'deepseek-flash'
            return httpx.Response(200, json={'id':'flash-mock','model':'deepseek-flash','choices':[],'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2}})
        client.app.state.provider_relay.transport = httpx.MockTransport(handler)
        response = client.post('/v1/chat/completions', headers={'Authorization':'Bearer '+key}, json={"safety_identifier": "test-user", 'model':'deepseek-v4.1-flash','messages':[]})
        assert response.status_code == 200 and response.json()['model'] == 'deepseek-v4.1-flash'


def test_v41_flash_replaces_legacy_alias_and_preserves_project_group_and_history(tmp_path):
    path = tmp_path / 'migration.db'
    database = Database(path)
    database.initialize()
    with database.connect() as connection:
        connection.execute("INSERT INTO projects(name,display_name) VALUES ('legacy','Legacy')")
        connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('ark','legacy','Ark','volcengine_ark')")
        connection.execute("UPDATE model_catalog SET display_name='DeepSeek V4 Flash',provider='volcengine_ark',modality='text',protocol='openai_text',upstream_model='deepseek-v4-flash-260425' WHERE alias='deepseek-v4-flash'")
        connection.execute("INSERT INTO project_model_bindings(project_name,model_alias,enabled,updated_by,version) VALUES ('legacy','deepseek-v4-flash',1,'admin',4)")
        connection.execute("INSERT INTO project_model_channels(project_name,model_alias,channel_id,weight) VALUES ('legacy','deepseek-v4-flash','ark',7)")
        connection.execute("INSERT INTO billing_model_rates(id,model_alias,metric,resolution,effective_month,unit_size,unit_price_micros,created_by) VALUES ('old-rate','deepseek-v4-flash','input_tokens','','2026-10',1000000,2000000,'admin')")
        connection.execute("INSERT INTO request_logs(api_key_id,project_name,action,status_code,duration_ms,model_alias) VALUES ('legacy-key','legacy','chat',200,1,'deepseek-v4-flash')")
        connection.execute("DELETE FROM app_migrations WHERE id='deepseek-v4-1-flash-replacement-v1'")
    # request_logs' API key is intentionally historical and may refer to a removed key; SQLite has no FK here.
    database.initialize()
    database.initialize()
    with database.connect() as connection:
        assert connection.execute("SELECT version FROM project_model_bindings WHERE project_name='legacy' AND model_alias='deepseek-v4.1-flash'").fetchone()[:] == (4,)
        assert connection.execute("SELECT channel_id,weight FROM project_model_channels WHERE project_name='legacy' AND model_alias='deepseek-v4.1-flash'").fetchone()[:] == ('ark',7)
        assert connection.execute("SELECT provider,enabled FROM model_catalog WHERE alias='deepseek-v4-flash'").fetchone()[:] == ('maxmodel',1)
        assert connection.execute("SELECT unit_price_micros FROM billing_model_rates WHERE id='old-rate'").fetchone()[0] == 2000000
        assert connection.execute("SELECT model_alias FROM request_logs WHERE api_key_id='legacy-key'").fetchone()[0] == 'deepseek-v4-flash'
        assert connection.execute("SELECT COUNT(*) FROM model_catalog WHERE alias='deepseek-v4.1-flash' AND enabled=1").fetchone()[0] == 1


def test_v41_flash_fresh_catalog_does_not_seed_sales_price_or_legacy_alias(tmp_path):
    database = Database(tmp_path / 'fresh.db')
    database.initialize()
    with database.connect() as connection:
        assert connection.execute("SELECT upstream_model,enabled FROM model_catalog WHERE alias='deepseek-v4.1-flash'").fetchone()[:] == ('deepseek-v4-1-flash-261017',1)
        assert connection.execute("SELECT provider,upstream_model,enabled FROM model_catalog WHERE alias='deepseek-v4-flash'").fetchone()[:] == ('maxmodel','deepseek-v4-flash',1)
        assert connection.execute("SELECT COUNT(*) FROM billing_sales_rates WHERE model_alias='deepseek-v4.1-flash'").fetchone()[0] == 0


def test_flash_release_upgrade_preserves_undated_access_and_separate_prices(tmp_path):
    legacy = "deepseek-v4.1-flash"
    fixed = (legacy + "-1017", legacy + "-1214")
    with relay_client(tmp_path) as client:
        state = client.app.state
        _, key, _ = provision(client, provider="volcengine_ark", alias=legacy, upstream_model="ignored")
        state.billing.set_rate(legacy, current_month(), {"inputPerMillionYuan": "2", "outputPerMillionYuan": "4"}, SUPER_ACTOR)
        with state.database.connect() as connection:
            connection.execute("DELETE FROM model_catalog WHERE alias IN (?,?)", fixed)
            connection.execute("UPDATE model_catalog SET display_name='DeepSeek V4.1 Flash' WHERE alias=?", (legacy,))
        state.database.initialize()
        state.database.initialize()
        with state.database.connect() as connection:
            assert not connection.execute("PRAGMA foreign_key_check").fetchall()
            assert not connection.execute("SELECT 1 FROM billing_sales_rates WHERE model_alias IN (?,?)", fixed).fetchall()
        headers = {"Authorization": "Bearer " + key}
        assert [row["id"] for row in client.get("/v1/models", headers=headers).json()["data"]] == [legacy]
        state.billing.set_rate(fixed[1], current_month(), {"inputPerMillionYuan": "3", "outputPerMillionYuan": "7"}, SUPER_ACTOR)
        public = {row["id"]: row for row in client.get("/api/public/models").json()["data"]}
        assert public[legacy]["compatibilityOnly"] and "releaseDate" not in public[legacy]
        assert [public[alias]["releaseDate"] for alias in fixed] == ["2026-10-17", "2026-12-14"]
        assert all("compatibilityOnly" not in public[alias] for alias in fixed)
        assert {p["listPriceYuan"] for p in public[legacy]["prices"]} == {"2.000000", "4.000000"}
        assert public[fixed[0]]["prices"] == []
        assert {p["listPriceYuan"] for p in public[fixed[1]]["prices"]} == {"3.000000", "7.000000"}


def test_fixed_flash_releases_reject_rolling_channels(tmp_path):
    with relay_client(tmp_path) as client:
        create_project(client, "fixed")
        relay = client.app.state.provider_relay
        channels = [
            relay.create_channel(project_name="fixed", name=provider, provider=provider, config={},
                                 secret=secret, actor_id="admin")
            for provider, secret in (("deepseek", "mock-deepseek-secret"), ("vega", json.dumps({"apiKey": "mock-tokenhub-secret"})))
        ]
        models = {row["model"]: row for row in relay.project_models("fixed")}
        for alias in ("deepseek-v4.1-flash-1017", "deepseek-v4.1-flash-1214"):
            assert models[alias]["providers"] == ["volcengine_ark"]
            for channel in channels:
                with pytest.raises(ApiError) as exc:
                    relay.set_model_channel_group("fixed", alias, [{"channelId": channel["id"], "weight": 1}],
                                                  True, models[alias]["version"], "admin")
                assert exc.value.code == "model_provider_mismatch"


@pytest.mark.parametrize('alias', ['deepseek-v4-pro', 'deepseek-v4.1-flash', 'glm-5.2'])
def test_tokenhub_text_channel_is_opt_in_and_uses_official_api(tmp_path, alias):
    with relay_client(tmp_path) as client:
        key_id, key, original = provision(client, provider='volcengine_ark', alias=alias, upstream_model='ignored')
        relay = client.app.state.provider_relay
        channel = relay.create_channel(project_name='relay_project', name='TokenHub', provider='vega', config={}, secret=json.dumps({'apiKey':'tokenhub-secret-example'}), actor_id='admin')
        model = next(item for item in relay.project_models('relay_project') if item['model'] == alias)
        assert 'vega' in model['providers']
        assert [item['channelId'] for item in model['channels']] == [original['id']]
        relay.set_model_channel_group('relay_project', alias, [{'channelId':channel['id'],'weight':1}], True, model['version'], 'admin')
        def handler(request):
            assert str(request.url) == 'https://tokenhub.tencentmaas.com/v1/chat/completions'
            assert request.headers['authorization'] == 'Bearer tokenhub-secret-example'
            assert json.loads(request.content)['model'] == alias
            return httpx.Response(200, json={'id':'tokenhub-call','choices':[{'message':{'content':'ok'}}], 'usage':{'prompt_tokens':2,'completion_tokens':1,'total_tokens':3}})
        relay.transport = httpx.MockTransport(handler)
        response = client.post('/v1/chat/completions', headers={'Authorization':'Bearer '+key}, json={"safety_identifier": "test-user", 'model':alias,'messages':[{'role':'user','content':'hi'}]})
        assert response.status_code == 200
        assert response.json()["model"] == alias
        with client.app.state.database.connect() as connection:
            usage = connection.execute("SELECT request_id,channel_id,total_tokens FROM inference_usage").fetchone()
            assert usage['channel_id'] == channel['id'] and usage['total_tokens'] == 3
            assert usage['request_id'] == response.headers['x-request-id']
            assert usage['request_id'] != 'tokenhub-call'
