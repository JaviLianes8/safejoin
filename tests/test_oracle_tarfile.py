"""Cross-check against an independent oracle: the standard library's PEP 706 ``data`` filter.

``tarfile.data_filter`` was written separately from this package. Whatever it refuses
for leaving the destination or being absolute, ``member_parts`` and
``link_target_parts`` refuse too; whatever they accept, the filter accepts and lands
in the same place. The filter is laxer by design (it strips a leading ``/`` and knows
nothing of Windows names), so only that direction is asserted.
"""

from __future__ import annotations

import os
import random
import tarfile
from pathlib import Path

import pytest
from hostile import NAMES, PAYLOADS

from safejoin import UnsafePathError, link_target_parts, member_parts

data_filter = getattr(tarfile, "data_filter", None)
pytestmark = pytest.mark.skipif(data_filter is None, reason="this Python has no tarfile filters")
_TOKENS = ["a", "b", "..", ".", "", "/", "\\", "C:", "x.", "CON", "~", "a b", "é"]
_REFUSALS = ("AbsolutePathError", "OutsideDestinationError", "AbsoluteLinkError")
_LINK_REFUSALS = ("LinkOutsideDestinationError", *_REFUSALS)


def _names(seed: int, count: int) -> list[str]:
    rng = random.Random(seed)
    made = ["/".join(rng.choice(_TOKENS) for _ in range(rng.randint(1, 6))) for _ in range(count)]
    return [*PAYLOADS, *NAMES, *made]


def _filter(info: tarfile.TarInfo, dest: Path) -> str | None:
    """Return the filter's refusal class name, or ``None`` when it accepts."""
    assert data_filter is not None
    try:
        data_filter(info, str(dest))
    except tarfile.FilterError as exc:
        return type(exc).__name__
    except (ValueError, OSError) as exc:
        # The filter itself fails: across drives on Windows ("C:x"), or a name too long
        # for realpath on Linux. It gave no answer, so there is nothing to compare.
        return type(exc).__name__
    return None


def _plain(text: str) -> bool:
    # Names the filter reads the same way on every platform: no backslash, no NUL.
    return "\\" not in text and "\x00" not in text


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_member_names_agree_with_the_data_filter(tmp_path: Path, seed: int) -> None:
    dest = tmp_path.resolve()
    accepted = refused = 0
    for name in _names(seed, 3000):
        if "\x00" in name:
            continue
        verdict = _filter(tarfile.TarInfo(name), dest)
        try:
            parts = member_parts(name)
        except UnsafePathError:
            refused += 1
            continue
        accepted += 1
        assert verdict not in _REFUSALS, (name, verdict)
        if _plain(name) and verdict is None:
            assert dest.joinpath(*parts) == Path(os.path.realpath(dest / name)), name
    assert accepted > 500 and refused > 500


@pytest.mark.parametrize("hard", [False, True])
@pytest.mark.parametrize("seed", [3, 4])
def test_link_targets_agree_with_the_data_filter(tmp_path: Path, seed: int, hard: bool) -> None:
    dest = tmp_path.resolve()
    rng = random.Random(seed)
    accepted = 0
    for target in _names(seed, 2000):
        if not _plain(target):
            continue
        member = rng.choice(["l", "d/l", "d/e/l"])
        info = tarfile.TarInfo(member)
        info.type = tarfile.LNKTYPE if hard else tarfile.SYMTYPE
        info.linkname = target
        verdict = _filter(info, dest)
        try:
            link_target_parts(member, target, hard=hard)
        except UnsafePathError:
            continue
        accepted += 1
        assert verdict not in _LINK_REFUSALS, (member, target, verdict)
    assert accepted > 100


def test_the_filter_refusals_are_all_refused_here(tmp_path: Path) -> None:
    dest = tmp_path.resolve()
    seen = 0
    for name in _names(5, 3000):
        if "\x00" in name or _filter(tarfile.TarInfo(name), dest) not in _REFUSALS:
            continue
        seen += 1
        with pytest.raises(UnsafePathError):
            member_parts(name)
    assert seen > 100
