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

### Security

- On Windows, `safe_link_target` and `is_within` read every link on the way from its
  reparse data before resolving, as `safe_join` already did. A link to a named pipe
  made them connect to it before refusing, and `is_within` with the base or the target
  written another way (a junction to the base, an 8.3 short name, a volume GUID path,
  an administrative share) skipped the check. A path or link target on a remote share
  other than the base's own is now outside without the share being contacted.
- Resolved mode decides whether a path is inside the base by the directory itself
  (`os.stat`), not by comparing lower-cased text. On Windows a junction to a sibling
  whose name differs from the base only in case (a case-sensitive folder, or `pak`
  next to `pa` + Kelvin sign, which NTFS keeps apart) passed as inside in
  `safe_join`, `safe_open`, `safe_member_path` and `is_within`; it is now refused.
- On Windows, a stream of a symlink or junction (`link:stream`) is refused with
  `SymlinkError` even with `windows_rules=False`. `lstat` of such a name finds nothing,
  so the link was never seen, and Windows wrote the stream into the link's target;
  `safe_open` also left an empty stream there before refusing.
- On Windows, `safejoin scan` no longer opens what it was given before knowing it is
  a regular file: `os.stat` of a named pipe path (`\\.\pipe\x`, `\\localhost\pipe\x`)
  or of a symlink to one connected to the pipe. Pipe and device spellings are refused
  from their text, and a symlink or junction is refused with `lstat`, not followed.
- On Windows, a component that reads as a drive inside untrusted input (`a/C:x`, or
  `base\..\C:\x` given to `is_within`) is refused even with `windows_rules=False`:
  path joining restarted at the drive, so `is_within` could answer `True` for it.
- On Windows, every link is followed the way Windows follows it, from its reparse
  data. A relative target that starts with a backslash (`\w\b\x`) begins at the root
  of the link's own volume, but it was read against the current drive: a link on
  another drive, or reached through a link to one, that pointed back this way passed
  as inside while Windows wrote on the other drive, and with a link to a named pipe
  there the resolve connected to it. On a substituted or mapped drive the root is the
  real volume's, and an absolute target that is not a disk, share or volume path is a
  device. A target name Windows keeps as written while `lstat` would rewrite it (`x.`,
  `x `, `NUL`, a stream) is no longer followed: the link is refused.
- On Python 3.10 a dangling link could resolve to a path without a drive, which the
  check of the result then read on the current drive; such a resolution is refused.
- `safejoin scan` compares names in symlink chains ignoring case and normalisation,
  so a chain such as `A` -> `..` then `a/X` -> `..` is reported, as Windows and
  macOS would follow it once extracted.

### Changed

- `safe_member_path` and `safe_link_target` refuse a member that lands on the base
  itself (after a link `d` -> `.`), as PEP 706's `data` filter does; `safe_link_target`
  also checks the member's own path the way `safe_member_path` does.
- The final containment check after resolving is by `os.stat` identity too: a base
  written as `\\localhost\D$\...` or as a volume GUID path contains a link inside it
  written `D:\...`. It was refused.
- On Windows, a link target written through another spelling of the base (a junction
  to it, an 8.3 short name, a volume GUID path) is inside: each directory on the way is
  compared with the base by `os.stat`. It was refused.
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
- `is_within(..., resolve=False)` on Windows ignores the case of ASCII letters only.
- The command line writes results in the file system encoding, so a path piped on
  Windows is the real path rather than an escaped one, and says "1 member checked".
- `safejoin scan` reads only regular files (a FIFO no longer blocks it) and reports
  a file that is not an archive in one line.

### Fixed

- A component longer than a file name may be (255 UTF-16 code units on Windows or
  under Windows rules, 255 bytes elsewhere) raises `InvalidPartError` from
  `check_part`, on every platform, whether or not its parent exists and whatever
  Windows' long path setting is. Before, Linux raised `SymlinkError`, and a missing
  parent (or `LongPathsEnabled=0`) let the name through.
- A `TypeError` for a value that is not a path quoted its type name whole; it is cut
  like any other input.
- `safejoin scan` quoted zip, tar and OS error text at up to 120 characters, or whole
  for a missing file; it now keeps it to 60 and reduces OS errors to their reason.
- A base written with the `\\?\` prefix accepts a `..` that stays inside it on every
  Windows build: some return such a path from `GetFullPathName` with the `..` left in,
  and Python 3.10 kept it.
- Quadratic time on long input: containment checks, `symlinks="deny"` with many
  parts, the Windows link prescreen and `safejoin scan` on deep member names are now
  linear (`symlinks="deny"` was still quadratic below a missing name: 8 seconds for
  `a/` repeated 64,000 times), and on Windows a path whose tail does not exist is
  resolved without the quadratic cost of `Path.resolve()` (seconds to milliseconds
  on 4,000 components).
- `safejoin scan` on a damaged zip whose directory points before the start of the
  file reported a raw `OSError`; it now reports the archive as unreadable (or the
  member as unverifiable), found by the new archive fuzz test.

### Added

- `safejoin --version` and `python -m safejoin`.
- Runnable examples in every public docstring, README and GUIDE, all run by the tests.
- `WINDOWS.md`, `ARCHIVES.md` and `UPGRADING.md`, split out of the guide.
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

## [0.1.0] - not published

- First release.
- `safe_join(base, *parts)` joins untrusted parts onto a trusted base and
  returns an absolute path, raising `UnsafePathError` on any attempt to escape
  the base through `..`, an absolute or rooted part, a Windows drive change, or
  a symlink that points outside the base.
- `is_within(base, target)` reports whether a path stays inside a base.
- Both accept `resolve=False` for a purely lexical check that never touches the
  filesystem. Guards the path traversal / zip slip threat model. Zero runtime
  dependencies, fully typed, ships `py.typed`.

[Unreleased]: https://github.com/JaviLianes8/safejoin/compare/v1.0.0...main
[1.0.0]: https://github.com/JaviLianes8/safejoin/releases/tag/v1.0.0
