"""Audit every member name and link of a zip or tar archive without extracting it."""

from __future__ import annotations

import lzma
import os
import stat
import tarfile
import zipfile
import zlib
from dataclasses import dataclass, field

from ._archive import link_target_parts, member_parts
from ._errors import UnsafePathError
from ._text import brief, quoted

_ZIP_LINK_LIMIT = 4096
_READ_ERRORS = (
    tarfile.TarError,
    zipfile.BadZipFile,
    EOFError,
    NotImplementedError,
    RuntimeError,
    zlib.error,
    lzma.LZMAError,
    # A damaged directory can make zipfile seek to a negative offset (EINVAL).
    OSError,
)


@dataclass
class _Entry:
    name: str
    target: str | None = None
    hard: bool = False
    special: bool = False
    problem: str | None = None


def _zip_entries(path: str) -> list[_Entry]:
    entries: list[_Entry] = []
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            entry = _Entry(info.filename)
            try:
                # Opening a member compares its local header name with the central
                # directory name; streaming unzip tools trust the local one.
                with archive.open(info) as member:
                    if stat.S_ISLNK(info.external_attr >> 16):
                        raw = member.read(_ZIP_LINK_LIMIT + 1)
                        if len(raw) > _ZIP_LINK_LIMIT:
                            raise zipfile.BadZipFile("oversized symlink target")
                        entry.target = raw.decode("utf-8", "surrogateescape")
            except _READ_ERRORS as exc:
                entry.problem = f"cannot verify member: {brief(exc)}"
            entries.append(entry)
    return entries


def _tar_entries(path: str) -> list[_Entry]:
    entries: list[_Entry] = []
    with tarfile.open(path, mode="r:*") as archive:
        for info in archive.getmembers():
            link = info.linkname if (info.issym() or info.islnk()) else None
            special = info.ischr() or info.isblk() or info.isfifo()
            entries.append(_Entry(info.name, link, info.islnk(), special))
    return entries


@dataclass
class _Links:
    """Symlink member paths as a tree, so a prefix lookup is linear in the path length."""

    children: dict[str, _Links] = field(default_factory=dict)
    is_link: bool = False

    def add(self, pieces: tuple[str, ...]) -> None:
        node = self
        for piece in pieces:
            node = node.children.setdefault(piece, _Links())
        node.is_link = True

    def passes_through(self, pieces: tuple[str, ...]) -> bool:
        """True when a proper prefix of ``pieces`` is a symlink member."""
        node = self
        for piece in pieces[:-1]:
            child = node.children.get(piece)
            if child is None:
                return False
            if child.is_link:
                return True
            node = child
        return False


def _check(entry: _Entry, links: _Links) -> str | None:
    if entry.problem is not None:
        return entry.problem
    pieces = member_parts(entry.name)
    if entry.special:
        return "device or FIFO member"
    if links.passes_through(pieces):
        return "its path passes through an earlier symlink member"
    if entry.target is None:
        return None
    landing = link_target_parts(entry.name, entry.target, hard=entry.hard)
    if not entry.hard:
        links.add(pieces)
        if not landing:
            return "symlink to the archive root"
    if links.passes_through((*landing, "")):
        return "its link target passes through an earlier symlink member"
    return None


def scan_archive(path: str | os.PathLike[str]) -> tuple[int, list[str]]:
    """Return the member count and a list of problems, one line per unsafe member.

    Member names go through ``member_parts`` and link targets through
    ``link_target_parts``. Also reported: device and FIFO members (PEP 706's ``data``
    filter refuses them), symlinks to the archive root, members or link targets whose
    path passes through an earlier symlink member, and zip members whose local header
    does not match the central directory. Nothing is extracted or written. Raises
    ``ValueError`` when the file is not a readable zip or tar archive.
    """
    text = os.fspath(path)
    try:
        entries = _zip_entries(text) if zipfile.is_zipfile(text) else _tar_entries(text)
    except _READ_ERRORS as exc:
        raise ValueError(
            f"cannot read {quoted(text)} as a zip or tar archive: {brief(exc)}"
        ) from exc
    links = _Links()
    problems: list[str] = []
    for entry in entries:
        try:
            problem = _check(entry, links)
        except UnsafePathError as exc:
            problem = str(exc)
        if problem is not None:
            problems.append(f"{quoted(entry.name)}: {problem}")
    return len(entries), problems
