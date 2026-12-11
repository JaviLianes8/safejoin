"""Seeded fuzz of archives and raw text: no crash, no hang, no quadratic blow-up."""

from __future__ import annotations

import io
import random
import tarfile
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from safejoin import UnsafePathError, check_part, link_target_parts, member_parts
from safejoin._scan import scan_archive

_LOOK_ALIKES = "".join(map(chr, (0xA5, 0x2215, 0xFF0E, 0xFF0F, 0x202E)))
_ODD = "".join(map(chr, (0xD800, 0x10FFFF, 0x0, 0x1, 0x1F, 0x7F)))
_POOLS = ["./\\:", "aZ09 .", _ODD, _LOOK_ALIKES]


def _zip_bytes(rng: random.Random) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for index in range(rng.randint(1, 6)):
            archive.writestr(f"d{index}/f{index}.txt", "x" * rng.randint(0, 200))
    return buffer.getvalue()


def _tar_bytes(rng: random.Random) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for index in range(rng.randint(1, 6)):
            info = tarfile.TarInfo(f"d{index}/f{index}.txt")
            data = b"x" * rng.randint(0, 200)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_damaged_archives_only_raise_value_error(tmp_path: Path, seed: int) -> None:
    rng = random.Random(seed)
    for number in range(150):
        data = bytearray(_zip_bytes(rng) if number % 2 else _tar_bytes(rng))
        for _ in range(rng.randint(1, 8)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        if rng.random() < 0.3:
            del data[rng.randrange(len(data)) :]
        path = tmp_path / f"a{number}"
        path.write_bytes(bytes(data))
        try:
            count, problems = scan_archive(path)
        except ValueError:
            continue
        assert count >= 0
        assert all(isinstance(line, str) and len(line) < 600 for line in problems)


def _random_text(rng: random.Random) -> str:
    return "".join(rng.choice(rng.choice(_POOLS)) for _ in range(rng.randint(0, 24)))


_CHECKS: list[Callable[[str], object]] = [
    lambda text: check_part(text, windows_rules=True),
    lambda text: check_part(text, windows_rules=False),
    member_parts,
    lambda text: link_target_parts("a/b", text),
    lambda text: link_target_parts("a/b", text, hard=True),
]


@pytest.mark.parametrize("seed", [10, 11, 12])
def test_pure_checks_only_raise_unsafe_path_error(seed: int) -> None:
    rng = random.Random(seed)
    for _ in range(4000):
        text = _random_text(rng)
        for check in _CHECKS:
            try:
                check(text)
            except UnsafePathError as exc:
                assert len(str(exc)) <= 300


def _seconds(call: Callable[[], object]) -> float:
    start = time.perf_counter()
    call()
    return time.perf_counter() - start


def test_scan_stays_linear_on_deep_names_and_many_links(tmp_path: Path) -> None:
    archive = tmp_path / "deep.tar"
    deep = "/".join(["a"] * 30_000)
    with tarfile.open(archive, "w", format=tarfile.PAX_FORMAT) as tar:
        for index in range(200):
            link = tarfile.TarInfo(f"l{index}")
            link.type, link.linkname = tarfile.SYMTYPE, "a"
            tar.addfile(link)
        for index in range(5):
            tar.addfile(tarfile.TarInfo(f"{deep}/{index}"), io.BytesIO(b""))
    assert _seconds(lambda: scan_archive(archive)) < 3.0


def test_member_checks_stay_linear_on_huge_names() -> None:
    assert _seconds(lambda: member_parts("/".join(["a"] * 100_000))) < 2.0
    with pytest.raises(UnsafePathError):
        member_parts("/".join(["a"] * 100_000) + "/..")
    deep_member = "/".join(["d"] * 50_000) + "/l"
    climb = "/".join([".."] * 50_000) + "/x"
    assert _seconds(lambda: link_target_parts(deep_member, climb)) < 2.0
