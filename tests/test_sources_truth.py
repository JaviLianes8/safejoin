"""Facts re-read from the public sources in tests/fixtures/sources (see MANIFEST.json).

The copies are fetched by ``scripts/fetch_sources.py`` and never committed; these tests
skip when they are absent. Only facts are read from them (names, characters, rules).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from safejoin import RESERVED_NAMES, InvalidPartError, UnsafePathError, check_part, member_parts

_FOLDER = Path(__file__).resolve().parent / "fixtures" / "sources"


def _source(name: str) -> str:
    path = _FOLDER / name
    if not path.is_file():
        pytest.skip(f"{name} not fetched; run scripts/fetch_sources.py")
    manifest = json.loads((_FOLDER / "MANIFEST.json").read_text(encoding="utf-8"))
    entry = next(item for item in manifest["files"] if item["file"] == name)
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == entry["sha256"], "copy differs from manifest"
    return data.decode("utf-8")


def test_the_manifest_records_url_date_size_hash_and_licence() -> None:
    manifest = json.loads((_FOLDER / "MANIFEST.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        assert entry["url"].startswith("https://")
        assert set(entry) == {"file", "url", "fetched", "size", "sha256", "licence"}


def _reserved_from_microsoft() -> list[str]:
    text = _source("ms-naming-a-file.md")
    line = next(row for row in text.splitlines() if row.strip().startswith("CON, PRN, AUX, NUL"))
    names = re.split(r",\s*(?:and\s+)?", line.split(".")[0].strip())
    return [name.strip() for name in names]


def test_every_name_microsoft_reserves_is_in_reserved_names() -> None:
    names = _reserved_from_microsoft()
    assert len(names) == 28
    assert set(names) <= RESERVED_NAMES
    for name in names:
        for spelled in (name, name.lower(), name + ".txt", name + ".tar.gz"):
            with pytest.raises(InvalidPartError):
                check_part(spelled, windows_rules=True)


def test_every_character_microsoft_reserves_is_refused() -> None:
    text = _source("ms-naming-a-file.md")
    block = text.split("The following reserved characters:")[1].split("Integer value zero")[0]
    characters = re.findall(r"^\s*-\s+\\?(\S)\s+\(", block, re.MULTILINE)
    assert sorted(characters) == sorted('<>:"/\\|?*')
    for char in characters:
        if char in "/\\":
            # Separators split the name instead; both count under Windows rules.
            assert member_parts(f"a{char}b") == ("a", "b")
            continue
        # ":" after one letter reads as a drive (AbsolutePartError); the rest are invalid.
        with pytest.raises(UnsafePathError):
            check_part(f"a{char}b", windows_rules=True)
        with pytest.raises(UnsafePathError):
            member_parts(f"a{char}b")
    assert "range from 1 through 31" in text
    for code in range(1, 32):
        with pytest.raises(InvalidPartError):
            check_part(f"a{chr(code)}b", windows_rules=True)


def test_microsoft_says_a_trailing_dot_or_space_is_not_kept() -> None:
    text = _source("ms-naming-a-file.md")
    assert "Do not end a file or directory name with a space or a period" in text
    for name in ("a.", "a ", "secret.txt.", "dir ."):
        with pytest.raises(InvalidPartError):
            check_part(name, windows_rules=True)


def test_pep_706_data_filter_rules_hold_for_member_names() -> None:
    text = _source("pep-0706.rst")
    assert "Refuse to extract files with absolute paths" in text
    assert "would end up outside the destination" in text
    assert "Refuse to extract device files (including pipes)" in text
    for name in ("../x", "a/../../x", "/etc/passwd", "C:/x", "C:x", "\\\\host\\share\\x"):
        with pytest.raises(ValueError):
            member_parts(name)
