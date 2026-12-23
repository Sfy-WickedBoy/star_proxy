from pathlib import Path

from app.database import BUILTIN_DISABLED_MODEL_ALIASES, BUILTIN_MODEL_CATALOG, BUILTIN_REMOVED_MODEL_ALIASES


def test_inventory_covers_each_public_builtin_alias_and_operation():
    path = Path(__file__).resolve().parents[1] / "docs/platform-meter-inventory.md"
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        fields = [item.strip() for item in line.strip("|").split("|")]
        alias = fields[0].strip("`")
        if len(fields) == 4 and alias not in {"text-v2", "embedding-v1", "image-v1", "video-v1", "tts-v1", "asr-v1", "audio-v1"}:
            assert alias not in rows
            rows[alias] = fields
    excluded = set(BUILTIN_DISABLED_MODEL_ALIASES) | set(BUILTIN_REMOVED_MODEL_ALIASES)
    models = {row[0]: row for row in BUILTIN_MODEL_CATALOG if row[0] not in excluded and row[3] != "video"}
    assert rows.keys() == models.keys()
    for alias, (_, _, _, modality, protocol, _, capabilities) in models.items():
        _, operation, metrics, version = rows[alias]
        assert metrics and version
        if modality == "text":
            assert ("Chat" in operation) == bool(capabilities.get("chat"))
            assert ("Responses" in operation) == bool(capabilities.get("responses"))
            assert version == "`text-v2`"
        elif modality == "image":
            assert ("异步图片" in operation) == bool(capabilities.get("asyncTasks"))
            assert version == "`image-v1`"
        elif modality == "embedding":
            assert version == "`embedding-v1`"
        else:
            assert version == {"speech_tts": "`tts-v1`", "speech_asr": "`asr-v1`",
                               "speech_audio_generation": "`audio-v1`"}[protocol]
