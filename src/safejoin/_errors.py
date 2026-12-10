"""The exceptions the package raises, all subclasses of ``UnsafePathError``."""

from __future__ import annotations


class UnsafePathError(ValueError):
    """Raised when an untrusted path would be unsafe to use under its trusted base.

    ``part`` is the untrusted input that caused the refusal (``None`` when no single
    part is to blame, for example a NUL byte in the base) and ``reason`` is a short
    machine-readable tag such as ``"absolute"`` or ``"escape"``. The message quotes
    at most 60 characters of any input; ``part`` keeps it whole.

    >>> from safejoin import safe_join
    >>> try:
    ...     safe_join("base", "../etc/passwd", resolve=False)
    ... except UnsafePathError as exc:
    ...     print(exc.reason, exc.part)
    escape ../etc/passwd
    """

    reason: str = "unsafe"

    def __init__(self, message: str, *, part: str | None = None) -> None:
        super().__init__(message)
        self.part = part


class AbsolutePartError(UnsafePathError):
    """An untrusted part is absolute or rooted: ``/etc``, ``C:\\``, ``C:foo``, ``\\\\host``.

    >>> from safejoin import check_part
    >>> check_part("/etc/passwd")
    Traceback (most recent call last):
    ...
    safejoin.AbsolutePartError: untrusted part '/etc/passwd' is absolute or rooted
    """

    reason = "absolute"


class TraversalError(UnsafePathError):
    """The joined path would leave the base, through ``..`` or a link.

    >>> from safejoin import safe_join
    >>> safe_join("base", "a", "../../x", resolve=False)
    Traceback (most recent call last):
    ...
    safejoin.TraversalError: untrusted part '../../x' climbs above the base
    """

    reason = "escape"


class InvalidPartError(UnsafePathError):
    """A part holds something no safe name may hold.

    Examples are a NUL byte, a Windows device name such as ``CON``, an alternate data
    stream such as ``file.txt:stream``, or a look-alike of a separator.

    >>> from safejoin import check_part
    >>> check_part("a\\x00b")
    Traceback (most recent call last):
    ...
    safejoin.InvalidPartError: untrusted part 'a\\x00b' holds a NUL byte
    """

    reason = "invalid"


class SymlinkError(UnsafePathError):
    """A symlink or junction was refused by policy, could not be verified, or loops.

    >>> SymlinkError("link refused", part="lnk").reason
    'symlink'
    """

    reason = "symlink"


for _error in (UnsafePathError, AbsolutePartError, TraversalError, InvalidPartError, SymlinkError):
    # Tracebacks and pickles name the public module, where the classes are documented.
    _error.__module__ = "safejoin"
