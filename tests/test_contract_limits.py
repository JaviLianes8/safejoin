"""Name length, the base itself, odd archive members and races, pinned on every platform."""

from __future__ import annotations

import io
import os
import stat
import sys
import tarfile
import threading
from pathlib import Path
from typing import Any

import pytest
from conftest import can_symlink, make_junction

from safejoin import (
    InvalidPartError,
    TraversalError,
    check_part,
    link_target_parts,
    member_parts,
    safe_join,
    safe_link_target,
    safe_member_path,
    safe_open,
)
from safejoin._scan import scan_archive

_LONG = "a" * 300


@pytest.mark.parametrize("parts", [("x", _LONG, "y"), (_LONG,), ("x", "y", _LONG)])
def test_an_over_long_name_is_an_invalid_part_wherever_it_is(
    tmp_path: Path, parts: tuple[str, ...]
) -> None:
    for kwargs in ({}, {"resolve": False}, {"symlinks": "deny"}):
        with pytest.raises(InvalidPartError, match="longer than") as info:
            safe_join(tmp_path, *parts, **kwargs)
        assert info.value.part == _LONG
    with pytest.raises(InvalidPartError, match="longer than"):
        safe_member_path(tmp_path, "/".join(parts))
    with pytest.raises(InvalidPartError, match="longer than"):
        link_target_parts("m", "/".join(parts))
    with pytest.raises(InvalidPartError, match="longer than"):
        safe_open(tmp_path, *parts, mode="w")
    assert os.listdir(tmp_path) == []


def test_the_name_limit_is_the_one_the_os_enforces(tmp_path: Path) -> None:
    wide = "\U0001f600" if sys.platform == "win32" else "é"
    longest = wide * (127 if sys.platform == "win32" else 255 // 2)
    for fits in ("a" * 255, longest):
        safe_join(tmp_path, fits).write_bytes(b"")
    for over in ("a" * 256, longest + wide):
        with pytest.raises(InvalidPartError, match="longer than"):
            check_part(over)
        with pytest.raises(OSError):
            (tmp_path / over).write_bytes(b"")


def test_a_member_that_lands_on_the_base_itself_is_refused(tmp_path: Path) -> None:
    base = tmp_path / "base"
    (base / "sub").mkdir(parents=True)
    if can_symlink(tmp_path):
        os.symlink(".", base / "d", target_is_directory=True)
    elif not make_junction(base, base / "d"):
        pytest.skip("no way to link a directory to itself here")
    with pytest.raises(TraversalError, match="base itself"):
        safe_member_path(base, "d")
    with pytest.raises(TraversalError, match="base itself"):
        safe_link_target(base, "d", "sub")
    assert safe_member_path(base, "d/x") == base.resolve() / "x"
    assert safe_member_path(base, "d", resolve=False) == Path(os.path.abspath(base / "d"))


def test_a_long_type_name_is_cut_in_messages() -> None:
    oddity = type("T" * 500, (), {})()
    for call in (
        lambda: member_parts(oddity),
        lambda: safe_join(".", oddity),
        lambda: check_part(oddity),
        lambda: safe_join(oddity, "x"),
    ):
        with pytest.raises(TypeError) as info:
            call()
        assert len(str(info.value)) < 150 and "..." in str(info.value)


def test_a_handle_that_is_not_a_regular_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    real = os.fstat

    def as_device(fd: int) -> os.stat_result:
        info = real(fd)
        if not stat.S_ISREG(info.st_mode):
            return info
        return os.stat_result((stat.S_IFCHR | 0o666, *tuple(info)[1:]))

    # As if a device were swapped in between the checks and the open.
    monkeypatch.setattr(os, "fstat", as_device)
    for mode in ("r", "a"):
        with pytest.raises(InvalidPartError, match="not a regular file"):
            safe_open(tmp_path, "f.txt", mode=mode)


def _tar(path: Path, *members: tarfile.TarInfo) -> Path:
    with tarfile.open(path, "w") as archive:
        for info in members:
            archive.addfile(info, io.BytesIO(b"") if info.isfile() else None)
    return path


def _member(name: str, kind: bytes, link: str = "") -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type, info.linkname = kind, link
    return info


def test_names_equal_only_after_folding_twice_are_one_chain(tmp_path: Path) -> None:
    # NFKC, casefold, NFKC again: U+03AA U+0301 and U+0390 both end as U+0390.
    link = _member("Ϊ́", tarfile.SYMTYPE, "sub")
    archive = _tar(tmp_path / "t.tar", link, _member("ΐ/x", tarfile.REGTYPE))
    count, problems = scan_archive(archive)
    assert count == 2
    assert any("earlier symlink" in line for line in problems), problems


@pytest.mark.parametrize("kind", [tarfile.BLKTYPE, tarfile.CHRTYPE, tarfile.FIFOTYPE])
def test_every_device_or_fifo_member_is_reported(tmp_path: Path, kind: bytes) -> None:
    archive = _tar(tmp_path / "d.tar", _member("dev", kind), _member("ok", tarfile.REGTYPE))
    assert scan_archive(archive) == (2, ["'dev': device or FIFO member"])


def test_a_fifo_swapped_in_after_the_stat_does_not_block_the_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if sys.platform == "win32":
        pytest.skip("POSIX FIFO")
    fifo, regular = tmp_path / "a.tar", tmp_path / "r"
    os.mkfifo(fifo)
    regular.write_bytes(b"")
    real = os.stat

    def swapped(path: str, *args: Any, **kwargs: Any) -> os.stat_result:
        if os.fspath(path) == str(fifo):
            return real(regular)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", swapped)
    errors: list[str] = []

    def scan() -> None:
        try:
            scan_archive(str(fifo))
        except ValueError as exc:
            errors.append(str(exc))

    thread = threading.Thread(target=scan, daemon=True)
    thread.start()
    thread.join(5)
    blocked = thread.is_alive()
    if blocked:  # let the blocked open finish so the thread ends
        os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
        thread.join(5)
    assert not blocked
    assert errors and "not a regular file" in errors[0]
