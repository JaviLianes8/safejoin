"""The fast resolve agrees with ``Path.resolve()`` and stays linear on long missing tails."""

from __future__ import annotations

import random
import sys
import time
from pathlib import Path

import pytest
from conftest import Tree

from safejoin import is_within, safe_join
from safejoin._paths import _resolve

NAMES = ["sub", "deep", "junc", "junc_in", "sl", "sl_in", "dangling", "up", "file.txt", "m", ".."]


def _walks(seed: int, count: int) -> list[list[str]]:
    rng = random.Random(seed)
    return [[rng.choice(NAMES) for _ in range(rng.randint(1, 7))] for _ in range(count)]


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_matches_path_resolve_through_real_links(shared_tree: Tree, seed: int) -> None:
    compared = 0
    for names in _walks(seed, 400):
        path = shared_tree.base.joinpath(*names)
        try:
            expected = path.resolve()
        except (OSError, RuntimeError):
            continue
        assert _resolve(path) == expected, names
        compared += 1
    assert compared > 300


def test_matches_path_resolve_on_missing_tails_with_climbs(shared_tree: Tree) -> None:
    base = shared_tree.base
    for tail in [
        ("m", ".."),
        ("m", "..", ".."),
        ("m", "n", "..", "..", "..", "sub"),
        ("m", ".", "x"),
    ]:
        for head in [(), ("sub",), ("sub", "deep"), ("sl_in",)]:
            path = base.joinpath(*head, *tail)
            assert _resolve(path) == path.resolve(), (head, tail)


def test_a_relative_path_resolves_like_path_resolve(
    shared_tree: Tree, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(shared_tree.base)
    for text in ["sub", "missing/x", "sub/../file.txt", "../out/x"]:
        assert _resolve(Path(text)) == Path(text).resolve(), text


def _timed(call: object) -> float:
    start = time.perf_counter()
    call()  # type: ignore[operator]
    return time.perf_counter() - start


def test_a_long_missing_tail_costs_linear_time(tmp_path: Path) -> None:
    # 4000 components resolve in about a millisecond; the quadratic path took seconds.
    long_part = "/".join(["a"] * 4000)
    assert _timed(lambda: safe_join(tmp_path, long_part)) < 1.0
    assert _timed(lambda: safe_join(tmp_path, *(["a"] * 4000), symlinks="deny")) < 1.0
    assert _timed(lambda: is_within(tmp_path, tmp_path / long_part)) < 1.0
    assert _timed(lambda: safe_join(tmp_path, *(["a"] * 4000), resolve=False)) < 1.0


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 drops trailing dots and spaces")
def test_a_missing_name_resolves_to_where_windows_stores_it(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    for written in ["x.", "y ", "z. ", "sub/w."]:
        path = tmp_path / written
        predicted = _resolve(path)
        with open(path, "x"):
            pass
        stored = [entry for entry in predicted.parent.iterdir() if entry.is_file()]
        assert stored == [predicted], written
        stored[0].unlink()
