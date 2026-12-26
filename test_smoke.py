import base64
import struct
import unittest
from unittest.mock import AsyncMock

from mcp.types import CallToolResult, ImageContent
from smoke import screenshot_size


def response(data, mime, key=None):
    value = base64.b64encode(data).decode()
    return CallToolResult(content=[ImageContent(type="image", mimeType=mime, data=value)],
                          _meta={key: value} if key else None)


class ViewerSmoke(unittest.IsolatedAsyncioTestCase):
    png = b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", 1280, 800)

    async def test_jpeg_and_metadata_free_raw_png(self):
        client = AsyncMock()
        client.call_tool.return_value = response(self.png, "image/png")
        preview = response(b"\xff\xd8\xff\xd9", "image/jpeg", "preview")
        self.assertEqual(await screenshot_size(client, preview), (1280, 800))
        client.call_tool.assert_awaited_once_with("desktop_screen", {})

    async def test_png_only(self):
        client = AsyncMock()
        for key in ("png", "preview"):
            result = response(self.png, "image/png", key)
            self.assertEqual(await screenshot_size(client, result), (1280, 800))
        client.call_tool.assert_not_awaited()

    async def test_missing_viewer_metadata(self):
        with self.assertRaisesRegex(RuntimeError, "metadata missing"):
            await screenshot_size(AsyncMock(), response(self.png, "image/png"))
