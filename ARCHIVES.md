# safejoin and archives

Part of the [safejoin guide](https://github.com/JaviLianes8/safejoin/blob/main/GUIDE.md).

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
