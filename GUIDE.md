# safejoin guide

This guide states what each function promises, in which mode, and what it does not.
Three topics have their own page: [Windows naming rules](https://github.com/JaviLianes8/safejoin/blob/main/WINDOWS.md),
[archives](https://github.com/JaviLianes8/safejoin/blob/main/ARCHIVES.md) (member names, link targets, `safejoin scan`) and
[upgrading from 0.2](https://github.com/JaviLianes8/safejoin/blob/main/UPGRADING.md).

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
