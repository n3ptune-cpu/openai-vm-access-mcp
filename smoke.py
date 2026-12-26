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
        assert not result.isError and result.meta.get("preview",result.meta.get("png")) == result.content[0].data
        if result.content[0].mimeType == "image/jpeg":
            assert base64.b64decode(result.content[0].data).startswith(b"\xff\xd8")
            result = await c.call_tool("desktop_screen", {})
            assert not result.isError
        png = base64.b64decode(result.meta.get("preview",result.meta.get("png")), validate=True)
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        print(len(tools), "tools. PNG size", struct.unpack(">II", png[16:24]))


if __name__ == "__main__":
    asyncio.run(check())
