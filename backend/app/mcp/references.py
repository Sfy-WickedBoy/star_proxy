"""App-only reference uploads. Each chunk fits the existing 256 KiB MCP envelope."""
import asyncio
import base64
import binascii
import io
import secrets
from dataclasses import dataclass, field
from typing import Literal

from fastapi import UploadFile
from pydantic import Field
from starlette.datastructures import Headers

from ..errors import ApiError
from ..storage import MEDIA_TYPES, MEBIBYTE
from .catalog import Args
from .finance import checked

CHUNK = 144 * 1024
FILE_LIMIT = 24 * MEBIBYTE
POOL_LIMIT = 96 * MEBIBYTE
TIMEOUT = 300


class Upload(Args):
    content_type: Literal["image/jpeg", "image/png", "image/webp", "video/mp4", "video/quicktime",
                          "audio/wav", "audio/mpeg"] | None = None
    size: int | None = Field(default=None, ge=1, le=FILE_LIMIT)
    transfer: str | None = Field(default=None, pattern="^[0-9a-f]{32}$")
    offset: int = Field(default=0, ge=0, le=FILE_LIMIT)
    data: str = Field(default="", max_length=CHUNK * 4 // 3)
    abort: bool = False


@dataclass
class Buffer:
    connection: str
    mime: str
    size: int
    file: io.BytesIO = field(default_factory=io.BytesIO)
    finishing: bool = False


def expire(pool, token):
    part = pool.get(token)
    if part and not part.finishing:
        pool.pop(token).file.close()


async def upload(request, conn, args):
    # Single application event loop. Do not yield between checking and claiming a part.
    state = request.app.state
    if not hasattr(state, "mcp_transfers"):
        state.mcp_transfers = {}
    pool = state.mcp_transfers
    token = args.transfer
    if token is None:
        if not args.content_type or not args.size or args.offset or args.data or args.abort:
            raise ApiError("请先选择文件。", 422, "mcp_upload_invalid")
        spec = MEDIA_TYPES[args.content_type]
        if args.size > min(state.settings.upload_max_bytes, int(spec["max_bytes"])):
            raise ApiError("文件超出当前上传限制。", 413, "mcp_upload_large")
        if state.settings.tos_public_base_url and not state.settings.tos_public_base_url.startswith("https://"):
            raise ApiError("参考素材需要 HTTPS 存储地址。", 409, "mcp_upload_origin")
        if (len(pool) >= 32 or sum(b.size for b in pool.values()) + args.size > POOL_LIMIT
                or sum(b.connection == conn.id for b in pool.values()) >= 2):
            raise ApiError("上传队列已满，请稍后再试。", 429, "mcp_upload_busy")
        token = secrets.token_hex(16)
        pool[token] = Buffer(conn.id, args.content_type, args.size)
        asyncio.get_running_loop().call_later(TIMEOUT, expire, pool, token)
        return {"transfer": token, "chunk_bytes": CHUNK, "offset": 0}

    part = pool.get(token)
    if not part or part.connection != conn.id or part.finishing:
        raise ApiError("上传已结束或已过期，请先查看历史上传。", 409, "mcp_upload_expired")
    if args.abort:
        expire(pool, token)
        return {"aborted": True}
    if args.offset != part.file.tell() or args.size is not None or args.content_type:
        raise ApiError("分块顺序有误。", 409, "mcp_upload_offset")
    try:
        chunk = base64.b64decode(args.data, validate=True)
    except (binascii.Error, ValueError):
        chunk = b""
    if len(chunk) != min(CHUNK, part.size - args.offset):
        raise ApiError("分块内容或长度无效。", 422, "mcp_upload_chunk")
    part.file.write(chunk)
    if part.file.tell() < part.size:
        return {"offset": part.file.tell()}

    part.finishing = True
    try:
        # Use exactly the same MIME/byte validation, quota reservation and cleanup as the site.
        with state.database.connect() as db:
            db.execute("BEGIN")
            checked(request, db, conn.id, "reference_upload", conn.account)
            checked(request, db, conn.id, "generate", conn.account)
        file = UploadFile(part.file, filename="reference" + str(MEDIA_TYPES[part.mime]["suffix"]),
                          headers=Headers({"content-type": part.mime}))
        result = await state.storage.upload_media(file, conn.key)
        return {"url": result["url"], "size": result["size"], "asset_type": result["assetType"]}
    finally:
        pool.pop(token, None)
        part.file.close()


class History(Args):
    offset: int = Field(default=0, ge=0, le=1_000_000)


def history(request, conn, args):
    with request.app.state.database.connect() as db:
        db.execute("BEGIN")
        checked(request, db, conn.id, "reference_upload", conn.account)
        checked(request, db, conn.id, "generate", conn.account)
        rows = db.execute("""
            SELECT source_url AS url, size_bytes AS size, datetime(created_at,'+8 hours') AS created,
                   substr(record_id,-6) AS suffix
            FROM asset_records WHERE project_name=? AND api_key_id=? AND source_type='tos'
              AND asset_type='Image' AND source_url LIKE 'https://%'
              AND (status='active' OR (status='uploaded_pending' AND created_at>datetime('now','-48 hours')))
            ORDER BY created_at DESC,record_id DESC LIMIT 13 OFFSET ?
        """, (conn.key.project_name, conn.key.id, args.offset)).fetchall()
    return {"items": [dict(r) for r in rows[:12]],
            "next_offset": args.offset + 12 if len(rows) > 12 else None}
