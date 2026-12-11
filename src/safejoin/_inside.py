"""Containment: whether a path is the base or lies below it."""

from __future__ import annotations

import os
import string
from pathlib import PurePath, PureWindowsPath
from typing import TypeVar

_P = TypeVar("_P", bound=PurePath)
_ASCII_UPPER = str.maketrans(string.ascii_lowercase, string.ascii_uppercase)


def canonical(path: _P) -> _P:
    """Drop a Win32 extended-length prefix so the same location compares equal."""
    text = str(path)
    if text.startswith("\\\\?\\UNC\\"):
        return type(path)("\\\\" + text[8:])
    if text.startswith("\\\\?\\") and len(text) >= 6 and text[5] == ":":
        return type(path)(text[4:])
    return path


def _same_directory(base: PurePath, head: tuple[str, ...]) -> bool:
    """Ask the OS whether two spellings that differ only in case open the same directory.

    Case rules are per volume and, on NTFS, per directory, and NTFS does not fold case
    the way Python does (``K`` and the Kelvin sign are two names there), so text alone
    cannot decide. Only spellings equal under ``casefold`` get here, which keeps the
    ``stat`` on the base's own volume.
    """
    if [part.casefold() for part in base.parts] != [part.casefold() for part in head]:
        return False
    try:
        return os.path.samestat(os.stat(base), os.stat(type(base)(*head)))
    except (OSError, ValueError):
        return False


def relative_inside(
    base: PurePath, target: PurePath, *, on_disk: bool = False
) -> tuple[str, ...] | None:
    """Return target's components below base, or ``None`` when it is not inside.

    Both paths must already be normalised; any leftover ``..`` counts as outside.
    Lexically (the default) components must match exactly, except that on Windows
    paths ASCII letters match in either case. With ``on_disk=True`` the paths name
    things that exist, as ``resolve()`` returns them: an exact match is the same
    directory, and a spelling that differs only in case is inside only when ``stat``
    shows it is the very same directory as the base.
    """
    base, target = canonical(base), canonical(target)
    base_parts, target_parts = base.parts, target.parts
    if len(target_parts) < len(base_parts):
        return None
    head = target_parts[: len(base_parts)]
    if head != base_parts:
        if on_disk:
            if not _same_directory(base, head):
                return None
        elif not isinstance(base, PureWindowsPath) or [
            part.translate(_ASCII_UPPER) for part in head
        ] != [part.translate(_ASCII_UPPER) for part in base_parts]:
            return None
    rest = target_parts[len(base_parts) :]
    return None if ".." in rest else rest


def contains(base: PurePath, target: PurePath, *, on_disk: bool = False) -> bool:
    """True when target equals base or lies below it (see ``relative_inside``)."""
    return relative_inside(base, target, on_disk=on_disk) is not None
