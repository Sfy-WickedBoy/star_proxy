"""Static MCP Apps resources. Never interpolate credentials or user content."""
from base64 import b64encode
from functools import lru_cache
from pathlib import Path

MIME = "text/html;profile=mcp-app"
PAGES = {
    "open_studio": ("星辰创作", "ui://star/studio-v1", "create"),
    "get_usage": ("用量账单", "ui://star/billing-v1", "billing"),
}


def tool_metadata(name):
    title, uri, _ = PAGES[name]
    return {"title": title, "_meta": {
        "ui": {"resourceUri": uri, "visibility": ["model", "app"]},
        "doubao/ui": {"entrypoints": [{"type": "global"}, {"type": "thread"}],
                      "preferredModelDisplayMode": "fullscreen"},
        "doubao/presentation": {"chatInput": {"hide": True}},
    }}


@lru_cache(maxsize=2)
def page(start):
    folder = Path(__file__).with_name("studio")
    template = (folder / "index.html").read_text(encoding="utf-8")
    artwork = b64encode((folder / "inspiration.avif").read_bytes()).decode("ascii")
    return (template.replace("{{start}}", start)
            .replace("{{style}}", (folder / "studio.css").read_text(encoding="utf-8"))
            .replace("{{artwork}}", artwork)
            .replace("{{assistant}}", (folder / "assistant.js").read_text(encoding="utf-8"))
            .replace("{{script}}", (folder / "studio.js").read_text(encoding="utf-8")))


def resources(conn, uri=None):
    for name, (title, address, start) in PAGES.items():
        if name == "get_usage" and "usage_read" not in conn.scopes:
            continue
        meta = {"ui": {"csp": {"connectDomains": [], "resourceDomains": []}, "prefersBorder": True},
                "doubao/ui": {"availableDisplayModes": ["inline", "fullscreen"],
                              "preferredDisplayMode": "fullscreen", "inlineExpansion": "fullscreen"}}
        if uri is None:
            yield {"uri": address, "name": title, "mimeType": MIME, "_meta": meta}
        elif uri == address:
            yield {"uri": address, "text": page(start), "mimeType": MIME, "_meta": meta}
