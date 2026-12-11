"""The three escapes found by the QA round on the real filesystem, each as it was exploited."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from conftest import Tree, make_junction, need_junctions, need_symlinks

from safejoin import (
    SymlinkError,
    UnsafePathError,
    is_within,
    safe_join,
    safe_member_path,
    safe_open,
)
from safejoin._scan import scan_archive

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows filesystem behaviour")


def _no_stream(path: Path, stream: str) -> bool:
    try:
        os.stat(f"{path}:{stream}")
    except FileNotFoundError:
        return True
    return False


@windows_only
def test_a_stream_of_a_junction_is_refused_without_windows_rules(tree: Tree) -> None:
    need_junctions(tree)
    with pytest.raises(SymlinkError) as caught:
        safe_join(tree.base, "junc:evil", windows_rules=False)
    assert caught.value.part == "junc:evil"
    assert is_within(tree.base, str(tree.base / "junc") + ":evil") is False
    with pytest.raises(SymlinkError):
        safe_join(tree.base, "junc:evil", resolve=False, symlinks="deny", windows_rules=False)
    with pytest.raises(SymlinkError):
        safe_join(tree.base, "junc::$DATA", windows_rules=False)


@windows_only
def test_safe_open_creates_nothing_through_a_stream_of_a_junction(tree: Tree) -> None:
    need_junctions(tree)
    for mode in ("w", "a", "x"):
        with pytest.raises(SymlinkError):
            safe_open(tree.base, "junc:x", mode=mode, windows_rules=False)
    assert _no_stream(tree.out, "x")


@windows_only
def test_a_stream_of_a_file_symlink_is_refused(tree: Tree) -> None:
    need_symlinks(tree)
    os.symlink(tree.out / "secret.txt", tree.base / "flnk")
    with pytest.raises(SymlinkError):
        safe_open(tree.base, "flnk:evil", mode="w", windows_rules=False)
    assert is_within(tree.base, str(tree.base / "flnk") + ":evil") is False
    assert _no_stream(tree.out / "secret.txt", "evil")


@windows_only
def test_a_stream_of_an_ordinary_file_stays_allowed_without_windows_rules(tree: Tree) -> None:
    path = safe_join(tree.base, "file.txt:note", windows_rules=False)
    assert path == tree.base.resolve() / "file.txt:note"


def _case_chain_tar(path: Path) -> Path:
    with tarfile.open(path, "w") as archive:
        for name, kind, link in [
            ("d", tarfile.DIRTYPE, ""),
            ("d/e", tarfile.DIRTYPE, ""),
            ("d/e/A", tarfile.SYMTYPE, ".."),
            ("d/e/a/X", tarfile.SYMTYPE, ".."),
            ("d/e/a/x/Y", tarfile.SYMTYPE, ".."),
            ("d/e/a/x/y/evil", tarfile.REGTYPE, ""),
        ]:
            info = tarfile.TarInfo(name)
            info.type, info.linkname = kind, link
            archive.addfile(info, io.BytesIO(b"") if kind == tarfile.REGTYPE else None)
    return path


def test_a_link_chain_that_differs_only_in_case_is_reported(tmp_path: Path) -> None:
    count, problems = scan_archive(_case_chain_tar(tmp_path / "case.tar"))
    assert count == 6
    flagged = {line.split(":", 1)[0] for line in problems}
    assert {"'d/e/a/X'", "'d/e/a/x/Y'", "'d/e/a/x/y/evil'"} <= flagged


def _sibling_through_junction(base: Path, sibling: Path) -> None:
    (sibling / "secret.txt").write_text("secret", encoding="utf-8")
    make_junction(sibling, base / "j")


def _assert_sibling_is_outside(base: Path, sibling: Path) -> None:
    with pytest.raises(UnsafePathError):
        safe_join(base, "j", "secret.txt")
    with pytest.raises(UnsafePathError):
        safe_member_path(base, "j/secret.txt")
    with pytest.raises(UnsafePathError):
        safe_open(base, "j", "secret.txt")
    with pytest.raises(UnsafePathError):
        safe_open(base, "j", "secret.txt", mode="w")
    assert is_within(base, base / "j" / "secret.txt") is False
    assert is_within(base, sibling / "secret.txt") is False
    assert (sibling / "secret.txt").read_text(encoding="utf-8") == "secret"


@windows_only
def test_a_kelvin_sign_sibling_is_outside(tmp_path: Path) -> None:
    base, sibling = tmp_path / "pak", tmp_path / "pa\u212a"
    base.mkdir()
    sibling.mkdir()
    assert sorted(os.listdir(tmp_path)) == sorted(["pak", "pa\u212a"])
    _sibling_through_junction(base, sibling)
    _assert_sibling_is_outside(base, sibling)
    assert is_within(base, sibling / "secret.txt", resolve=False) is False


@windows_only
def test_a_case_sensitive_sibling_is_outside(tmp_path: Path) -> None:
    base, sibling = _case_sensitive_pair(tmp_path / "cs")
    _assert_sibling_is_outside(base, sibling)


def _case_sensitive_pair(root: Path) -> tuple[Path, Path]:
    """``root/data`` and ``root/DATA``, two directories, with a junction data/j -> DATA."""
    root.mkdir()
    switch = ["fsutil", "file", "setCaseSensitiveInfo", str(root), "enable"]
    if subprocess.run(switch, capture_output=True, check=False).returncode != 0:
        pytest.skip("this system cannot turn on per-directory case sensitivity")
    base, sibling = root / "data", root / "DATA"
    base.mkdir()
    try:
        sibling.mkdir()
    except FileExistsError:
        # fsutil exits 0 even when it is refused (access denied on some folders).
        pytest.skip("this folder refused per-directory case sensitivity")
    assert sorted(os.listdir(root)) == ["DATA", "data"]
    _sibling_through_junction(base, sibling)
    return base, sibling


@windows_only
def test_a_base_spelled_in_another_case_is_still_the_base(tmp_path: Path) -> None:
    (tmp_path / "Data").mkdir()
    base = Path(str(tmp_path / "Data").upper())
    path = safe_join(base, "x.txt")
    assert path.parent == (tmp_path / "Data").resolve()
    assert is_within(base, tmp_path / "data" / "x.txt") is True


@windows_only
def test_each_layer_refuses_the_escapes_on_its_own(
    tree: Tree, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    need_junctions(tree)
    monkeypatch.setattr("safejoin._join.first_link_below", lambda *args: None)
    with pytest.raises(SymlinkError):
        safe_join(tree.base, "junc:evil", windows_rules=False)
    base, _ = _case_sensitive_pair(tmp_path / "cs")
    monkeypatch.setattr("safejoin._join.prescreen", lambda *args: None)
    with pytest.raises(UnsafePathError):
        safe_join(base, "j", "secret.txt")


def test_only_a_case_variant_of_the_base_is_asked_to_the_os(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pathlib import PureWindowsPath

    from safejoin._inside import relative_inside

    asked: list[object] = []

    def recording_stat(path: object, *args: object, **kwargs: object) -> os.stat_result:
        asked.append(path)
        raise FileNotFoundError(path)

    monkeypatch.setattr(os, "stat", recording_stat)
    base = PureWindowsPath("C:/data")
    for target in ("//host/share/x", "D:/data/x", "C:/other/x"):
        assert relative_inside(base, PureWindowsPath(target), on_disk=True) is None
    assert asked == []
    assert relative_inside(base, PureWindowsPath("C:/DATA/x"), on_disk=True) is None
    assert len(asked) == 1
