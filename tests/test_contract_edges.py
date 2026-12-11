"""Edge contracts added for mutations of the author round that the suite did not catch."""

from __future__ import annotations

import os
import stat
import sys
import time
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest
from conftest import Tree, need_junctions, need_symlinks

from safejoin import SymlinkError, TraversalError, is_within, safe_join
from safejoin._archive import safe_link_target
from safejoin._inside import canonical, relative_inside
from safejoin._prescreen import _disk_path, prescreen
from safejoin._scan import scan_archive


def _stops_at_links(path: Path, part: str | None = None) -> Path:
    """A resolver that gives up on links, as realpath did in CVE-2025-4517."""
    return Path(path).absolute()


def test_a_resolution_that_leaves_a_link_behind_is_refused(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not tree.symlinks:
        need_junctions(tree)
    link = "sl_in" if tree.symlinks else "junc_in"
    monkeypatch.setattr("safejoin._join.resolved", _stops_at_links)
    monkeypatch.setattr("safejoin._join.prescreen", lambda *args: None)
    with pytest.raises(SymlinkError) as caught:
        safe_join(tree.base, link, "deep")
    assert caught.value.part == link
    assert is_within(tree.base, tree.base / link / "deep") is False


def test_containment_ignores_case_on_windows_paths_only() -> None:
    assert relative_inside(PureWindowsPath("C:/Data/Base"), PureWindowsPath("c:/data/BASE/x")) == (
        "x",
    )
    assert relative_inside(PurePosixPath("/data/base"), PurePosixPath("/data/BASE/x")) is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows paths compare without case")
def test_is_within_ignores_case_on_windows(tmp_path: Path) -> None:
    base = str(tmp_path).upper()
    assert is_within(base, str(tmp_path / "a").lower(), resolve=False) is True
    assert is_within(base, str(tmp_path / "a").lower()) is True


def test_a_leftover_climb_counts_as_outside() -> None:
    assert relative_inside(PurePosixPath("/b"), PurePosixPath("/b/x/../..")) is None
    assert relative_inside(PureWindowsPath("C:/b"), PureWindowsPath("C:/b/x/..")) is None
    assert relative_inside(PurePosixPath("/b"), PurePosixPath("/b/x/y")) == ("x", "y")


def test_extended_length_prefixes_compare_equal_to_plain_paths() -> None:
    # PureWindowsPath turns these slashes into backslashes: the \?\ forms Windows returns.
    unc = PureWindowsPath("//?/UNC/srv/share/x")
    assert canonical(unc) == PureWindowsPath("//srv/share/x")
    assert relative_inside(PureWindowsPath("//srv/share"), unc) == ("x",)
    drive = PureWindowsPath("//?/C:/data/x")
    assert canonical(drive) == PureWindowsPath("C:/data/x")
    assert relative_inside(PureWindowsPath("C:/data"), drive) == ("x",)
    device = PureWindowsPath("//?/GLOBALROOT/x")
    assert canonical(device) == device


def test_a_link_loop_is_refused_quickly(tree: Tree) -> None:
    if not tree.symlinks:
        pytest.skip("this OS account may not create symlinks")
    start = time.perf_counter()
    for _ in range(20):
        with pytest.raises(SymlinkError):
            safe_join(tree.base, "loop_a", "x")
    # The prescreen gives up after 40 hops; a much higher limit takes seconds here.
    assert time.perf_counter() - start < 2.0


def test_device_link_targets_have_no_disk_path() -> None:
    # os.readlink on Windows 11 reports these with the NT prefix, so both spellings count.
    back = chr(92)
    for prefix in (back * 2 + "." + back, back + "??" + back):
        assert _disk_path(prefix + "pipe" + back + "x") is None
        assert _disk_path(prefix + "GLOBALROOT" + back + "Device" + back + "Null") is None
    assert _disk_path(back * 2 + "?" + back + "C:" + back + "x") == "C:" + back + "x"


def test_the_prescreen_never_climbs_above_its_root(tmp_path: Path) -> None:
    with pytest.raises(TraversalError):
        prescreen(tmp_path, tmp_path, ("..", "x"), "p")


def test_an_oversized_zip_link_target_is_not_trusted(tmp_path: Path) -> None:
    archive = tmp_path / "long.zip"
    with zipfile.ZipFile(archive, "w") as out:
        info = zipfile.ZipInfo("link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        out.writestr(info, "a/" * 2500)
    count, problems = scan_archive(archive)
    assert count == 1
    assert len(problems) == 1
    assert "oversized" in problems[0]


def test_a_link_target_that_lands_outside_says_where(tree: Tree) -> None:
    need_symlinks(tree)
    os.symlink(".", tree.base / "a", target_is_directory=True)
    with pytest.raises(TraversalError, match=r"lands at .*outside base"):
        safe_link_target(tree.base, "a/l", "../x")
