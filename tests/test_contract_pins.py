"""Pins for behaviours a second mutation round found unguarded."""

from __future__ import annotations

import io
import os
import sys
import tarfile
from pathlib import Path, PureWindowsPath

import pytest

from safejoin import TraversalError, is_within, safe_join, safe_link_target
from safejoin._inside import relative_inside
from safejoin._landing import disk_path as _disk_path
from safejoin._prescreen import prescreen
from safejoin._scan import scan_archive
from safejoin._winfinal import drive_is_remote

# Letters whose Unicode case mapping lands on an ASCII letter, or comes from one.
LOOKALIKES = {"pis": "p\u0131s", "pas": "pa\u017f", "pak": "pa\u212a"}


def test_lexical_windows_containment_folds_ascii_letters_only() -> None:
    for plain, lookalike in LOOKALIKES.items():
        base = PureWindowsPath("C:/", plain)
        assert relative_inside(base, PureWindowsPath("C:/", lookalike, "x")) is None, lookalike
        assert relative_inside(base, PureWindowsPath("C:/", plain.upper(), "x")) == ("x",)


@pytest.mark.skipif(sys.platform != "win32", reason="lexical case folding is for Windows paths")
def test_is_within_lexical_does_not_fold_lookalikes() -> None:
    for plain, lookalike in LOOKALIKES.items():
        assert is_within("C:\\" + plain, "C:\\" + lookalike + "\\x", resolve=False) is False


def _tar(path: Path, *members: tuple[str, str]) -> Path:
    """Symlink members are (name, target); a member with no target is a file."""
    with tarfile.open(path, "w") as archive:
        for name, link in members:
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE if link else tarfile.REGTYPE
            info.linkname = link
            archive.addfile(info, None if link else io.BytesIO(b""))
    return path


def test_the_scan_folds_names_fully_not_just_lower_case(tmp_path: Path) -> None:
    # casefold("\u00df") is "ss"; lower() leaves it alone.
    archive = _tar(tmp_path / "fold.tar", ("SS", "sub"), ("\u00df/x", ""))
    _, problems = scan_archive(archive)
    assert problems == ["'\u00df/x': its path passes through an earlier symlink member"]


def test_a_hard_link_target_is_relative_to_the_archive_root(tmp_path: Path) -> None:
    (tmp_path / "d").mkdir()
    root = tmp_path.resolve()
    assert safe_link_target(tmp_path, "d/m", "x", hard=True) == root / "x"
    assert safe_link_target(tmp_path, "d/m", "x") == root / "d" / "x"


def test_volume_link_targets_are_disk_paths() -> None:
    back = chr(92)
    volume = "Volume{d6aea7cd-1afd-4a0f-9ea6-796b4ddd89fe}" + back + "x"
    assert _disk_path(back + "??" + back + volume) == back * 2 + "?" + back + volume
    assert _disk_path(back * 2 + "?" + back + "pipe" + back + "x") is None


@pytest.mark.skipif(sys.platform != "win32", reason="the prescreen runs on Windows")
def test_the_prescreen_refuses_a_path_outside_the_base(tmp_path: Path) -> None:
    (tmp_path / "base").mkdir()
    (tmp_path / "other").mkdir()
    base = tmp_path / "base"
    assert prescreen(base, base.resolve(), base / "a" / "b", "p") == ("a", "b")
    with pytest.raises(TraversalError):
        prescreen(base, base.resolve(), tmp_path / "other" / "x", "p")


@pytest.mark.skipif(sys.platform != "win32", reason="drive letters are a Windows concern")
def test_a_mapped_network_drive_counts_as_another_share(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert drive_is_remote(Path.cwd().drive) is False
    monkeypatch.setattr("safejoin._prescreen.drive_is_remote", lambda drive: drive == "Q:")
    with pytest.raises(TraversalError, match="another share"):
        prescreen(tmp_path, tmp_path.resolve(), Path("Q:/x"), "p")


@pytest.mark.skipif(sys.platform != "win32", reason="the prescreen runs on Windows")
def test_a_link_to_an_unusable_name_outside_is_a_traversal(tmp_path: Path) -> None:
    base = tmp_path / "base"
    base.mkdir()
    (tmp_path / "out").mkdir()
    try:
        os.symlink(tmp_path / "out" / "a<b" / "c", base / "lnk", target_is_directory=True)
    except OSError:
        pytest.skip("this OS account may not create symlinks")
    with pytest.raises(TraversalError, match="outside base"):
        safe_join(base, "lnk", "f.txt")


def test_the_scan_never_opens_a_device(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[object] = []
    real_open = os.open

    def spy(path: str, flags: int, *args: int, **kwargs: int | None) -> int:
        opened.append(path)
        return real_open(path, flags, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "open", spy)
    with pytest.raises(ValueError, match="not a regular file"):
        scan_archive(os.devnull)
    assert opened == []


def test_the_scan_never_opens_what_is_not_a_regular_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # On Windows opening a pipe or a device is itself the side effect: decide by stat first.
    opened: list[str] = []
    real_open = os.open

    def recording(path: str, *args: int, **kwargs: int) -> int:
        opened.append(str(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", recording)
    for target in (os.devnull, str(tmp_path)):
        with pytest.raises(ValueError, match="not a regular file"):
            scan_archive(target)
    assert opened == []
