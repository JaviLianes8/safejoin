"""The return type of ``safe_open`` follows its mode, as a strict type checker sees it."""

from __future__ import annotations

import sys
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
    source = Path(safejoin.__file__).resolve().parents[1]
    # An installed wheel is found through site-packages, which mypy refuses in MYPYPATH.
    if source.name != "site-packages":
        monkeypatch.setenv("MYPYPATH", str(source))
    cache = str(tmp_path / "cache")
    args = ["--strict", "--python-executable", sys.executable, "--cache-dir", cache]
    out, err, _ = api.run([*args, str(tmp_path / "consumer.py")])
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
