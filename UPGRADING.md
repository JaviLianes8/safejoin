# Upgrading safejoin from 0.2 to 1.0

Part of the [safejoin guide](https://github.com/JaviLianes8/safejoin/blob/main/GUIDE.md).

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
