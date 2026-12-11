"""Keep error messages short whatever the size of the untrusted input they mention."""

from __future__ import annotations

from pathlib import Path

# A message quotes at most this many characters of any one value, so a huge or hostile
# input can never make a message huge.
LIMIT = 60
_HALF = (LIMIT - 3) // 2


def quoted(value: str | Path) -> str:
    """Return ``repr`` of a value, keeping its head and tail when it is long.

    >>> quoted("a.txt")
    "'a.txt'"
    >>> quoted("x" * 100)
    "'xxxxxxxxxxxxxxxxxxxxxxxxxxx...xxxxxxxxxxxxxxxxxxxxxxxxxxx'"
    """
    text = repr(str(value))
    if len(text) <= LIMIT:
        return text
    return text[:_HALF] + "..." + text[-_HALF:]


def type_name(value: object) -> str:
    """The name of a value's type, cut like a quoted value.

    >>> type_name(b"x")
    'bytes'
    """
    name = type(value).__name__
    return name if len(name) <= LIMIT else name[:_HALF] + "..." + name[-_HALF:]


def os_reason(error: BaseException) -> str:
    """What went wrong in an ``OSError``, without the path it quotes at full length.

    >>> os_reason(FileNotFoundError(2, "No such file or directory", "x" * 500))
    'No such file or directory'
    """
    reason = getattr(error, "strerror", None)
    if isinstance(reason, str) and reason:
        return reason[:LIMIT]
    return type_name(error)


def brief(error: BaseException) -> str:
    """An error from elsewhere (zipfile, tarfile, the OS) in one line of at most 60 characters.

    An ``OSError`` with a reason is reduced to it, so the path it quotes is left out.

    >>> brief(ValueError("bad " + "x" * 500))[-8:]
    'xxxxx...'
    >>> brief(FileNotFoundError(2, "No such file or directory", "x" * 500))
    'No such file or directory'
    """
    if isinstance(error, OSError) and error.strerror:
        return os_reason(error)
    text = " ".join(str(error).split())
    return text if len(text) <= LIMIT else text[: LIMIT - 3] + "..."
