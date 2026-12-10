"""Low-level path helpers: canonical comparison, containment and link inspection."""

from __future__ import annotations

import os
import stat
from pathlib import Path, PureWindowsPath

from ._errors import InvalidPartError, SymlinkError, TraversalError
from ._text import os_reason, quoted

# Reparse tags with this bit set are name surrogates: symlinks and junctions (mount
# points). Other reparse points, such as cloud placeholders, are ordinary files.
_NAME_SURROGATE = 0x20000000
# ERROR_INVALID_NAME and ERROR_BAD_PATHNAME: Windows refuses the name itself.
INVALID_NAME_ERRORS = (123, 161)


def canonical(path: Path) -> Path:
    """Drop a Win32 extended-length prefix so the same location compares equal."""
    text = str(path)
    if text.startswith("\\\\?\\UNC\\"):
        return Path("\\\\" + text[8:])
    if text.startswith("\\\\?\\") and len(text) >= 6 and text[5] == ":":
        return Path(text[4:])
    return path


def relative_inside(base: Path, target: Path) -> tuple[str, ...] | None:
    """Return target's components below base, or ``None`` when it is not inside.

    The comparison is lexical on already-normalised paths, case-insensitive on
    Windows, and any leftover ``..`` component counts as outside.
    """
    # Compared part by part: PurePath.relative_to scans every parent, quadratic in depth.
    base_parts, target_parts = canonical(base).parts, canonical(target).parts
    if len(target_parts) < len(base_parts):
        return None
    windows = isinstance(base, PureWindowsPath)
    for mine, theirs in zip(base_parts, target_parts):
        if mine != theirs and not (windows and mine.lower() == theirs.lower()):
            return None
    rest = target_parts[len(base_parts) :]
    return None if ".." in rest else rest


def contains(base: Path, target: Path) -> bool:
    """True when target equals base or lies below it."""
    return relative_inside(base, target) is not None


def absolute(path: Path) -> Path:
    """Lexically absolute and normalised: ``..`` collapsed, filesystem untouched."""
    return Path(os.path.abspath(path))


def _resolve(path: Path) -> Path:
    """``path.resolve()``, but only the part that exists goes through the OS.

    The non-strict resolve of a long path whose tail is missing costs one system call
    per component, each on the whole path: quadratic in the length. Walking down from
    the root stops at the first missing component, the missing tail is collapsed
    lexically (which is what ``resolve`` does with it), and only the existing head is
    resolved. Any other error falls back to ``resolve()`` itself.
    """
    parts = path.absolute().parts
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
    names: list[str] = []
    climbs = 0
    for name in parts[depth:]:
        if name == "..":
            if names:
                names.pop()
            else:
                climbs += 1
        elif name not in ("", "."):
            names.append(name)
    head = Path(*parts[:depth])
    if ".." in parts[depth:]:
        # A climb can lead back into names that exist (and may be links): walk again.
        # Each round removes at least one missing name with its "..", so this ends.
        return _resolve(head.joinpath(*([".."] * climbs), *names))
    return head.resolve().joinpath(*names)


def resolved(path: Path, part: str | None = None) -> Path:
    """``Path.resolve()`` with loops and resolution failures reported as SymlinkError."""
    try:
        return _resolve(path)
    except (OSError, RuntimeError, ValueError) as exc:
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
        raise InvalidPartError(f"{quoted(path)} is too long for this system", part=part) from exc
    except OSError as exc:
        if getattr(exc, "winerror", None) in INVALID_NAME_ERRORS:
            raise InvalidPartError(f"{quoted(path)} is not a valid name", part=part) from exc
        raise SymlinkError(f"cannot inspect {quoted(path)}: {os_reason(exc)}", part=part) from exc


def first_link_below(base: Path, target: Path, part: str | None = None) -> Path | None:
    """Return the first existing component strictly below base that is a link.

    Components are checked with ``lstat`` from the base down and the walk stops at
    the first one that does not exist.
    """
    parts = relative_inside(base, target)
    if parts is None:
        raise TraversalError(f"path {quoted(target)} is not inside base {quoted(base)}", part=part)
    current = canonical(base)
    for name in parts:
        current = current / name
        info = lstat_or_none(current, part)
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
        current = current / name
        if missing:
            missing += 1
            continue
        info = lstat_or_none(current, part)
        if info is None:
            missing = 1
        elif is_link(info):
            return current, part
    return None
