import re
import secrets

import pytest
from pydantic import SecretStr

from app.errors import ApiError
from app.onboarding import OnboardingSpec
from app.onboarding_txt import MAX_TXT_BYTES, parse_txt


MODEL = "glm-5.2"


def credentials():
    return {key: secrets.token_hex(16) for key in ("ak", "sk", "apiKey")}


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "gbk"])
def test_windows_txt_draft_and_secret_separation(encoding, caplog):
    keys = credentials()
    password = secrets.token_urlsafe(20) + ":extra"
    login = "https://example.invalid/" + secrets.token_hex(12)
    endpoint = "ep-" + secrets.token_hex(10)
    extra = secrets.token_hex(12)
    raw = "\\ \r\n".join((
        " 项目名： SampleFilm", " \tAPI-key ： " + keys["apiKey"], "用户名：example-user",
        "密码：" + password, "登录地址：" + login, "AK: " + keys["ak"], "\u3000sk：" + keys["sk"],
        "doubao-audio1.5：" + endpoint, "备注：" + extra, "",
    )).encode(encoding)
    parsed = parse_txt(raw, {MODEL, "doubao-audio1.5", endpoint})
    assert parsed.missing == []
    assert parsed.spec == {
        "customerName": "SampleFilm", "customerRef": parsed.spec["customerRef"], "projectName": "SampleFilm",
        "keyName": "SampleFilm", "volcengineUsername": "example-user", "models": [], "qps": None,
        "quotas": {}, "access": {"mode": "pending", "allowedIps": []}, "expiresAt": None,
    }
    assert re.fullmatch(r"C-[A-Z0-9]{10}", parsed.spec["customerRef"])
    assert parsed.warnings and "doubao-audio1.5" not in repr(parsed)
    assert all(isinstance(value, SecretStr) for value in parsed.credentials.values())
    assert {k: v.get_secret_value() for k, v in parsed.credentials.items()} == keys
    for private in (*keys.values(), password, login, endpoint, extra):
        assert private not in repr(parsed) + repr(parsed.credentials) + caplog.text
    spec = OnboardingSpec.model_validate({**parsed.spec, "models": [MODEL]})
    assert parsed.complete_credentials({}, spec) == {
        "access_key_id": keys["ak"], "secret_access_key": keys["sk"], "ark_api_key": keys["apiKey"],
    }


def test_explicit_models_only_exact_matches_and_no_endpoint_ids():
    text = (
        "Project Name: Film\n客户名称：示例客户\n客户编号：C-1024\n业务 Key 名称：制作服务\n"
        "模型：glm-5.2、ep-ignored，unlisted;doubao-seedream-4.0\n"
    )
    parsed = parse_txt(text.encode(), {MODEL, "ep-ignored", "doubao-seedream-4.0"})
    assert parsed.spec["models"] == [MODEL, "doubao-seedream-4.0"]
    assert parsed.spec["customerName"] == "示例客户" and parsed.spec["customerRef"] == "C-1024"
    assert parsed.spec["keyName"] == "制作服务"
    assert parsed.missing == ["ak", "sk", "apiKey"]
    assert parsed.warnings and "ep-ignored" not in repr(parsed) and "unlisted" not in repr(parsed)
    assert parse_txt(b"Project: Film\nModels: glm-5.2", {MODEL}).warnings == []


def test_ordinary_names_are_not_treated_as_key_prefixes():
    parsed = parse_txt(b"Project: spark-film\ncustomerName: mark-test\nkeyName: task-service", {MODEL})
    assert parsed.spec["projectName"] == "spark-film"


def test_missing_project_and_credentials_can_be_completed():
    keys = credentials()
    raw = ("Access Key ID: " + keys["ak"] + "\nSecret_Access_Key: \nArk API Key:\n").encode()
    parsed = parse_txt(raw, {MODEL})
    assert parsed.spec["projectName"] == parsed.spec["keyName"] == parsed.spec["customerName"] == ""
    assert parsed.spec["volcengineUsername"] is None
    assert parsed.missing == ["sk", "apiKey"]
    spec = OnboardingSpec.model_validate({
        **parsed.spec, "keyName": "Production", "projectName": "Film", "customerName": "Studio", "models": [MODEL],
    })
    extra = {"sk": keys["sk"], "apiKey": keys["apiKey"]}
    for invalid in ({}, {"sk": keys["sk"]}, keys, {**extra, "url": keys["ak"]},
                    {**extra, "sk": ""}, {**extra, "apiKey": "short"}, {**extra, "sk": keys["sk"] + "\r\n"}):
        with pytest.raises(ApiError) as failure:
            parsed.complete_credentials(invalid, spec)
        assert failure.value.status_code == 422
        assert all(value not in str(failure.value) for value in keys.values())
    assert parsed.complete_credentials(extra, spec) == {
        "access_key_id": keys["ak"], "secret_access_key": keys["sk"], "ark_api_key": keys["apiKey"],
    }
    assert set(parsed.credentials) == {"ak"}


def test_public_fields_cannot_copy_secrets_from_upload_or_supplement():
    keys = credentials()
    password = secrets.token_hex(16)
    raw = ("Project: Film\nmodel: glm-5.2\npwd: " + password + "\naccess-key: " + keys["ak"]).encode()
    parsed = parse_txt(raw, {MODEL})
    extra = {"sk": keys["sk"], "apiKey": keys["apiKey"]}
    for value in (password, keys["ak"]):
        with pytest.raises(ApiError) as failure:
            parse_txt(raw + b"\nUsername: imported-" + value.encode(), {MODEL})
        assert failure.value.code == "onboarding_txt_sensitive_field" and value not in str(failure.value)
    for value in (password, *keys.values()):
        spec = OnboardingSpec.model_validate({**parsed.spec, "customerName": "Studio " + value})
        with pytest.raises(ApiError) as failure:
            parsed.complete_credentials(extra, spec)
        assert failure.value.code == "onboarding_txt_sensitive_field" and value not in str(failure.value)
    parsed.spec["projectName"] = "film"
    with pytest.raises(ApiError) as failure:
        parsed.complete_credentials(extra, OnboardingSpec.model_validate(parsed.spec))
    assert failure.value.code == "onboarding_txt_project_mismatch"


@pytest.mark.parametrize("prefix", ["ARK-", "aKlt", "vap_live_", "sk-", " 密码：", " api key: "])
def test_misplaced_plaintext_cannot_be_previewed_or_submitted(prefix):
    value = "Studio" + prefix + secrets.token_hex(12)
    raw = b"Project: Film\nmodel: glm-5.2"
    parsed = parse_txt(raw, {MODEL})
    with pytest.raises(ApiError) as preview:
        parse_txt(raw + ("\n客户名称：" + value).encode(), {MODEL})
    spec = OnboardingSpec.model_validate({**parsed.spec, "keyName": value})
    with pytest.raises(ApiError) as submit:
        parsed.complete_credentials(credentials(), spec)
    for failure in (preview.value, submit.value):
        assert failure.code == "onboarding_txt_sensitive_field"
        assert value not in str(failure) and not failure.details


@pytest.mark.parametrize("raw", [
    b"", b"\n \t", b"\xff", b"\x00Project: Film", b"Project: Film\n\x07", b"Project: Film\x1b",
    b"ignored", b"password: ignored\nlogin-url: https://example.invalid", b"Project: invalid/project",
    b"Models: glm-5.2,glm-5.2", b"customerRef: invalid", b"sk: a b", b"api-key:" + b"x" * 4097,
])
def test_invalid_files_are_rejected_without_echo(raw):
    marker = secrets.token_hex(16)
    with pytest.raises(ApiError) as failure:
        parse_txt(raw + b"\nNote: " + marker.encode(), {MODEL})
    assert failure.value.status_code == 422 and marker not in str(failure.value)


@pytest.mark.parametrize("pair", [
    ("项目名", "PROJECT_NAME"), ("用户名", "User Name"), ("AK", "Access-Key-ID"),
    ("sk", "Secret Access Key"), ("api-key", "方舟 API Key"), ("密码", "password"), ("模型", "models"),
])
def test_duplicate_labels_even_under_different_spellings(pair):
    value = secrets.token_hex(16)
    with pytest.raises(ApiError) as failure:
        parse_txt(f"{pair[0]}：\n{pair[1]}: {value}".encode(), {MODEL})
    assert failure.value.code == "onboarding_txt_duplicate" and value not in str(failure.value)


def test_size_limit_is_in_bytes():
    raw = "项目名称：Film".encode().ljust(MAX_TXT_BYTES)
    assert parse_txt(raw, set()).spec["projectName"] == "Film"
    with pytest.raises(ApiError) as failure:
        parse_txt(raw + b"\n", set())
    assert failure.value.status_code == 413
