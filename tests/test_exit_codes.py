# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import ast
import asyncio
import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import AsyncMock, patch

from paperrader import components
from paperrader.application.pipeline import AllSourcesFailedError
from paperrader.domain.config import Config
from paperrader.domain.models import Paper
from paperrader.interface.bridge import main as bridge_main
from paperrader.interface.cli import (
    _build_parser,
    _cmd_background,
    _cmd_components,
    _cmd_obsidian_export,
    _cmd_search,
    _cmd_track_check,
    _cmd_track_init,
    _cmd_zotero_export,
    _resolve_track_config,
    main,
)
from paperrader.interface.exit_codes import EXIT_CODES
from paperrader.interface.stdio import configure_stdio
from paperrader.storage.library import Store


class TestStdio(unittest.TestCase):
    def test_reconfigures_legacy_encoded_streams_to_utf8(self):
        raw_in = io.BytesIO("变分自编码器".encode())
        raw_out = io.BytesIO()
        stdin = io.TextIOWrapper(raw_in, encoding="cp1252")
        stdout = io.TextIOWrapper(raw_out, encoding="cp1252")
        configure_stdio((stdin, stdout))
        self.assertEqual(stdin.read(), "变分自编码器")
        stdout.write("✓ 变分自编码器\n")
        stdout.flush()
        self.assertEqual(raw_out.getvalue().decode("utf-8"), "✓ 变分自编码器" + os.linesep)

    def test_ignores_streams_without_reconfigure(self):
        stream = io.StringIO()
        configure_stdio((stream,))
        stream.write("ok ✓")
        self.assertEqual(stream.getvalue(), "ok ✓")


class TestBridgeErrors(unittest.TestCase):
    def test_unexpected_exception_returns_json_error(self):
        out = io.StringIO()
        request = json.dumps({
            "protocol": 1,
            "request_id": "unexpected-1",
            "method": "components.status",
        }) + "\n"
        with patch("sys.stdin", io.StringIO(request)), \
             patch("paperrader.interface.bridge.components.status", side_effect=TypeError("boom")), \
             redirect_stdout(out):
            self.assertEqual(bridge_main(), 1)
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "error")
        self.assertEqual(response["request_id"], "unexpected-1")
        self.assertIn("TypeError: boom", response["message"])


class TestComponentErrors(unittest.TestCase):
    def test_pip_timeout_becomes_runtime_error(self):
        with patch.object(components, "_ensure_pip"), \
             patch(
                 "paperrader.components.subprocess.run",
                 side_effect=subprocess.TimeoutExpired(["python"], 300),
             ):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                components._pip(["install", "pypdf>=5"])

    def test_pip_nonzero_becomes_runtime_error(self):
        completed = subprocess.CompletedProcess(
            ["python"], 1, stdout="", stderr="No matching distribution found for pypdf",
        )
        with patch.object(components, "_ensure_pip"), \
             patch("paperrader.components.subprocess.run", return_value=completed):
            with self.assertRaisesRegex(RuntimeError, "No matching distribution"):
                components._pip(["install", "pypdf>=5"])


class TestCliExitCodes(unittest.TestCase):
    def test_config_load_error_returns_2(self):
        out = io.StringIO()
        with patch("paperrader.interface.cli.Config.load", side_effect=ValueError("bad timeout")), \
             redirect_stdout(out):
            self.assertEqual(main(["library"]), 2)
        self.assertIn("Config error: bad timeout", out.getvalue())

    def test_component_failures_distinguish_runtime_and_input(self):
        args = _build_parser().parse_args(["components", "install", "pdf"])
        out = io.StringIO()
        with patch("paperrader.interface.cli.components.install", side_effect=RuntimeError("network down")), \
             redirect_stdout(out):
            self.assertEqual(_cmd_components(args, Config(library_dir=Path("."))), 1)
        self.assertIn("Install failed: network down", out.getvalue())

        with patch("paperrader.interface.cli.components.install", side_effect=ValueError("unknown component")), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(_cmd_components(args, Config(library_dir=Path("."))), 2)

    def test_search_value_error_returns_2_and_source_failure_returns_1(self):
        args = _build_parser().parse_args(["search", "query", "--sources", "arxiv"])
        with patch(
            "paperrader.interface.cli.run_research",
            new_callable=AsyncMock,
            side_effect=ValueError("source unavailable"),
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(asyncio.run(_cmd_search(args, Config(library_dir=Path(".")))), 2)
        with patch(
            "paperrader.interface.cli.run_research",
            new_callable=AsyncMock,
            side_effect=AllSourcesFailedError("all failed"),
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(asyncio.run(_cmd_search(args, Config(library_dir=Path(".")))), 1)

    def test_search_requested_obsidian_failure_returns_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp))
            args = _build_parser().parse_args(["search", "query", "--sources", "arxiv", "--obsidian"])
            summary = {
                "papers": [],
                "n_results": 0,
                "n_fetched": 0,
                "errors": {},
                "report_path": Path(tmp) / "report.md",
            }
            with patch(
                "paperrader.interface.cli.run_research",
                new_callable=AsyncMock,
                return_value=summary,
            ), redirect_stdout(io.StringIO()):
                self.assertEqual(asyncio.run(_cmd_search(args, config)), 2)

    def test_background_config_error_returns_2(self):
        args = _build_parser().parse_args(["background", "concept"])
        with patch(
            "paperrader.interface.cli.background",
            new_callable=AsyncMock,
            side_effect=ValueError("set PAPERRADER_MAILTO"),
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(asyncio.run(_cmd_background(args, Config(library_dir=Path(".")))), 2)

    def test_export_configuration_errors_return_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp))
            Store(config.ensure_library() / "library.db").upsert(Paper(source="x", title="A"))
            obsidian = _build_parser().parse_args(["obsidian", "export", "all"])
            with redirect_stdout(io.StringIO()):
                self.assertEqual(_cmd_obsidian_export(obsidian, config), 2)
            zotero = _build_parser().parse_args(["zotero", "export", "all"])
            with redirect_stdout(io.StringIO()):
                self.assertEqual(asyncio.run(_cmd_zotero_export(zotero, config)), 2)

    def test_track_defaults_fall_back_to_packaged_resources(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                config = Config(library_dir=Path(tmp) / "library")
                init_args = _build_parser().parse_args(["track", "init"])
                check_args = _build_parser().parse_args(["track", "check"])
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(_cmd_track_init(init_args, config), 0)
                    self.assertEqual(_cmd_track_check(check_args, config), 0)
                text = out.getvalue()
                self.assertIn("Seeded", text)
                self.assertIn("Sources:", text)
                self.assertIn("arxiv", text)
            finally:
                os.chdir(old)

    def test_track_config_prefers_cli_config_then_legacy_config(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                cli_config = Path(tmp) / "cli-config"
                legacy = Path(tmp) / "config"
                cli_config.mkdir()
                legacy.mkdir()
                (cli_config / "sources.toml").write_text("cli", encoding="utf-8")
                (legacy / "sources.toml").write_text("legacy", encoding="utf-8")

                with _resolve_track_config("sources.toml") as path:
                    self.assertEqual(path, Path("cli-config") / "sources.toml")

                (cli_config / "sources.toml").unlink()
                with _resolve_track_config("sources.toml") as path:
                    self.assertEqual(path, Path("config") / "sources.toml")

                (legacy / "sources.toml").unlink()
                with _resolve_track_config("sources.toml") as path:
                    self.assertIn("paperrader", Path(path).resolve().parts)
            finally:
                os.chdir(old)

    def test_missing_explicit_track_config_returns_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp))
            out = io.StringIO()
            with patch("paperrader.interface.cli.Config.load", return_value=config), redirect_stdout(out):
                code = main(["track", "--sources-file", str(Path(tmp) / "missing.toml"), "check"])
            self.assertEqual(code, 2)
            self.assertIn("Config error:", out.getvalue())

    def test_exit_codes_command_does_not_load_config(self):
        out = io.StringIO()
        with patch(
            "paperrader.interface.cli.Config.load",
            side_effect=AssertionError("exit-codes must not require a valid config"),
        ), redirect_stdout(out):
            self.assertEqual(main(["exit-codes"]), 0)
        text = out.getvalue()
        for expected in ("Exit status codes", "0", "1", "2", "130", "SIGINT", "HTTP status codes", "126, 127"):
            self.assertIn(expected, text)


def _returned_int_literals(source: str) -> set[int]:
    tree = ast.parse(source)
    values: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Return) and node.value is not None:
            for child in ast.walk(node.value):
                if isinstance(child, ast.Constant) and type(child.value) is int:
                    values.add(child.value)
    return values


class TestExitCodeContract(unittest.TestCase):
    def test_cli_and_bridge_do_not_reuse_http_or_reserved_shell_codes(self):
        root = Path(__file__).resolve().parent.parent
        cli_codes = _returned_int_literals(
            (root / "paperrader" / "interface" / "cli.py").read_text(encoding="utf-8")
        )
        bridge_codes = _returned_int_literals(
            (root / "paperrader" / "interface" / "bridge.py").read_text(encoding="utf-8")
        )
        documented = {code for code, _, _ in EXIT_CODES}
        self.assertEqual(documented, {0, 1, 2, 130})
        self.assertLessEqual(cli_codes, documented)
        self.assertLessEqual(bridge_codes, {0, 1})
        # HTTP status codes and shell-reserved/signal codes are not application statuses.
        reserved = {126, 127, 137, 143, 200, 400, 401, 403, 404, 409, 429, 500, 502, 503}
        self.assertFalse((cli_codes | bridge_codes) & reserved)


if __name__ == "__main__":
    unittest.main()
