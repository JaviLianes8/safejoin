"""Low-level path helpers: resolution and link inspection."""

from __future__ import annotations

import errno
import os
import stat
import sys
from pathlib import Path

from ._errors import InvalidPartError, SymlinkError, TraversalError
from ._inside import canonical, relative_inside
from ._text import os_reason, quoted

# Reparse tags with this bit set are name surrogates: symlinks and junctions (mount
# points). Other reparse points, such as cloud placeholders, are ordinary files.
_NAME_SURROGATE = 0x20000000
# ERROR_INVALID_NAME and ERROR_BAD_PATHNAME: Windows refuses the name itself.
INVALID_NAME_ERRORS = (123, 161)


def absolute(path: Path) -> Path:
    """Lexically absolute and normalised: ``..`` collapsed, filesystem untouched."""
    return Path(os.path.abspath(path))


def _resolve(path: Path) -> Path:
    """``path.resolve()``, but on Windows only the part that exists goes through the OS.

    Windows resolves a path whose tail is missing by asking for the final path of
    every shorter prefix in turn, each one the whole path long: quadratic in the
    length (20 seconds for a 32,000 character path). ``ntpath.realpath`` normalises
    lexically first, so the missing tail holds no ``..`` and can be appended as is
    once the existing head is resolved. POSIX ``realpath`` is linear enough as it is.
    """
    if sys.platform != "win32":
        return path.resolve()
    parts = Path(os.path.abspath(path)).parts
    depth = 1
    while depth < len(parts):
        try:
            os.lstat(Path(*parts[: depth + 1]))
        except (FileNotFoundError, NotADirectoryError):
            break
        except (OSError, ValueError):
            return path.resolve()
        depth += 1
    if depth >= len(parts):
        return path.resolve()
    return Path(*parts[:depth]).resolve().joinpath(*parts[depth:])


def resolved(path: Path, part: str | None = None) -> Path:
    """``Path.resolve()`` with loops and resolution failures reported as SymlinkError."""
    try:
        return _resolve(path)
    except OSError as exc:
        if exc.errno == errno.ENAMETOOLONG:
            message = f"{quoted(path)} is too long for this system"
            raise InvalidPartError(message, part=part) from exc
        raise SymlinkError(f"cannot resolve {quoted(path)}: {os_reason(exc)}", part=part) from exc
    except (RuntimeError, ValueError) as exc:
        # ValueError: a path longer than Windows accepts at all.
        raise SymlinkError(f"cannot resolve {quoted(path)}: {os_reason(exc)}", part=part) from exc


def is_link(info: os.stat_result) -> bool:
    """True for a symlink, or on Windows a junction or other name-surrogate reparse point."""
    if stat.S_ISLNK(info.st_mode):
        return True
    return bool(getattr(info, "st_reparse_tag", 0) & _NAME_SURROGATE)


def lstat_or_none(path: Path, part: str | None = None) -> os.stat_result | None:
    """``lstat`` that returns ``None`` for a missing path and raises typed errors.

    A name Windows refuses raises ``InvalidPartError``; any other failure to inspect
    an existing path raises ``SymlinkError``, because the path cannot be verified.
    """
    try:
        return os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except ValueError as exc:
        raise InvalidPartError(
            f"{quoted(path)} cannot be a file name on this system", part=part
        ) from exc
    except OSError as exc:
        if getattr(exc, "winerror", None) in INVALID_NAME_ERRORS:
            raise InvalidPartError(f"{quoted(path)} is not a valid name", part=part) from exc
        if exc.errno == errno.ENAMETOOLONG:
            message = f"{quoted(path)} is too long for this system"
            raise InvalidPartError(message, part=part) from exc
        raise SymlinkError(f"cannot inspect {quoted(path)}: {os_reason(exc)}", part=part) from exc


def lstat_step(parent: Path, name: str, part: str | None = None) -> os.stat_result | None:
    """``lstat_or_none(parent / name)``, refusing a Windows stream of a link.

    Windows opens ``lnk:s`` by following ``lnk`` and opening stream ``s`` of whatever
    it points at, yet ``lstat`` of the whole name finds nothing, so a walk that stopped
    there would never see the link. The file a stream belongs to is checked instead.
    """
    if sys.platform == "win32" and ":" in name:
        host = name.split(":", 1)[0]
        info = lstat_or_none(parent / host, part) if host not in ("", ".", "..") else None
        if info is not None and is_link(info):
            raise SymlinkError(f"{quoted(parent / name)} is a stream of a link", part=part)
    return lstat_or_none(parent / name, part)


def first_link_below(base: Path, target: Path, part: str | None = None) -> Path | None:
    """Return the first existing component strictly below base that is a link.

    Components are checked with ``lstat`` from the base down and the walk stops at
    the first one that does not exist.
    """
    parts = relative_inside(base, target, on_disk=True)
    if parts is None:
        raise TraversalError(f"path {quoted(target)} is not inside base {quoted(base)}", part=part)
    current = canonical(base)
    for name in parts:
        info = lstat_step(current, name, part)
        current = current / name
        if info is None:
            return None
        if is_link(info):
            return current
    return None


def first_link_as_written(base: Path, steps: list[tuple[str, str]]) -> tuple[Path, str] | None:
    """Like ``first_link_below`` but over ``(component, part)`` pairs as written.

    ``lnk/../x`` checks ``lnk`` before stepping back, so a link that is only passed
    through still counts. Returns the link and the part it came from. Below a missing
    component nothing exists, so ``lstat`` is skipped until a ``..`` climbs back out:
    that keeps the walk linear in the number of components.
    """
    current, missing = canonical(base), 0
    for name, part in steps:
        if name in ("", "."):
            continue
        if name == "..":
            current, missing = current.parent, max(missing - 1, 0)
            continue
        if missing:
            current, missing = current / name, missing + 1
            continue
        info = lstat_step(current, name, part)
        current = current / name
        if info is None:
            missing = 1
        elif is_link(info):
            return current, part
    return None
