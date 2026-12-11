"""Hostile parts as long as a path can be cost time in proportion to their length."""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from pathlib import Path

from safejoin import UnsafePathError, safe_join


def _best(call: Callable[[], object]) -> float:
    times = []
    for _ in range(3):
        start = time.perf_counter()
        with contextlib.suppress(UnsafePathError):
            call()
        times.append(time.perf_counter() - start)
    return min(times)


def _scales_linearly(make: Callable[[int], Callable[[], object]]) -> None:
    sizes = (4000, 8000, 16000, 32000)
    times = [_best(make(size)) for size in sizes]
    # Linear is about 8 times the smallest; the quadratic walk was 30 to 60 times.
    assert times[-1] < 16 * max(times[0], 0.005), times


def test_symlinks_deny_is_linear_below_a_missing_name(tmp_path: Path) -> None:
    _scales_linearly(lambda n: lambda: safe_join(tmp_path, "a/" * n, symlinks="deny"))


def test_symlinks_deny_is_linear_in_and_out_of_a_real_directory(tmp_path: Path) -> None:
    (tmp_path / "d").mkdir()
    _scales_linearly(lambda n: lambda: safe_join(tmp_path, "d/../" * n, symlinks="deny"))
