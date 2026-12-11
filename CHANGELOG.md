# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-11

The public API of 0.2.0 is now stable: the fifteen names in `safejoin.__all__`, their
parameters, defaults, error classes and `reason` tags, and the `safejoin` command
with `check`, `within`, `member` and `scan`. They will not change incompatibly before
2.0.

### Changed

- Error messages quote at most 60 characters of any input or path, and OS error text
  is reduced to its reason; `UnsafePathError.part` still holds the whole input.
- The error classes report `safejoin` as their module.
- A path too long for Windows, a name the OS cannot encode, or a link that cannot be
  read raises `InvalidPartError` or `SymlinkError` instead of a raw `ValueError` or
  `OSError`.
- `safe_open` raises a short `LookupError` for an unknown `encoding` or `errors`, and
  is typed by mode: `IO[str]` for text modes, `IO[bytes]` for binary modes.
- The command line exits 130 on interrupt, exits 1 without a traceback when its output
  is closed, and cuts usage errors to 200 characters.

### Fixed

- Quadratic time on long input: containment checks, `symlinks="deny"` with many
  parts, the Windows link prescreen and `safejoin scan` on deep member names are now
  linear, and on Windows a path whose tail does not exist is resolved without the
  quadratic cost of `Path.resolve()` (seconds to milliseconds on 4,000 components).
- `safejoin scan` on a damaged zip whose directory points before the start of the
  file reported a raw `OSError`; it now reports the archive as unreadable (or the
  member as unverifiable), found by the new archive fuzz test.

### Added

- Runnable examples in every public docstring, README and GUIDE, all run by the tests.
- Ground truth recorded from the real operating system on Windows 11 and Linux, the
  public sources the rules come from, and the `tarfile` data filter as an oracle.

## [0.2.0] - 2026-11-02

### Security

- NUL bytes in a part or in the base are refused with `InvalidPartError`; 0.1
  accepted them and could return a path containing NUL.
- A `..` that climbs above the base is refused even when later parts come back down
  (`../base/x`), which could leave the base when the base itself is a symlink.
- On Windows (or anywhere with `windows_rules=True`), device names such as `CON`,
  `nul.txt` and `COM1`, alternate data streams (`file.txt:stream`), names ending in a
  dot or a space, forbidden characters and look-alike or best-fit characters that
  become separators are refused. 0.1 accepted them.
- Resolved mode now verifies its own result: a link left unresolved below the base
  (a loop, an over-long path, an unreadable component) is refused with `SymlinkError`
  instead of being trusted or surfacing as `RuntimeError` or `OSError`.
- Resolved mode also applies the lexical check, so a name Windows maps to the device
  namespace (`NUL`) is refused even with Windows rules off; `is_within` reports such a
  target as outside.
- Containment ignores the Win32 `\\?\` prefix on either side and treats any leftover
  `..` as outside, which removes a false rejection and a lexical blind spot.

- On Windows, resolved mode follows links below the base with `readlink` before
  calling `Path.resolve()`, so a link to a named pipe, a device or a remote share is
  refused without being opened or contacted.
- Every untrusted input is read exactly once as a plain `str`, so a `str` subclass or
  a path-like object that changes its answer cannot bypass the checks.

### Added

- Typed errors `AbsolutePartError`, `TraversalError`, `InvalidPartError` and
  `SymlinkError`, all subclasses of `UnsafePathError`, with `.part` naming the
  offending input and `.reason`.
- `safe_join(..., symlinks="deny")` refuses any symlink or junction below the base;
  `windows_rules=` turns Windows naming rules on or off explicitly.
- `check_part` validates one untrusted part without the filesystem.
- `safe_open` opens a regular file inside the base with `O_NOFOLLOW` descriptor walks
  on POSIX and a final-path check on Windows, truncating only after the check, and
  refuses to write to a file that has other hard links.
- `member_parts`, `safe_member_path`, `link_target_parts` and `safe_link_target` for
  zip and tar extraction.
- `RESERVED_NAMES`, the Windows device names that are refused.
- A `safejoin` command with `check`, `within`, `member` and `scan`; `scan` also
  reports link chains through earlier symlink members and zip local header mismatches.
- `GUIDE.md` with the threat model and the guarantee of each mode.

## [0.1.0]

- First release.
- `safe_join(base, *parts)` joins untrusted parts onto a trusted base and
  returns an absolute path, raising `UnsafePathError` on any attempt to escape
  the base through `..`, an absolute or rooted part, a Windows drive change, or
  a symlink that points outside the base.
- `is_within(base, target)` reports whether a path stays inside a base.
- Both accept `resolve=False` for a purely lexical check that never touches the
  filesystem. Guards the path traversal / zip slip threat model. Zero runtime
  dependencies, fully typed, ships `py.typed`.
