"""LinkCredit text engines listed for Chat Completions in the December 2026 guide."""

import json
from pathlib import Path

BASE_URLS = {
    "linkcredit": "https://api.linkcretech.com/v1",
    "linkcredit_us": "https://api-us.linkcretech.com/v1",
}

ENGINES = json.loads((Path(__file__).parent / "model_catalog" / "linkcredit-text.json").read_text(encoding="utf-8"))

CAPABILITIES = {"chat": True, "stream": True, "responses": False}
