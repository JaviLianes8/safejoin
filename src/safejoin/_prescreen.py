"""Follow links without ever opening what they point at (Windows).

``Path.resolve()`` on Windows opens each reparse point it meets. A link that points at
a named pipe, a device or a remote share would make the resolve itself connect there,
before any containment check runs. This walk reads link targets with ``readlink``
(which opens only the link), puts each target in place of its link as text, and
decides whether the path ends inside the base. Only then may ``resolve()`` run: every
link it can meet points at a local disk path. The base is recognised by identity, so
another spelling of it (a junction to it, an 8.3 short name, a volume GUID path) is
still the base.
"""

from __future__ import annotations

import ntpath
import os
from pathlib import Path

from ._errors import InvalidPartError, SymlinkError, TraversalError
from ._inside import canonical, relative_inside
from ._paths import absolute, is_link, lstat_step
from ._text import os_reason, quoted
from ._winfinal import drive_is_remote

_MAX_HOPS = 40


def _disk_path(target: str) -> str | None:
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


def _landing(link: Path, target: str, part: str | None) -> Path:
    """Where a link points, lexically; a device target is refused."""
    disk = _disk_path(target)
    if disk is None:
        raise SymlinkError(f"link {quoted(link)} points at a device, not a file", part=part)
    drive, rest = ntpath.splitdrive(disk)
    if drive or rest.startswith(("\\", "/")):
        return canonical(absolute(Path(disk)))
    return canonical(absolute(link.parent / disk))


def _share(path: Path) -> str | None:
    """The remote share a path lives on (``\\\\host\\share`` or a mapped drive), if any."""
    # pathlib before 3.12 cuts a volume GUID drive short; ntpath does not.
    drive = ntpath.splitdrive(str(path))[0]
    if drive.startswith("\\\\") and not drive.startswith(("\\\\?\\", "\\\\.\\")):
        return drive.casefold()
    if len(drive) == 2 and drive[1] == ":" and drive_is_remote(drive):
        return drive.casefold()
    return None


def _start(
    root: Path, path: Path, home: os.stat_result | None, shares: set[str | None], part: str | None
) -> tuple[Path, tuple[str, ...], bool]:
    """Where the walk of ``path`` begins, and whether that is the base itself."""
    names = relative_inside(root, path, on_disk=True)
    if names is not None:
        return root, names, True
    drive, rest = ntpath.splitdrive(str(path))
    device = drive.startswith(("\\\\.\\", "\\\\?\\"))
    if device and not drive[4:].upper().startswith("VOLUME{"):
        raise SymlinkError(f"{quoted(path)} is a device path, not a file", part=part)
    if _share(path) not in shares:
        raise TraversalError(f"{quoted(path)} is outside the base, on another share", part=part)
    anchor = Path(drive + "\\")
    try:
        inside = home is not None and os.path.samestat(os.stat(anchor), home)
    except (OSError, ValueError):
        inside = False
    return anchor, tuple(name for name in rest.split("\\") if name), inside


def prescreen(base: Path, safe_base: Path, target: Path, part: str | None) -> tuple[str, ...]:
    """Walk ``target`` with links replaced by their targets; return its names below the base.

    Every existing component is checked with ``lstat`` and every link read with
    ``readlink``, never opened. A directory is the base when ``os.stat`` says so.
    Raises ``TraversalError`` when the walk ends outside the base (a share other than
    the base's is outside without being contacted), ``SymlinkError`` for a device
    target, a link that cannot be read or too many hops, and ``InvalidPartError`` for
    a name Windows refuses inside the base.
    """
    root = canonical(absolute(base))
    try:
        home: os.stat_result | None = os.stat(safe_base)
    except (OSError, ValueError):
        home = None
    shares = {None, _share(root), _share(canonical(safe_base))}
    path, hops, link = canonical(absolute(target)), 0, None
    while True:
        current, names, inside = _start(root, path, home, shares, part)
        mark = len(current.parts) if inside else None
        for index, name in enumerate(names):
            try:
                info = lstat_step(current, name, part)
            except (SymlinkError, InvalidPartError):
                if mark is not None:
                    raise
                info = None  # outside the base: what cannot be inspected is not trusted
            if info is None:
                return _verdict(current, names[index:], mark, link, part)
            step = current / name
            if is_link(info):
                hops += 1
                if hops > _MAX_HOPS:
                    raise SymlinkError(f"too many links below {quoted(root)} (a loop?)", part=part)
                landing = _landing(step, _readlink(step, part), part)
                path, link = landing.joinpath(*names[index + 1 :]), step
                break
            current = step
            if mark is None and home is not None and os.path.samestat(info, home):
                mark = len(current.parts)
        else:
            return _verdict(current, (), mark, link, part)


def _readlink(step: Path, part: str | None) -> str:
    try:
        return os.readlink(step)
    except OSError as exc:
        raise SymlinkError(f"cannot read link {quoted(step)}: {os_reason(exc)}", part=part) from exc


def _verdict(
    current: Path, rest: tuple[str, ...], mark: int | None, link: Path | None, part: str | None
) -> tuple[str, ...]:
    if mark is None:
        where = f"link {quoted(link)} points" if link is not None else "the path lands"
        raise TraversalError(f"{where} at {quoted(current)}, outside base", part=part)
    return (*current.parts[mark:], *rest)
