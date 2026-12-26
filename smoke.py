"""Check an installed local server without printing the screenshot."""

import asyncio
import base64
import struct

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def check():
    async with (
        httpx.AsyncClient(trust_env=False, timeout=60) as client,
        streamable_http_client("http://127.0.0.1:3001/mcp", http_client=client) as (
            r,
            w,
            _,
        ),
        ClientSession(r, w) as c,
    ):
        await c.initialize()
        tools = {t.name: t for t in (await c.list_tools()).tools}
        name = "show_desktop_screenshot"
        uri = tools[name].meta["ui"]["resourceUri"]
        resource = (await c.read_resource(uri)).contents[0]
        assert resource.mimeType == "text/html;profile=mcp-app"
        result = await c.call_tool(name, {})
        width, height = await screenshot_size(c, result)
        print(len(tools), "tools. PNG size", (width, height))


async def screenshot_size(client, result):
    if result.isError or not result.content or result.content[0].type != "image":
        raise RuntimeError("No screenshot returned by the viewer")
    image = result.content[0]
    meta = result.meta or {}
    if meta.get("preview", meta.get("png")) != image.data:
        raise RuntimeError("Viewer metadata missing or different from the image")
    if image.mimeType == "image/jpeg":
        jpeg = base64.b64decode(image.data, validate=True)
        if not (jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9")):
            raise RuntimeError("Invalid JPEG preview")
        # desktop_screen returns an ordinary MCP image without viewer metadata.
        raw = await client.call_tool("desktop_screen", {})
        if raw.isError or not raw.content or raw.content[0].type != "image":
            raise RuntimeError("Failed to capture lossless screenshot")
        image = raw.content[0]
    png = base64.b64decode(image.data, validate=True)
    if image.mimeType != "image/png" or len(png) < 24 or not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("Invalid desktop PNG")
    return struct.unpack(">II", png[16:24])


if __name__ == "__main__":
    asyncio.run(check())
