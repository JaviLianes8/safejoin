"""Path-traversal-safe joining of a trusted base directory with untrusted relative parts.

``SymlinkPolicy`` is the type of the ``symlinks`` argument, ``"allow_inside"`` or
``"deny"``. ``RESERVED_NAMES`` holds the Windows device names that are refused:

>>> import safejoin
>>> "COM1" in safejoin.RESERVED_NAMES, "CONIN$" in safejoin.RESERVED_NAMES
(True, True)
>>> import typing
>>> typing.get_args(safejoin.SymlinkPolicy)
('allow_inside', 'deny')
"""

from __future__ import annotations

from ._archive import link_target_parts, member_parts, safe_link_target, safe_member_path
from ._errors import (
    AbsolutePartError,
    InvalidPartError,
    SymlinkError,
    TraversalError,
    UnsafePathError,
)
from ._join import SymlinkPolicy, is_within, safe_join
from ._open import safe_open
from ._rules import RESERVED_NAMES, check_part

__version__ = "1.0.0"

__all__ = [
    "RESERVED_NAMES",
    "AbsolutePartError",
    "InvalidPartError",
    "SymlinkError",
    "SymlinkPolicy",
    "TraversalError",
    "UnsafePathError",
    "check_part",
    "is_within",
    "link_target_parts",
    "member_parts",
    "safe_join",
    "safe_link_target",
    "safe_member_path",
    "safe_open",
]
