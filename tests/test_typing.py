"""The return type of ``safe_open`` follows its mode, as a strict type checker sees it."""

from __future__ import annotations

from pathlib import Path

import pytest

import safejoin

CONSUMER = """\
from safejoin import safe_open

def mode() -> str:
    return "rb"

reveal_type(safe_open("base", "a.txt"))
reveal_type(safe_open("base", "a.txt", mode="w", encoding="utf-8"))
reveal_type(safe_open("base", "a.bin", mode="rb"))
reveal_type(safe_open("base", "a.bin", mode="x+b"))
reveal_type(safe_open("base", "a", mode=mode()))
"""


def test_safe_open_is_typed_by_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api = pytest.importorskip("mypy.api")
    (tmp_path / "consumer.py").write_text(CONSUMER, encoding="utf-8")
    monkeypatch.setenv("MYPYPATH", str(Path(safejoin.__file__).resolve().parents[1]))
    cache = str(tmp_path / "cache")
    out, err, _ = api.run(["--strict", "--cache-dir", cache, str(tmp_path / "consumer.py")])
    revealed = [
        line.split("Revealed type is ")[1].replace("builtins.", "")
        for line in out.splitlines()
        if "Revealed" in line
    ]
    assert revealed == [
        '"typing.IO[str]"',
        '"typing.IO[str]"',
        '"typing.IO[bytes]"',
        '"typing.IO[bytes]"',
        '"typing.IO[Any]"',
    ], (out, err)
