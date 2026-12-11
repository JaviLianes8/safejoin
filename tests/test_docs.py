"""The documentation is executable: doctests, README and GUIDE examples and transcripts run."""

from __future__ import annotations

import doctest
import importlib
import inspect
import pkgutil
import re
import shlex
import tempfile
from pathlib import Path

import pytest

import safejoin
from safejoin._cli import main

_ROOT = Path(__file__).resolve().parent.parent
_MODULES = ["safejoin"] + [
    f"safejoin.{info.name}" for info in pkgutil.iter_modules(safejoin.__path__)
]
_DOCS = ["README.md", "GUIDE.md", "WINDOWS.md", "ARCHIVES.md", "UPGRADING.md"]
_EXAMPLES = ["README.md", "GUIDE.md", "WINDOWS.md"]
_PYCON = re.compile(r"```pycon\n(.*?)```", re.DOTALL)
_SHELL = re.compile(r"```console\n(.*?)```", re.DOTALL)


@pytest.fixture(autouse=True)
def _temp_inside_the_test(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Examples create temporary directories; keep them under pytest's own folder.
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


def _text(name: str) -> str:
    return (_ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", _MODULES)
def test_module_doctests_pass(name: str) -> None:
    result = doctest.testmod(importlib.import_module(name))
    assert result.failed == 0


@pytest.mark.parametrize("name", safejoin.__all__)
def test_every_public_name_has_a_runnable_example(name: str) -> None:
    value = getattr(safejoin, name)
    if inspect.isroutine(value) or inspect.isclass(value):
        assert ">>>" in (value.__doc__ or ""), name
    else:
        lines = (safejoin.__doc__ or "").splitlines()
        assert any(line.startswith(">>>") and name in line for line in lines), name


@pytest.mark.parametrize("name", _EXAMPLES)
def test_every_pycon_example_runs(name: str) -> None:
    blocks = _PYCON.findall(_text(name))
    assert blocks
    parser, runner = doctest.DocTestParser(), doctest.DocTestRunner()
    # Blocks of one document share a namespace, as a reader following along would.
    namespace: dict[str, object] = {}
    for number, block in enumerate(blocks):
        test = parser.get_doctest(block, namespace, f"{name}[{number}]", name, 0)
        runner.run(test, clear_globs=False)
        namespace.update(test.globs)
    assert runner.summarize(verbose=False).failed == 0


def _transcripts() -> list[tuple[str, str, str]]:
    found = []
    for name in _DOCS:
        for block in _SHELL.findall(_text(name)):
            command, output = "", list[str]()
            for line in [*block.splitlines(), "$ "]:
                if line.startswith("$ "):
                    if command:
                        found.append((name, command, "\n".join(output)))
                    command, output = line[2:], []
                else:
                    output.append(line)
    return found


_TRANSCRIPTS = _transcripts()


def test_the_readme_holds_command_line_transcripts() -> None:
    assert any(name == "README.md" for name, _, _ in _TRANSCRIPTS)


@pytest.mark.parametrize(("name", "command", "expected"), _TRANSCRIPTS)
def test_every_transcript_prints_what_it_shows(
    name: str, command: str, expected: str, capsys: pytest.CaptureFixture[str]
) -> None:
    line, _, status = command.partition("# exit ")
    words = shlex.split(line)
    assert words[0] == "safejoin", f"{name}: transcripts run safejoin: {command}"
    assert main(words[1:]) == int(status), command
    out, err = capsys.readouterr()
    assert (out + err).splitlines() == expected.splitlines(), command


@pytest.mark.parametrize("name", _DOCS)
def test_links_are_absolute_and_examples_use_only_public_names(name: str) -> None:
    text = _text(name)
    for target in re.findall(r"\]\(([^)]+)\)", text):
        assert target.startswith(("https://", "#")), target
    assert "safejoin._" not in text
    assert "\u2014" not in text


def test_the_readme_states_the_windows_residue_of_safe_open() -> None:
    why = _text("README.md").split("## Why another one", 1)[1].split("## Install", 1)[0]
    assert "without a window" not in why
    claim = why[why.index("`safejoin` also opens files") :]
    assert "on Windows the open itself" in " ".join(claim.split())
