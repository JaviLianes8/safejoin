# safejoin

[![Lianes8 Certified](https://lianes8studio.com/certified/lianes8-certified-badge.svg)](https://lianes8studio.com/certified)

Join a trusted base directory with untrusted path parts (a URL segment, a form field,
a zip or tar member name) and get back a path that stays inside the base at the moment
of the call, or a typed error that names the offending part. Typed, zero dependencies, and
tested on the real filesystem with real symlinks and Windows junctions.

## The problem

`os.path.join(base, user_input)` happily returns `/etc/passwd` for
`"../../etc/passwd"` or `"/etc/passwd"`. The usual fix, `os.path.realpath` plus a
`commonpath` check, still misses things Windows does to a name after the check:
`secret.txt.` and `secret.txt ` are stored as `secret.txt`, `file.txt:stream` writes
into an alternate stream of `file.txt`, and `NUL` names a device. All of this was
recorded on Windows 11 by `scripts/capture_os_names.py`
(`tests/fixtures/os-capture/windows.json`).

## Why another one

Checked on 2026-12-11 against the current releases, by running them:

- Werkzeug 3.1.9 `werkzeug.security.safe_join` is lexical: on Windows it returned a
  path through a junction that leads outside the base, and accepted `a.txt:stream`,
  `x.` and `C:x`. It returns `None` instead of raising, so the reason is lost.
- `tarfile`'s PEP 706 `data` filter covers tar extraction only, strips a leading `/`
  instead of refusing it, and knows nothing of Windows names. `safejoin` agrees with
  it everywhere it refuses (`tests/test_oracle_tarfile.py`) and is stricter beyond.
- `safejoin` also opens files so that a link swapped in after the check is refused
  (`safe_open`: on POSIX nothing outside the base is opened; on Windows the open itself
  may reach the link's target before the handle is refused, see the guide), and audits
  whole zip and tar files (`safejoin scan`).

## Install

```
pip install safejoin
```

Python 3.10 or newer. No dependencies.

## Quick start

```pycon
>>> import tempfile
>>> from pathlib import Path
>>> from safejoin import UnsafePathError, safe_join, safe_open
>>> base = Path(tempfile.mkdtemp())
>>> safe_join(base, "images", "cat.png") == base.resolve() / "images" / "cat.png"
True
>>> try:
...     safe_join(base, "images", "../../etc/passwd")
... except UnsafePathError as exc:
...     print(exc.reason, exc.part)
escape ../../etc/passwd
>>> with safe_open(base, "notes.txt", mode="w", encoding="utf-8") as handle:
...     handle.write("hello")
5
>>> with safe_open(base, "notes.txt", encoding="utf-8") as handle:
...     handle.read()
'hello'

```

Archives: validate every member before extracting it.

```pycon
>>> from safejoin import member_parts, safe_member_path
>>> member_parts("docs\\readme.txt")
('docs', 'readme.txt')
>>> safe_member_path(base, "docs/readme.txt") == base.resolve() / "docs" / "readme.txt"
True
>>> safe_member_path(base, "../evil.sh")
Traceback (most recent call last):
...
safejoin.TraversalError: member name '../evil.sh' holds a '..' component

```

## Command line

```console
$ safejoin member docs/readme.txt "a\b.txt"  # exit 0
docs/readme.txt
a/b.txt
$ safejoin member ../evil.sh  # exit 1
safejoin: unsafe (escape): member name '../evil.sh' holds a '..' component
$ safejoin check --lexical --windows-rules on base CON.txt  # exit 1
safejoin: unsafe (invalid): untrusted part 'CON.txt': component 'CON.txt' is a Windows device name
$ safejoin within --lexical base base/a/../b  # exit 0
inside
```

`safejoin check BASE PART...` prints the safe absolute path (spelled exactly as the OS
encodes file names, also through a pipe), `--json` prints an object, `safejoin scan
upload.zip` audits every member and link of a zip or tar file, and `safejoin COMMAND
--help` lists the options of a command. `python -m safejoin` runs the same tool and
`--version` prints the version. Exit status: 0 safe, 1 unsafe or error, 130 interrupted.

## API

| Name | What it does |
| --- | --- |
| `safe_join(base, *parts, resolve=True, symlinks="allow_inside", windows_rules=None)` | Join and return the safe absolute path, or raise |
| `is_within(base, target, *, resolve=True)` | `True` when target is base or lies below it |
| `check_part(part, *, windows_rules=None)` | Validate one untrusted part without the filesystem |
| `safe_open(base, *parts, mode="r", ...)` | Open a regular file inside base, refusing a link swapped in after the check |
| `member_parts(name)` | Validate a zip or tar member name, return its components |
| `safe_member_path(base, name, *, resolve=True, symlinks="allow_inside")` | Where a member may be extracted, or raise |
| `link_target_parts(member_name, target, *, hard=False)` | Validate a tar link target inside the archive |
| `safe_link_target(base, member_name, target, *, hard=False)` | Check a link target against what is on disk |
| `UnsafePathError` | Base error (a `ValueError`) with `.part` and `.reason` |
| `AbsolutePartError`, `TraversalError`, `InvalidPartError`, `SymlinkError` | Its typed subclasses |
| `RESERVED_NAMES` | The Windows device names that are refused |
| `SymlinkPolicy` | The type of `symlinks`: `"allow_inside"` or `"deny"` |

Error messages quote at most 60 characters of any input; `.part` keeps it whole.

## What is refused

- `..` that climbs above the base, even if later parts come back down.
- Absolute and rooted parts: `/etc`, `\Windows`, `C:\x`, drive-relative `C:x`, UNC
  `\\host\share` and `//host/share`, device paths `\\?\` and `\\.\`.
- NUL bytes, in every mode and on every platform.
- A name longer than a file name may be (255 UTF-16 code units on Windows or under
  Windows rules, 255 bytes elsewhere), whether or not its parent directory exists.
- On Windows, a component that reads as a drive (`a/C:x`), even with
  `windows_rules=False`: path joining would restart there. `is_within` answers
  `False` for such a target.
- An archive member that lands on the base itself (after a link `d` -> `.`):
  extracting it would replace the base.
- On Windows by default, and anywhere with `windows_rules=True`: device names
  (`CON`, `nul.txt`, `COM1`, `COM` with a superscript digit, `CONIN$`), alternate data
  streams, names ending in a dot or space, characters Windows forbids, and look-alikes
  that compatibility normalisation or best-fit code page conversion turn into `/`,
  `\` or `:`.
- Symlinks and junctions that lead outside the base (resolved mode), and every link
  below the base with `symlinks="deny"`. On Windows, every function that resolves
  (`safe_join`, `safe_open`, `safe_member_path`, `safe_link_target`, `is_within`)
  first reads each link on the way from its reparse data and places its target where
  Windows would (a rooted target on the link's own volume), so a link to a named pipe,
  a device or a remote share other than the base's is refused without being opened.
- A link to a directory whose name differs from the base only in letter case (another
  directory on a case-sensitive folder, or a look-alike such as the Kelvin sign that
  NTFS keeps apart): in resolved mode "inside" means the same directory as the base,
  checked with `os.stat`, not a name that compares equal. The other way round, a base
  written as `\\localhost\D$\...` or a volume GUID path contains a link inside it
  written `D:\...`.
- On Windows, a stream of a symlink or junction (`link:stream`), even with
  `windows_rules=False`: Windows would follow the link and open the stream of its
  target.

Not covered, by design: URL decoding (decode once, then call it), races between the
check and a later plain `open()` of the returned path (use `safe_open`; on Windows it
refuses a junction swapped in after the check, but the open itself may already have
reached the junction's target, see the guide), a link swapped in while a call is
running, hard links on reads, and OEM code pages other than 437 and 850. The [guide](https://github.com/JaviLianes8/safejoin/blob/main/GUIDE.md)
states the threat model and the guarantee of each mode, with separate pages for
[Windows naming rules](https://github.com/JaviLianes8/safejoin/blob/main/WINDOWS.md), [archives](https://github.com/JaviLianes8/safejoin/blob/main/ARCHIVES.md) and
[upgrading from 0.2](https://github.com/JaviLianes8/safejoin/blob/main/UPGRADING.md); changes are in the
[changelog](https://github.com/JaviLianes8/safejoin/blob/main/CHANGELOG.md).

## Background

- Zip Slip: https://security.snyk.io/research/zip-slip-vulnerability
- CVE-2007-4559, path traversal in `tarfile`: https://nvd.nist.gov/vuln/detail/CVE-2007-4559
- PEP 706, the `tarfile` extraction filters: https://peps.python.org/pep-0706/
- CVE-2025-4517, a `tarfile` filter bypass where `os.path.realpath()` stopped resolving
  without an error: https://nvd.nist.gov/vuln/detail/CVE-2025-4517
- WorstFit, best-fit code page conversion attacks: https://worst.fit/
- Windows naming rules: https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file

## License

MIT. See [LICENSE](https://github.com/JaviLianes8/safejoin/blob/main/LICENSE).

## Links

- Website: https://lianes8studio.com
- GitHub: https://github.com/JaviLianes8
- LinkedIn: https://www.linkedin.com/in/jlianes/
