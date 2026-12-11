"""No public function opens a link target before deciding, and the base is known by identity."""

from __future__ import annotations

import os
import sys
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path

import pytest
from conftest import can_symlink, make_junction

from safejoin import (
    UnsafePathError,
    is_within,
    safe_join,
    safe_link_target,
    safe_member_path,
    safe_open,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="junctions and pipes")
BACK = chr(92)


def _spellings(path: Path) -> dict[str, str]:
    """The same directory written as itself, through a junction, 8.3, volume GUID and C$."""
    import ctypes

    kernel = ctypes.windll.kernel32
    names = {"plain": str(path)}
    alias = path.parent / (path.name + "-alias")
    make_junction(path, alias)
    names["junction"] = str(alias)
    buffer = ctypes.create_unicode_buffer(1024)
    if kernel.GetShortPathNameW(str(path), buffer, 1024) and buffer.value != str(path):
        names["short"] = buffer.value
    if kernel.GetVolumePathNameW(str(path), buffer, 1024):
        root = buffer.value
        if kernel.GetVolumeNameForVolumeMountPointW(root, buffer, 1024):
            names["volume"] = buffer.value + str(path)[len(root) :]
    names["admin share"] = BACK * 2 + "localhost" + BACK + path.drive[0] + "$" + str(path)[2:]
    return names


@contextmanager
def _pipe(address: str) -> Iterator[list[int]]:
    """A real named pipe server that counts every client that connects to it."""
    from multiprocessing.connection import Client, Listener

    count, stop = [0], threading.Event()
    with Listener(address, family="AF_PIPE") as listener:

        def serve() -> None:
            while True:
                listener.accept().close()
                if stop.is_set():
                    return
                count[0] += 1

        server = threading.Thread(target=serve, daemon=True)
        server.start()
        yield count
        stop.set()
        Client(address, family="AF_PIPE").close()
        server.join(timeout=10)


def _refused(call: Callable[[], object]) -> None:
    try:
        result = call()
    except UnsafePathError:
        return
    assert result is False, result


def test_no_public_function_connects_to_a_linked_pipe(tmp_path: Path) -> None:
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    base = tmp_path / "longbasename"
    (base / "d").mkdir(parents=True)
    address = BACK * 2 + "." + BACK + "pipe" + BACK + "safejoin-" + uuid.uuid4().hex
    # Link first: os.symlink itself probes its target on Windows.
    os.symlink(address, base / "p")
    with _pipe(address) as count:
        for name, spelled in _spellings(base).items():
            for call in (
                partial(safe_join, spelled, "p", "x"),
                partial(safe_join, spelled, "d", "..", "p"),
                partial(safe_open, spelled, "p", "x", mode="w"),
                partial(safe_member_path, spelled, "p/x"),
                partial(safe_link_target, spelled, "m", "p/x"),
                partial(safe_link_target, spelled, "d/m", "../p/x"),
                partial(safe_link_target, spelled, "m", "p/x", hard=True),
                partial(is_within, spelled, base / "p" / "x"),
                partial(is_within, base, spelled + BACK + "p" + BACK + "x"),
                partial(is_within, spelled, spelled + BACK + "p"),
            ):
                _refused(call)
            time.sleep(0.2)
            assert count[0] == 0, name
        assert is_within(base, BACK * 2 + "?" + address[3:]) is False
        assert is_within(base, address) is False
        time.sleep(0.2)
        assert count[0] == 0


def test_a_link_to_an_unroutable_share_is_refused_without_contacting_it(tmp_path: Path) -> None:
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    base = tmp_path / "base"
    base.mkdir()
    share = BACK * 2 + "192.0.2.1" + BACK + "share"
    os.symlink(share + BACK + "x", base / "unc", target_is_directory=True)
    started = time.monotonic()
    for spelled in _spellings(base).values():
        for call in (
            partial(safe_join, spelled, "unc", "f.txt"),
            partial(safe_open, spelled, "unc", "f.txt", mode="w"),
            partial(safe_member_path, spelled, "unc/f.txt"),
            partial(safe_link_target, spelled, "m", "unc/f.txt"),
            partial(is_within, spelled, base / "unc" / "f.txt"),
            partial(is_within, base, share + BACK + "f.txt"),
        ):
            _refused(call)
    # One SMB attempt to an unroutable host takes far longer than the whole loop.
    assert time.monotonic() - started < 5


def _link(target: Path, link: Path) -> bool:
    """A symlink when allowed (any spelling), else a junction (local drive paths only)."""
    if can_symlink(link.parent):
        os.symlink(target, link, target_is_directory=True)
        return True
    if str(target).startswith(BACK * 2):
        return False
    return make_junction(target, link)


def _aliased_tree(tmp_path: Path) -> tuple[Path, dict[str, str], dict[str, str]]:
    base, out = tmp_path / "longbasename", tmp_path / "outsidelongname"
    (base / "sub").mkdir(parents=True)
    out.mkdir()
    return base, _spellings(base), _spellings(out)


def test_a_link_target_spelled_through_an_alias_of_the_base_is_inside(tmp_path: Path) -> None:
    base, inside, _ = _aliased_tree(tmp_path)
    expected = (base / "sub" / "f.txt").resolve()
    for name, spelled in inside.items():
        link = "j-" + name.replace(" ", "")
        if name == "admin share" or not _link(Path(spelled) / "sub", base / link):
            continue  # a share other than the base's is outside without being contacted
        assert safe_join(base, link, "f.txt") == expected, name
        assert is_within(base, base / link / "f.txt") is True, name
        assert safe_link_target(base, "m", link + "/f.txt") == expected, name
        with safe_open(base, link, "f.txt", mode="w", encoding="utf-8") as handle:
            handle.write(name)
        assert expected.read_text(encoding="utf-8") == name


def test_a_link_target_spelled_through_an_alias_of_another_directory_is_outside(
    tmp_path: Path,
) -> None:
    base, _, outside = _aliased_tree(tmp_path)
    for name, spelled in outside.items():
        link = "o-" + name.replace(" ", "")
        if not _link(Path(spelled), base / link):
            continue
        with pytest.raises(UnsafePathError):
            safe_join(base, link, "f.txt")
        assert is_within(base, base / link / "f.txt") is False, name
        with pytest.raises(UnsafePathError):
            safe_link_target(base, "m", link + "/f.txt")
    assert sorted(os.listdir(tmp_path / "outsidelongname")) == []


def test_an_absolute_link_to_the_real_base_counts_when_the_base_is_a_junction(
    tmp_path: Path,
) -> None:
    real = tmp_path / "real"
    (real / "sub").mkdir(parents=True)
    make_junction(real / "sub", real / "abs")
    make_junction(real, tmp_path / "base")
    assert safe_join(tmp_path / "base", "abs", "f") == (real / "sub" / "f").resolve()
