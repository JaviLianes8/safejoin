"""Parse ``open()`` modes and text arguments before any file is touched."""

from __future__ import annotations

import codecs
import os
from typing import Literal

from ._text import quoted

# Spelled out because a type checker needs the literals themselves.
OpenTextMode = Literal[
    "r", "r+", "rt", "r+t", "rt+", "w", "w+", "wt", "w+t", "wt+",
    "a", "a+", "at", "a+t", "at+", "x", "x+", "xt", "x+t", "xt+",
]  # fmt: skip
OpenBinaryMode = Literal[
    "rb", "r+b", "rb+", "wb", "w+b", "wb+", "ab", "a+b", "ab+", "xb", "x+b", "xb+"
]  # fmt: skip


def open_flags(mode: str) -> tuple[int, str, bool]:
    """Translate an ``open()`` mode into OS flags, an ``fdopen`` mode and a truncate flag."""
    kinds = [char for char in mode if char in "rwax"]
    if len(kinds) != 1 or len(set(mode)) != len(mode) or set(mode) - set("rwax+bt"):
        raise ValueError(f"invalid mode: {quoted(mode)}")
    if "b" in mode and "t" in mode:
        raise ValueError(f"invalid mode: {quoted(mode)}")
    kind, plus = kinds[0], "+" in mode
    access = os.O_RDWR if plus else (os.O_RDONLY if kind == "r" else os.O_WRONLY)
    extra = {"r": 0, "w": os.O_CREAT, "a": os.O_CREAT | os.O_APPEND, "x": os.O_CREAT | os.O_EXCL}
    view = {"r": "r", "w": "w", "a": "a", "x": "w"}[kind] + ("+" if plus else "")
    return access | extra[kind], view + ("b" if "b" in mode else ""), kind == "w"


def check_text_args(
    view: str, encoding: str | None, errors: str | None, newline: str | None
) -> None:
    """Fail before any file is touched, so ``fdopen`` cannot fail after taking the fd."""
    if "b" in view and (encoding, errors, newline) != (None, None, None):
        raise ValueError("binary mode does not take encoding, errors or newline")
    try:
        if encoding is not None:
            codecs.lookup(encoding)
        if errors is not None:
            codecs.lookup_error(errors)
    except LookupError:
        # The codec registry quotes the name at full length; a caller may pass anything.
        raise LookupError(
            f"unknown encoding or error handler: {quoted(str(encoding))}, {quoted(str(errors))}"
        ) from None
    if newline not in (None, "", "\n", "\r", "\r\n"):
        raise ValueError(f"illegal newline value: {quoted(newline)}")
