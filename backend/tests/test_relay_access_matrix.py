"""Exercise the same model/price constraints exposed in the public and private catalogs."""
import pytest

from app.errors import ApiError
from app.security import ApiPrincipal
from app.toc_model_catalog import TocModelCatalog
from app.toc_wallet import prepare_toc_request
from test_provider_relay import provision, relay_client
from test_toc_model_catalog import FakeBilling, FakeProviderRelay, active_text_model, configured_rate


def test_channel_selection_checks_optional_features_before_sending_anything(tmp_path):
    """A shared model name cannot make one supplier inherit another's tools."""
    flash, pro = "deepseek-v4.1-flash", "deepseek-v4-pro"
    with relay_client(tmp_path) as client:
        relay = client.app.state.provider_relay
        actors = {}
        for project, provider, alias in [("direct", "deepseek", flash), ("advanced", "deepseek", pro),
                                         ("hosted", "volcengine_ark", flash)]:
            key, _, _ = provision(client, provider=provider, alias=alias, project_name=project, upstream_model=alias)
            actors[project] = ApiPrincipal(key, project)

        def route(project="direct", operation="responses", **payload):
            alias = pro if project == "advanced" else flash
            return relay.validate_text_operation(actors[project], alias, operation, stream=False, payload=payload)

        web = {"type": "deepseek_web_search"}
        read = {"type": "deepseek_read_url"}
        native = {"type": "web_search"}
        function = {"type": "function", "name": "lookup"}
        search = {"type": "tool_search", "execution": "client"}
        assert route(tools=[web, read]).provider == "deepseek"
        assert route(tools=[search, function]).alias == flash
        assert route(tools=[{"type": "custom", "name": "apply_patch"}]).alias == flash
        assert route("advanced", tools=[native]).alias == pro
        assert route("hosted", tools=[function]).provider == "volcengine_ark"
        assert route(input=[{"type": "input_file", "file_id": "demo"}]).alias == flash
        assert route(operation="chat", tools=[read]).alias == flash
        for actor, operation, payload in [
            ("direct", "responses", {"tools": "unknown"}),
            ("direct", "responses", {"tools": [None]}),
            ("direct", "responses", {"tools": [{}]}),
            ("direct", "responses", {"tools": [native]}),
            ("direct", "responses", {"tools": [{"type": "tool_search", "execution": "server"}]}),
            ("direct", "responses", {"tools": [{"type": "custom", "name": "unsupported"}]}),
            ("direct", "responses", {"tools": [web, function]}),
            ("direct", "responses", {"tools": [read], "title": "sample"}),
            ("direct", "responses", {"tools": [read], "functions": []}),
            ("direct", "responses", {"tools": [web], "function_call": "auto"}),
            ("direct", "responses", {"tools": [web], "tool_choice": {"function": {"name": web["type"]}}}),
            ("direct", "responses", {"tools": [read], "tool_choice": [read["type"]]}),
            ("direct", "responses", {"background": True}),
            ("direct", "chat", {"tools": [False]}),
            ("direct", "chat", {"tools": [native]}),
            ("direct", "chat", {"tools": [read, function]}),
            ("direct", "chat", {"tools": [web], "functions": []}),
            ("direct", "chat", {"tools": [web], "function_call": "auto"}),
            ("direct", "chat", {"tools": [web], "tool_choice": web["type"]}),
            ("direct", "chat", {"presence_penalty": 0.2}),
            ("advanced", "responses", {"tools": [read]}),
            ("advanced", "chat", {"tools": [web]}),
            ("hosted", "responses", {"title": "private"}),
            ("hosted", "responses", {"input": [{"file_id": "demo"}]}),
            ("hosted", "responses", {"tools": [web]}),
            ("hosted", "chat", {"tools": [read]}),
            ("hosted", "chat", {"thinking_enabled": True}),
            ("direct", "chat", {"messages": [{"type": "image_url"}] * 601}),
        ]:
            with pytest.raises(ApiError) as denied:
                route(actor, operation, **payload)
            assert denied.value.status_code == 422
        image = {"type": "input_image", "image_url": "data:image/png;base64,QUJDRA=="}
        assert route(input=[image]).provider == "deepseek"
        with pytest.raises(ApiError) as denied:
            route(input=[{**image, "image_url": "data:image/png;base64,%"}])
        assert denied.value.code == "image_input_invalid"


def test_guest_prices_with_incomplete_or_invalid_profiles_are_not_callable():
    model = active_text_model()
    rate = configured_rate()
    inputs, outputs = rate["prices"][:2]
    if outputs["metric"] != "output_tokens":
        outputs = next(row for row in rate["prices"] if row["metric"] == "output_tokens")
    image = {**model, "modality": "image", "capabilities": {"generations": True}}
    video = {**model, "modality": "video", "capabilities": {"video": True, "resolutions": ["480p"]}}
    price = {**inputs, "metric": "image", "dimension": "input:after_first"}
    second = {**inputs, "metric": "video_second", "dimension": "480p"}
    for entry, prices in [
        (model, None), (model, [False, {"metric": "internal"}]), (model, [inputs, outputs, price]),
        (model, [{**inputs, "dimension": "tokens:unpublished"}, outputs]),
        (model, [{**inputs, "dimension": "tokens:0-32000"}, outputs]),
        ({**model, "capabilities": None}, [inputs, outputs]),
        (image, [price]), (image, [{**price, "dimension": "output:le2610000"}]),
        (video, [second]), (video, [{**second, "dimension": "720p"}]),
        ({**video, "capabilities": {**video["capabilities"], "durationMax": 0}}, [second]),
    ]:
        catalog = TocModelCatalog(FakeProviderRelay([entry, {"id": ""}]), FakeBilling([{**rate, "prices": prices}]))
        rows = catalog.guest_catalog()["data"]
        if entry["modality"] == "video":
            assert rows == []
        else:
            assert len(rows) == 1 and rows[0]["prices"] == [] and "requestLimits" not in rows[0]


def price(metric, dimension=None):
    return {"metric": metric, "dimension": dimension, "effectivePriceYuan": "0.000003", "unitSize": 1}


def test_personal_keys_reserve_only_eligible_requests_and_conservative_prices():
    text = {"id": "gpt-5", "modality": "text", "prices": [price("input_tokens"), price("output_tokens")]}
    image = {"modality": "image", "prices": [price("image"), price("image", "input:after_first")],
             "requestLimits": {"maxImagesPerRequest": 4, "maxReferenceImages": 4}}
    video = {"modality": "video", "prices": [price("video_second")],
             "requestLimits": {"supportedResolutions": ["360p", "480p"]}}

    def prepare(model, operation, **payload):
        return prepare_toc_request(model, operation, payload, request_bytes=100)

    normalized, _, cost, _ = prepare(text, "chat", messages=[{}])
    assert normalized["max_completion_tokens"] == 8192 and cost == 3 * (116 + 8192)
    normalized, _, cost, _ = prepare(text, "responses", input="hello", max_output_tokens=2)
    assert normalized["max_output_tokens"] == 2 and cost == 3 * 118
    assert prepare(text, "responses", input=[{}, {}], max_output_tokens=2)[2] == 3 * 134
    for size in ("1k", "1.5K", "2k", "1024x1024"):
        assert prepare(image, "image", image=["a", "b"], n=2, size=size)[2] == 9
    normalized, _, cost, _ = prepare(video, "video", duration=5, metadata={"content": [{"type": "text"}]})
    assert normalized["metadata"]["resolution"] == "480p" and cost == 15
    for model, operation, payload, code in [
        (text, "chat", {"messages": [{}], "n": 2}, "text_choice_count_invalid"),
        (text, "chat", {"messages": [{}], "max_tokens": 1, "max_completion_tokens": 2}, "output_limit_invalid"),
        (text, "responses", {"input": []}, "message_count_invalid"),
        (text, "responses", {"input": "ok", "max_output_tokens": True}, "output_limit_invalid"),
        ({**text, "prices": [price("input_tokens")]}, "responses", {"input": "ok"}, "model_not_billable"),
        ({**text, "prices": [None, {}, {**price("input_tokens"), "unitSize": False}]}, "chat", {}, "model_not_billable"),
        (text, "image", {}, "operation_not_billable"),
        (image, "image", {"prompt": "字" * 12000}, "image_prompt_too_large"),
        (image, "image", {"image": ["a", "b", "c"], "n": 2}, "image_count_invalid"),
        (image, "image", {"size": "1x30"}, "image_size_invalid"),
        (image, "image", {"size": "bad"}, "image_size_invalid"),
        ({**image, "prices": [price("image", "input:after_first")]}, "image", {}, "model_not_billable"),
        ({**image, "prices": [price("image")]}, "image", {"image": ["a", "b"]}, "model_not_billable"),
        (video, "video", {"draft": True}, "video_draft_unsupported"),
        (video, "video", {"frames": 24}, "video_frames_unsupported"),
        (video, "video", {"content": [{}] * 33}, "video_content_invalid"),
        (video, "video", {"content": [{"type": "video_url"}]}, "video_reference_unsupported"),
        (video, "video", {"content": [{"type": "image_url"}] * 5}, "video_reference_count_invalid"),
        ({**video, "prices": [price("image")]}, "video", {}, "model_not_billable"),
    ]:
        with pytest.raises(ApiError) as error:
            prepare(model, operation, **payload)
        assert error.value.code == "toc_" + code
