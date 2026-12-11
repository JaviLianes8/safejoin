# safejoin 1.0.0 certification report

Progress:
- [x] Branch `release/1.0.0` created from `main` (0.2.0, e0fbabe)
- [x] Baseline gates run on 0.2.0
- [x] Ground truth: real OS captures on Windows 11 and Linux, public sources with manifest, `tarfile` data filter as oracle (item 7)
- [x] API review and 1.0.0 changes (items 1 to 5)
- [x] Contract, oracle, fuzz and author mutation round (items 6, 9, 18)
- [x] Docs: README, GUIDE, CHANGELOG (items 11, 12)
- [x] Packaging, e2e and upgrade from PyPI 0.2.0 (items 8, 10, 13, 14)
- [x] Gates (item 15)
- [ ] Independent reviewer and five QA lenses (items 16, 19): pending, run by the maintainer
- [ ] PR and trace guard (item 17): PR open, review pending; merge and PyPI publish left to the maintainer

## Scorecard (at the head of the PR)

| # | Item | Verdict | Evidence |
| --- | --- | --- | --- |
| 1 | API reviewed for stability | PASS | Same fifteen names as 0.2.0, same parameters, defaults, error classes and `reason` tags, same four commands; every behaviour change in CHANGELOG 1.0.0 and the guide's "Upgrading from 0.2" section |
| 2 | `__all__` exact | PASS | `test_contract` pins `__all__`; `test_docs` checks every public name has an example |
| 3 | Docstrings with runnable examples | PASS | `>>>` examples on every public function, error class, `RESERVED_NAMES` and `SymlinkPolicy`; module doctests, README and GUIDE `pycon` blocks and `$ safejoin` transcripts run in `test_docs` |
| 4 | Typed end to end | PASS | `mypy --strict src tests` clean; `py.typed` shipped; `safe_open` overloads give `IO[str]`, `IO[bytes]` or `IO[Any]` by mode, checked by `reveal_type` in a strict external consumer on 3.10.19 and 3.14.2 |
| 5 | Typed, documented, safe errors | PASS | errors table in GUIDE; messages quote at most 60 characters of any input (`test_messages`, 23 hostile calls, every message under 300 characters); `.part` keeps the whole input; errors pickle and report module `safejoin`; raw `ValueError`/`OSError`/`LookupError` no longer escape |
| 6 | Contract asserts the full promise | PASS | 409 tests (156 functions): promise per public name, OS captures, sources, `tarfile` oracle, fuzz, timing, edge contracts from the mutation round |
| 7 | Real ground truth | PASS | OS captures on Windows 11 build 26300 and WSL2 Linux; Microsoft naming rules and PEP 706 fetched 2026-12-11 (manifest tracked); `tarfile.data_filter` as an independent oracle |
| 8 | Real e2e incl. PyPI upgrade | PASS | wheel in clean venvs, suite run from the sdist with `src` removed against the installed package, CLI driven by subprocess, a real closed pipe; PyPI 0.2.0 upgraded in place, results match CHANGELOG |
| 9 | Seeded fuzz, no crash, hang or blow-up | PASS | `test_fuzz` and `test_fuzz_hostile` (damaged zip/tar, 600 archives; 12,000 raw strings through the pure checks); five quadratic paths found and fixed, pinned by timing contracts |
| 10 | Every interpreter on this PC | PASS | see "Interpreter matrix" |
| 11 | README | PASS | problem, verified why, install, quick start, API table, refusals; absolute links tested; `twine check --strict` PASSED |
| 12 | CHANGELOG dated 1.0.0 | PASS | `## [1.0.0] - 2026-12-11`; 0.2.0 dated with its real PyPI upload, 2026-11-02 |
| 13 | pyproject | PASS | 1.0.0, Production/Stable, OS Independent, 3.10 to 3.14, MIT, Homepage/Source/Issues/Changelog, keywords, no dependencies (contract-tested) |
| 14 | sdist and wheel contents | PASS | wheel: thirteen modules, `py.typed`, LICENSE; sdist: src, tests, OS captures, sources manifest only (no third-party text), the two capture scripts, docs |
| 15 | Gates exit 0 alone | PASS | see "Gates" |
| 16 | Independent reviewer | pending | run by the maintainer |
| 17 | PR, trace guard | pending | PR open from `release/1.0.0`; merge and PyPI publish left to the maintainer |
| 18 | Mutation round | PASS | 50 author mutations; 10 survivors and 1 hang, each closed by a new contract (one is equivalent on Windows and killed on Linux), see below |
| 19 | Five QA lenses | pending | run by the maintainer |

## Baseline on 0.2.0 (e0fbabe, before any change)

| Command | Result |
| --- | --- |
| `ruff format --check .`, `ruff check .`, `mypy --strict src` | exit 0 |
| `pytest` | 273 passed, 4 skipped (61 s) |
| `pytest --doctest-modules src` | no doctests |

Measured on PyPI 0.2.0 in a clean venv (Python 3.13.17): a 50,000-character part gave a
50,042-character message; `symlinks="deny"` with 300 parts took 6.2 s; a 4,000-component
missing tail took 9.2 s; a path too long for Windows raised a bare `ValueError`; an unknown
encoding gave a 5,018-character `LookupError`; error classes reported `safejoin._errors`.

## Ground truth (item 7)

- `tests/fixtures/os-capture/windows.json` (Windows 11 10.0.26300, 113 rows) and `linux.json`
  (WSL2, Linux 6.6.87.2, Python 3.14.4) were written by `scripts/capture_os_names.py`. It joins
  each payload naively under a fresh directory, lets the OS create the file (`open(..., "x")`)
  and records where it actually landed. `test_os_capture` then checks that every payload
  safejoin accepts lands exactly where the OS put it (32), every payload the OS placed outside
  or elsewhere is refused (29), and every name Windows aliases (devices, trailing dots and
  spaces, streams: 20) is refused by `check_part(windows_rules=True)` on any OS.
- Findings: on build 26300 `CON.txt` and `AUX.` are stored as plain files, `NUL` is still the
  device; trailing dots and spaces are dropped; `a:b` writes a stream. The guide records them.
- `tests/fixtures/sources/MANIFEST.json`: the Microsoft "Naming Files, Paths, and Namespaces"
  page (CC BY 4.0, sha256 `bf2485c9...`) and PEP 706 (public domain/CC0, sha256 `4931e979...`),
  both fetched 2026-12-11 by `scripts/fetch_sources.py`. The copies are gitignored; only the
  manifest is tracked. `test_sources_truth` checks the 28 reserved names, the reserved
  characters, trailing dot/space and PEP 706's rules against the text, and skips if absent.
- `test_oracle_tarfile`: for generated member names and link targets, whenever safejoin accepts,
  `tarfile.data_filter` must not refuse (its own `ValueError`/`OSError` counts as no answer).
- README's "why": Werkzeug 3.1.9 `safe_join`, checked 2026-12-11, follows a junction out and
  accepts `a.txt:stream`, `x.` and `C:x`.

## API review and 1.0.0 changes (items 1 to 5)

No public name, parameter or default changed. Changes, all in CHANGELOG 1.0.0:

- Messages quote at most 60 characters of any input (`_text.quoted`) and OS errors are cut to
  their reason; the command line cuts usage errors to 200 characters.
- Error classes report module `safejoin`; they survive pickling.
- Too-long paths, unencodable names and unreadable links raise `InvalidPartError` or
  `SymlinkError`; an unknown `encoding`/`errors` gives a short `LookupError`.
- `safe_open` is overloaded by mode literal (20 text modes, 12 binary modes).
- CLI: exit 130 on interrupt, exit 1 without a traceback on a closed pipe.
- Linear cost: containment compares part by part; the deny walk is one pass; the prescreen
  uses a deque and stops at the first missing component; `scan` tracks links in a trie; on
  Windows a missing tail is resolved without `Path.resolve()`'s quadratic walk.
- `scan` reports a damaged zip as unreadable instead of leaking `OSError` (found by fuzz).

## Author mutation round (item 18)

50 hand-written mutations over every module (`_rules` R1-R9, `_join` J1-J6, `_paths` P1-P7,
`_prescreen` S1-S3, `_open` O1-O5, `_modes` D1-D3, `_archive` A1-A5, `_scan` C1-C4, `_text`
T1-T2, `_cli` L1-L4, `_errors` E1-E2). Each copy ran the full suite with `-x` on Windows,
Python 3.13.2.

| Result | Mutations |
| --- | --- |
| Killed by the existing suite | 39 |
| Hung (S1, loop limit raised) | 1: now killed by `test_a_link_loop_is_refused_quickly` |
| Survived, closed by a new contract | 9 |
| Survived on Windows, equivalent there | 1 (O5) |

| Survivor | Mutation | Contract that kills it now |
| --- | --- | --- |
| J4 | ignore a link left after resolution | `test_contract_edges::test_a_resolution_that_leaves_a_link_behind_is_refused` |
| P1 | keep a leftover `..` as inside | `test_a_leftover_climb_counts_as_outside` |
| P2 | case-sensitive compare on Windows | `test_containment_ignores_case_on_windows_paths_only` |
| P3 | wrong `\\?\UNC\` prefix strip | `test_extended_length_prefixes_compare_equal_to_plain_paths` |
| P7 | resolve the first missing component too | `test_resolve::test_a_missing_name_resolves_to_where_windows_stores_it` (checked against the file Windows creates) |
| S2 | treat `\\.\` link targets as disk paths | `test_device_link_targets_have_no_disk_path` |
| S3 | let the prescreen climb above its root | `test_the_prescreen_never_climbs_above_its_root` |
| A5 | drop the landing check in `safe_link_target` | `test_a_link_target_that_lands_outside_says_where` |
| C3 | raise the zip link size limit | `test_an_oversized_zip_link_target_is_not_trusted` |
| O5 | accept any non-directory in `safe_open` | equivalent on Windows (device names are refused before open); killed on Linux by `test_open::test_a_planted_fifo_is_refused_without_blocking`, run with the mutation applied in WSL |

Every new contract was re-run against its mutation and fails with it applied.

## Packaging and end-to-end (items 8, 10, 14)

- Build from a clean clone: `python -m build`, `twine check --strict` PASSED for wheel and sdist.
- Upgrade: in one venv, PyPI 0.2.0 was installed, probed, upgraded in place to the 1.0.0 wheel
  and probed again. Messages went from 50,042 to 96 characters, module `safejoin._errors` to
  `safejoin`, bare `ValueError` to `InvalidPartError`, `LookupError` 5,018 to 102 characters,
  deny with 300 parts 6.23 s to 0.01 s, 4,000-component tail 9.23 s to 0.02 s. Unchanged:
  plain joins, escapes, member checks and `is_within` give the same results.
- CLI e2e: `test_e2e_cli` installs the wheel in a fresh venv and drives `safejoin` by
  subprocess (check, within, member, scan, exit codes, a junction or symlink out).

### Interpreter matrix

Wheel installed in a clean venv, suite run from the extracted sdist with `src` removed.

Run at 7d78a64 (the head before this report).

| Interpreter | Result |
| --- | --- |
| 3.10.19 (uv) | 400 passed, 9 skipped (one more: the pyproject contract needs `tomllib`) |
| 3.11.9 | 401 passed, 8 skipped |
| 3.12.12 (uv) | 401 passed, 8 skipped |
| 3.13.2 | 401 passed, 8 skipped |
| 3.13.17 | 401 passed, 8 skipped |
| 3.14.2 (uv) | 401 passed, 8 skipped |
| 3.14.2t (uv, GIL disabled) | 401 passed, 8 skipped |
| WSL2 Ubuntu, Linux 6.6.87.2, Python 3.14.4 | 394 passed, 15 skipped; `mypy --strict src tests` clean; ruff clean |

The first run at d6c3973 failed the closed-pipe contract on 3.10, 3.11, 3.12 and 3.14:
there Windows reports a write to a closed pipe as `EINVAL`, not `EPIPE`, and the command
printed "Invalid argument" and exited 120 at shutdown. 7d78a64 treats an `OSError` with an
unwritable stdout as a closed pipe; the run above is after that fix.

Not runnable here: the uv 3.13t trampoline; 3.8 and 3.9 are below `requires-python`.
Skips are platform-specific tests (POSIX-only or Windows-only) and the source tests, whose
third-party copies are not shipped in the sdist.

## Gates (item 15)

Each command run alone in the repository at 7d78a64, Windows, Python 3.13.2, ruff 0.17.0:

| Command | Result |
| --- | --- |
| `ruff format --check .` | exit 0, 43 files already formatted |
| `ruff check .` | exit 0 |
| `mypy --strict src` | exit 0, 13 source files |
| `pytest` | exit 0, 405 passed, 4 skipped (77 s) |

The 4 skips: three POSIX-only tests (FIFO, open with `O_NOFOLLOW`, POSIX backslash and colon) and the corpus case for lexical mode without `deny`, which by design does not follow links.

## Decisions for the maintainer

- Items 16, 17 and 19: independent reviewer, PR merge and the five QA lenses are yours.
- Nothing was uploaded to PyPI.
