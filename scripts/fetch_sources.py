"""Fetch the public references the source tests read, and record them in MANIFEST.json.

The copies stay on the maintainer's machine (git ignores them); only the manifest with each
URL, date, size and SHA-256 is tracked. Run from the repository root:

    python scripts/fetch_sources.py
"""

from __future__ import annotations

import datetime
import hashlib
import json
import urllib.request
from pathlib import Path

SOURCES = {
    "ms-naming-a-file.md": "https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/"
    "desktop-src/FileIO/naming-a-file.md",
    "pep-0706.rst": "https://raw.githubusercontent.com/python/peps/main/peps/pep-0706.rst",
}
LICENCES = {
    "ms-naming-a-file.md": "Microsoft documentation, CC BY 4.0; local copy only",
    "pep-0706.rst": "PEP 706, public domain or CC0-1.0-Universal; local copy only",
}

FOLDER = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "sources"


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    today = datetime.date.today().isoformat()
    entries = []
    for name, url in SOURCES.items():
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json, text/plain"}
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
        (FOLDER / name).write_bytes(body)
        entries.append(
            {
                "file": name,
                "url": url,
                "fetched": today,
                "size": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
                "licence": LICENCES[name],
            }
        )
    manifest = {"note": "public references fetched for the source tests", "files": entries}
    text = json.dumps(manifest, indent=2) + "\n"
    (FOLDER / "MANIFEST.json").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
