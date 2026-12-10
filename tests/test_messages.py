"""Error messages stay short and quote at most 60 characters of any untrusted input."""

from __future__ import annotations

import io
import pickle
import tarfile
from collections.abc import Callable
from pathlib import Path

import pytest

import safejoin
from safejoin import (
    UnsafePathError,
    check_part,
    is_within,
    link_target_parts,
    member_parts,
    safe_join,
    safe_link_target,
    safe_member_path,
    safe_open,
)
from safejoin._scan import scan_archive

HUGE = "Q" * 50_000
LIMIT = 300


def _hostile(tmp: Path) -> list[Callable[[], object]]:
    calls: list[Callable[[], object]] = [
        lambda: check_part(HUGE + "\x00"),
        lambda: check_part("/" + HUGE),
        lambda: check_part(HUGE + ":s", windows_rules=True),
        lambda: check_part("a/" + HUGE + ".", windows_rules=True),
        lambda: safe_join(tmp, "../" + HUGE),
        lambda: safe_join(tmp, "a", "../../" + HUGE, resolve=False),
        lambda: safe_join(tmp, HUGE + "/../../x"),
        lambda: safe_join(str(tmp) + "\x00" + HUGE, "x"),
        lambda: safe_join(tmp, "x", symlinks=HUGE),  # type: ignore[arg-type]
        lambda: safe_join(tmp, b"x" * 1000),  # type: ignore[arg-type]
        lambda: safe_join(tmp, "/".join(["a"] * 3000) + "/" + "b" * 400),
        lambda: member_parts("../" + HUGE),
        lambda: member_parts(HUGE + "/CON"),
        lambda: member_parts("./" * 20_000),
        lambda: link_target_parts("a/" + HUGE, "../../" + HUGE),
        lambda: link_target_parts("a", HUGE, hard=True) and link_target_parts("a", ".", hard=True),
        lambda: safe_member_path(tmp, "/" + HUGE),
        lambda: safe_link_target(tmp, "a", "../" + HUGE),
        lambda: safe_open(tmp, "x", mode=HUGE),
        lambda: safe_open(tmp, "x", encoding=HUGE),
        lambda: safe_open(tmp, "x", errors=HUGE),
        lambda: safe_open(tmp, "x", newline=HUGE),
        lambda: safe_open(tmp, "missing-dir", HUGE),
    ]
    return calls


def test_every_refusal_is_short_and_cuts_the_input(tmp_path: Path) -> None:
    raised = 0
    for number, call in enumerate(_hostile(tmp_path)):
        try:
            call()
        except (ValueError, TypeError, LookupError, OSError) as exc:
            text = str(exc)
            assert len(text) <= LIMIT, (number, len(text))
            assert "Q" * 61 not in text, number
            raised += 1
    assert raised >= 20


def test_the_part_attribute_keeps_the_whole_input(tmp_path: Path) -> None:
    with pytest.raises(UnsafePathError) as caught:
        safe_join(tmp_path, "../" + HUGE)
    assert caught.value.part == "../" + HUGE
    assert len(str(caught.value)) < 200


def test_scan_problems_quote_names_briefly(tmp_path: Path) -> None:
    archive = tmp_path / "long.tar"
    with tarfile.open(archive, "w") as tar:
        info = tarfile.TarInfo("../" + HUGE)
        tar.addfile(info, io.BytesIO(b""))
    count, problems = scan_archive(archive)
    assert count == 1
    assert len(problems) == 1
    assert len(problems[0]) <= LIMIT * 2
    assert "Q" * 61 not in problems[0]


def test_is_within_never_raises_on_huge_input(tmp_path: Path) -> None:
    assert is_within(tmp_path, tmp_path / HUGE[:200]) is True
    assert is_within(tmp_path, "/" + HUGE) is False


@pytest.mark.parametrize(
    "error",
    [
        safejoin.UnsafePathError,
        safejoin.AbsolutePartError,
        safejoin.TraversalError,
        safejoin.InvalidPartError,
        safejoin.SymlinkError,
    ],
)
def test_errors_belong_to_the_public_module_and_survive_pickling(
    error: type[UnsafePathError],
) -> None:
    assert error.__module__ == "safejoin"
    copy = pickle.loads(pickle.dumps(error("message", part="p")))
    assert (type(copy), str(copy), copy.part, copy.reason) == (
        error,
        "message",
        "p",
        error.reason,
    )
