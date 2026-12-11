"""Contracts for the API, command line and mutation findings of the QA round."""

from __future__ import annotations

import errno
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from conftest import Tree, need_symlinks

import safejoin
from safejoin import InvalidPartError, SymlinkError, TraversalError, safe_join, safe_open
from safejoin._archive import safe_link_target
from safejoin._open import _require_regular
from safejoin._scan import scan_archive
from safejoin._text import LIMIT, brief


def _module(*args: str) -> subprocess.CompletedProcess[bytes]:
    """Run ``python -m safejoin`` from the package actually under test, output piped."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHONIO", "PYTHONUTF8"))}
    env["PYTHONPATH"] = str(Path(safejoin.__file__).resolve().parents[1])
    command = [sys.executable, "-m", "safejoin", *args]
    return subprocess.run(command, capture_output=True, env=env, timeout=60, check=False)


def test_piped_output_spells_the_path_as_the_os_does(tmp_path: Path) -> None:
    name = "日本-é"
    result = _module("check", "--lexical", str(tmp_path), name)
    assert result.returncode == 0
    assert os.fsdecode(result.stdout).strip() == str(tmp_path.absolute() / name)
    result = _module("member", f"{name}/x")
    assert os.fsdecode(result.stdout).strip() == f"{name}/x"


def test_the_command_has_a_version_and_runs_as_a_module() -> None:
    result = _module("--version")
    assert (result.returncode, result.stdout.decode().strip()) == (
        0,
        f"safejoin {safejoin.__version__}",
    )


def test_the_package_exposes_only_its_public_names() -> None:
    public = [name for name in dir(safejoin) if not name.startswith("_")]
    assert public == sorted(safejoin.__all__)


def test_one_member_is_counted_in_the_singular(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import zipfile

    from safejoin._cli import main

    with zipfile.ZipFile(tmp_path / "one.zip", "w") as archive:
        archive.writestr("a.txt", "x")
    assert main(["scan", str(tmp_path / "one.zip")]) == 0
    assert capsys.readouterr().out == "1 member checked, 0 unsafe\n"


def test_foreign_error_text_is_one_short_line() -> None:
    assert len(brief(ValueError("bad\n" + "x" * 500))) <= LIMIT
    assert "\n" not in brief(ValueError("two\nlines"))
    assert brief(FileNotFoundError(2, "No such file or directory", "x" * 500)) == (
        "No such file or directory"
    )


def test_a_missing_archive_names_the_reason_not_the_os_text(tmp_path: Path) -> None:
    with pytest.raises(ValueError) as caught:
        scan_archive(tmp_path / ("x" * 200))
    message = str(caught.value)
    assert "Errno" not in message and "\n" not in message and len(message) < 200


@pytest.mark.parametrize(
    "content", [b"", b"MIT License\n\nCopyright\n" * 20], ids=["empty", "text"]
)
def test_a_file_that_is_no_archive_is_one_plain_line(tmp_path: Path, content: bytes) -> None:
    (tmp_path / "LICENSE").write_bytes(content)
    with pytest.raises(ValueError) as caught:
        scan_archive(tmp_path / "LICENSE")
    assert str(caught.value).endswith(": not a zip or tar archive")
    assert "\n" not in str(caught.value) and "gzip" not in str(caught.value)


def test_a_directory_or_device_is_refused_before_reading(tmp_path: Path) -> None:
    for path in (str(tmp_path), os.devnull):
        with pytest.raises(ValueError, match="not a regular file"):
            scan_archive(path)


@pytest.mark.skipif(sys.platform == "win32", reason="FIFOs are POSIX only")
def test_a_fifo_is_refused_without_blocking(tmp_path: Path) -> None:
    fifo = tmp_path / "ff"
    os.mkfifo(fifo)  # type: ignore[attr-defined,unused-ignore]
    outcome: list[BaseException] = []

    def scan() -> None:
        try:
            scan_archive(fifo)
        except BaseException as exc:
            outcome.append(exc)

    worker = threading.Thread(target=scan, daemon=True)
    worker.start()
    worker.join(10)
    if worker.is_alive():
        # Release the blocked reader so the test process can still exit.
        os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))  # type: ignore[attr-defined,unused-ignore]
        pytest.fail("scan_archive blocked on a FIFO")
    assert isinstance(outcome[0], ValueError) and "not a regular file" in str(outcome[0])


def test_a_name_too_long_for_the_os_is_an_invalid_part(tmp_path: Path) -> None:
    with pytest.raises(InvalidPartError):
        safe_join(tmp_path, "a" * 300)
    with pytest.raises(InvalidPartError):
        safe_join(tmp_path, "a" * 300, "b")


def test_safe_open_raises_what_open_raises_for_a_missing_parent(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        safe_open(tmp_path, "missing", "x.txt", mode="w")
    assert os.listdir(tmp_path) == []


def test_a_link_loop_below_the_member_is_refused(tree: Tree) -> None:
    need_symlinks(tree)
    os.symlink("l2", tree.base / "l1")
    os.symlink("l1", tree.base / "l2")
    # On 3.10 and 3.11 Path.resolve() itself raises on the loop; later it stops and leaves the
    # link in place, and only the final link check catches it.
    with pytest.raises((TraversalError, SymlinkError)) as caught:
        safe_link_target(tree.base, "m", "l1/x")
    if isinstance(caught.value, TraversalError):
        assert "could not be fully resolved" in str(caught.value)


@pytest.mark.skipif(sys.platform == "win32", reason="the descriptor walk is POSIX only")
def test_a_component_that_vanishes_mid_walk_is_a_link_error(
    tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tree.base / "dir").mkdir()
    (tree.base / "dir" / "f.txt").write_text("x", encoding="utf-8")
    real_open, real_lstat = os.open, os.lstat

    def swapped(path: str, flags: int, *args: object, **kwargs: object) -> int:
        if kwargs.get("dir_fd") is not None and path == "dir":
            raise OSError(errno.ENOTDIR, "Not a directory")
        return real_open(path, flags, *args, **kwargs)  # type: ignore[arg-type]

    def vanished(path: str, *args: object, **kwargs: object) -> os.stat_result:
        if kwargs.get("dir_fd") is not None:
            raise FileNotFoundError(errno.ENOENT, "gone")
        return real_lstat(path, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "open", swapped)
    monkeypatch.setattr(os, "lstat", vanished)
    with pytest.raises(SymlinkError, match="changed while opening"):
        safe_open(tree.base, "dir", "f.txt")


def test_only_regular_files_pass_the_final_check(tmp_path: Path) -> None:
    fd = os.open(os.devnull, os.O_RDONLY)
    try:
        with pytest.raises(InvalidPartError, match="not a regular file"):
            _require_regular(fd, Path(os.devnull), "x")
    finally:
        os.close(fd)
    (tmp_path / "f").write_bytes(b"")
    fd = os.open(tmp_path / "f", os.O_RDONLY)
    try:
        _require_regular(fd, tmp_path / "f", "f")
    finally:
        os.close(fd)
