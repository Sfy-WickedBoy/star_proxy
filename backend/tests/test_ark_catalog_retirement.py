"""Ark model updates must not reroute old jobs or rewrite historical charges."""

import json
import sqlite3

import httpx
import pytest

from app.billing import BillingManager
from app.database import ARK_RETIRED_ALIASES
from app.official_rates import OFFICIAL_VOLCENGINE_RATES
from test_provider_relay import provision, relay_client


IMAGE = "doubao-seedream-4.0"
MINI = "doubao-seed-2.0-mini"
OLD_IMAGE = "doubao-seedream-4-0-250828"
NEW_IMAGE = "doubao-seedream-4-0-260415"


def test_ark_same_model_upgrade_preserves_failed_idempotency_and_pinned_version(tmp_path):
    calls = []

    def respond(request):
        body = json.loads(request.content)
        calls.append(body["model"])
        if body["model"] == OLD_IMAGE:
            return httpx.Response(404, json={"error": {"message": "Model not found"}})
        return httpx.Response(200, json={
            "model": "doubao-seedream-4-0-20260415",
            "data": [{"url": "https://example.com/image.png"}],
            "usage": {"generated_images": 1, "total_tokens": 16384},
        })

    with relay_client(tmp_path) as client:
        _, secret, channel = provision(client, provider="volcengine_ark", alias=IMAGE, upstream_model="ignored")
        state = client.app.state
        state.provider_relay.transport = httpx.MockTransport(respond)
        state.provider_relay.set_model_channel_group(
            "relay_project", MINI, [{"channelId": channel["id"], "weight": 7}], True, 0, "admin"
        )
        with state.database.connect() as db:
            db.executemany("UPDATE model_catalog SET upstream_model=? WHERE alias=?", [
                (OLD_IMAGE, IMAGE), ("doubao-seed-2-0-mini-260215", MINI),
            ])

        def submit(key):
            return client.post("/v1/images/generations", json={"safety_identifier": "test-user", "model": IMAGE, "prompt": "Sunrise", "n": 1},
                               headers={"Authorization": f"Bearer {secret}", "Idempotency-Key": key})

        assert submit("old").json()["error"]["code"] == "model_request_rejected"
        state.database.initialize()
        state.database.initialize()
        assert submit("old").json()["error"]["code"] == "idempotency_request_failed"
        result = submit("new")
        assert result.status_code == 200 and result.json()["model"] == IMAGE
        assert submit("new").json() == result.json()
        assert calls == [OLD_IMAGE, NEW_IMAGE]
        with state.database.connect() as db:
            assert [tuple(row) for row in db.execute(
                "SELECT upstream_model,status FROM inference_tasks ORDER BY rowid"
            )] == [(OLD_IMAGE, "failed"), (NEW_IMAGE, "succeeded")]
            assert [tuple(row) for row in db.execute(
                "SELECT model_alias,generated_images FROM inference_usage"
            )] == [(IMAGE, 1)]
            assert tuple(db.execute(
                "SELECT m.upstream_model,g.channel_id,g.weight FROM model_catalog m "
                "JOIN project_model_channels g ON g.model_alias=m.alias WHERE m.alias=?", (MINI,)
            ).fetchone()) == ("doubao-seed-2-0-mini-260428", channel["id"], 7)


def test_ark_retirement_rolls_back_and_preserves_history_only(tmp_path):
    video, text, billed = "doubao-seedance-1.0-pro", "doubao-seed-2.0-code", "doubao-seedream-4.5"
    with relay_client(tmp_path) as client:
        key_id, secret, channel = provision(client, provider="volcengine_ark", alias=IMAGE, upstream_model="ignored")
        database = client.app.state.database
        with database.connect() as db:
            for alias in ARK_RETIRED_ALIASES:
                modality = "video" if "seedance" in alias else "text" if alias == text else "image"
                db.execute(
                    "INSERT INTO model_catalog(alias,display_name,provider,modality,protocol,upstream_model) "
                    "VALUES (?,?,'volcengine_ark',?,'legacy','old-version')", (alias, alias, modality),
                )
                db.execute("INSERT INTO project_model_bindings(project_name,model_alias) VALUES ('relay_project',?)", (alias,))
                db.execute("INSERT INTO project_model_channels(project_name,model_alias,channel_id) "
                           "VALUES ('relay_project',?,?)", (alias, channel["id"]))
                db.execute("INSERT INTO api_key_model_permissions(api_key_id,model_alias) VALUES (?,?)", (key_id, alias))
                db.execute("INSERT INTO billing_model_rates(id,model_alias,metric,effective_month,unit_size,"
                           "unit_price_micros,created_by) VALUES (?,?,'image','2026-09',1,123,'admin')", (alias, alias))
                db.execute("INSERT INTO platform_meter_operation_controls(model_alias,operation,status,reason,updated_by)"
                           " VALUES (?,'image','paused','test','admin')", (alias,))
            db.execute(
                "INSERT INTO inference_tasks(id,api_key_id,project_name,model_alias,channel_id,credential_id,"
                "upstream_model,operation,status,request_hash,created_at) "
                "SELECT 'legacy-task',?,'relay_project',?,channel_id,id,'pinned','video','succeeded','hash',1 "
                "FROM provider_credentials WHERE channel_id=?", (key_id, video, channel["id"]),
            )
            db.execute(
                "INSERT INTO inference_usage(id,request_id,api_key_id,project_name,model_alias,channel_id,status,total_tokens) "
                "VALUES ('usage','old-request',?,'relay_project',?,?,'succeeded',25)", (key_id, text, channel["id"]),
            )
            db.execute("INSERT INTO billing_statements(id,statement_number,project_name,billing_month,status,total_micros) "
                       "VALUES ('bill','1','relay_project','2026-09','confirmed',123)")
            db.execute("INSERT INTO billing_statement_lines(id,statement_id,model_alias,metric,quantity,unit_size,"
                       "unit_price_micros,list_amount_micros,net_amount_micros) "
                       "VALUES ('line','bill',?,'image','1',1,123,123,123)", (billed,))
            db.execute("CREATE TRIGGER reject_retirement BEFORE DELETE ON model_catalog "
                       "WHEN OLD.alias='doubao-seedream-5.0' BEGIN SELECT RAISE(ABORT, 'blocked'); END")

        with pytest.raises(sqlite3.IntegrityError, match="blocked"):
            database.initialize()
        with database.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM api_key_model_permissions").fetchone()[0] == len(ARK_RETIRED_ALIASES)
            db.execute("DROP TRIGGER reject_retirement")
        database.initialize()
        database.initialize()
        with database.connect() as db:
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            assert dict(db.execute("SELECT alias,enabled FROM model_catalog WHERE protocol='legacy'")) == {
                video: 0, text: 0, billed: 0,
            }
            assert tuple(db.execute("SELECT model_alias,upstream_model FROM inference_tasks").fetchone()) == (video, "pinned")
            assert tuple(db.execute("SELECT model_alias,total_tokens FROM inference_usage").fetchone()) == (text, 25)
            assert tuple(db.execute("SELECT model_alias,net_amount_micros FROM billing_statement_lines").fetchone()) == (billed, 123)
            assert dict(db.execute("SELECT model_alias,unit_price_micros FROM billing_model_rates WHERE created_by='admin'")) == {
                video: 123, text: 123, billed: 123,
            }
            assert not db.execute("SELECT 1 FROM api_key_model_permissions").fetchone()
            assert [r[0] for r in db.execute("SELECT model_alias FROM project_model_channels")] == [IMAGE]
        headers = {"Authorization": f"Bearer {secret}"}
        assert [m["id"] for m in client.get("/v1/models", headers=headers).json()["data"]] == [IMAGE]
        assert client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user",
            "model": billed, "prompt": "snow",
        }).json()["error"]["code"] == "model_not_allowed"


def test_retired_ark_models_keep_legacy_usage_dimensions_without_seeding_rates(tmp_path):
    video = "doubao-seedance-1.0-pro-fast"
    short = "seedance-1.0-pro"
    text = "doubao-seed-2.0-code"
    assert not ARK_RETIRED_ALIASES.intersection(OFFICIAL_VOLCENGINE_RATES)
    assert BillingManager._text_rate_dimension(text, 32001) == "tokens:32001-128000"
    with relay_client(tmp_path) as client:
        key_id, _, _ = provision(client, provider="volcengine_ark", alias=IMAGE, upstream_model="ignored")
        database = client.app.state.database
        with database.connect() as db:
            db.execute("DELETE FROM app_migrations WHERE id='ark-models-2026-11-24'")
            db.executemany(
                "INSERT INTO model_catalog(alias,display_name,provider,modality,protocol,upstream_model,enabled) "
                "VALUES (?,'old','volcengine_ark','video','async_video',?,0)",
                [(video, "doubao-seedance-1-0-pro-fast-251015"), (short, "doubao-seedance-1-0-pro-250528")],
            )
            db.execute(
                "INSERT INTO video_usage(api_key_id,project_name,task_id,model,output_tokens) "
                "VALUES (?,'relay_project','legacy-usage','doubao-seedance-1-0-pro-fast-251015',500)", (key_id,),
            )
            db.execute(
                "INSERT INTO video_tasks(api_key_id,project_name,task_id,record_json,status,created_at) "
                "VALUES (?,'relay_project','legacy-job',?,'succeeded',1)", (key_id, json.dumps({"model": short})),
            )
        database.initialize()
        database.initialize()
        with database.connect() as db:
            assert dict(db.execute("SELECT alias,enabled FROM model_catalog WHERE display_name='old'")) == {
                video: 0, short: 0,
            }
            for alias in (video, short):
                metrics, reason = BillingManager._relay_measurements({
                    "provider": "volcengine_ark", "model_alias": alias, "modality": "video", "output_tokens": 500,
                })
                assert reason is None and metrics == [("output_tokens", "", 500)]
                assert not db.execute("SELECT 1 FROM billing_model_rates WHERE model_alias=?", (alias,)).fetchone()


def test_retired_video_finishes_once_with_original_credential_after_rotation(mock_video_grant, tmp_path):
    alias = "doubao-seedance-1.0-pro"
    model = "doubao-seedance-1-0-pro-250528"
    path = "/api/v3/contents/generations/tasks"
    calls = []

    def respond(request):
        calls.append((request.method, request.url.path))
        assert request.headers["authorization"] == "Bearer secret-volcengine_ark-abcdefgh"
        return httpx.Response(200, json={
            "id": "cgt-accepted", "model": model, "status": "succeeded",
            "content": {"video_url": "https://example.org/video.mp4"},
            "duration": 4, "usage": {"completion_tokens": 1200, "total_tokens": 1200},
        })

    with relay_client(tmp_path, model_rate_enabled=True) as client:
        key_id, secret, channel = provision(client, provider="volcengine_ark", alias=IMAGE, upstream_model="ignored")
        state = client.app.state
        state.provider_relay.transport = httpx.MockTransport(respond)
        with state.database.connect() as db:
            db.execute(
                "INSERT INTO model_catalog(alias,display_name,provider,modality,protocol,upstream_model) "
                "VALUES (?,'legacy','volcengine_ark','video','async_video',?)", (alias, model),
            )
            db.execute(
                "INSERT INTO inference_tasks(id,api_key_id,project_name,model_alias,channel_id,credential_id,"
                "upstream_model,upstream_task_id,operation,status,request_hash,created_at) "
                "SELECT 'existing',?,'relay_project',?,channel_id,id,?,'cgt-accepted','video','running','hash',1 "
                "FROM provider_credentials WHERE channel_id=?", (key_id, alias, model, channel["id"]),
            )
        state.provider_relay.rotate_channel_secret(channel["id"], "mock-rotated-credential", "super-admin")
        state.database.initialize()
        headers = {"Authorization": f"Bearer {secret}"}
        for _ in range(2):
            result = client.get(f"{path}/existing", headers=headers)
            assert result.status_code == 200 and result.json()["status"] == "succeeded"
            assert result.json()["model"] == alias
        rejected = client.post(path, headers=headers, json={"safety_identifier": "test-user",
            "model": alias, "content": [{"type": "text", "text": "a boat"}], "duration": 4,
        })
        assert rejected.json()["error"]["code"] == "model_not_allowed"
        assert calls == [("GET", f"{path}/cgt-accepted")]
        with state.database.connect() as db:
            assert [tuple(row) for row in db.execute(
                "SELECT task_id,model_alias,channel_id,output_tokens FROM inference_usage"
            )] == [("existing", alias, channel["id"], 1200)]


def test_seedream_combined_limit_before_upstream_submission(tmp_path):
    calls = []

    def respond(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={"data": [{"url": "https://example.org/output.png"}]})

    with relay_client(tmp_path) as client:
        _, secret, _ = provision(client, provider="volcengine_ark", alias=IMAGE, upstream_model="ignored")
        client.app.state.provider_relay.transport = httpx.MockTransport(respond)
        headers = {"Authorization": f"Bearer {secret}"}
        body = {"model": IMAGE, "prompt": "snow", "image": ["https://example.org/ref.png"] * 14}
        for extra in ({"n": 2}, {"sequential_image_generation": "auto",
                                  "sequential_image_generation_options": {"max_images": 2}}):
            response = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **body, **extra})
            assert response.status_code == 422 and response.json()["error"]["code"] == "image_input_count_invalid"
        assert not calls
        response = client.post("/v1/images/generations", headers=headers, json={"safety_identifier": "test-user", **body, "n": 1})
        assert response.status_code == 200
        assert len(calls) == 1 and len(calls[0]["image"]) == 14
