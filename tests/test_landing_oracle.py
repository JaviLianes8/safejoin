"""Windows as the oracle: write through each link and find where the file really went."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from conftest import can_symlink, drive_for, pipe_server

from safejoin import SymlinkError, UnsafePathError, is_within, safe_join

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows link targets")
BACK = chr(92)


def _spellings(root: Path, drive: str) -> list[str]:
    rel = str(root)[2:]
    share = BACK * 2 + "localhost" + BACK + root.drive[0] + "$" + rel
    spelled = [
        "c",
        ".." + BACK + "c",
        ".." + BACK + "a" + BACK + ".." + BACK + "c",
        rel + BACK + "c",
        BACK + "c",
        drive + BACK + "c",
        str(root / "c"),
        BACK * 2 + "?" + BACK + str(root / "c"),
    ]
    return spelled + ([share + BACK + "c"] if os.path.isdir(share) else [])


def test_every_landing_is_where_windows_writes(tmp_path: Path) -> None:
    from safejoin._landing import landing

    root = tmp_path / "vol"
    (root / "a" / "c").mkdir(parents=True)
    (root / "c").mkdir()
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    with drive_for(str(root)) as drive:
        spellings, compared = _spellings(root, drive), 0
        for tag, folder in (("r", root / "a"), ("d", Path(drive + BACK + "a"))):
            for index, target in enumerate(spellings):
                link = folder / f"l{tag}{index}"
                os.symlink(target, link, target_is_directory=True)
                try:
                    predicted, cut = landing(link, None)
                    probe = link / f"p{tag}{index}.txt"
                    probe.write_text(target)
                except OSError:
                    continue  # Windows refused to follow it: nothing to compare
                assert not cut, target
                written = [p for p in tmp_path.rglob(probe.name) if p.is_file()]
                assert len(written) == 1, target
                assert os.path.samefile(written[0].parent, predicted), (target, predicted)
                written[0].unlink()
                compared += 1
        # Only a bare rooted target (the volume's own root has no "c") cannot be followed.
        assert compared == 2 * len(spellings) - 2


def test_a_target_name_windows_does_not_rewrite_is_never_followed(tmp_path: Path) -> None:
    base = tmp_path / "base"
    (base / "sub").mkdir(parents=True)
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    pipe = BACK * 2 + "." + BACK + "pipe" + BACK + "safejoin-" + uuid.uuid4().hex
    literal = BACK * 2 + "?" + BACK + str(base / "sub" / "x.")
    os.symlink(pipe, literal)
    os.symlink("sub" + BACK + "x.", base / "l")
    with pipe_server(pipe) as count:
        assert is_within(base, base / "l") is False
        with pytest.raises(SymlinkError, match="reads otherwise"):
            safe_join(base, "l")
        with pytest.raises(UnsafePathError):
            safe_join(base, "sub", "x.")
        assert count[0] == 0
    os.unlink(literal)


def test_a_target_that_climbs_above_its_volume_is_refused(tmp_path: Path) -> None:
    base = tmp_path / "base"
    base.mkdir()
    if not can_symlink(tmp_path):
        pytest.skip("this OS account may not create symlinks")
    climb = BACK.join([".."] * (len(base.parts) + 2)) + BACK + "x"
    os.symlink(climb, base / "l", target_is_directory=True)
    with pytest.raises(OSError):
        (base / "l" / "f.txt").write_text("Windows refuses the climb as well")
    with pytest.raises(SymlinkError, match="above its volume"):
        safe_join(base, "l", "f.txt")
    assert is_within(base, base / "l" / "f.txt") is False
