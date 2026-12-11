"""Windows: every link lands where the OS takes it, on substituted, mapped and other drives."""

from __future__ import annotations

import ctypes
import ntpath
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from conftest import can_symlink, drive_for, pipe_server

from safejoin import (
    SymlinkError,
    TraversalError,
    UnsafePathError,
    is_within,
    safe_join,
    safe_link_target,
    safe_member_path,
    safe_open,
)

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows drives and volumes")
BACK = chr(92)


def _refused_everywhere(base: str, *parts: str) -> None:
    assert is_within(base, BACK.join((base, *parts))) is False
    with pytest.raises(TraversalError):
        safe_join(base, *parts)
    with pytest.raises(TraversalError):
        safe_link_target(base, "m", "/".join(parts))
    with pytest.raises(TraversalError):
        safe_member_path(base, "/".join(parts))


def test_a_rooted_target_starts_at_the_root_of_the_real_volume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    rel, out = str(tmp_path)[2:], tmp_path / "out"
    out.mkdir()
    (tmp_path / "vol").mkdir()
    with drive_for(str(tmp_path / "vol")) as drive:
        base = drive + rel + BACK + "out"
        Path(base).mkdir(parents=True)
        os.symlink(rel + BACK + "out" + BACK + "x.txt", base + BACK + "r")
        with monkeypatch.context() as patch:
            patch.chdir(drive + BACK)
            _refused_everywhere(base, "r")
        with open(base + BACK + "r", "w") as handle:
            handle.write("Windows went to the volume root, not to the drive root")
        assert (out / "x.txt").is_file()
        assert not (Path(base) / "x.txt").exists()


def _fixed_drives(exclude: str) -> Iterator[str]:
    for letter in "CDEFGHIJ":
        drive = letter + ":"
        if drive != exclude.upper() and ctypes.windll.kernel32.GetDriveTypeW(drive + BACK) == 3:
            yield drive


@contextmanager
def _two_drives(tmp_path: Path) -> Iterator[tuple[Path, Path]]:
    tag, made = "sj-" + uuid.uuid4().hex[:8], []
    try:
        for drive in (tmp_path.drive.upper(), *_fixed_drives(tmp_path.drive)):
            try:
                (Path(drive + BACK) / tag).mkdir()
            except OSError:
                continue
            made.append(Path(drive + BACK) / tag)
            if len(made) == 2:
                break
        if len(made) < 2:
            pytest.skip("needs two local drives with a writable root")
        yield made[0], made[1]
    finally:
        for top in made:
            for path in sorted(top.rglob("*"), key=lambda item: -len(item.parts)):
                path.unlink() if path.is_symlink() or path.is_file() else path.rmdir()
            top.rmdir()


def test_a_rooted_target_on_another_drive_is_read_on_that_drive(tmp_path: Path) -> None:
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    with _two_drives(tmp_path) as (here, there):
        base, evil = here / "b", there / "evil"
        base.mkdir()
        evil.mkdir()
        os.symlink(evil, base / "l", target_is_directory=True)
        rooted = BACK + here.name + BACK + "b" + BACK
        os.symlink(rooted + "x.txt", evil / "r")
        _refused_everywhere(str(base), "l", "r")
        pipe = BACK * 2 + "." + BACK + "pipe" + BACK + "safejoin-" + uuid.uuid4().hex
        (there / "b").mkdir()
        os.symlink(pipe, there / "b" / "x")
        os.symlink(rooted + "x", evil / "p")
        with pipe_server(pipe) as count:
            assert is_within(base, base / "l" / "p") is False
            for call in (
                lambda: safe_join(base, "l", "p"),
                lambda: safe_link_target(base, "m", "l/p"),
                lambda: safe_member_path(base, "l/p"),
                lambda: safe_open(base, "l", "p", mode="rb"),
            ):
                with pytest.raises(UnsafePathError):
                    call()
            assert count[0] == 0


def test_a_drive_root_spelled_by_subst_is_the_base(tmp_path: Path) -> None:
    base = tmp_path / "vol"
    (base / "sub").mkdir(parents=True)
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    with drive_for(str(base)) as drive:
        os.symlink(drive + BACK + "sub", base / "l", target_is_directory=True)
        inside = base.resolve() / "sub" / "f.txt"
        assert safe_join(base, "l", "f.txt") == inside
        assert safe_link_target(base, "m", "l/f.txt") == inside
        assert is_within(base, base / "l" / "f.txt") is True


def test_a_base_on_a_mapped_share_follows_links_relative_to_it(tmp_path: Path) -> None:
    base = tmp_path / "base"
    (base / "sub").mkdir(parents=True)
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    os.symlink("sub", base / "s", target_is_directory=True)
    share = BACK * 2 + "localhost" + BACK + tmp_path.drive[0] + "$" + str(base)[2:]
    if not os.path.isdir(share):
        pytest.skip("no administrative share on this machine")
    with drive_for(share, network=True) as drive:
        root = drive + BACK
        assert safe_join(root, "s", "f.txt").name == "f.txt"
        assert safe_link_target(root, "m", "s/f.txt").parent.name == "sub"
        assert is_within(root, root + "s" + BACK + "f.txt") is True


def test_an_extended_base_collapses_its_own_dots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Some Windows builds hand extended paths back from GetFullPathName untouched.
    real = ntpath._getfullpathname  # type: ignore[attr-defined]
    keep = BACK * 2 + "?" + BACK
    monkeypatch.setattr(
        ntpath, "_getfullpathname", lambda p: p if str(p).startswith(keep) else real(p)
    )
    base = keep + str(tmp_path / "base")
    Path(base).mkdir()
    for got in (safe_join(base, "d", "..", "f.txt"), safe_link_target(base, "d/m", "../f.txt")):
        assert ".." not in Path(got).parts and Path(got).name == "f.txt"
    assert is_within(base, base + BACK + "d" + BACK + ".." + BACK + "f.txt") is True


def test_a_resolution_without_a_drive_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Python 3.10 resolves a dangling link to a rooted target without its drive.
    monkeypatch.setattr("safejoin._paths._resolve", lambda path: Path(BACK + "x"))
    with pytest.raises(SymlinkError, match="full path"):
        safe_join(tmp_path, "a")
    assert is_within(tmp_path, tmp_path / "a") is False
