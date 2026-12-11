"""Open a file inside a base so that a link swapped in after the check cannot win."""

from __future__ import annotations

import errno
import os
import stat
import sys
from pathlib import Path
from typing import IO, Any, overload

from ._errors import InvalidPartError, SymlinkError, TraversalError
from ._inside import canonical, relative_inside
from ._join import StrPath, SymlinkPolicy, safe_join
from ._modes import OpenBinaryMode, OpenTextMode, check_text_args, open_flags
from ._paths import resolved
from ._rules import plain_text
from ._text import quoted

_LINK_ERRNOS = (errno.ELOOP, errno.EMLINK)


def _require_regular(fd: int, path: Path, part: str | None) -> None:
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        raise InvalidPartError(f"{quoted(path)} is not a regular file", part=part)


if sys.platform == "win32":
    from ._winfinal import final_path

    def _platform_open(
        safe_base: Path, path: Path, flags: int, perms: int, policy: str, part: str | None
    ) -> int:
        fd = os.open(path, flags | os.O_NOINHERIT | os.O_BINARY, perms)
        try:
            final = Path(final_path(fd))
            if relative_inside(safe_base, final, on_disk=True) is None:
                raise TraversalError(
                    f"opened file {quoted(final)} is outside base {quoted(safe_base)}", part=part
                )
            same = canonical(final) == canonical(path)
            if policy == "deny" and not same:
                raise SymlinkError(f"{quoted(path)} was reached through a link", part=part)
            _require_regular(fd, path, part)
        except BaseException:
            os.close(fd)
            raise
        return fd

else:

    def _step(name: str, flags: int, perms: int, dir_fd: int, part: str | None) -> int:
        try:
            return os.open(name, flags, perms, dir_fd=dir_fd)
        except OSError as exc:
            if exc.errno == errno.ENXIO:
                raise InvalidPartError(f"{quoted(name)} is not a regular file", part=part) from exc
            if exc.errno in _LINK_ERRNOS:
                raise SymlinkError(f"{quoted(name)} is a symlink", part=part) from exc
            if exc.errno == errno.ENOTDIR:
                try:
                    is_link = stat.S_ISLNK(os.lstat(name, dir_fd=dir_fd).st_mode)
                except FileNotFoundError:
                    is_link = True  # it changed under us: treat as a swap
                if is_link:
                    raise SymlinkError(f"{quoted(name)} changed while opening", part=part) from exc
            raise

    def _platform_open(
        safe_base: Path, path: Path, flags: int, perms: int, policy: str, part: str | None
    ) -> int:
        names = relative_inside(safe_base, path, on_disk=True) or ()
        walk = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(safe_base, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            for name in names[:-1]:
                inner = _step(name, walk, 0, fd, part)
                os.close(fd)
                fd = inner
            final = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
            opened = _step(names[-1], flags | final, perms, fd, part)
        finally:
            os.close(fd)
        try:
            _require_regular(opened, path, part)
            os.set_blocking(opened, True)
        except BaseException:
            os.close(opened)
            raise
        return opened


@overload
def safe_open(
    base: StrPath,
    *parts: StrPath,
    mode: OpenTextMode = "r",
    buffering: int = -1,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    symlinks: SymlinkPolicy = "allow_inside",
    windows_rules: bool | None = None,
    permissions: int = 0o666,
) -> IO[str]: ...


@overload
def safe_open(
    base: StrPath,
    *parts: StrPath,
    mode: OpenBinaryMode,
    buffering: int = -1,
    encoding: None = None,
    errors: None = None,
    newline: None = None,
    symlinks: SymlinkPolicy = "allow_inside",
    windows_rules: bool | None = None,
    permissions: int = 0o666,
) -> IO[bytes]: ...


@overload
def safe_open(
    base: StrPath,
    *parts: StrPath,
    mode: str,
    buffering: int = -1,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    symlinks: SymlinkPolicy = "allow_inside",
    windows_rules: bool | None = None,
    permissions: int = 0o666,
) -> IO[Any]: ...


def safe_open(
    base: StrPath,
    *parts: StrPath,
    mode: str = "r",
    buffering: int = -1,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    symlinks: SymlinkPolicy = "allow_inside",
    windows_rules: bool | None = None,
    permissions: int = 0o666,
) -> IO[Any]:
    """Open a regular file inside base, the way ``open()`` would, refusing a swapped link.

    The path is first validated with ``safe_join`` (same ``symlinks`` and
    ``windows_rules``). Then:

    * on POSIX the file is opened by walking from a descriptor of the resolved base
      with ``O_NOFOLLOW`` on every component, so a symlink planted after the check
      makes the call fail with ``SymlinkError`` instead of escaping;
    * on Windows the file is opened, the OS is asked for the final path of the handle,
      and a handle outside the base is closed and refused before ``"w"`` truncates. A
      junction swapped in between check and open can still make the open itself reach
      its target (an empty file, a pipe connection); no content there is read or written.

    Only regular files are opened (``InvalidPartError`` for a FIFO or device). Write
    modes refuse a file with other hard links, whose names may be outside; reads
    through a hard link are not detected. Parent directories are not created: the OS
    error of the open itself (``FileNotFoundError``) propagates as from ``open()``.
    ``mode`` accepts ``r``, ``w``, ``a`` or ``x`` with optional ``+`` and ``b`` or ``t``.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as base:
    ...     with safe_open(base, "notes.txt", mode="w", encoding="utf-8") as handle:
    ...         handle.write("hello")
    ...     with safe_open(base, "notes.txt", encoding="utf-8") as handle:
    ...         handle.read()
    5
    'hello'
    """
    flags, view, truncate = open_flags(mode)
    check_text_args(view, encoding, errors, newline)
    base_text = plain_text(base, "base")
    texts = [plain_text(item, "parts") for item in parts]
    path = safe_join(base_text, *texts, symlinks=symlinks, windows_rules=windows_rules)
    part = texts[-1] if texts else None
    safe_base = resolved(Path(base_text))
    if not relative_inside(safe_base, path, on_disk=True) or path.is_dir():
        raise InvalidPartError(f"{quoted(path)} is a directory, not a file", part=part)
    fd = _platform_open(safe_base, path, flags, permissions, symlinks, part)
    try:
        if flags & (os.O_WRONLY | os.O_RDWR) and os.fstat(fd).st_nlink > 1:
            raise InvalidPartError(
                f"{quoted(path)} has other hard links; refusing to write", part=part
            )
        if truncate:
            os.ftruncate(fd, 0)
    except BaseException:
        os.close(fd)
        raise
    return os.fdopen(fd, view, buffering, encoding, errors, newline)
