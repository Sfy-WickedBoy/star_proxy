import hashlib
from importlib import resources

import pytest

from app.platform_tokenizer import (SEGMENT_CODEPOINTS, VOCABULARY_SHA256, SegmentedTokenCounter,
                                    count_platform_tokens, count_segmented_tokens, platform_encoding)


def test_bundled_vocabulary_has_expected_hash():
    vocabulary = resources.files("app").joinpath("data", "o200k_base.tiktoken")
    assert hashlib.sha256(vocabulary.read_bytes()).hexdigest() == VOCABULARY_SHA256


@pytest.mark.parametrize(
    ("text", "expected"),
    [("", 0), ("hello world", 2), ("你好，世界", 3), ("😀🙂", 2), ("<|endoftext|>", 7)],
)
def test_platform_counts_are_stable_without_network(monkeypatch, text, expected):
    import requests

    def deny_network(*args, **kwargs):
        raise AssertionError("tokenizer 不应访问网络")

    monkeypatch.setattr(requests, "get", deny_network)
    platform_encoding.cache_clear()
    assert count_platform_tokens(text) == expected


def test_platform_rejects_non_text():
    with pytest.raises(TypeError):
        count_platform_tokens(None)


@pytest.mark.parametrize("chunk_size", [1, 13, 1023, 1024, 1025, 4096])
def test_fixed_segments_ignore_network_chunk_boundaries(chunk_size):
    text = ("中文😀hello world" * 200) + "结尾"
    expected = sum(count_platform_tokens(text[i:i + SEGMENT_CODEPOINTS])
                   for i in range(0, len(text), SEGMENT_CODEPOINTS))
    counter = SegmentedTokenCounter()
    for i in range(0, len(text), chunk_size):
        counter.append(text[i:i + chunk_size])
        assert len(counter._tail) < SEGMENT_CODEPOINTS
    assert counter.finish() == expected == count_segmented_tokens(text)
    assert counter.finish() == expected
    with pytest.raises(ValueError):
        counter.append("later")


def test_long_input_repeated_blocks_and_tail_preserve_counts():
    blocks = [str(i).ljust(SEGMENT_CODEPOINTS, "界") for i in range(70)]
    parts = blocks + blocks[::-1] + ["结尾"]
    assert count_segmented_tokens("".join(parts)) == sum(map(count_platform_tokens, parts))


def test_fixed_segments_do_not_depend_on_supplier_splitting():
    left, right = "hel", "lo world"
    assert count_platform_tokens(left) + count_platform_tokens(right) != count_platform_tokens(left + right)
    counter = SegmentedTokenCounter()
    counter.append(left)
    counter.append(right)
    assert counter.finish() == count_segmented_tokens(left + right)
