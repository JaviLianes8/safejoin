"""Windows: a base spelled as a share or a volume, drives inside untrusted input, pipes."""

from __future__ import annotations

import os
import sys
import time
import uuid
from functools import partial
from pathlib import Path

import pytest
from conftest import can_symlink, make_junction, pipe_server

from safejoin import (
    InvalidPartError,
    TraversalError,
    UnsafePathError,
    check_part,
    is_within,
    safe_join,
    safe_link_target,
    safe_member_path,
    safe_open,
)
from safejoin._landing import disk_path as _disk_path
from safejoin._scan import scan_archive

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows spellings")
BACK = chr(92)


def _admin_share(path: Path) -> str:
    return BACK * 2 + "localhost" + BACK + path.drive[0] + "$" + str(path)[2:]


def _volume_root(path: Path) -> str | None:
    import ctypes

    kernel, buffer = ctypes.windll.kernel32, ctypes.create_unicode_buffer(1024)
    if not kernel.GetVolumePathNameW(str(path), buffer, 1024) or len(buffer.value) != 3:
        return None
    if not kernel.GetVolumeNameForVolumeMountPointW(buffer.value, buffer, 1024):
        return None
    return str(buffer.value)


def test_a_base_on_an_admin_share_accepts_links_spelled_locally(tmp_path: Path) -> None:
    base, out = tmp_path / "Base", tmp_path / "out"
    (base / "sub").mkdir(parents=True)
    out.mkdir()
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    os.symlink(base / "sub", base / "s", target_is_directory=True)
    os.symlink(out, base / "o", target_is_directory=True)
    unc = _admin_share(base)
    if not os.path.isdir(unc):
        pytest.skip("no administrative share on this machine")
    for got in (
        safe_join(unc, "s", "f.txt"),
        safe_member_path(unc, "s/f.txt"),
        safe_link_target(unc, "m", "s/f.txt"),
    ):
        assert got.name == "f.txt" and os.path.samefile(got.parent, base / "sub"), got
    assert is_within(unc, unc + BACK + "s" + BACK + "f.txt") is True
    assert is_within(unc, base / "sub" / "f.txt") is True
    with safe_open(unc, "s", "f.txt", mode="w", encoding="utf-8") as handle:
        handle.write("inside")
    assert (base / "sub" / "f.txt").read_text(encoding="utf-8") == "inside"
    for call in (
        partial(safe_join, unc, "o", "f.txt"),
        partial(safe_open, unc, "o", "f.txt", mode="w"),
        partial(safe_member_path, unc, "o/f.txt"),
        partial(safe_link_target, unc, "m", "o/f.txt"),
    ):
        with pytest.raises(UnsafePathError):
            call()
    assert is_within(unc, unc + BACK + "o" + BACK + "f.txt") is False
    assert is_within(unc, out / "f.txt") is False
    assert os.listdir(out) == []


def test_a_drive_root_spelled_by_volume_guid_is_the_base(tmp_path: Path) -> None:
    root = _volume_root(tmp_path)
    if root is None:
        pytest.skip("the temporary folder is not on a lettered volume")
    (tmp_path / "sub").mkdir()
    make_junction(tmp_path / "sub", tmp_path / "j")
    names = tmp_path.relative_to(tmp_path.anchor).parts
    got = safe_join(root, *names, "j", "f.txt")
    assert got.name == "f.txt" and os.path.samefile(got.parent, tmp_path / "sub")
    assert is_within(root, tmp_path / "j" / "f.txt") is True
    landing = safe_link_target(root, "/".join(names) + "/m", "j/f.txt")
    assert os.path.samefile(landing.parent, tmp_path / "sub")


def test_a_drive_inside_untrusted_input_is_refused(tmp_path: Path) -> None:
    base = tmp_path / "base"
    base.mkdir()
    # Back to the drive root, then the base again: joining restarts at the drive.
    target = str(base) + (BACK + "..") * (len(base.parts) - 1) + BACK + str(base) + BACK + "x"
    assert os.path.abspath(target) != str(base / "x")
    assert is_within(base, target) is False
    assert is_within(base, target, resolve=False) is False
    assert is_within(base, str(base) + BACK + "a" + BACK + "C:x", resolve=False) is False
    for part in ("a/" + base.drive + "/x", "a" + BACK + "C:x", "a/c:"):
        with pytest.raises(InvalidPartError, match="drive"):
            check_part(part, windows_rules=False)
        with pytest.raises(InvalidPartError, match="drive"):
            safe_join(base, part, windows_rules=False)
    assert safe_join(base, "file.txt:note", windows_rules=False).name == "file.txt:note"


def test_the_scan_never_connects_to_a_pipe(tmp_path: Path) -> None:
    name = "safejoin-" + uuid.uuid4().hex
    address = BACK * 2 + "." + BACK + "pipe" + BACK + name
    spellings = [
        address,
        "//./pipe/" + name,
        BACK * 2 + "?" + BACK + "pipe" + BACK + name,
        BACK * 2 + "localhost" + BACK + "pipe" + BACK + name,
        BACK * 2 + "?" + BACK + "UNC" + BACK + "localhost" + BACK + "PIPE" + BACK + name,
    ]
    if can_symlink(tmp_path):
        # Link first: os.symlink itself probes its target on Windows.
        os.symlink(address, tmp_path / "p.zip")
        spellings.append(str(tmp_path / "p.zip"))
    with pipe_server(address) as count:
        for spelled in spellings:
            with pytest.raises(ValueError, match="not a regular file"):
                scan_archive(spelled)
        time.sleep(0.2)
        assert count[0] == 0


def test_a_link_to_a_device_cannot_be_a_link_target(tmp_path: Path) -> None:
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    os.symlink(BACK * 2 + "." + BACK + "pipe" + BACK + "safejoin-none", tmp_path / "p")
    with pytest.raises(TraversalError, match="could not be fully resolved"):
        safe_link_target(tmp_path, "m", "p/x")


def test_an_extended_unc_target_in_lower_case_is_another_share(tmp_path: Path) -> None:
    share = BACK * 2 + "?" + BACK + "unc" + BACK + "192.0.2.1" + BACK + "share"
    assert _disk_path(share + BACK + "x") == BACK * 2 + "192.0.2.1" + BACK + "share" + BACK + "x"
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    os.symlink(share, tmp_path / "unc", target_is_directory=True)
    started = time.monotonic()
    with pytest.raises(TraversalError, match="another share"):
        safe_join(tmp_path, "unc", "f.txt")
    assert time.monotonic() - started < 5


def test_the_scan_refuses_a_mailslot_as_text(tmp_path: Path) -> None:
    from safejoin._archivefile import _is_file_spelling

    name = "safejoin-" + uuid.uuid4().hex
    for spelled in (
        BACK * 2 + "localhost" + BACK + "mailslot" + BACK + name,
        BACK * 2 + "?" + BACK + "UNC" + BACK + "localhost" + BACK + "MAILSLOT" + BACK + name,
    ):
        assert _is_file_spelling(spelled) is False
        with pytest.raises(ValueError, match="not a regular file"):
            scan_archive(spelled)
    assert _is_file_spelling(str(tmp_path / "mailslot" / name)) is True
