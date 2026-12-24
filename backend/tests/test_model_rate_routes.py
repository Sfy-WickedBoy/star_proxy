import httpx
import pytest

from test_provider_relay import provision, relay_client
from app.model_rate_limit import RateLimiter


def test_new_application_enables_model_rate_limit_by_default(tmp_path):
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        assert client.app.state.model_rate.settings.enabled() is True


def test_text_endpoints_share_bucket_and_reject_before_selecting_channel(tmp_path):
    calls = []
    def upstream(request):
        calls.append(request)
        return httpx.Response(200, json={'id': 'ok', 'choices': [], 'output': []})
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider='volcengine_ark', alias='glm-5.2', upstream_model='ignored')
        relay = client.app.state.provider_relay
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
        relay.transport = httpx.MockTransport(upstream)
        relay.routing_random = lambda: 0.0
        headers = {'Authorization': 'Bearer ' + secret}
        for _ in range(5):
            response = client.post('/v1/chat/completions', headers=headers,
                                   json={"safety_identifier": "test-user", 'model': 'glm-5.2', 'messages': []})
            assert response.status_code == 200, response.text
        def forbidden_selection():
            raise AssertionError('over-limit requests must not select a channel')
        relay.routing_random = forbidden_selection
        response = client.post('/v1/responses', headers=headers, json={"safety_identifier": "test-user", 'model': 'glm-5.2', 'input': 'hi', 'stream': True})
        assert response.status_code == 429
        assert response.headers['retry-after'] == '1'
        assert response.json()['error']['code'] == 'model_rate_limited'
        assert len(calls) == 5


def test_embeddings_and_speech_requests_are_limited_before_upstream(tmp_path):
    calls = []
    def upstream(request):
        calls.append(request)
        return httpx.Response(200, json={'data': {'embedding': [0.1]}, 'usage': {}})
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider='volcengine_ark', alias='doubao-embedding-vision', upstream_model='ignored')
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(upstream)
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
        headers = {'Authorization': 'Bearer ' + secret}
        for _ in range(5):
            response = client.post('/v1/embeddings', headers=headers, json={"safety_identifier": "test-user", 'model': 'doubao-embedding-vision', 'input': 'a'})
            assert response.status_code == 200, response.text
        response = client.post('/v1/embeddings', headers=headers, json={"safety_identifier": "test-user", 'model': 'doubao-embedding-vision', 'input': 'a'})
        assert response.status_code == 429
        assert len(calls) == 5


def test_video_replay_is_rate_limited_after_model_disabled(mock_video_grant, tmp_path):
    requests = []
    def upstream(request):
        requests.append(request)
        return httpx.Response(200, json={'id': 'upstream-video'})
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, channel = provision(client, provider='volcengine_ark', alias='doubao-seedance-2.0', upstream_model='ignored')
        relay = client.app.state.provider_relay
        relay.transport = httpx.MockTransport(upstream)
        now = [0.0]
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: now[0])
        headers = {'Authorization': 'Bearer ' + secret, 'Idempotency-Key': 'replay-example'}
        payload = {'model': 'doubao-seedance-2.0', 'safety_identifier': 'artist_17',
                   'content': [{'type': 'text', 'text': 'hello'}]}
        path = '/api/v3/contents/generations/tasks'
        first = client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload})
        assert first.status_code == 200, first.text
        assert client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 429
        relay.set_model_channel_group('relay_project', 'doubao-seedance-2.0',
                                      [{'channelId': channel['id'], 'weight': 1}], False, 1, 'admin')
        now[0] = 2.0
        replay = client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload})
        assert replay.status_code == 200, replay.text
        assert replay.json() == first.json()
        assert len(requests) == 1


def test_image_rate_limit_applies_to_idempotent_replay(tmp_path):
    calls = []
    def upstream(request):
        calls.append(request)
        return httpx.Response(200, json={'created': 1, 'data': [{'url': 'https://example.com/image.png'}]})
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider='volcengine_ark', alias='doubao-seedream-5.0-pro', upstream_model='ignored')
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
        headers = {'Authorization': 'Bearer ' + secret, 'Idempotency-Key': 'image-1'}
        payload = {'model': 'doubao-seedream-5.0-pro', 'prompt': 'hello'}
        path = '/v1/images/generations'
        first = client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload})
        assert first.status_code == 200, first.text
        assert client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 200
        assert client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 429
        assert len(calls) == 1


def test_video_query_uses_separate_bucket_and_preserves_ownership(mock_video_grant, tmp_path):
    def upstream(request):
        if request.method == 'POST':
            return httpx.Response(200, json={'id': 'upstream-video'})
        return httpx.Response(200, json={'status': 'running'})
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider='volcengine_ark', alias='doubao-seedance-2.0', upstream_model='ignored')
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
        headers = {'Authorization': 'Bearer ' + secret, 'Idempotency-Key': 'query-test'}
        base = '/api/v3/contents/generations/tasks'
        created = client.post(base, headers=headers, json={
            'model': 'doubao-seedance-2.0', 'safety_identifier': 'artist_17', 'content': [{'type': 'text', 'text': 'x'}],
        })
        assert created.status_code == 200, created.text
        path = base + '/' + created.json()['id']
        for _ in range(5):
            assert client.get(path, headers=headers).status_code == 200
        assert client.get(path, headers=headers).status_code == 429
        assert client.get(base + '/missing', headers=headers).status_code == 404


def test_transcription_replay_consumes_inference_tokens(tmp_path, monkeypatch):
    monkeypatch.setattr("app.provider_relay.measure_remote_duration", lambda *_args, **_kwargs: 2.5)
    calls = []
    def upstream(request):
        calls.append(request)
        return httpx.Response(200, headers={'x-api-status-code': '20000000'}, json={})
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider='volcengine_speech', alias='doubao-seedasr-2.0', upstream_model='ignored')
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
        headers = {'Authorization': 'Bearer ' + secret, 'Idempotency-Key': 'asr-one'}
        payload = {'model': 'doubao-seedasr-2.0', 'url': 'https://cdn.example/a.mp3'}
        for _ in range(2):
            response = client.post('/v1/audio/transcriptions', headers=headers, json={"safety_identifier": "test-user", **payload})
            assert response.status_code == 202, response.text
        assert client.post('/v1/audio/transcriptions', headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 429
        assert len(calls) == 1


@pytest.mark.parametrize("alias,limit", [
    ("glm-5.2", 5), ("doubao-seedance-2.6", 1), ("doubao-seedance-2.6-flash", 1), ("doubao-seedance-2.5-flash", 1),
])
def test_model_rate_rejection_does_not_consume_existing_qpm_quota(mock_video_grant, tmp_path, alias, limit):
    calls = []

    def upstream(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={'id': 'ok', 'choices': []})

    if alias.startswith("doubao-seedance-"):
        path = "/api/v3/contents/generations/tasks"
        payload = {"model": alias, "safety_identifier": "mock-artist",
                   "content": [{"type": "text", "text": "A paper boat."}], "duration": 4}
    else:
        path = "/v1/chat/completions"
        payload = {"model": alias, "messages": []}
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider='volcengine_ark', alias=alias, upstream_model='ignored')
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
        with client.app.state.database.connect() as c:
            c.execute("INSERT OR REPLACE INTO project_quotas(project_name,enabled,write_qpm,max_concurrency) VALUES ('relay_project',1,100,2)")
        headers = {'Authorization': 'Bearer ' + secret}
        for _ in range(limit):
            assert client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload}).status_code == 200
        last = client.post(path, headers=headers, json={"safety_identifier": "test-user", **payload})
        assert last.status_code == 429
        assert len(calls) == limit
        with client.app.state.database.connect() as c:
            # Only the QPS clock is fixed. The real QPM clock can cross a minute boundary.
            used = c.execute("SELECT SUM(value) FROM quota_usage_windows WHERE scope_type='project' "
                             "AND scope_id='relay_project' AND metric='write_qpm'").fetchone()[0]
        assert used == limit


def test_upstream_429_is_recorded_separately_from_local_rejection(tmp_path):
    def upstream(_request):
        return httpx.Response(429, json={'error': {'message': 'upstream limited'}})
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider='volcengine_ark', alias='glm-5.2', upstream_model='ignored')
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
        response = client.post('/v1/chat/completions', headers={'Authorization': 'Bearer ' + secret},
                              json={"safety_identifier": "test-user", 'model': 'glm-5.2', 'messages': []})
        assert response.status_code == 429
        result = client.app.state.model_rate.monitor.query(project='relay_project')
        assert sum(row['allowed'] for row in result['points']) == 1
        assert sum(row['localRejected'] for row in result['points']) == 0
        assert sum(row['upstreamRejected'] for row in result['points']) == 1


def test_qpm_quota_429_is_not_counted_as_an_upstream_rejection(tmp_path):
    def upstream(request):
        return httpx.Response(200, json={'id': 'ok', 'choices': []})
    with relay_client(tmp_path, model_rate_enabled=True) as client:
        _, secret, _ = provision(client, provider='volcengine_ark', alias='glm-5.2', upstream_model='ignored')
        client.app.state.provider_relay.transport = httpx.MockTransport(upstream)
        client.app.state.model_rate.limiter = RateLimiter(clock=lambda: 0.0)
        with client.app.state.database.connect() as c:
            c.execute("INSERT OR REPLACE INTO project_quotas(project_name,enabled,write_qpm) VALUES ('relay_project',1,1)")
        headers = {'Authorization': 'Bearer ' + secret}
        assert client.post('/v1/chat/completions', headers=headers,
                          json={"safety_identifier": "test-user", 'model': 'glm-5.2', 'messages': []}).status_code == 200
        limited = client.post('/v1/chat/completions', headers=headers,
                              json={"safety_identifier": "test-user", 'model': 'glm-5.2', 'messages': []})
        assert limited.status_code == 429
        assert limited.json()['error']['code'] == 'quota_exceeded'
        result = client.app.state.model_rate.monitor.query(project='relay_project')
        assert sum(row['allowed'] for row in result['points']) == 2
        assert sum(row['upstreamRejected'] for row in result['points']) == 0
