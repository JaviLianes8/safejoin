# safejoin on Windows: naming rules

Part of the [safejoin guide](https://github.com/JaviLianes8/safejoin/blob/main/GUIDE.md).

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
