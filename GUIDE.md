# safejoin guide

This guide states what each function promises, in which mode, and what it does not.

## Words

- **base**: the directory you trust. It is never validated as untrusted input, but a
  NUL byte in it is refused.
- **part**: an untrusted string (or `os.PathLike[str]`). Bytes are a `TypeError`.
- **inside**: equal to the base or below it, after normalisation. In resolved mode
  that is decided by the directory itself: a path whose leading components spell the
  resolved base exactly is inside, and one that differs only in letter case is inside
  only when `os.stat` reports the same directory as the base. On Windows the same
  holds for link targets: a target written through another spelling of the base (a
  junction to it, an 8.3 short name, a `\\?\Volume{...}\` path) is inside, because
  each directory on the way is compared with the base by `os.stat`. A target on a
  remote share other than the base's own is outside, without the share being contacted.
  The last check, after `Path.resolve()`, is by identity as well: a base written
  `\\localhost\D$\...` or as a volume GUID path stays so when resolved, while a link
  inside it to `D:\...` resolves to that spelling, so each leading directory of the
  resolved path is compared with the base by `os.stat`. Text cannot decide it:
  NTFS folders can be case-sensitive, and NTFS does not fold case as Python does (it
  keeps `k` and the Kelvin sign U+212A apart). Lexical mode never asks the OS: on
  Windows paths it ignores the case of ASCII letters only, every other character must
  match exactly, and it cannot know about a case-sensitive folder.

## Errors

| Error | `reason` | Raised for |
| --- | --- | --- |
| `AbsolutePartError` | `absolute` | an absolute or rooted part, a drive, UNC or device path |
| `TraversalError` | `escape` | `..` above the base, a result or link target outside it, an archive member that lands on the base itself |
| `InvalidPartError` | `invalid` | NUL, Windows names and characters, a component over 255 units or read as a drive, a name the OS refuses, a non-file for `safe_open` |
| `SymlinkError` | `symlink` | a link refused by `symlinks="deny"`, a loop, a link that cannot be read or verified |
| `ValueError` | | a bad `symlinks` value or `safe_open` mode or newline |
| `LookupError` | | an unknown `encoding` or `errors` for `safe_open` |
| `OSError` | | what `open()` itself raises once `safe_open` has validated the path: a missing parent directory (`FileNotFoundError`), no permission |
| `TypeError` | | bytes or another non-text type where a path is expected |

All four path errors subclass `UnsafePathError`, itself a `ValueError`. `part` holds the
offending input in full; the message quotes at most 60 characters of any input or
path, so a hostile name can never make a log line huge. The classes report
`safejoin` as their module and survive pickling.

```pycon
>>> from safejoin import TraversalError, safe_join
>>> try:
...     safe_join("base", "a", "../../" + "x" * 200, resolve=False)
... except TraversalError as exc:
...     print(exc.reason, len(exc.part), len(str(exc)) < 120)
escape 206 True

```

## Order of checks in `safe_join`

1. `symlinks` must be `"allow_inside"` or `"deny"`, otherwise `ValueError`.
2. Each part goes through `check_part`:
   - a NUL byte raises `InvalidPartError`;
   - an absolute or rooted part raises `AbsolutePartError`. On POSIX without Windows
     rules that means a leading `/`. On Windows, or with `windows_rules=True`, it also
     means a drive (`C:`, `C:x`), a leading `\`, UNC (`\\host\share`, `//host/share`)
     and device paths (`\\?\`, `\\.\`);
   - a component longer than a file name may be raises `InvalidPartError`, whether or
     not its parent exists: 255 UTF-16 code units on Windows or under Windows rules,
     255 bytes in the file system encoding elsewhere (the limit of NTFS, ext4, APFS);
   - under Windows rules each component is checked for device names, forbidden
     characters (including `:`, so alternate data streams), a trailing dot or space,
     and look-alike characters (see below), raising `InvalidPartError`. On Windows
     without them, a component that reads as a drive (`a/C:x`, `a/c:`) still raises
     `InvalidPartError`: Windows path joining restarts at a drive.
3. Components are counted lexically. A `..` that would climb above the base raises
   `TraversalError`, even if later parts come back down (`../base/x`). This matters
   when the base itself is a symlink: the OS would climb from the link's target.
4. The joined path is normalised lexically (`os.path.abspath`) and must be inside the
   lexical base. On Windows this also catches names that `GetFullPathName` sends to the
   device namespace, such as `NUL`.
5. **`symlinks="deny"`**: every existing component below the base, in the path as
   written and before any `..` is collapsed (so `lnk/../x` checks `lnk`), is checked
   with `lstat`; a symlink or a junction raises `SymlinkError`, even when it points
   inside. Other Windows reparse points (cloud placeholders) are treated as ordinary
   files. This runs before anything is resolved.

   On Windows, in every walk below the base (this one, the prescreen and the final
   check of resolved mode), a component written `name:stream` is checked on `name`,
   the file the stream belongs to: if `name` is a symlink or a junction the part is
   refused with `SymlinkError`, whatever `windows_rules` says, because Windows would
   follow the link and open the stream of its target. With Windows rules on, `:` is
   refused earlier anyway.
6. **Resolved mode** (`resolve=True`, default): on Windows, every link on the way is
   first followed as text, from its reparse data, which opens only the link itself,
   and each directory reached is compared with the base by `os.stat`. A target is
   placed where Windows places it: an absolute one at its drive, share or volume; a
   relative one from the link's real directory, and one that starts with a backslash
   from the root of the link's own volume (on a substituted or mapped drive, the real
   volume's root, not the drive's). A target name Windows keeps as written while
   `lstat` would rewrite it (`x.`, `NUL`, a stream) raises `SymlinkError`. A path that ends outside
   the base this way raises `TraversalError`, and so does a link to a remote share
   other than the base's own (UNC or a mapped drive), which is never contacted. A link
   that names a device (`\\.\pipe\...`, `\\?\GLOBALROOT\...`) raises `SymlinkError`.
   All of this happens before `Path.resolve()` could open or connect to anything;
   `is_within` and `safe_link_target` run the same walk before they resolve. The walk
   sees the links as they are during the call: one swapped in by a concurrent writer
   between the walk and the resolve is not covered. Then base and joined path are resolved
   with `Path.resolve()`, which follows symlinks and junctions, including dangling ones.
   The result must be inside the resolved base (by `os.stat` when its spelling of the
   base differs, see "inside"), and every existing component below the
   base is checked again with `lstat`: if one is still a link, the resolution did not
   finish (a loop, an over-long path) and `SymlinkError` is raised. A component that
   cannot be inspected raises `SymlinkError`, or `InvalidPartError` when the OS refuses
   the name itself. A link that leads outside
   raises `TraversalError`.

The returned path is absolute: resolved in resolved mode, lexical otherwise.

```pycon
>>> from safejoin import is_within, safe_join
>>> safe_join("base", "a/./b", "../c.txt", resolve=False).name
'c.txt'
>>> is_within("base", "base/a/../../other", resolve=False)
False

```

Cost is linear in the length of the input. On Windows a path whose tail does not exist
is resolved by resolving only the part that exists: `Path.resolve()` itself takes
about 20 seconds on a 32,000 character missing path, `safe_join` a few milliseconds
(`tests/test_resolve.py`, which also checks the result equals `Path.resolve()`).

## Guarantees per mode

| Mode | At the moment of the call, the returned path... |
| --- | --- |
| `resolve=True` | resolves to the base directory itself or below it, through any links that exist |
| `resolve=True, symlinks="deny"` | is inside and reaches no symlink or junction |
| `resolve=False, symlinks="deny"` | is inside lexically and reaches no link |
| `resolve=False` | is inside **lexically only**; a link below the base is not followed |

Plain lexical mode never touches the filesystem. Use it for paths that are not on
this machine (for example, a remote store) or when you control every link below the
base.

## Windows rules

`windows_rules=None` (default) means on when running on Windows and off elsewhere.
Pass `True` to apply them on any platform, for example when the files may later be
copied to Windows.

```pycon
>>> from safejoin import check_part
>>> check_part("CON.txt", windows_rules=False)
>>> check_part("secret.txt.", windows_rules=True)
Traceback (most recent call last):
...
safejoin.InvalidPartError: untrusted part 'secret.txt.': component 'secret.txt.' ends with a dot or a space, which Windows silently strips

```

What Windows really does with each refused name was recorded on Windows 11 (build
26300, NTFS) by `scripts/capture_os_names.py` into
`tests/fixtures/os-capture/windows.json`, and on Linux (WSL2 Ubuntu) into `linux.json`.
On that build a trailing dot or space is stripped, `name:stream` writes to an
alternate stream of `name`, and a bare `NUL` is still a device; `CON.txt` and `AUX.`
were stored as ordinary files. Device names with an extension stay refused anyway:
Microsoft's naming rules still reserve them, and older Windows versions map them to
the device. They refuse:

- device names in `RESERVED_NAMES` (`CON`, `PRN`, `AUX`, `NUL`, `COM0` to `COM9`,
  `LPT0` to `LPT9`, the superscript digit variants and `CONIN$`, `CONOUT$`), in any
  case, with any extension, and with spaces before the extension (`CON .txt`);
- `< > : " | ? *` and control characters, so `file.txt:stream` and
  `dir::$INDEX_ALLOCATION` are refused;
- a name ending in a dot or a space, which Windows strips (`secret.txt.` would alias
  `secret.txt`);
- characters whose NFKC form contains a separator, a colon or a forbidden character,
  or is a dot-only or device name (full-width `．．`, `／`, `ＣＯＮ`);
- characters that best-fit code page conversion turns into `/`, `\` or `:` (for
  example the yen sign in cp932 and the division slash in cp1252). A program that later
  passes the name through a narrow ("A") Windows API would otherwise see a separator.
  The list is checked against the real converter for every ANSI code page Windows uses
  as a system code page (874, 932, 936, 949, 950, 1250 to 1258) plus the OEM pages 437
  and 850. Other OEM pages are only used by narrow file APIs after
  `SetFileApisToOEM`, and are not covered: some of them map letters such as `Š` to `\`,
  and refusing those letters would break ordinary names.

## `safe_open`

The return type follows the mode, as with `open()`: `IO[str]` for a literal text mode,
`IO[bytes]` for a literal binary mode, `IO[Any]` for a mode only known at run time.

`safe_open` runs `safe_join` (resolved mode, with the `symlinks` and `windows_rules`
you pass), then:

- **POSIX**: opens the resolved base, then each directory with
  `O_DIRECTORY | O_NOFOLLOW` relative to the previous descriptor, then the file with
  `O_NOFOLLOW | O_NONBLOCK`. A symlink planted after the check makes it fail with
  `SymlinkError`; nothing outside is opened.
- **Windows**: opens the path, asks the OS for the final path of the handle with
  `GetFinalPathNameByHandleW`, and closes and refuses the handle unless that path is
  inside the resolved base (and, with `"deny"`, equal to the checked path).
  Truncation for `"w"` happens only after the check. What remains: an attacker who
  can swap a junction in the base between the check and the open can make the open
  itself reach the junction's target before it is refused: a create (`"w"`, `"a"`,
  `"x"`) may leave an empty file there, and a target that is a named pipe sees a
  connection. No content outside the base is read, written or truncated through it.

On both, only regular files are returned: a directory, a FIFO or a device raises
`InvalidPartError` instead of blocking. Write modes refuse a file with more than one
hard link, because its other names may be outside the base (otherwise `"w"` would
truncate them too); reads through a hard link cannot be detected. Parent directories
are not created.

## Archives

`member_parts(name)` applies the same rules on every platform, because archives
travel: `\` is a separator, absolute and drive names are refused, any `..` component
is refused, Windows rules always apply, empty and `.` components are dropped, and a
name with nothing left is refused.

`link_target_parts(member_name, target, hard=False)` validates a tar link target without
the filesystem. Symlink targets are relative to the member's directory; hard link
targets are relative to the archive root. `..` is allowed only as a leading run that
stays inside the archive: `a/..` is refused, because if `a` is a link the OS climbs
from its target, not from `a`.

That lexical view cannot see links created by earlier members, so at extraction time
use `safe_member_path` for every write and `safe_link_target` for every link. Both
resolve against what is already on disk, the way PEP 706's `data` filter does. Both
refuse a member that lands on the base itself (after an earlier link `d` -> `.`, a
member `d`) with `TraversalError`, because extracting it would replace the base.
`safejoin scan` runs these checks over a whole zip or tar file without extracting it.
It also reports device and FIFO members, symlinks to the archive root, any member or
link target whose path passes through an earlier symlink member (after a symlink
member `d`, both a member `d/x` and a link to `d/x` are reported), and zip members
whose local header name differs from the central directory name (streaming unzip
tools read the local one). Names in those chains are compared ignoring case and
Unicode normalisation, as Windows and macOS would once the archive is extracted, so
`A` -> `..` followed by `a/x` is reported too. The scan judges each member by its
name: once one member is reported, treat the whole archive as unsafe, because what
later members reach on disk may differ. Only a regular file is read, so a FIFO or a
device is refused without blocking, and a file that is not a zip or tar archive gives
one line saying so. On Windows, where `os.stat` opens what it looks at, the archive
path is never opened or followed before it is known to be a regular file: a device or
pipe spelling (`\\.\pipe\x`, `\\?\pipe\x`, `\\host\pipe\x`) is refused from its text, and
`lstat` refuses a symlink or junction instead of following it. On POSIX `stat` opens
nothing, so a symlink to a regular archive is followed.

## What safejoin does not do

- It does not URL-decode. Decode once, then validate the decoded string.
- It cannot protect a path you use later with plain `open()`: the filesystem may
  change in between. Use `safe_open`, or open relative to directory descriptors
  yourself.
- It cannot tell a hard link from an ordinary file by path. `safe_open` refuses to
  write to a file with several links, but `safe_join` and reads cannot detect them.
- Case-insensitive or normalising filesystems (macOS, Windows) may map two different
  names to one file. In resolved mode that never moves a path outside the base,
  because containment is checked on the directory itself, but deny lists keyed on
  names are not reliable there. `is_within(..., resolve=False)` compares text only.

## Upgrading from 0.2

The public names, parameters and defaults are unchanged. What changed in 1.0.0:

- error messages quote at most 60 characters of any input or path (0.2 quoted them
  whole, including the OS error text); `part` still holds the full input;
- the error classes report `safejoin` as their module, so tracebacks read
  `safejoin.TraversalError`;
- a path too long for Windows, a name that cannot be encoded, or a link that cannot
  be read now raises `InvalidPartError` or `SymlinkError` instead of a bare
  `ValueError` or `OSError` from the OS layer;
- an unknown `encoding` or `errors` in `safe_open` raises `LookupError` with a short
  message;
- `safe_join` with many parts or very deep paths, `symlinks="deny"` and
  `safejoin scan` on very deep member names are linear instead of quadratic;
- the command line exits 130 when interrupted and 1 quietly when its output is closed,
  and cuts usage errors to 200 characters;
- resolved mode decides containment by the directory itself: a link to a directory
  whose name differs from the base only in case (a case-sensitive folder, the Kelvin
  sign) was accepted by 0.2 and is now refused;
- on Windows, a stream of a symlink or junction (`link:stream`) is refused even with
  `windows_rules=False`; 0.2 returned a path that wrote into the link's target;
- `is_within(..., resolve=False)` on Windows ignores the case of ASCII letters only
  (0.2 lower-cased every character);
- a component longer than 255 units raises `InvalidPartError` on every platform,
  whether or not its parent exists (0.2 raised `SymlinkError` on Linux, and returned
  a path when the parent was missing);
- on Windows a part with a component that reads as a drive (`a/C:x`) is refused even
  with `windows_rules=False`, and `is_within` answers `False` for such a target;
- `safe_member_path` and `safe_link_target` refuse a member that lands on the base
  itself, and `safe_link_target` checks the member's own path as `safe_member_path`
  does;
- a base written as an administrative share or a volume GUID path contains links
  inside it written in the local spelling (0.2 refused them);
- on Windows a link is followed where Windows takes it: a relative target starting
  with a backslash from the root of the link's own volume, and a target name Windows
  would read otherwise (`x.`, `NUL`) is refused;
- `safejoin scan` also reports symlink chains that differ only in case, refuses
  anything but a regular file without blocking (on Windows also a symlink or junction
  to the archive, and pipe or device paths, without opening them), and reports a file
  that is not an archive in one line;
- the command line writes results on stdout in the file system encoding, so a piped
  path is the real one, and has `--version` and `python -m safejoin`.
