import asyncio
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from paperrader.application.updates import (
    LATEST_RELEASE_URL,
    check_for_update,
    is_newer_version,
    parse_version,
)
from paperrader.domain.config import Config
from paperrader.interface.bridge import handle
from paperrader.interface.cli import _build_parser, _cmd_check_update


class TestVersionComparison(unittest.TestCase):
    def test_parse_and_compare(self):
        self.assertEqual(parse_version("v0.3.0"), (0, 3, 0))
        self.assertEqual(parse_version("1.2.3-rc1"), (1, 2, 3))
        self.assertIsNone(parse_version("unknown"))
        self.assertTrue(is_newer_version("0.3.0", "0.3.1"))
        self.assertTrue(is_newer_version("0.3.0", "0.4.0"))
        self.assertFalse(is_newer_version("0.3.0", "0.3.0"))
        self.assertFalse(is_newer_version("0.3.0", "not-a-version"))


class TestUpdateCheck(unittest.TestCase):
    def setUp(self):
        self.config = Config(library_dir=Path("library"))

    def test_reports_newer_release(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if str(request.url) == LATEST_RELEASE_URL:
                return httpx.Response(
                    302,
                    request=request,
                    headers={"Location": "https://github.com/autentisitet/paper-rader/releases/tag/v0.4.0"},
                )
            return httpx.Response(200, request=request, text="release page")

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await check_for_update(self.config, client=client)

        result = asyncio.run(run())
        self.assertEqual(result["latest"], "0.4.0")
        self.assertEqual(result["tag"], "v0.4.0")
        self.assertTrue(result["update_available"])
        self.assertIn("/releases/tag/v0.4.0", result["url"])

    def test_same_version_is_not_an_update(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if str(request.url) == LATEST_RELEASE_URL:
                return httpx.Response(
                    302,
                    request=request,
                    headers={"Location": "https://github.com/autentisitet/paper-rader/releases/tag/v0.3.0"},
                )
            return httpx.Response(200, request=request, text="release page")

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await check_for_update(self.config, client=client)

        result = asyncio.run(run())
        self.assertFalse(result["update_available"])
        self.assertEqual(result["url"], "https://github.com/autentisitet/paper-rader/releases/tag/v0.3.0")

    def test_missing_tag_and_http_errors_raise(self):
        async def run(status=200, text="release page"):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(status, request=request, text=text),
                ),
            ) as client:
                return await check_for_update(self.config, client=client)

        with self.assertRaises(ValueError):
            asyncio.run(run())
        with self.assertRaises(httpx.HTTPStatusError):
            asyncio.run(run(status=503))


class TestUpdateCliAndBridge(unittest.TestCase):
    def test_cli_text_and_json_output(self):
        info = {
            "current": "0.3.0",
            "latest": "0.4.0",
            "tag": "v0.4.0",
            "update_available": True,
            "url": "https://github.com/autentisitet/paper-rader/releases/tag/v0.4.0",
            "name": "paperrader 0.4.0",
            "published_at": "2026-12-16T00:00:00Z",
        }
        args = _build_parser().parse_args(["check-update"])
        out = io.StringIO()
        with patch("paperrader.interface.cli.check_for_update", new_callable=AsyncMock, return_value=info), \
             redirect_stdout(out):
            self.assertEqual(asyncio.run(_cmd_check_update(args, Config(library_dir=Path("library")))), 0)
        self.assertIn("Update available: 0.3.0 -> 0.4.0", out.getvalue())

        json_args = _build_parser().parse_args(["check-update", "--json"])
        out = io.StringIO()
        with patch("paperrader.interface.cli.check_for_update", new_callable=AsyncMock, return_value=info), \
             redirect_stdout(out):
            self.assertEqual(asyncio.run(_cmd_check_update(json_args, Config(library_dir=Path("library")))), 0)
        self.assertTrue(json.loads(out.getvalue())["update_available"])

    def test_cli_failure_is_clean_and_returns_1(self):
        args = _build_parser().parse_args(["check-update"])
        out = io.StringIO()
        with patch(
            "paperrader.interface.cli.check_for_update",
            new_callable=AsyncMock,
            side_effect=httpx.ConnectError("offline"),
        ), redirect_stdout(out):
            self.assertEqual(asyncio.run(_cmd_check_update(args, Config(library_dir=Path("library")))), 1)
        self.assertIn("Update check failed:", out.getvalue())

    def test_bridge_updates_check(self):
        info = {"current": "0.3.0", "latest": "0.3.0", "update_available": False}
        out = io.StringIO()
        with patch(
            "paperrader.interface.bridge.check_for_update",
            new_callable=AsyncMock,
            return_value=info,
        ), redirect_stdout(out):
            asyncio.run(handle({"protocol": 1, "request_id": "u1", "method": "updates.check"}))
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "response")
        self.assertEqual(response["result"]["current"], "0.3.0")


if __name__ == "__main__":
    unittest.main()
