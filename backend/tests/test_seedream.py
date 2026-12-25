import json
from decimal import Decimal

import httpx
import pytest

from app import seedream as sd
from app.ark_bills import _reference
from app.credit_pricing import measured_cost, quote
from app.errors import ApiError
from test_provider_relay import provision, relay_client

URL = "/v1/images/generations"
IMG = "https://example.test/input.png"


@pytest.mark.parametrize("alias,options,sizes,cost", [
    (sd.V55, {"prompt": "apple", "background": "transparent"}, ["1024x1024"], "0.13"),
    (sd.V55, {"prompt": "edit", "image": [IMG, IMG]}, ["2048x2048"], "0.33"),
    (sd.V55, {"image": IMG, "layer_decomposition": True,
              "layer_decomposition_options": {"max_images": 3, "text_recognition": True}},
     ["1024x1024", "2048x2048", "2880x2880"], "0.93"),
    (sd.FLASH, {"prompt": "apple"}, ["1024x1024"], "0.12"),
    (sd.FLASH, {"image": IMG, "layer_decomposition": True}, ["1024x1024", "2048x2048"], "0.24"),
    (sd.PRO, {"image": IMG, "layer_decomposition": True}, ["1024x1024", "2048x2048"], "0.45"),
])
def test_image_prices_and_replay(tmp_path, alias, options, sizes, cost):
    calls = []
    def handle(req):
        body = json.loads(req.content)
        calls.append(body)
        assert body["model"] == {sd.V55: "doubao-seedream-5-5-261028", sd.FLASH: "doubao-seedream-5-0-flash-260915",
                                 sd.PRO: "doubao-seedream-5-0-pro-260628"}[alias]
        assert all(body.get(k) == v for k, v in options.items())
        if "background" in body:
            assert body["output_format"] == "png"
        return httpx.Response(200, json={"data": [{"size": size, "z_index": i, "name": "item", "bounding_box": {"absolute": [0,0,4,4]},
                                                                "text_recognition": {"text": "item", "internal": "private"}, "url": f"https://image.volces.com/{i}.png"}
                                                  for i,size in enumerate(sizes)]})
    with relay_client(tmp_path) as c:
        _, key, _ = provision(c, provider="volcengine_ark", alias=alias, upstream_model="ignored")
        c.app.state.provider_relay.transport = httpx.MockTransport(handle)
        headers = {"Authorization": "Bearer " + key, "Idempotency-Key": "image"}
        payload = {"model": alias, "safety_identifier": "demo-user", **options}
        for _ in range(2):
            res = c.post(URL, json=payload, headers=headers)
            assert res.status_code == 200, res.text
            assert res.json()["data"][-1]["z_index"] == len(sizes)-1
            assert "private" not in res.text
            assert res.json()["usage"]["output_images"] == len(sizes)
        assert c.post(URL, json={**payload, "prompt": "other"}, headers=headers).status_code == 409
        assert len(calls) == 1
        with c.app.state.database.connect() as db:
            row, = db.execute("SELECT u.*,t.metadata_json,t.billing_metadata_json FROM inference_usage u JOIN inference_tasks t ON u.task_id=t.id")
            rates = [dict(r) for r in db.execute("SELECT * FROM billing_reference_rates WHERE model_alias=? AND effective_month='2026-12'", (alias,))]
        usage = dict(row, modality="image", provider="volcengine_ark")
        assert _reference(usage, rates) == Decimal(cost)
        reserve, card = quote({"rules_json":"{}", "cost_bps":10000},alias,"image",payload,
                              json.loads(row["billing_metadata_json"]), "volcengine_ark")
        assert reserve >= measured_cost(card, usage, json.loads(row["metadata_json"])) == Decimal(cost)*1000000


@pytest.mark.parametrize("options", [
    {"layer_decomposition": 1}, {"layer_decomposition_options": {}},
    {"layer_decomposition": True, "background":"auto"},
    {"layer_decomposition": True, "layer_decomposition_options":{"max_images":101}},
    {"layer_decomposition": True, "layer_decomposition_options":{"text_recognition":1}},
    {"background":"transparent","output_format":"jpeg"},
])
def test_invalid(options):
    with pytest.raises(ApiError):
        sd.validate(sd.V55, options, IMG)


def test_background_auto_is_55_only():
    sd.validate(sd.V55, {"background":"auto"}, None)
    with pytest.raises(ApiError):
        sd.validate(sd.FLASH, {"background":"auto"}, None)


def test_unknown_sizes():
    assert sd.buckets(sd.V55, False, [{}], 1) is None
    assert sd.buckets(sd.PRO, True, [{"size": "0x0"}], 1) is None
    assert sd.buckets(sd.PRO, True, [], 1) is None
    assert sd.buckets(sd.V55, False, [{"error": "failure"}], 1) is None


def test_layer_ocr_filters_unknown_fields():
    line = {"bounding_box": {"absolute":[1,2,3,4]}, "rotation_angle": 30,
            "runs": [None, {"text":"abc", "style":{"bold":True, "private":1}}]}
    result = sd.layer_fields({"z_index":1, "text_recognition":{"text":"abc", "lines":[line]}})
    saved = result["text_recognition"]["lines"][0]
    assert saved["runs"] == [{"text":"abc", "style":{"bold":True}}]
    assert saved["rotation_angle"] == 30 and saved["bounding_box"] == line["bounding_box"]


def test_wallet_reserves_tiers():
    from app.toc_wallet import prepare_toc_request
    prices = [{"metric":"image", "dimension":dim, "unitSize":1, "effectivePriceYuan":price}
              for dim,price in sd.PRICES[sd.V55].items()]
    model = {"id":sd.V55, "modality":"image", "prices":prices, "requestLimits":{"maxReferenceImages":3}}
    payload = {"image":[IMG, IMG], "prompt":"edit"}
    assert prepare_toc_request(model, "image", payload, request_bytes=100)[2] == 620000
    with pytest.raises(ApiError):
        prepare_toc_request(model, "image", {**payload,"layer_decomposition":True}, request_bytes=100)
    with pytest.raises(ApiError):
        prepare_toc_request({**model,"prices":prices[1:]}, "image", payload, request_bytes=100)
