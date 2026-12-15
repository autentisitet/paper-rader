#!/usr/bin/env python3
# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Verify an installed paperrader distribution (wheel or bundled sidecar).

This script uses only the standard library and never imports paperrader itself.
It launches the selected interpreter from a temporary directory outside the
checkout so repository source files cannot shadow the installed package.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_TIMEOUT = 360
TRACEBACK = "Traceback (most recent call last)"


def _find_script(bin_dir: Path, name: str) -> Path | None:
    for candidate in (bin_dir / name, bin_dir / f"{name}.exe", bin_dir / f"{name}.cmd", bin_dir / f"{name}.bat"):
        if candidate.is_file():
            return candidate
    return None


def _script_command(script: Path) -> list[str]:
    if script.suffix.lower() in (".cmd", ".bat"):
        return [os.environ.get("COMSPEC", "cmd.exe"), "/c", str(script)]
    return [str(script)]


def _last_json(text: str) -> dict | None:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    try:
        value = json.loads(lines[-1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


class Verifier:
    def __init__(self, python: str, workdir: Path) -> None:
        self.python = python
        self.workdir = workdir
        self.failures: list[str] = []
        self.env = self._clean_env()

    def _clean_env(self) -> dict[str, str]:
        env = dict(os.environ)
        for key in list(env):
            if key.startswith("PAPERRADER_") or key in (
                "PYTHONPATH",
                "PYTHONHOME",
                "PYTHONIOENCODING",
                "PYTHONUTF8",
            ):
                env.pop(key, None)
        env["PAPERRADER_LIBRARY"] = str(self.workdir / "library")
        return env

    def run(
        self,
        args: list[str],
        *,
        input_text: str | None = None,
        extra_env: dict[str, str] | None = None,
        executable: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.env)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [executable or self.python, *args],
            cwd=self.workdir,
            env=env,
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DEFAULT_TIMEOUT,
        )

    def run_cmd(
        self,
        command: list[str],
        *,
        input_text: str | None = None,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = dict(self.env)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            command,
            cwd=self.workdir,
            env=env,
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DEFAULT_TIMEOUT,
        )

    def check(self, condition: bool, label: str, detail: str = "") -> bool:
        if condition:
            print(f"ok   {label}")
            return True
        self.failures.append(label)
        print(f"FAIL {label}" + (f": {detail}" if detail else ""))
        return False

    def check_result(
        self,
        result: subprocess.CompletedProcess[str],
        *,
        rc: int,
        label: str,
        out_contains: tuple[str, ...] = (),
        no_traceback: bool = True,
    ) -> bool:
        missing = [needle for needle in out_contains if needle not in result.stdout]
        combined = f"{result.stdout}\n{result.stderr}"
        ok = result.returncode == rc and not missing
        if no_traceback and TRACEBACK in combined:
            ok = False
        detail = (
            f"expected rc={rc}, got rc={result.returncode}, missing={missing}, "
            f"stdout={ascii(result.stdout[:300])}, stderr={ascii(result.stderr[:300])}"
        )
        return self.check(ok, label, detail)

    def verify_common(
        self,
        *,
        expect_prefix: Path | None,
        expect_python_home: Path | None,
        bin_dir: Path | None,
        launcher: Path | None,
    ) -> None:
        imported = self.run(["-c", "import paperrader; print(paperrader.__version__)"])
        version = imported.stdout.strip() if imported.returncode == 0 else ""
        self.check(
            imported.returncode == 0 and bool(version),
            "import paperrader",
            imported.stderr[:300],
        )

        self.check_result(
            self.run(["-m", "paperrader", "--version"]),
            rc=0,
            label="python -m paperrader --version",
            out_contains=(f"paperrader {version}",) if version else (),
        )
        self.check_result(
            self.run(["-m", "paperrader", "exit-codes"]),
            rc=0,
            label="exit-codes documentation command",
            out_contains=("Exit status codes", "130", "HTTP status codes"),
        )

        if expect_prefix is not None:
            root = expect_prefix.resolve()
            probe = self.run([
                "-c",
                "import pathlib, paperrader; print(pathlib.Path(paperrader.__file__).resolve())",
            ])
            actual_text = probe.stdout.strip()
            actual = Path(actual_text).resolve() if actual_text else None
            inside = (
                probe.returncode == 0
                and actual is not None
                and actual.is_relative_to(root)
            )
            self.check(
                inside,
                "installed package is not shadowed by the checkout",
                f"expected under {ascii(str(root))}, got {ascii(actual_text)}",
            )

        if expect_python_home is not None:
            root = expect_python_home.resolve()
            probe = self.run(["-c", "import sys; print(sys.base_prefix)"])
            actual_text = probe.stdout.strip()
            actual = Path(actual_text).resolve() if actual_text else None
            inside = (
                probe.returncode == 0
                and actual is not None
                and actual.is_relative_to(root)
            )
            self.check(
                inside,
                "bundled Python runtime moved with the sidecar",
                f"expected under {ascii(str(root))}, got {ascii(actual_text)}",
            )

        if bin_dir is not None:
            for name in ("paperrader", "rader"):
                script = _find_script(bin_dir, name)
                self.check(script is not None, f"{name} console script exists", str(bin_dir))
                if script is not None:
                    result = self.run_cmd([*_script_command(script), "--version"])
                    self.check_result(
                        result,
                        rc=0,
                        label=f"{name} console script --version",
                        out_contains=(f"{name} {version}",) if version else (),
                    )

        self.check_result(
            self.run(["-m", "paperrader", "library"]),
            rc=0,
            label="library on an empty store",
            out_contains=("Library is empty.",),
        )
        self.check_result(
            self.run(["-m", "paperrader", "show", "does-not-exist"]),
            rc=1,
            label="show missing id exits 1",
            out_contains=("No paper with id",),
        )
        self.check_result(
            self.run(["-m", "paperrader", "search", "x", "--sources", "not-a-source"]),
            rc=2,
            label="invalid argument exits 2",
        )
        self.check_result(
            self.run(["-m", "paperrader", "not-a-command"]),
            rc=2,
            label="unknown command exits 2",
        )
        self.check_result(
            self.run(["-m", "paperrader", "components", "install", "not-a-component"]),
            rc=2,
            label="unknown component exits 2",
        )
        self.check_result(
            self.run(
                ["-m", "paperrader", "library"],
                extra_env={"PAPERRADER_TIMEOUT": "not-a-number"},
            ),
            rc=2,
            label="invalid config exits 2",
            out_contains=("Config error:",),
        )

        self.check_result(
            self.run(["-m", "paperrader", "track", "init"]),
            rc=0,
            label="track init uses bundled example topics",
            out_contains=("Seeded",),
        )
        self.check_result(
            self.run(["-m", "paperrader", "track", "check"]),
            rc=0,
            label="track check uses bundled sources.toml",
            out_contains=("Sources:", "arxiv"),
        )
        tree = self.run(
            ["-m", "paperrader", "track", "topic", "tree"],
            extra_env={"PYTHONIOENCODING": "cp1252"},
        )
        self.check_result(
            tree,
            rc=0,
            label="CLI output is UTF-8 even under a cp1252 pipe",
            out_contains=("✓",),
        )
        self.check_result(
            self.run(["-m", "paperrader", "track", "--sources-file", "missing.toml", "check"]),
            rc=2,
            label="missing explicit config exits 2",
            out_contains=("Config error:",),
        )

        catalog = json.dumps({
            "protocol": 1,
            "request_id": "烟雾-test",
            "method": "catalog.list",
            "params": {},
        }, ensure_ascii=False) + "\n"
        bridge = self.run(["-m", "paperrader.interface.bridge"], input_text=catalog)
        parsed = _last_json(bridge.stdout)
        self.check(
            bridge.returncode == 0
            and parsed is not None
            and parsed.get("type") == "response"
            and parsed.get("request_id") == "烟雾-test"
            and TRACEBACK not in f"{bridge.stdout}\n{bridge.stderr}",
            "bridge catalog.list preserves UTF-8 request IDs",
            f"rc={bridge.returncode}, stdout={ascii(bridge.stdout[:300])}, "
            f"stderr={ascii(bridge.stderr[:300])}",
        )

        cp1252_bridge = self.run(
            ["-m", "paperrader.interface.bridge"],
            input_text=catalog,
            extra_env={"PYTHONIOENCODING": "cp1252"},
        )
        parsed = _last_json(cp1252_bridge.stdout)
        self.check(
            cp1252_bridge.returncode == 0
            and parsed is not None
            and parsed.get("request_id") == "烟雾-test"
            and TRACEBACK not in f"{cp1252_bridge.stdout}\n{cp1252_bridge.stderr}",
            "bridge stdio is UTF-8 even under a cp1252 pipe",
            f"rc={cp1252_bridge.returncode}, stdout={ascii(cp1252_bridge.stdout[:300])}",
        )

        bad_request = json.dumps({
            "protocol": 2,
            "request_id": "bad-1",
            "method": "catalog.list",
        }) + "\n"
        bad = self.run(["-m", "paperrader.interface.bridge"], input_text=bad_request)
        parsed = _last_json(bad.stdout)
        self.check(
            bad.returncode == 1
            and parsed is not None
            and parsed.get("type") == "error"
            and parsed.get("request_id") == "bad-1"
            and TRACEBACK not in f"{bad.stdout}\n{bad.stderr}",
            "bridge protocol error returns JSON and exit 1",
            f"rc={bad.returncode}, stdout={ascii(bad.stdout[:300])}, stderr={ascii(bad.stderr[:300])}",
        )

        status_request = json.dumps({
            "protocol": 1,
            "request_id": "components-status",
            "method": "components.status",
            "params": {},
        }) + "\n"
        status_bridge = self.run(["-m", "paperrader.interface.bridge"], input_text=status_request)
        parsed = _last_json(status_bridge.stdout)
        self.check(
            status_bridge.returncode == 0
            and parsed is not None
            and parsed.get("type") == "response"
            and any(item.get("id") == "pdf" for item in parsed.get("result", [])),
            "bridge components.status lists pdf",
            f"rc={status_bridge.returncode}, stdout={ascii(status_bridge.stdout[:300])}",
        )

        if launcher is not None:
            if not launcher.is_file():
                self.check(False, "sidecar launcher exists", str(launcher))
            else:
                launcher_request = json.dumps({
                    "protocol": 1,
                    "request_id": "launcher-1",
                    "method": "catalog.list",
                    "params": {},
                }) + "\n"
                result = self.run_cmd([*_script_command(launcher)], input_text=launcher_request)
                parsed = _last_json(result.stdout)
                self.check(
                    result.returncode == 0
                    and parsed is not None
                    and parsed.get("type") == "response"
                    and parsed.get("request_id") == "launcher-1",
                    "sidecar launcher speaks JSON-lines",
                    f"rc={result.returncode}, stdout={ascii(result.stdout[:300])}, "
                    f"stderr={ascii(result.stderr[:300])}",
                )

    def verify_components(self) -> None:
        self.check_result(
            self.run(["-m", "paperrader", "components", "status"]),
            rc=0,
            label="components status before install",
            out_contains=("pdf", "installable"),
        )
        self.check_result(
            self.run(["-m", "paperrader", "components", "install", "pdf"]),
            rc=0,
            label="components install pdf",
            out_contains=("Installed pdf v",),
        )
        self.check_result(
            self.run(["-m", "paperrader", "components", "status"]),
            rc=0,
            label="components status after install",
            out_contains=("installed v",),
        )
        self.check_result(
            self.run(["-m", "paperrader", "components", "uninstall", "pdf"]),
            rc=0,
            label="components uninstall pdf",
            out_contains=("Uninstalled pdf",),
        )
        after = self.run(["-m", "paperrader", "components", "status"])
        self.check(
            after.returncode == 0
            and "installable" in after.stdout
            and "installed v" not in after.stdout,
            "components status after uninstall",
            f"rc={after.returncode}, stdout={ascii(after.stdout[:300])}, "
            f"stderr={ascii(after.stderr[:300])}",
        )

    def verify_uninstall(self, bin_dir: Path | None) -> None:
        self.check_result(
            self.run([
                "-m", "pip", "uninstall", "-y",
                "--disable-pip-version-check", "--no-input", "paperrader",
            ]),
            rc=0,
            label="pip uninstall paperrader",
        )
        missing = self.run(["-c", "import paperrader"])
        self.check(
            missing.returncode != 0,
            "paperrader is not importable after uninstall",
            f"rc={missing.returncode}, stderr={ascii(missing.stderr[:300])}",
        )
        module = self.run(["-m", "paperrader", "--version"])
        self.check(
            module.returncode != 0,
            "python -m paperrader fails after uninstall",
            f"rc={module.returncode}",
        )
        shown = self.run([
            "-m", "pip", "show", "--disable-pip-version-check", "paperrader",
        ])
        self.check(
            shown.returncode != 0,
            "pip show reports paperrader removed",
            f"rc={shown.returncode}, stdout={ascii(shown.stdout[:200])}",
        )
        if bin_dir is not None:
            for name in ("paperrader", "rader"):
                self.check(
                    _find_script(bin_dir, name) is None,
                    f"{name} console script removed",
                    str(bin_dir),
                )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable, help="interpreter with paperrader installed")
    parser.add_argument("--bin-dir", type=Path, default=None, help="console-script directory to check")
    parser.add_argument("--expect-prefix", type=Path, default=None, help="installed package must live below this path")
    parser.add_argument(
        "--expect-python-home",
        type=Path,
        default=None,
        help="sys.base_prefix must live below this path (bundled sidecar)",
    )
    parser.add_argument("--launcher", type=Path, default=None, help="sidecar launcher script to smoke-test")
    parser.add_argument("--check-components", action="store_true", help="install and uninstall the pdf component")
    parser.add_argument("--uninstall", action="store_true", help="uninstall the distribution and verify cleanup")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="paperrader-verify-") as tmp:
        verifier = Verifier(args.python, Path(tmp))
        verifier.verify_common(
            expect_prefix=args.expect_prefix,
            expect_python_home=args.expect_python_home,
            bin_dir=args.bin_dir,
            launcher=args.launcher,
        )
        if args.check_components:
            verifier.verify_components()
        if args.uninstall:
            verifier.verify_uninstall(args.bin_dir)

    print()
    if verifier.failures:
        print(f"{len(verifier.failures)} check(s) failed:")
        for failure in verifier.failures:
            print(f"  - {failure}")
        return 1
    print("All installed-distribution checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
