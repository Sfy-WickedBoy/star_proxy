import pytest

from app.model_rate_limit import canonical_model, rate_policy, effective_rate


@pytest.mark.parametrize("model,modality,operation,expected", [
    ("doubao-seed-2.0-pro", "text", "inference", (5, 200)),
    ("doubao-seed-2.0-lite", "text", "inference", (10, 200)),
    ("deepseek-v4.1-flash", "text", "inference", (10, 200)),
    ("model-fast", "embedding", "inference", (10, 200)),
    ("doubao-seedream-4.0", "image", "inference", (2, 20)),
    ("doubao-seedance-2.0-fast", "video", "inference", (1, 10)),
    ("doubao-seed-tts-2.0", "audio", "inference", (2, 20)),
    ("anything", "video", "query", (5, 20)),
    ("anything", "video", "cancel", (2, 20)),
    ("unknown", "unknown", "inference", (2, 20)),
])
def test_default_policy(model, modality, operation, expected):
    assert rate_policy(model, modality, operation) == expected


def test_aliases_share_identity_and_override_takes_precedence():
    assert canonical_model("seedance-2.0") == "doubao-seedance-2.0"
    assert canonical_model("doubao-seedance-2.0") == "doubao-seedance-2.0"
    assert effective_rate("seedance-2.0", "video", "inference", 7) == 7
    with pytest.raises(ValueError):
        effective_rate("seedance-2.0", "video", "inference", 11)


def test_every_builtin_model_has_a_policy_and_override_is_validated():
    from app.database import BUILTIN_MODEL_CATALOG

    for alias, _name, _provider, modality, *_ in BUILTIN_MODEL_CATALOG:
        default, maximum = rate_policy(alias, modality, "inference")
        assert 1 <= default <= maximum
        assert effective_rate(alias, modality, "inference", None) == default
        assert effective_rate(alias, modality, "inference", maximum) == maximum
        for invalid in (0, -1, maximum + 1, True, 1.5):
            with pytest.raises(ValueError):
                effective_rate(alias, modality, "inference", invalid)
