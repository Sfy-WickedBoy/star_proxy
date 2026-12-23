"""Versioned platform token counting, independent of provider usage.

The vocabulary is bundled so production requests never download a tokenizer.
This module only counts text selected by a caller; the versioned request and
response normalization policy is defined separately.
"""

from functools import lru_cache
from threading import Lock
from importlib import metadata, resources

import tiktoken
from tiktoken.load import load_tiktoken_bpe


TOKENIZER_VERSION = "tiktoken-0.14.0-o200k-base"
SEGMENT_CODEPOINTS = 1024
VOCABULARY_SHA256 = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"
_PATTERN = "|".join(
    [
        r"""[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?""",
        r"""[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?""",
        r"""\p{N}{1,3}""",
        r""" ?[^\s\p{L}\p{N}]+[\r\n/]*""",
        r"""\s*[\r\n]+""",
        r"""\s+(?!\S)""",
        r"""\s+""",
    ]
)


_encoding_lock = Lock()


@lru_cache(maxsize=1)
def platform_encoding() -> tiktoken.Encoding:
    """Load and verify the pinned vocabulary once per process."""
    if metadata.version("tiktoken") != "0.14.0":
        raise RuntimeError("平台 tokenizer 版本不匹配")
    vocabulary = resources.files("app").joinpath("data", "o200k_base.tiktoken")
    with resources.as_file(vocabulary) as path:
        ranks = load_tiktoken_bpe(str(path), expected_hash=VOCABULARY_SHA256)
    return tiktoken.Encoding(
        name=TOKENIZER_VERSION,
        pat_str=_PATTERN,
        mergeable_ranks=ranks,
        special_tokens={"<|endoftext|>": 199999, "<|endofprompt|>": 200018},
    )


def count_platform_tokens(text: str) -> int:
    """Count all input as ordinary text, including special-token spellings."""
    if not isinstance(text, str):
        raise TypeError("平台 token 计量输入必须是字符串")
    # lru_cache alone permits concurrent cold loads of the entire vocabulary.
    with _encoding_lock:
        encoding = platform_encoding()
    return len(encoding.encode_ordinary(text))


class SegmentedTokenCounter:
    """Count fixed content segments independently of transport chunking."""

    def __init__(self) -> None:
        self._tail = ""
        self._count = 0
        self._finished = False

    def append(self, text: str) -> None:
        if not isinstance(text, str):
            raise TypeError("平台 token 计量输入必须是字符串")
        if self._finished:
            raise ValueError("平台 token 计量已经结束")
        position = 0
        while position < len(text):
            take = min(SEGMENT_CODEPOINTS - len(self._tail), len(text) - position)
            self._tail += text[position:position + take]
            position += take
            if len(self._tail) == SEGMENT_CODEPOINTS:
                self._count += count_platform_tokens(self._tail)
                self._tail = ""

    def finish(self) -> int:
        if not self._finished:
            if self._tail:
                self._count += count_platform_tokens(self._tail)
                self._tail = ""
            self._finished = True
        return self._count


def count_segmented_tokens(text: str) -> int:
    if not isinstance(text, str):
        raise TypeError("平台 token 计量输入必须是字符串")
    # Keep exact 1024-codepoint boundaries. Repeated sections in long inputs
    # share counts only during this call, never across customers or requests.
    counts: dict[str, int] = {}
    total = 0
    for start in range(0, len(text), SEGMENT_CODEPOINTS):
        part = text[start:start + SEGMENT_CODEPOINTS]
        count = counts.get(part)
        if count is None:
            count = count_platform_tokens(part)
            if len(counts) < 64:
                counts[part] = count
        total += count
    return total
