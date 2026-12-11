"""Release contracts: metadata, mode typing, and the command line under hostile conditions."""

from __future__ import annotations

import io
import subprocess
import sys
import typing
from pathlib import Path

import pytest

import safejoin
from safejoin import safe_open
from safejoin._cli import main
from safejoin._modes import OpenBinaryMode, OpenTextMode, open_flags

_ROOT = Path(__file__).resolve().parent.parent


def test_pyproject_states_a_stable_dependency_free_release() -> None:
    tomllib = pytest.importorskip("tomllib", reason="tomllib arrived in Python 3.11")
    project = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == safejoin.__version__ == "1.0.0"
    assert project["dependencies"] == []
    assert project["requires-python"] == ">=3.10"
    assert "Development Status :: 5 - Production/Stable" in project["classifiers"]
    versions = {c.rsplit(" ", 1)[1] for c in project["classifiers"] if "Python :: 3." in c}
    assert versions == {"3.10", "3.11", "3.12", "3.13", "3.14"}
    assert {"Homepage", "Source", "Issues", "Changelog"} <= set(project["urls"])
    assert project["license"] == "MIT"
    assert project["keywords"]


def test_the_changelog_dates_the_release() -> None:
    text = (_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## [1.0.0] - 2026-12-11" in text


@pytest.mark.parametrize("mode", typing.get_args(OpenTextMode))
def test_every_typed_text_mode_opens_as_text(mode: str) -> None:
    assert "b" not in open_flags(mode)[1]


@pytest.mark.parametrize("mode", typing.get_args(OpenBinaryMode))
def test_every_typed_binary_mode_opens_as_binary(mode: str) -> None:
    assert "b" in open_flags(mode)[1]


@pytest.mark.parametrize(
    ("mode", "kind"),
    [("w", str), ("wb", bytes), ("x+", str), ("ab+", bytes)],
)
def test_safe_open_returns_the_type_its_mode_promises(
    tmp_path: Path, mode: str, kind: type
) -> None:
    with safe_open(tmp_path, f"f{len(mode)}{kind.__name__}", mode=mode) as handle:
        handle.write(kind())
        assert isinstance(handle, io.TextIOBase if kind is str else io.BufferedIOBase)


def test_usage_errors_are_cut_to_200_characters(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["check", "--windows-rules", "x" * 5000, "base", "a"])
    assert caught.value.code == 1
    message = capsys.readouterr().err.splitlines()[-1]
    assert message.startswith("safejoin check: error: ")
    assert len(message.split(": error: ", 1)[1]) <= 200
    assert "x" * 300 not in message


def test_an_interrupt_exits_130(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(*args: object, **kwargs: object) -> object:
        raise KeyboardInterrupt

    monkeypatch.setattr("safejoin._cli.member_parts", interrupted, raising=False)
    monkeypatch.setattr("safejoin._archive.member_parts", interrupted)
    assert main(["member", "a"]) == 130


def test_an_unreadable_archive_is_an_error_with_exit_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    junk = tmp_path / "junk.zip"
    junk.write_bytes(b"not an archive at all" * 10)
    assert main(["scan", str(junk)]) == 1
    assert capsys.readouterr().err.startswith("safejoin: error: cannot read")
    assert main(["scan", str(tmp_path / "missing.zip")]) == 1


def test_a_closed_output_ends_quietly_with_exit_1(tmp_path: Path) -> None:
    code = (
        "import sys; sys.argv = ['safejoin', 'member'] + ['a/b'] * 500000; "
        "from safejoin._cli import main; sys.exit(main())"
    )
    src = str(_ROOT / "src")
    with subprocess.Popen(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=tmp_path,
        env={"PYTHONPATH": src, "SYSTEMROOT": _systemroot()},
    ) as proc:
        assert proc.stdout is not None and proc.stderr is not None
        proc.stdout.read(10)
        proc.stdout.close()
        err = proc.stderr.read()
        assert proc.wait(timeout=60) == 1
    assert b"Traceback" not in err


def _systemroot() -> str:
    import os

    return os.environ.get("SYSTEMROOT", "")
