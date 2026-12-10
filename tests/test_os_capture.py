"""Ground truth from the real operating system, recorded by scripts/capture_os_names.py.

Each row says where Windows 11 (NTFS) or Linux (WSL2 Ubuntu, tmpfs) really put a file
created by a naive ``os.path.join(inner, payload)``: the normalised path the OS chose,
whether it named a device, and every file that then existed. Two promises are held to
it: whatever ``safe_join`` accepts is exactly where the OS stores it, inside the base;
and every payload the OS stored under another name, outside the base, or as a device
is refused.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path, PurePosixPath

import pytest

from safejoin import UnsafePathError, check_part, safe_join

_FOLDER = Path(__file__).resolve().parent / "fixtures" / "os-capture"
_HOST = "windows" if sys.platform == "win32" else "linux"


def _rows(name: str) -> list[dict[str, object]]:
    data = json.loads((_FOLDER / f"{name}.json").read_text(encoding="utf-8"))
    rows: list[dict[str, object]] = data["rows"]
    return rows


def _misplaced(row: dict[str, object]) -> bool:
    """The OS put the file somewhere other than the inner folder, under another name."""
    normalised = row["normalised"]
    if row["device"] or (normalised is None and "\x00" not in str(row["payload"])):
        return True
    files = row.get("files") or []
    if normalised is not None and not str(normalised).startswith("inner"):
        return True
    return bool(files) and files != [normalised]


def _aliased(row: dict[str, object]) -> bool:
    """The stored name is not the name as written: a stripped dot, space or stream."""
    files = row.get("files") or []
    payload = str(row["payload"]).replace("\\", "/")
    return bool(files) and files != [str(PurePosixPath("inner", payload))]


def test_both_captures_are_present_and_real() -> None:
    for name, system in [("windows", "Windows-11"), ("linux", "Linux")]:
        data = json.loads((_FOLDER / f"{name}.json").read_text(encoding="utf-8"))
        assert data["system"].startswith(system)
        assert len(data["rows"]) > 100


@pytest.mark.parametrize("rules", [None, True])
def test_accepted_payloads_land_exactly_where_the_os_put_them(rules: bool | None) -> None:
    base = Path.cwd() / "capture-root" / "inner"
    accepted = 0
    for row in _rows(_HOST):
        payload = str(row["payload"])
        try:
            result = safe_join(base, payload, resolve=False, windows_rules=rules)
        except UnsafePathError:
            continue
        accepted += 1
        where = result.relative_to(base.parent).as_posix()
        assert where == row["normalised"], payload
        assert not _misplaced(row), payload
        if where != "inner":
            assert row["files"] == [where] or row["error"], payload
    assert accepted > 20


def test_every_payload_the_os_misplaced_is_refused() -> None:
    base = Path.cwd() / "capture-root" / "inner"
    refused = 0
    for row in _rows(_HOST):
        if not _misplaced(row):
            continue
        with pytest.raises(UnsafePathError):
            safe_join(base, str(row["payload"]), resolve=False)
        refused += 1
    assert refused > 10


def test_windows_rules_refuse_every_name_windows_aliased_on_any_platform() -> None:
    # Runs on Linux too: this is the promise of windows_rules=True for files that
    # may later be copied to Windows.
    refused = 0
    for row in _rows("windows"):
        if row["device"] or (_aliased(row) and not _misplaced_by_path_syntax(row)):
            with pytest.raises(UnsafePathError):
                check_part(str(row["payload"]), windows_rules=True)
            refused += 1
    assert refused > 15


def _misplaced_by_path_syntax(row: dict[str, object]) -> bool:
    """``..``, ``.`` and doubled separators move a file by design; ``safe_join`` judges them."""
    pieces = str(row["payload"]).replace("\\", "/").split("/")
    return any(piece in ("", ".", "..") for piece in pieces)
