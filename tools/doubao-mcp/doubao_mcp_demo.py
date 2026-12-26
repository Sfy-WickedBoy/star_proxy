# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp==1.30.0", "imageio-ffmpeg==0.6.0"]
# ///
"""Loopback-only demo. Run with uv run --no-env-file tools/doubao-mcp/doubao_mcp_demo.py [--self-test]."""

import argparse
import asyncio
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import httpx
import imageio_ffmpeg
from pydantic import Field, StringConstraints
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.fastmcp import FastMCP
from starlette.datastructures import Headers
from starlette.responses import FileResponse, JSONResponse

HOST = "127.0.0.1"
PORT = 18765
URL = f"http://{HOST}:{PORT}/mcp"
# Public test marker to verify header propagation. Never use a business key.
AUTH = "Bearer demo-only"
server = FastMCP(
    "star-proxy-demo",
    host=HOST,
    port=PORT,
    stateless_http=True,
    json_response=True,
    instructions="本地连接测试。所有数据均为模拟数据，请在回答中明确标注。",
)


@server.tool()
def list_models() -> str:
    """列出本地测试可用的模拟模型及用途。"""
    return "【模拟数据】星辰文本（demo-text）、星辰绘图（demo-image）、星辰视频（demo-video）。"


@server.tool()
def get_account_status() -> str:
    """查询模拟账户状态和人民币余额。"""
    return "【模拟数据】账户状态正常，余额 123.45 元。本次测试未扣费。"


MEDIA = f"http://{HOST}:{PORT}/demo"
FILES = {"/demo/image.png": "image.png", "/demo/video.mp4": "video.mp4"}
Prompt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
tasks: dict[str, float] = {}
duration = 6


def prepare_media(folder: Path):
    # A fixed fractal zoom, independent of user input.
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi",
               "-i", "mandelbrot=size=640x360:rate=24:end_pts=96"]
    subprocess.run(command + ["-frames:v", "1", str(folder / "image.png"),
                              "-frames:v", "96", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                              "-movflags", "+faststart", str(folder / "video.mp4")],
                   check=True, timeout=30)


@server.tool()
def generate_image(prompt: Prompt) -> dict[str, object]:
    """模拟文生图。忽略提示词，展示固定分形样图和原始链接，注明模拟。"""
    return {"model": "demo-image", "images": [{"url": f"{MEDIA}/image.png"}],
            "note": "模拟样图，仅本机服务运行期间可访问，不扣费。"}


@server.tool()
def generate_video(prompt: Prompt) -> dict[str, object]:
    """模拟提交视频任务，忽略提示词。请用返回的 task_id 调用 get_task 等待结果。"""
    if len(tasks) >= 128:
        del tasks[next(iter(tasks))]
    task_id = uuid4().hex
    tasks[task_id] = time.monotonic()
    return {"task_id": task_id, "model": "demo-video", "status": "queued",
            "poll_after_seconds": 2, "note": "模拟任务，不扣费。请调用 get_task，wait_seconds=6。"}


@server.tool()
async def get_task(task_id: str, wait_seconds: Annotated[int, Field(ge=0, le=25)] = 0) -> dict[str, object]:
    """查询模拟视频进度，可等待最多 25 秒。完成后展示原始视频链接。"""
    if task_id not in tasks:
        raise ValueError("模拟任务不存在或已过期，请检查 task_id。")
    start = tasks[task_id]
    await asyncio.sleep(min(wait_seconds, max(0, start + duration - time.monotonic())))
    elapsed = time.monotonic() - start
    done = elapsed >= duration
    return {"task_id": task_id, "operation": "generate_video",
            "status": "succeeded" if done else ("queued" if elapsed < 1 else "running"),
            "progress_percent": min(100, int(elapsed * 100 / duration)),
            "result_urls": [f"{MEDIA}/video.mp4"] if done else [],
            "next_action": "展示本机模拟视频链接" if done else "继续调用 get_task，wait_seconds=6"}


transport = server.streamable_http_app()


async def app(scope, receive, send):
    # Only the two synthetic files can be fetched without the MCP header.
    if scope["type"] == "http" and scope["method"] in ("GET", "HEAD") and scope["path"] in FILES:
        response = FileResponse(media_dir / FILES[scope["path"]])
        return await response(scope, receive, send)
    if scope["type"] == "http" and Headers(scope=scope).getlist("authorization") != [AUTH]:
        response = JSONResponse(
            {"error": "unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
        )
        return await response(scope, receive, send)
    await transport(scope, receive, send)


async def check(url=URL):
    async with httpx.AsyncClient(trust_env=False, timeout=10) as client:
        for headers in ({}, {"Authorization": "Bearer invalid"}):
            response = await client.post(url, headers=headers, json={})
            assert response.status_code == 401
        client.headers["Authorization"] = AUTH
        async with streamable_http_client(url, http_client=client) as (read, write, _):
            async with ClientSession(read, write) as session:
                info = await session.initialize()
                print(info.serverInfo.name, info.protocolVersion)
                await session.send_ping()
                expected = {"list_models": "demo-video", "get_account_status": "123.45 元"}
                assert {t.name for t in (await session.list_tools()).tools} == set(expected) | {
                    "generate_image", "generate_video", "get_task"}
                for name, marker in expected.items():
                    result = await session.call_tool(name, {})
                    assert not result.isError and marker in result.content[0].text
                    print(result.content[0].text)
                args = {"prompt": "分形"}
                image = await session.call_tool("generate_image", args)
                video = await session.call_tool("generate_video", args)
                query = {"task_id": video.structuredContent["task_id"]}
                assert video.structuredContent["status"] == "queued"
                assert (await session.call_tool("get_task", {"task_id": "missing"})).isError
                assert (await session.call_tool("get_task", dict(query, wait_seconds=26))).isError
                progress = await session.call_tool("get_task", dict(query, wait_seconds=2))
                assert progress.structuredContent["status"] == "running"
                final = await session.call_tool("get_task", dict(query, wait_seconds=6))
                assert final.structuredContent["status"] == "succeeded"
                client.headers.pop("Authorization")
                base = url.removesuffix("/mcp")
                assert image.structuredContent["images"][0]["url"] == base + "/demo/image.png"
                assert final.structuredContent["result_urls"] == [base + "/demo/video.mp4"]
                png = await client.get(image.structuredContent["images"][0]["url"])
                assert png.content.startswith(b"\x89PNG")
                mp4 = await client.get(final.structuredContent["result_urls"][0],
                                       headers={"Range": "bytes=0-31"})
                assert mp4.status_code == 206 and mp4.content[4:8] == b"ftyp"
                print("PNG, MP4 range and task lifecycle OK")


async def self_test():
    """Test the checked-out code without connecting to an existing local instance."""
    global MEDIA
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        base = f"http://{HOST}:{sock.getsockname()[1]}"
        MEDIA = base + "/demo"
        local = uvicorn.Server(uvicorn.Config(app, host=HOST, access_log=False, proxy_headers=False))
        running = asyncio.create_task(local.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(30):
                while not local.started:
                    if running.done():
                        raise RuntimeError("Local demo failed to start")
                    await asyncio.sleep(0.05)
                await check(base + "/mcp")
        finally:
            local.should_exit = True
            await running


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Test the running demo server")
    mode.add_argument("--self-test", action="store_true", help="Run an isolated demo on a temporary loopback port")
    args = parser.parse_args()
    if args.check:
        asyncio.run(check())
    else:
        with tempfile.TemporaryDirectory() as folder:
            media_dir = Path(folder)
            prepare_media(media_dir)
            if args.self_test:
                asyncio.run(self_test())
            else:
                uvicorn.run(app, host=HOST, port=PORT, access_log=False, proxy_headers=False)
