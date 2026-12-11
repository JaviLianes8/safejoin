"""Audit every member name and link of a zip or tar archive without extracting it."""

from __future__ import annotations

import lzma
import os
import stat
import sys
import tarfile
import unicodedata
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import IO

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


def _open_regular(text: str) -> IO[bytes]:
    """Open the archive only if it is a regular file: a FIFO or a device would block."""
    if not stat.S_ISREG(os.stat(text).st_mode):
        raise ValueError(f"cannot read {quoted(text)}: not a regular file")
    if sys.platform == "win32":
        fd = os.open(text, os.O_RDONLY | os.O_BINARY)
    else:
        fd = os.open(text, os.O_RDONLY | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"cannot read {quoted(text)}: not a regular file")
        if sys.platform != "win32":
            os.set_blocking(fd, True)
    except BaseException:
        os.close(fd)
        raise
    return os.fdopen(fd, "rb")


def _zip_entries(handle: IO[bytes]) -> list[_Entry]:
    entries: list[_Entry] = []
    with zipfile.ZipFile(handle) as archive:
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


def _open_tar(handle: IO[bytes], text: str) -> tarfile.TarFile:
    try:
        return tarfile.open(fileobj=handle, mode="r:*")
    except tarfile.TarError as exc:
        raise ValueError(f"cannot read {quoted(text)}: not a zip or tar archive") from exc


def _tar_entries(handle: IO[bytes], text: str) -> list[_Entry]:
    entries: list[_Entry] = []
    with _open_tar(handle, text) as archive:
        for info in archive.getmembers():
            link = info.linkname if (info.issym() or info.islnk()) else None
            special = info.ischr() or info.isblk() or info.isfifo()
            entries.append(_Entry(info.name, link, info.islnk(), special))
    return entries


def _key(piece: str) -> str:
    """Fold a name the way the most forgiving filesystem would match it.

    Windows and macOS ignore case and macOS ignores normalisation, so ``A`` and ``a``
    may be one directory once extracted. Folding too much only reports more chains.
    """
    return unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", piece).casefold())


@dataclass
class _Links:
    """Symlink member paths as a tree, so a prefix lookup is linear in the path length."""

    children: dict[str, _Links] = field(default_factory=dict)
    is_link: bool = False

    def add(self, pieces: tuple[str, ...]) -> None:
        node = self
        for piece in pieces:
            node = node.children.setdefault(_key(piece), _Links())
        node.is_link = True

    def passes_through(self, pieces: tuple[str, ...]) -> bool:
        """True when a proper prefix of ``pieces`` is a symlink member."""
        node = self
        for piece in pieces[:-1]:
            child = node.children.get(_key(piece))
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
    path passes through an earlier symlink member (names compared ignoring case and
    normalisation, as an extracting filesystem may), and zip members whose local
    header does not match the central directory. Nothing is extracted or written.
    Raises ``ValueError`` when the file is not a regular file or not a readable zip
    or tar archive.
    """
    text = os.fspath(path)
    try:
        with _open_regular(text) as handle:
            if zipfile.is_zipfile(handle):
                entries = _zip_entries(handle)
            else:
                handle.seek(0)
                entries = _tar_entries(handle, text)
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
