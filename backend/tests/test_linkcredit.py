import json

import httpx
import pytest

from test_provider_relay import provision, relay_client


@pytest.mark.parametrize(("provider", "host", "alias", "engine"), [
    ("linkcredit", "api.linkcretech.com", "gpt-6.3-astra", "Engine-9-1"),
    ("linkcredit_us", "api-us.linkcretech.com", "claude-sonnet-5-5", "Engine-5-4"),
    ("linkcredit", "api.linkcretech.com", "gemini-4-hydrogen", "Engine-1-10"),
])
def test_linkcredit_chat(tmp_path, provider, host, alias, engine):
    with relay_client(tmp_path) as client:
        _, key, _ = provision(client, provider=provider, alias=alias, upstream_model=engine)

        def respond(request):
            assert str(request.url) == f"https://{host}/v1/chat/completions"
            assert request.headers["authorization"] == f"Bearer secret-{provider}-abcdefgh"
            assert json.loads(request.content)["model"] == engine
            return httpx.Response(200, json={"id": "chat", "model": engine, "choices": [],
                                             "usage": {"prompt_tokens": 4, "completion_tokens": 1}})

        client.app.state.provider_relay.transport = httpx.MockTransport(respond)
        headers = {"Authorization": f"Bearer {key}"}
        payload = {"model": alias, "messages": [{"role": "user", "content": "hello"}],
                   "safety_identifier": "test-user"}
        response = client.post("/v1/chat/completions", headers=headers, json=payload)
        assert response.status_code == 200, response.text
        assert response.json()["model"] == alias


def test_upgrade_existing_channel_constraint(tmp_path):
    import sqlite3
    from app.database import Database, SCHEMA

    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(SCHEMA.replace("'linkcredit','linkcredit_us',", ""))
        connection.execute("INSERT INTO projects(name,display_name) VALUES ('legacy','Legacy')")
        connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('old','legacy','old','openai')")
    for _ in range(2):
        Database(path).initialize()
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT provider FROM provider_channels WHERE id='old'").fetchone() == ("openai",)
        connection.execute("INSERT INTO provider_channels(id,project_name,name,provider) VALUES ('new','legacy','new','linkcredit_us')")
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
