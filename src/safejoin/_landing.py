"""Where Windows goes through a link, worked out without opening what it points at."""

from __future__ import annotations

import ntpath
from pathlib import Path

from ._errors import SymlinkError
from ._inside import canonical
from ._reparse import read_link, real_directory, volume_root
from ._rules import windows_problem
from ._text import os_reason, quoted


def disk_path(target: str) -> str | None:
    """Return a Win32 disk path for a link target, or ``None`` for a device target."""
    if target.startswith("\\??\\"):
        target = "\\\\?\\" + target[4:]
    if target.startswith("\\\\.\\"):
        return None
    if target.startswith("\\\\?\\"):
        rest = target[4:]
        if rest[1:2] == ":":
            return rest
        if rest[:4].upper() == "UNC\\":
            return "\\\\" + rest[4:]
        if rest[:7].upper() == "VOLUME{":
            return target
        return None
    return target


def _anchor(link: Path, target: str, relative: bool, part: str | None) -> tuple[str, list[str]]:
    """The root a target is read from, and every name below that root, in order."""
    if not relative:
        disk = disk_path(target) if target.startswith("\\??\\") else None
        if disk is None:
            raise SymlinkError(f"link {quoted(link)} points at a device, not a file", part=part)
        drive, rest = ntpath.splitdrive(disk)
        return drive, rest.split("\\")
    if target.startswith("\\\\"):
        raise SymlinkError(f"link {quoted(link)} has a target Windows reads otherwise", part=part)
    try:
        here = str(canonical(Path(real_directory(str(link.parent)))))
        root = str(canonical(Path(volume_root(here)))).rstrip("\\")
    except OSError as exc:
        message = f"cannot place link {quoted(link)}: {os_reason(exc)}"
        raise SymlinkError(message, part=part) from exc
    if not here.casefold().startswith(root.casefold()):
        raise SymlinkError(f"cannot place link {quoted(link)} on its volume", part=part)
    inner = [] if target.startswith("\\") else here[len(root) :].split("\\")
    return root, inner + target.split("\\")


def landing(link: Path, part: str | None) -> tuple[Path, bool]:
    """Return where a link leads and whether the walk must stop short of it.

    An absolute target is an object path: only a disk, a share or a volume is
    followed, anything else counts as a device. A relative target is read from the
    link's real directory, and one that starts with a backslash from the root of the
    link's own volume, which on a substituted or mapped drive is not that drive's root.
    ``..`` is applied by name, as Windows does, and one that climbs above the volume
    is refused, as Windows refuses it.

    Windows follows a target with no Win32 rewriting: ``x.`` keeps its dot and ``NUL``
    is a plain name there, while ``lstat`` of the same text would look at ``x`` or at
    the NUL device. For such a name the directory above it is returned with ``True``:
    the walk can place that directory but must not vouch for what lies below.
    """
    try:
        target, relative = read_link(str(link))
    except OSError as exc:
        raise SymlinkError(f"cannot read link {quoted(link)}: {os_reason(exc)}", part=part) from exc
    root, names = _anchor(link, target, relative, part)
    stack: list[str] = []
    for name in names:
        if name in ("", "."):
            continue
        if name != "..":
            stack.append(name)
        elif stack:
            stack.pop()
        else:
            raise SymlinkError(f"link {quoted(link)} climbs above its volume", part=part)
    for depth, name in enumerate(stack):
        if windows_problem(name) is not None:
            return canonical(Path(root + "\\", *stack[:depth])), True
    return canonical(Path(root + "\\", *stack)), False
