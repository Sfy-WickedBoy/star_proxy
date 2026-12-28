from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.errors import ApiError
from app.toc_model_catalog import TocModelCatalog
from app.toc_wallet import prepare_toc_request
from test_billing import SUPER_ACTOR
from test_toc_api_keys import customer_headers, ready_client, seed_customer_session


def test_guest_catalog_is_public_read_only_and_has_no_project_terms(tmp_path, client_factory, monkeypatch):
    with client_factory(tmp_path / "public.db") as client:
        state = client.app.state

        def reject_terms(*args):
            raise AssertionError("public catalog must not access customer terms")

        monkeypatch.setattr(state.billing, "project_terms", reject_terms)
        response = client.get("/api/public/models?projectName=private", headers={"Authorization": "Bearer invalid"})
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"].startswith("public")
        assert "set-cookie" not in response.headers and "discount" not in response.text
        data = response.json()["data"]
        assert data and all("provider" not in row and "upstreamModel" not in row for row in data)
        assert all(p["listPriceYuan"] == p["effectivePriceYuan"] for row in data for p in row["prices"])
        monkeypatch.setattr(state.provider_relay, "catalog", reject_terms)
        assert response.json() == client.get("/api/public/models").json()
        assert client.post("/api/public/models").status_code == 405
        for private in ("/api/customer/models", "/api/customer/wallet", "/api/customer/keys",
                        "/api/customer/security/events", "/api/internal/apikey/list", "/v1/models"):
            assert client.get(private).status_code == 401


class FakeProviderRelay:
    def __init__(self, models: list[dict[str, Any]]) -> None:
        self.models = models
        self.catalog_calls = 0
        self.projects: list[str] = []

    def catalog(self) -> list[dict[str, Any]]:
        self.catalog_calls += 1
        return self.models

    def available_models(self, principal: Any) -> list[dict[str, Any]]:
        self.projects.append(principal.project_name)
        return []


class FakeBilling:
    def __init__(self, rates: list[dict[str, Any]]) -> None:
        self.rates = rates
        self.projects: list[str] = []
        self.available: list[list[dict[str, Any]]] = []

    def public_rates(self, project_name: str, available: list[dict[str, Any]], *, include_references=False) -> dict[str, Any]:
        assert include_references
        self.projects.append(project_name)
        self.available.append(available)
        return {
            "month": "2026-12",
            "currency": "CNY",
            "tax_inclusive": False,
            "billing_enabled": False,
            "discount_bps": 10000,
            "data": self.rates,
        }


def active_text_model(**overrides: Any) -> dict[str, Any]:
    model: dict[str, Any] = {
        "id": "deepseek-v4-pro",
        "object": "model",
        "created": 0,
        "owned_by": "richbest",
        "display_name": "DeepSeek V4 Pro",
        "provider": "volcengine_ark",
        "manufacturer": "deepseek",
        "modality": "text",
        "capabilities": {"chat": True, "responses": True, "stream": True},
    }
    model.update(overrides)
    return model


def configured_rate(model_id: str = "deepseek-v4-pro") -> dict[str, Any]:
    return {
        "id": model_id,
        "object": "model_price",
        "display_name": "Internal display name",
        "provider": "private-provider",
        "configured": True,
        "prices": [
            {
                "metric": "input_tokens",
                "dimension": None,
                "unit_size": 1_000_000,
                "list_price_yuan": "2.000000",
                "effective_price_yuan": "1.800000",
                "internal_route": "must-not-leak",
            },
            {
                "metric": "output_tokens",
                "dimension": None,
                "unit_size": 1_000_000,
                "list_price_yuan": "8.000000",
                "effective_price_yuan": "7.200000",
            },
        ],
    }


def test_model_catalog_shows_global_models_without_project_channels_or_prices() -> None:
    relay = FakeProviderRelay([active_text_model()])
    billing = FakeBilling([])

    result = TocModelCatalog(relay, billing).list_models("toc_shared")

    assert [model["id"] for model in result["data"]] == ["deepseek-v4-pro"]
    assert result["data"][0]["prices"] == []
    assert "requestLimits" not in result["data"][0]
    assert relay.catalog_calls == 1
    assert relay.projects == []
    assert billing.available == [[relay.models[0]]]


def test_project_default_prices_do_not_enable_personal_wallet_billing(tmp_path, client_factory, monkeypatch):
    monkeypatch.setattr("app.billing.current_month", lambda: "2026-12")
    with client_factory(tmp_path / "reference.db") as client:
        state = client.app.state
        alias = "coze-2.2-turbo"
        state.database.create_project("shared", "Shared", "")
        response = client.get("/api/public/models")
        models = {row["id"]: row for row in response.json()["data"]}
        coze = models[alias]
        assert coze["prices"] == [] and "requestLimits" not in coze
        assert {p["metric"]: p["unitPriceYuan"] for p in coze["referencePrices"]} == {
            "input_tokens": "3.000000", "output_tokens": "15.000000", "cached_input_tokens": "0.150000",
        }
        assert "system:" not in response.text and "modeltop:" not in response.text
        assert models["doubao-seedance-2.5"]["specifications"]["durationMax"] == 30
        assert models["doubao-embedding-vision"]["specifications"]["dimensions"] == [1024, 2048]
        with pytest.raises(ApiError) as error:
            prepare_toc_request(coze, "chat", {"messages": [{}]}, request_bytes=20)
        assert error.value.code == "toc_model_not_billable"
        project_price = state.billing.public_rates("shared", [{"id": alias}])["data"][0]
        assert project_price["configured"] and project_price["price_source"] == "official"
        assert {p["metric"]: p["list_price_yuan"] for p in project_price["prices"]} == {
            "input_tokens": "3.000000", "output_tokens": "15.000000", "cached_input_tokens": "0.150000",
        }
        assert not any("reference" in key for key in project_price)

        # Partial and explicitly free sales prices both outrank the reference card.
        for prices in ({"inputPerMillionYuan": "0"}, {"inputPerMillionYuan": "0", "outputPerMillionYuan": "0"}):
            state.billing.set_rate(alias, "2026-12", prices, SUPER_ACTOR)
            model = state.toc_model_catalog.get_model("shared", alias)
            assert "referencePrices" not in model
            assert model["specifications"]["vision"] is True
            if len(prices) == 1:
                assert model["prices"] == [] and "requestLimits" not in model
                assert model["catalogSalesPrices"][0]["effectivePriceYuan"] == "0.000000"
            else:
                assert len(model["prices"]) == 2 and "catalogSalesPrices" not in model
                assert all(p["effectivePriceYuan"] == "0.000000" for p in model["prices"])


def test_catalog_limits_reference_sources_dimensions_and_specifications():
    model = active_text_model(capabilities={
        "vision": True, "sizes": ["1K", "private"], "dimensions": [False, -1, 2048],
        "maxN": True, "inputTypes": ["image", "private"], "secret": "private",
    })
    row = {
        "metric": "input_tokens", "unitSize": 1000000, "dimension": "modeltop:text",
        "source": "system:modeltop:2026-10-15", "sourceMonth": "2026-10", "unitPriceYuan": "3.000000",
    }
    billing = FakeBilling([{"id": model["id"], "configured": False, "reference_rates": [
        row, {**row, "sourceMonth": "2026-09"}, {**row, "source": "private"},
        {**row, "metric": "private"}, {**row, "dimension": "private"},
    ]}])
    result = TocModelCatalog(FakeProviderRelay([model]), billing).list_models(None)["data"][0]
    assert result["referencePrices"] == [{
        "metric": "input_tokens", "unitSize": 1000000, "unit": "Token", "dimension": "text",
        "sourceMonth": "2026-10", "unitPriceYuan": "3.000000",
    }]
    assert result["specifications"] == {
        "vision": True, "sizes": ["1K"], "dimensions": [2048], "inputTypes": ["image"],
    }


def test_model_catalog_keeps_models_without_safe_capabilities_or_prices() -> None:
    relay = FakeProviderRelay([
        active_text_model(
            id="unverified-model",
            capabilities={"maxmodelEndpoint": "unknown", "upstreamModel": "internal-model"},
        ),
        active_text_model(id="missing-price-model"),
    ])
    billing = FakeBilling([
        {"id": "unverified-model", "configured": True, "prices": configured_rate()["prices"]},
        {"id": "missing-price-model", "configured": False, "prices": []},
    ])

    result = TocModelCatalog(relay, billing).list_models("toc_shared")

    models = {model["id"]: model for model in result["data"]}
    assert set(models) == {"unverified-model", "missing-price-model"}
    assert models["unverified-model"]["capabilities"] == {}
    assert models["unverified-model"]["prices"] == []
    assert models["missing-price-model"]["prices"] == []
    assert "requestLimits" not in models["missing-price-model"]


def test_model_catalog_keeps_partial_prices_and_unmetered_modalities_visible() -> None:
    relay = FakeProviderRelay([
        active_text_model(
            id="partial-text-model",
            capabilities={"chat": True, "responses": True, "stream": True},
        ),
        active_text_model(
            id="embedding-model",
            modality="embedding",
            capabilities={"embeddings": True},
        ),
    ])
    billing = FakeBilling([
        {
            "id": "partial-text-model",
            "configured": True,
            "prices": configured_rate()["prices"][:1],
        },
        {
            "id": "embedding-model",
            "configured": True,
            "prices": [{
                "metric": "input_tokens",
                "dimension": None,
                "unit_size": 1_000_000,
                "list_price_yuan": "1.000000",
                "effective_price_yuan": "1.000000",
            }],
        },
    ])

    result = TocModelCatalog(relay, billing).list_models("toc_shared")

    models = {model["id"]: model for model in result["data"]}
    assert set(models) == {"partial-text-model", "embedding-model"}
    assert models["partial-text-model"]["prices"] == []
    assert models["embedding-model"]["capabilities"]["embeddings"] is True
    assert models["embedding-model"]["prices"] == []
    assert models["embedding-model"]["catalogSalesPrices"][0]["unit"] == "Token"
    assert "requestLimits" not in models["embedding-model"]


def test_model_catalog_returns_only_sanitized_public_model_capabilities_and_rates() -> None:
    relay = FakeProviderRelay([
        active_text_model(
            provider="volcengine_ark",
            channel_id="channel-secret-id",
            upstream_model="doubao-internal-version",
            base_url="https://private.internal.example",
            weight=90,
            capabilities={
                "chat": True,
                "responses": True,
                "stream": True,
                "maxInputImages": 2,
                "maxmodelEndpoint": "internal-adapter",
                "secret": "never-return-this",
            },
        ),
    ])
    billing = FakeBilling([configured_rate()])

    result = TocModelCatalog(relay, billing).list_models("toc_shared")

    assert result == {
        "month": "2026-12",
        "currency": "CNY",
        "taxInclusive": False,
        "data": [{
            "id": "deepseek-v4-pro",
            "displayName": "DeepSeek V4 Pro",
            "manufacturer": "deepseek",
            "modality": "text",
            "capabilities": {"chat": True, "responses": True, "stream": True},
            "requestLimits": {
                "maxRequestBytes": 65_536,
                "maxMessages": 32,
                "maxOutputTokens": 8_192,
                "maxReservationYuan": "10.000000",
            },
            "prices": [
                {
                    "metric": "input_tokens",
                    "dimension": None,
                    "unitSize": 1_000_000,
                    "unit": "Token",
                    "listPriceYuan": "2.000000",
                    "effectivePriceYuan": "1.800000",
                },
                {
                    "metric": "output_tokens",
                    "dimension": None,
                    "unitSize": 1_000_000,
                    "unit": "Token",
                    "listPriceYuan": "8.000000",
                    "effectivePriceYuan": "7.200000",
                },
            ],
        }],
    }
    assert relay.catalog_calls == 1
    assert relay.projects == []
    assert billing.projects == ["toc_shared"]


def test_model_catalog_publishes_only_finitely_priced_modes_and_the_toc_limits() -> None:
    image = {
        "id": "doubao-seedream-5.0-pro",
        "object": "model",
        "display_name": "Image Model",
        "manufacturer": "test",
        "modality": "image",
        "provider": "volcengine_ark",
        "capabilities": {"generations": True, "imageInput": True, "maxInputImages": 8, "maxN": 10},
    }
    video = {
        "id": "video-model",
        "object": "model",
        "display_name": "Video Model",
        "manufacturer": "test",
        "modality": "video",
        "provider": "volcengine_ark",
        "capabilities": {
            "video": True,
            "durationMin": 4,
            "durationMax": 30,
            "resolutions": ["480p", "720p", "1080p"],
        },
    }
    image_price = {
        "id": "doubao-seedream-5.0-pro", "configured": True,
        "prices": [
            {"metric": "image", "dimension": "output:le2610000", "unit_size": 1,
             "list_price_yuan": "0.200000", "effective_price_yuan": "0.200000"},
            {"metric": "image", "dimension": "output:gt2610000", "unit_size": 1,
             "list_price_yuan": "0.300000", "effective_price_yuan": "0.300000"},
            {"metric": "image", "dimension": "input:after_first", "unit_size": 1,
             "list_price_yuan": "0.100000", "effective_price_yuan": "0.100000"},
        ],
    }
    video_price = {
        "id": "video-model", "configured": True,
        "prices": [
            {"metric": "video_second", "dimension": resolution, "unit_size": 1,
             "list_price_yuan": price, "effective_price_yuan": price}
            for resolution, price in (("480p", "0.030000"), ("720p", "0.050000"), ("1080p", "0.080000"))
        ],
    }
    mixed_image_price = {
        "id": "unsafe-image", "configured": True,
        "prices": [image_price["prices"][0], {
            "metric": "output_tokens", "dimension": None, "unit_size": 1_000_000,
            "list_price_yuan": "1.000000", "effective_price_yuan": "1.000000",
        }],
    }
    result = TocModelCatalog(
        FakeProviderRelay([image, {**image, "id": "unsafe-image"}, video, {**video, "id": "unknown-duration", "capabilities": {"video": True, "resolutions": ["720p"]}}]),
        FakeBilling([image_price, video_price, {**video_price, "id": "unknown-duration"}, mixed_image_price]),
    ).list_models("toc_shared")

    models = {model["id"]: model for model in result["data"]}
    assert set(models) == {
        "doubao-seedream-5.0-pro", "unsafe-image", "video-model", "unknown-duration",
    }
    assert models["doubao-seedream-5.0-pro"]["capabilities"]["maxN"] == 4
    assert models["doubao-seedream-5.0-pro"]["capabilities"]["maxInputImages"] == 4
    assert models["doubao-seedream-5.0-pro"]["requestLimits"]["maxOutputPixels"] == 2_610_000
    assert models["doubao-seedream-5.0-pro"]["requestLimits"]["maxImagesPerRequest"] == 4
    assert models["doubao-seedream-5.0-pro"]["requestLimits"]["maxReferenceImages"] == 4
    assert [price["dimension"] for price in models["doubao-seedream-5.0-pro"]["prices"]] == [
        "output:le2610000", "input:after_first",
    ]
    assert models["video-model"]["requestLimits"]["maxDurationSeconds"] == 10
    assert models["video-model"]["requestLimits"]["maxResolution"] == "720p"
    assert models["video-model"]["requestLimits"]["supportedResolutions"] == ["480p", "720p"]
    assert [price["dimension"] for price in models["video-model"]["prices"]] == ["480p", "720p"]
    assert models["unsafe-image"]["prices"] == []
    assert "requestLimits" not in models["unknown-duration"]
    assert models["unknown-duration"]["prices"] == []


def test_all_accounts_use_the_same_shared_project_catalog() -> None:
    relay = FakeProviderRelay([active_text_model()])
    billing = FakeBilling([configured_rate()])
    catalog = TocModelCatalog(relay, billing)

    first_account_view = catalog.list_models("toc_shared")
    second_account_view = catalog.list_models("toc_shared")

    assert first_account_view == second_account_view
    assert relay.catalog_calls == 2
    assert relay.projects == []
    assert billing.projects == ["toc_shared", "toc_shared"]


def test_customer_model_list_and_detail_require_session_and_show_unbound_catalog_models(
    tmp_path: Any,
    client_factory: Any,
) -> None:
    client: TestClient = ready_client(tmp_path / "toc-model-route.db", client_factory)
    with client:
        credentials = seed_customer_session(
            client,
            account_id="catalog-account",
            email="catalog@example.test",
        )
        relay = FakeProviderRelay([active_text_model()])
        billing = FakeBilling([configured_rate()])
        client.app.state.toc_model_catalog = TocModelCatalog(relay, billing)

        unauthenticated = client.get("/api/customer/models")
        listed = client.get(
            "/api/customer/models",
            headers=customer_headers(credentials),
        )
        detail = client.get(
            "/api/customer/models/deepseek-v4-pro",
            headers=customer_headers(credentials),
        )
        missing = client.get(
            "/api/customer/models/unknown-model",
            headers=customer_headers(credentials),
        )

    assert unauthenticated.status_code == 401
    assert listed.status_code == 200
    assert listed.headers["cache-control"] == "no-store"
    assert listed.json()["data"][0]["id"] == "deepseek-v4-pro"
    assert detail.status_code == 200
    assert detail.json()["model"]["id"] == "deepseek-v4-pro"
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "toc_model_not_found"
    assert relay.catalog_calls == 3
    assert relay.projects == []
