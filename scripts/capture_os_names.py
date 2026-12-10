"""Ask the real operating system what it does with each hostile name, and record it.

For every payload in ``tests/hostile.py`` (plus the single names of the fuzz corpus) a
fresh directory ``<scratch>/<n>/inner`` is made next to a sibling ``outside``. The
payload is normalised by the OS (``GetFullPathNameW`` on Windows, ``os.path.abspath``
elsewhere) and, when that stays inside the scratch folder and is not a device, a file
is created there with ``open(..., "x")``, which never overwrites. Every file that then
exists anywhere under ``<n>`` is listed. Nothing outside the scratch folder is opened.

The output is real program output, not hand-written data:

    python scripts/capture_os_names.py <scratch-dir> tests/fixtures/os-capture/<name>.json
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from hostile import NAMES, PAYLOADS  # noqa: E402


def _full_path(path: str) -> str:
    if sys.platform != "win32":
        return os.path.abspath(path)
    import ctypes

    buffer = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetFullPathNameW(path, 32768, buffer, None)  # type: ignore[attr-defined,unused-ignore]
    return buffer.value if length else ""


def _files(root: Path) -> list[str]:
    found = []
    for folder, _, names in os.walk(root):
        for name in names:
            found.append(Path(folder, name).relative_to(root).as_posix())
    return sorted(found)


def _probe(scratch: Path, number: int, payload: str) -> dict[str, object]:
    root = scratch / str(number)
    inner, outside = root / "inner", root / "outside"
    inner.mkdir(parents=True)
    outside.mkdir()
    row: dict[str, object] = {"payload": payload}
    if "\x00" in payload:
        row.update(normalised=None, device=False, attempted=False, error="NUL byte")
        return row
    # Exactly what a naive caller does: os.path.join, then let the OS normalise it.
    full = _full_path(os.path.join(inner, payload))
    device = full.startswith(("\\\\.\\", "\\\\?\\"))
    try:
        normalised = Path(full).relative_to(root).as_posix()
    except ValueError:
        normalised = None  # outside the scratch folder: never opened
    row.update(normalised=normalised, device=device)
    attempted = normalised is not None and not device
    row["attempted"] = attempted
    if attempted:
        try:
            Path(full).parent.mkdir(parents=True, exist_ok=True)
            with open(full, "x", encoding="utf-8"):
                pass
            row["error"] = None
        except (OSError, ValueError) as exc:
            row["error"] = f"{type(exc).__name__} winerror={getattr(exc, 'winerror', None)}"
    row["files"] = _files(root)
    return row


def main(scratch_dir: str, output: str) -> None:
    scratch = Path(scratch_dir)
    scratch.mkdir(parents=True, exist_ok=False)
    payloads = list(dict.fromkeys([*PAYLOADS, *NAMES]))
    try:
        rows = [_probe(scratch, number, payload) for number, payload in enumerate(payloads)]
    finally:
        shutil.rmtree(scratch)
    capture = {
        "note": "real output of scripts/capture_os_names.py; regenerate, never edit",
        "captured": date.today().isoformat(),
        "system": platform.platform(),
        "filesystem_root": "inner",
        "python": platform.python_version(),
        "rows": rows,
    }
    text = json.dumps(capture, indent=1, ensure_ascii=True) + "\n"
    Path(output).write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
