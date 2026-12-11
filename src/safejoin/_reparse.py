"""Read a Windows link exactly as the kernel will follow it, and find its volume."""

from __future__ import annotations

import struct
import sys

# Reparse tags of the two name surrogates Windows follows on its own.
_SYMLINK, _MOUNT_POINT = 0xA000000C, 0xA0000003
# SYMLINK_FLAG_RELATIVE: the target is read from the link's own location.
_RELATIVE = 1

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _CREATE = _KERNEL32.CreateFileW
    _CREATE.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    _CREATE.restype = wintypes.HANDLE
    _CONTROL = _KERNEL32.DeviceIoControl
    _CONTROL.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    _CONTROL.restype = wintypes.BOOL
    _FINAL = _KERNEL32.GetFinalPathNameByHandleW
    _FINAL.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    _FINAL.restype = wintypes.DWORD
    _VOLUME = _KERNEL32.GetVolumePathNameW
    _VOLUME.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    _VOLUME.restype = wintypes.BOOL
    _CLOSE = _KERNEL32.CloseHandle
    _CLOSE.argtypes = [wintypes.HANDLE]
    _INVALID = wintypes.HANDLE(-1).value
    _SHARE_ALL = 7
    _OPEN_EXISTING = 3
    # FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS: open the link itself,
    # or the directory itself, never what a reparse point leads to.
    _NO_FOLLOW = 0x00200000 | 0x02000000
    _GET_REPARSE_POINT = 0x000900A8
    _BUFFER = 16 * 1024

    def _long(path: str) -> str:
        if len(path) < 248 or path.startswith("\\\\"):
            return path
        return "\\\\?\\" + path

    def _open(path: str) -> int:
        handle = _CREATE(_long(path), 0, _SHARE_ALL, None, _OPEN_EXISTING, _NO_FOLLOW, None)
        if handle is None or handle == _INVALID:
            raise ctypes.WinError(ctypes.get_last_error())
        return int(handle)

    def read_link(path: str) -> tuple[str, bool]:
        """Return a symlink's or junction's raw target and whether it is relative.

        ``os.readlink`` drops the relative flag, yet the flag decides where Windows
        goes: a relative target ``\\x`` starts at the root of the link's own volume,
        while an absolute one is an object path such as ``\\??\\C:\\x``.
        """
        handle = _open(path)
        try:
            buffer, size = ctypes.create_string_buffer(_BUFFER), wintypes.DWORD()
            if not _CONTROL(
                handle, _GET_REPARSE_POINT, None, 0, buffer, _BUFFER, ctypes.byref(size), None
            ):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            _CLOSE(handle)
        data = buffer.raw[: size.value]
        tag = struct.unpack_from("<I", data)[0]
        offset, length = struct.unpack_from("<HH", data, 8)
        if tag == _SYMLINK:
            flags, start = struct.unpack_from("<I", data, 16)[0], 20
        elif tag == _MOUNT_POINT:
            flags, start = 0, 16
        else:
            raise OSError(f"reparse tag {tag:#x} is not a symlink or a junction")
        name = data[start + offset : start + offset + length].decode("utf-16-le", "surrogatepass")
        return name, bool(flags & _RELATIVE)

    def real_directory(path: str) -> str:
        """The final path of a directory, as Windows sees it (a subst drive undone)."""
        handle = _open(path)
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            if not _FINAL(handle, buffer, 32768, 0):
                raise ctypes.WinError(ctypes.get_last_error())
            return str(buffer.value)
        finally:
            _CLOSE(handle)

    def volume_root(path: str) -> str:
        """The root of the volume a real path lives on (a drive, mount folder or share)."""
        buffer = ctypes.create_unicode_buffer(32768)
        if not _VOLUME(_long(path), buffer, 32768):
            raise ctypes.WinError(ctypes.get_last_error())
        return str(buffer.value)

else:

    def read_link(path: str) -> tuple[str, bool]:
        """Windows only: the prescreen that calls it runs only there."""
        raise OSError("reparse points exist only on Windows")

    def real_directory(path: str) -> str:
        """Windows only."""
        raise OSError("only on Windows")

    def volume_root(path: str) -> str:
        """Windows only."""
        raise OSError("only on Windows")
