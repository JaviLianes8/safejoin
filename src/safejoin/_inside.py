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


def resolved_inside(base: PurePath, target: PurePath) -> tuple[str, ...] | None:
    """``relative_inside(on_disk=True)`` for a target ``resolve()`` returned, by identity.

    One directory can come back from ``resolve()`` spelled two ways: a base written
    ``\\\\localhost\\D$\\x`` or on a mapped drive stays so, while a link inside it to
    ``D:\\x\\sub`` resolves to the local spelling. When the text does not match, each
    leading directory of the target is compared with the base by ``os.stat``. Callers
    pass only paths whose links were already followed to a local disk (on Windows the
    prescreen proved it), so no ``stat`` here reaches a pipe or another share.
    """
    names = relative_inside(base, target, on_disk=True)
    if names is not None:
        return names
    try:
        home = os.stat(base)
    except (OSError, ValueError):
        return None
    parts = canonical(target).parts
    for depth in range(1, len(parts) + 1):
        try:
            info = os.stat(type(target)(*parts[:depth]))
        except (OSError, ValueError):
            return None
        if os.path.samestat(info, home):
            rest = parts[depth:]
            return None if ".." in rest else rest
    return None
