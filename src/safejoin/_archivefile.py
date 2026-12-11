"""Open an archive for reading only once it is known to be a regular file."""

from __future__ import annotations

import ntpath
import os
import stat
import sys
from typing import IO

from ._paths import is_link
from ._prescreen import _disk_path
from ._text import quoted


def _is_file_spelling(path: str) -> bool:
    """False for a device, named pipe or mailslot path, decided from the text alone."""
    disk = _disk_path(path)
    if disk is None:
        return False
    drive = ntpath.splitdrive(disk)[0]
    names = drive[2:].split("\\") if drive.startswith("\\\\") else []
    return not (len(names) > 1 and names[1].casefold() in ("pipe", "mailslot"))


def _inspect(text: str) -> os.stat_result:
    """What the archive path is, learnt without opening anything but the name itself.

    On Windows ``os.stat`` opens what it inspects, so a named pipe would see a client
    connect: pipe and device spellings are refused as text, and ``lstat`` (which opens
    a link, never its target) refuses a symlink or junction. On POSIX ``stat`` opens
    nothing, so a symlink to a regular file is followed.
    """
    if sys.platform != "win32":
        return os.stat(text)
    if not _is_file_spelling(os.path.abspath(text)):
        raise ValueError(f"cannot read {quoted(text)}: not a regular file")
    info = os.lstat(text)
    if is_link(info):
        raise ValueError(f"cannot read {quoted(text)}: a link, not a regular file")
    return info


def open_regular(text: str) -> IO[bytes]:
    """Open the archive only if it is a regular file: a FIFO or a device would block."""
    if not stat.S_ISREG(_inspect(text).st_mode):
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
