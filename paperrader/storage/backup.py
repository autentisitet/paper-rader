# SPDX-License-Identifier: GPL-3.0-or-later
"""Verified, staged library backups for cooperating local clients."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path, PurePosixPath

DATABASES = ("library.db", "track.db")
MANIFEST = "manifest.json"
GATE = ".backup-gate.sqlite3"
DIRTY = ".write-in-progress"


class BackupError(OSError):
    """A backup could not safely be completed."""


@contextmanager
def library_access(root: Path, *, writer: bool = False, backup: bool = False) -> Iterator[None]:
    """Serialize supported CLI/desktop operations; retain an interrupted-write marker."""
    if backup and not root.is_dir():
        raise BackupError("Library does not exist")
    root.mkdir(parents=True, exist_ok=True)
    gate_path = root / GATE
    marker = root / DIRTY
    if _is_link(gate_path) or _is_link(marker):
        raise BackupError("Unsafe library coordination path")
    with closing(sqlite3.connect(gate_path, timeout=1)) as gate:
        try:
            gate.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise BackupError("Library is busy; retry when the other operation finishes") from exc
            raise
        owns_marker = False
        try:
            if backup and marker.exists():
                raise BackupError("Previous write may be incomplete; inspect and recover the library first")
            if writer and not marker.exists():
                with marker.open("xb") as stream:
                    stream.write(b"Library write in progress. Inspect before clearing this marker.\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                owns_marker = True
            yield
            if owns_marker:
                marker.unlink()
        finally:
            gate.rollback()


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _relative(name: str) -> PurePosixPath:
    if not isinstance(name, str):
        raise BackupError("Invalid manifest path")
    path = PurePosixPath(name)
    if path.as_posix() != name or path.is_absolute() or not path.parts:
        raise BackupError(f"Invalid bundle path: {name!r}")
    for part in path.parts:
        if (part in (".", "..") or part[-1:] in (".", " ")
                or any(c in '<>:"\\|?*' or ord(c) < 32 for c in part)
                or PurePosixPath(part).name.split(".")[0].upper() in
                {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)),
                 *(f"LPT{i}" for i in range(10))}):
            raise BackupError(f"Unsafe bundle path: {name!r}")
    if name not in DATABASES and not (len(path.parts) >= 2 and path.parts[0] == "pdfs"):
        raise BackupError(f"Unexpected bundle path: {name!r}")
    return path


def _is_link(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _file(root: Path, name: str) -> Path:
    path = root
    for part in _relative(name).parts:
        path = path / part
        if _is_link(path):
            raise BackupError(f"Linked bundle path: {name!r}")
    if not path.is_file():
        raise BackupError(f"Missing file: {name!r}")
    return path


def _integrity(db: sqlite3.Connection) -> None:
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise BackupError("SQLite integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise BackupError("SQLite foreign key check failed")


def _snapshot(source: Path, target: Path) -> None:
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
            _integrity(dst)


def _paths(db: sqlite3.Connection) -> list[tuple]:
    return db.execute("SELECT key, pdf_path, text_path FROM papers").fetchall()


def _asset_name(root: Path, value: str) -> str:
    # Upstream stores relative paths relative to the process working directory.
    # Refuse ambiguous/stale paths rather than guessing their original location.
    path = Path(os.path.abspath(value))
    try:
        name = path.relative_to(root).as_posix()
    except ValueError as exc:
        raise BackupError(f"Asset is outside the configured library: {value!r}") from exc
    if name in DATABASES:
        raise BackupError("A paper asset cannot be a database")
    _file(root, name)
    return name


def _destination(source: Path, destination: Path) -> Path:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Destination already exists: {destination}")
    destination = destination.parent.resolve(strict=True) / destination.name
    if destination.is_relative_to(source) or source.is_relative_to(destination):
        raise BackupError("Destination must be outside the source tree")
    return destination


@contextmanager
def _stage(destination: Path) -> Iterator[Path]:
    # Same-filesystem publication. Parent must be controlled by the caller; external
    # concurrent creation of an empty destination directory is not portable to lock out.
    with tempfile.TemporaryDirectory(prefix=".rader-stage-", dir=destination.parent) as temp:
        stage = Path(temp) / "payload"
        stage.mkdir()
        yield stage
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"Destination already exists: {destination}")
        stage.rename(destination)


def _copy(source: Path, target: Path) -> str:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise BackupError("Case-insensitive or reserved destination collision")
    shutil.copyfile(source, target)
    checksum = _digest(target)
    if _digest(source) != checksum:
        raise BackupError(f"File changed during copying: {source.name}")
    return checksum


def backup_library(source: Path, destination: Path) -> Path:
    """Create a portable backup bundle; never write to the source data files."""
    source = source.resolve(strict=True)
    destination = _destination(source, destination)
    with library_access(source, backup=True), _stage(destination) as stage:
        files: dict[str, str] = {}
        for name in DATABASES:
            original = source / name
            if original.exists() or original.is_symlink():
                _snapshot(_file(source, name), stage / name)
                files[name] = ""
        if not files:
            raise BackupError("No library databases found")
        if "library.db" in files:
            with closing(sqlite3.connect(stage / "library.db")) as db:
                with db:
                    for key, *values in _paths(db):
                        names = []
                        for value in values:
                            if value is None:
                                names.append(None)
                                continue
                            name = _asset_name(source, value)
                            if name not in files:
                                files[name] = _copy(_file(source, name), stage / name)
                            names.append(name)
                        db.execute("UPDATE papers SET pdf_path=?, text_path=? WHERE key=?", (*names, key))
                _integrity(db)
        for name in DATABASES:
            if name in files:
                files[name] = _digest(stage / name)
        (stage / MANIFEST).write_text(json.dumps({"version": 1, "files": files}, indent=2), encoding="utf-8")
        _verify(stage)
    return destination


def _verify(root: Path) -> dict[str, str]:
    manifest = root / MANIFEST
    if _is_link(manifest) or not manifest.is_file():
        raise BackupError("Missing or unsafe backup manifest")
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise BackupError("Invalid backup manifest") from exc
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("files"), dict):
        raise BackupError("Unsupported backup manifest")
    files = data["files"]
    if not any(name in files for name in DATABASES):
        raise BackupError("Backup contains no database")
    if len({name.casefold() for name in files}) != len(files):
        raise BackupError("Case-insensitive path collision")
    for name, checksum in files.items():
        if not isinstance(checksum, str) or _digest(_file(root, name)) != checksum:
            raise BackupError(f"Backup checksum mismatch: {name!r}")
    referenced = set()
    for name in DATABASES:
        if name not in files:
            continue
        # Immutable prevents journal creation and use of unmanifested sidecars.
        with closing(sqlite3.connect((root / name).as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            _integrity(db)
            if name == "library.db":
                for _, *values in _paths(db):
                    for value in values:
                        if value is not None:
                            _relative(value)
                            if value in DATABASES or value not in files:
                                raise BackupError("Missing or invalid referenced asset in manifest")
                            referenced.add(value)
    if set(files) - set(DATABASES) != referenced:
        raise BackupError("Unexpected unreferenced assets in manifest")
    return files


def restore_library(source: Path, destination: Path) -> Path:
    """Restore a verified bundle to a new library, rebasing asset paths."""
    source = source.resolve(strict=True)
    destination = _destination(source, destination)
    files = _verify(source)
    with _stage(destination) as stage:
        for name, checksum in files.items():
            if _copy(_file(source, name), stage / name) != checksum:
                raise BackupError("Bundle changed during restoration")
        if "library.db" in files:
            with closing(sqlite3.connect(stage / "library.db")) as db:
                with db:
                    for key, *values in _paths(db):
                        paths = [str(destination.joinpath(*_relative(v).parts)) if v is not None else None
                                 for v in values]
                        db.execute("UPDATE papers SET pdf_path=?, text_path=? WHERE key=?", (*paths, key))
                _integrity(db)
    return destination
