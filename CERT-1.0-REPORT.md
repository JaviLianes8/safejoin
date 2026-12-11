# safejoin 1.0.0 certification report

Progress:
- [x] Branch `release/1.0.0` created from `main` (0.2.0, e0fbabe)
- [x] Baseline gates run on 0.2.0
- [x] Ground truth: real OS captures on Windows 11 and Linux, public sources with manifest, `tarfile` data filter as oracle (item 7)
- [x] API review and 1.0.0 changes (items 1 to 5)
- [x] Contract, oracle, fuzz and author mutation round (items 6, 9, 18)
- [x] Docs: README, GUIDE, CHANGELOG (items 11, 12)
- [x] Packaging, e2e and upgrade from PyPI 0.2.0 (items 8, 10, 13, 14)
- [x] Five QA lenses, round 1 at d06c0dd: every finding fixed with a contract (item 19, re-verification pending)
- [x] Gates, matrix and mutation round on the fixed head (items 10, 15, 18)
- [x] QA round 2 at 2600df6: B1, C1, A7, A8, E5 to E9 fixed with contracts; gates, matrix, item 14 and mutation round 2 on the final code (d0a106e)
- [ ] Independent reviewer (item 16): pending
- [ ] PR and trace guard (item 17): PR #3 open; merge and PyPI publish left to the maintainer

## Scorecard (at the head of PR #3, code at d0a106e)

| # | Item | Verdict | Evidence |
| --- | --- | --- | --- |
| 1 | API reviewed for stability | PASS | Same fifteen names as 0.2.0, same parameters, defaults, error classes and `reason` tags, same four commands; `--version` and `python -m safejoin` added; every behaviour change in CHANGELOG 1.0.0 and the guide's "Upgrading from 0.2" |
| 2 | `__all__` exact | PASS | `test_contract` pins `__all__`; `test_the_package_exposes_only_its_public_names` pins `dir(safejoin)` |
| 3 | Docstrings with runnable examples | PASS | `>>>` examples on every public function, error class, `RESERVED_NAMES` and `SymlinkPolicy`; README and GUIDE `pycon` blocks and `$ safejoin` transcripts run in `test_docs` |
| 4 | Typed end to end | PASS | `mypy --strict src tests` clean; `py.typed` shipped; `test_typing` runs mypy on a strict consumer and pins `IO[str]`, `IO[bytes]`, `IO[Any]` by mode, now also from an installed wheel (E9) |
| 5 | Typed, documented, safe errors | PASS | errors table in GUIDE, now including the `OSError` of the open itself; messages quote at most 60 characters of any input, and `scan` keeps foreign error text to one line of 60 (`test_foreign_error_text_is_one_short_line`) |
| 6 | Contract asserts the full promise | PASS | 441 passed, 10 skipped in a clean clone at d0a106e: promise per public name, the three escapes, the link prescreen of every resolving function (real pipe server, unroutable share, alias spellings), OS captures, sources, `tarfile` oracle, fuzz, timing, edge and layer contracts |
| 7 | Real ground truth | PASS | OS captures on Windows 11 build 26300 and WSL2 Linux; Microsoft naming rules and PEP 706 fetched 2026-12-11 (manifest tracked); `tarfile.data_filter` oracle; escapes reproduced on real NTFS (junctions, a Kelvin-sign sibling, a case-sensitive folder, alternate streams) |
| 8 | Real e2e incl. PyPI upgrade | PASS | wheel in clean venvs, suite from the sdist with `src` removed and `SAFEJOIN_WHEEL` set, CLI by subprocess; PyPI 0.2.0 upgraded in place on every interpreter with a pipe and alias probe, see "Interpreter matrix" |
| 9 | Seeded fuzz, no crash, hang or blow-up | PASS | `test_fuzz`, `test_fuzz_hostile`, timing contracts; lens c: linear scaling, 54k hostile paths, races without escape |
| 10 | Every interpreter on this PC | PASS | 3.10.19, 3.11.9, 3.12.12, 3.13.2, 3.13.17, 3.14.2, 3.14.2t and WSL 3.14.4, wheel e2e and PyPI 0.2.0 upgrade on each, see "Interpreter matrix" |
| 11 | README | PASS | `twine check --strict` PASSED at d0a106e; guarantees restated for the link prescreen, alias spellings and the Windows open |
| 12 | CHANGELOG dated 1.0.0 | PASS | `## [1.0.0] - 2026-12-11` with a Security section for the three escapes |
| 13 | pyproject | PASS | 1.0.0, Production/Stable, 3.10 to 3.14, MIT, Homepage/Source/Issues/Changelog, keywords, no dependencies (contract-tested) |
| 14 | sdist and wheel contents | PASS | wheel (21 entries, byte-identical at 0c75dd5 and d0a106e): fifteen modules, `py.typed`, LICENSE; sdist (57 entries): src, tests with the OS captures and the sources `MANIFEST.json` only, the two capture scripts, docs. No scratch files, no third-party text |
| 15 | Gates exit 0 alone | PASS | at d0a106e: `ruff format --check .`, `ruff check .`, `mypy --strict src tests`, `pytest` (441 passed, 10 skipped), see "Gates" |
| 16 | Independent reviewer | pending | |
| 17 | PR, trace guard | pending | PR #3 open from `release/1.0.0`; merge and PyPI publish left to the maintainer |
| 18 | Mutation round | PASS | author round: 50 mutations; fix round: 19; round 2: 31 (the 19 again, lens e round 2 survivors, C1/B1 undone), all killed, see below |
| 19 | Five QA lenses | pending | round 1 at d06c0dd: a FAIL, b FAIL, c FAIL, d PASS, e FAIL; round 2 at 2600df6: d PASS, b FAIL (B1), new findings from a, c, e (C1, A7, A8, E5 to E9); all fixed below; re-verification by the lenses pending |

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

## QA round 1 (lenses a to e, d06c0dd) and fixes (item 19)

Each finding has a contract. "Old" is the contract run against d06c0dd (Windows 3.13.2 and
WSL 3.14.4), "new" the same contract at c5132a4.

### Escapes (all on Windows)

| Finding | Root fix | Contract | Old | New |
| --- | --- | --- | --- | --- |
| F1 stream of a link (`jnc:evil` with `windows_rules=False`) wrote into the link target; `safe_open` left `out:x` behind | every walk below the base (`lstat_step`: deny walk, prescreen, final link check) checks a `name:stream` component on `name`; a link there is `SymlinkError` whatever `windows_rules` says, before anything is opened | `test_escapes::test_a_stream_of_a_junction_is_refused_without_windows_rules`, `test_safe_open_creates_nothing_through_a_stream_of_a_junction`, `test_a_stream_of_a_file_symlink_is_refused` | FAIL (accepted; `out:x` created) | PASS |
| F2 case-variant symlink chain in `scan` gave (6, []) | link-chain trie keyed on NFKC + casefold | `test_escapes::test_a_link_chain_that_differs_only_in_case_is_reported` | FAIL (Windows and Linux) | PASS |
| F3 junction to a sibling that differs only in case (`pak` vs `pa` + U+212A; `data` vs `DATA` in a case-sensitive folder) passed as inside | new `_inside.relative_inside(on_disk=True)`: exact match of the resolved base, otherwise inside only if `os.stat` says it is the same directory (only for casefold-equal spellings, so no other volume or share is touched); lexical mode compares ASCII letters only | `test_escapes::test_a_kelvin_sign_sibling_is_outside`, `test_a_case_sensitive_sibling_is_outside` (safe_join, safe_open read and write, safe_member_path, is_within resolved and lexical) | FAIL | PASS |

Controls that pass on both: `test_a_stream_of_an_ordinary_file_stays_allowed_without_windows_rules`,
`test_a_base_spelled_in_another_case_is_still_the_base`. Layer contracts added in the mutation
round: `test_each_layer_refuses_the_escapes_on_its_own`, `test_only_a_case_variant_of_the_base_is_asked_to_the_os`.

Upgrade probe (PyPI 0.2.0 then the 1.0.0 wheel in the same venv): the Kelvin-sign sibling went
from accepted to `TraversalError`. 0.2.0 already refused the stream of a junction: F1 came in
with the linear Windows resolver of this release round and is closed before release.

### Other findings

| Finding | Fix | Contract | Old | New |
| --- | --- | --- | --- | --- |
| A1 piped stdout escaped non-ASCII paths | stdout uses the file system encoding and error handler; stderr keeps `backslashreplace` | `test_contract_qa::test_piped_output_spells_the_path_as_the_os_does` | FAIL (`\u65e5\u672c/x`) | PASS (UTF-8 bytes) |
| A2 docs promised more than the code | README, GUIDE (words, errors, checks, guarantees table, archives, upgrade notes), CHANGELOG restated | `test_docs` runs every example | n/a | PASS |
| A3 GUIDE chain example `l/x` never flagged | example replaced by what `scan` reports; the guide says to refuse the whole archive on any problem | `test_scan::test_writing_through_a_symlinked_directory_is_reported`, `test_a_link_target_through_an_earlier_symlink_is_reported` | n/a | PASS |
| A4 `scan` quoted foreign error text up to 120 characters, whole for a missing file | `brief` keeps one line of 60, OS errors reduced to their reason | `test_foreign_error_text_is_one_short_line`, `test_a_missing_archive_names_the_reason_not_the_os_text` | FAIL | PASS |
| A5 a 300-character name: `SymlinkError` on Linux | `ENAMETOOLONG` maps to `InvalidPartError` | `test_a_name_too_long_for_the_os_is_an_invalid_part` | FAIL on Linux | PASS |
| A6 raw `FileNotFoundError`, no `--version`, no `python -m`, `--help` wording, `annotations` in `dir()`, "1 members" | documented as the open's own `OSError`; `--version`; `__main__`; README wording; no `__future__` import in `__init__`; singular | `test_safe_open_raises_what_open_raises_for_a_missing_parent`, `test_the_command_has_a_version_and_runs_as_a_module`, `test_the_package_exposes_only_its_public_names`, `test_one_member_is_counted_in_the_singular` | FAIL (all but the first, a doc fix) | PASS |
| D1 `scan LICENSE` gave two lines about gzip | a tar that does not open is "not a zip or tar archive", one line | `test_a_file_that_is_no_archive_is_one_plain_line[empty,text]` | FAIL | PASS |
| D2 `scan` blocked on a FIFO | `stat` then non-blocking open and `fstat`: only a regular file is read | `test_a_fifo_is_refused_without_blocking`, `test_a_directory_or_device_is_refused_before_reading` | FAIL | PASS |
| E1 `safe_link_target` loop check removable | contract with an in-base loop `l1` -> `l2` -> `l1` | `test_a_link_loop_below_the_member_is_refused` | PASS (code was right) | kills M1 |
| E2 POSIX `_step` ENOTDIR swap branch | injected race: component vanishes mid-walk | `test_a_component_that_vanishes_mid_walk_is_a_link_error` | PASS (code was right) | kills M2 |
| E3 `_require_regular` untested on Windows | direct contract on the `NUL` device descriptor; on Windows a device, pipe or directory is refused before the open, so the call is only reachable this way | `test_only_regular_files_pass_the_final_check` | PASS | kills M17 |
| E4 `safe_open` typing not pinned | strict mypy run on a consumer with `reveal_type` | `test_typing::test_safe_open_is_typed_by_mode` | PASS | pins the overloads |

## QA round 2 (2600df6) and fixes (item 19)

Lens d PASS. Lens b FAIL (B1, over-refusal only). Lenses a, c and e: every round 1 finding closed and
pinned, new findings below. "Old" is the contract run against 2600df6, "new" at the final commit
(Windows 3.13.2; the POSIX ones also in WSL).

| Finding | Fix | Contract | Old | New |
| --- | --- | --- | --- | --- |
| C1 a link to `\\.\pipe\X` made `safe_link_target` connect twice before refusing; `is_within` with the base or target spelled another way (junction alias, 8.3, `\\?\Volume{GUID}\`, `\\localhost\D$\`) skipped the prescreen and connected too | `_prescreen` rewritten: the path is walked from its anchor with `lstat` and every link read with `readlink`, never opened; the base is recognised by `os.stat` identity of each directory on the way; a device target is `SymlinkError`; a path or link on a share other than the base's (UNC or a mapped drive, asked locally with `GetDriveTypeW`) is outside without contact. `safe_join`, `safe_open`, `safe_member_path`, `is_within` and `safe_link_target` all run it before any resolve | `test_contract_links::test_no_public_function_connects_to_a_linked_pipe` (real pipe server counting connections; 10 calls per spelling, 5 spellings, plus `\\?\pipe\` and `\\.\pipe\` targets), `test_a_link_to_an_unroutable_share_is_refused_without_contacting_it` (192.0.2.1, under 5 s), `test_contract_pins::test_a_mapped_network_drive_counts_as_another_share` | FAIL (6 connections; 21 s of SMB attempts) | PASS (0 connections; under 5 s) |
| B1 a link inside the base written through another spelling of the base was refused | decided by identity, as above, so the guide's "decided by the directory itself" now holds for link targets | `test_a_link_target_spelled_through_an_alias_of_the_base_is_inside` (junction, 8.3, volume GUID: `safe_join`, `is_within`, `safe_link_target`, `safe_open` write lands inside), `test_a_link_target_spelled_through_an_alias_of_another_directory_is_outside` | FAIL | PASS |
| A7 README table said `member` | `member_name`, also in GUIDE | `test_docs` | n/a | PASS |
| A8 README promised "no link swap window" | README row and `safe_open` docstring say it refuses a swapped link; README "not covered" names the Windows residue and a link swapped in during a call; GUIDE states the prescreen sees links as they are during the call | `test_docs` | n/a | PASS |
| E5 lexical ASCII-only fold vs `.upper()` | pins with dotless i, long s and the Kelvin sign | `test_contract_pins::test_lexical_windows_containment_folds_ascii_letters_only`, `test_is_within_lexical_does_not_fold_lookalikes` | PASS, kills `.upper()` on 2600df6 | kills M20 |
| E6 scan `_key` casefold vs `.lower()` | chain `SS` then sharp s (`ß/x`) | `test_the_scan_folds_names_fully_not_just_lower_case` | PASS, kills `.lower()` on 2600df6 | kills M21 |
| E7 prescreen `bases` vs `bases[:1]` | absolute link to the real base when the base is a junction | `test_contract_links::test_an_absolute_link_to_the_real_base_counts_when_the_base_is_a_junction` | PASS, kills `bases[:1]` on 2600df6 | kills M22 (the identity check that replaced `bases`) |
| E8 hard link target from the member's folder | `safe_link_target(base, "d/m", "x", hard=True) == base/x` | `test_a_hard_link_target_is_relative_to_the_archive_root` | PASS, kills the mutation on 2600df6 | kills M23 |
| E9 `test_typing` failed against an installed wheel (site-packages in `MYPYPATH`) | `MYPYPATH` only for a source tree; mypy given the running interpreter | `test_typing::test_safe_open_is_typed_by_mode` from the sdist with `src` removed | FAIL (2600df6 wheel) | PASS |

Upgrade probe on every Windows interpreter (PyPI 0.2.0, then the wheel in the same venv): pipe
connections from `safe_link_target` and an alias-spelled `is_within`, and an alias-spelled link
inside the base, see "Interpreter matrix".

## Mutation rounds (item 18)

Author round (before QA): 50 hand-written mutations over every module, each with the full suite
and `-x` on Windows 3.13.2: 39 killed, 1 hang and 9 survivors closed by contracts, 1 equivalent on
Windows (O5) killed on Linux. Those contracts are still in the suite.

Fix round, at the fixed head: each mutation applied alone, full suite with `-x`. Windows runs on
Python 3.13.2 (two worktrees), POSIX runs in WSL2 Ubuntu Python 3.14.4.

| # | Mutation | Where run | Killed by |
| --- | --- | --- | --- |
| M1 | lens e: `safe_link_target` loop check `if False` | Windows, WSL | `test_a_link_loop_below_the_member_is_refused` |
| M2 | lens e: `_step` vanished component `is_link=False` | WSL | `test_a_component_that_vanishes_mid_walk_is_a_link_error` |
| M3 | F3 undone: case variant accepted without `stat` | Windows | `test_a_kelvin_sign_sibling_is_outside` |
| M4 | F3 undone: lexical compare by `lower()` | Windows | `test_a_kelvin_sign_sibling_is_outside` |
| M5 | F3 undone: `on_disk` ignored | Windows | `test_a_case_sensitive_sibling_is_outside` |
| M6 | F1 undone: no stream check | Windows | `test_a_stream_of_a_junction_is_refused_without_windows_rules` |
| M7 | F1 undone: stream checked on the whole name | Windows | `test_a_stream_of_a_junction_is_refused_without_windows_rules` |
| M8 | F1 undone in the prescreen only | Windows | `test_each_layer_refuses_the_escapes_on_its_own` (survived until this contract) |
| M9 | F2 undone: chain names compared exactly | Windows, WSL | `test_a_link_chain_that_differs_only_in_case_is_reported` |
| M10 | A1 undone: stdout `backslashreplace` | Windows | `test_piped_output_spells_the_path_as_the_os_does` |
| M11 | A4 undone: foreign text cut at 120 | Windows | `test_foreign_error_text_is_one_short_line` |
| M12 | D1 undone: tar open error passed through | Windows, WSL | `test_a_file_that_is_no_archive_is_one_plain_line[empty]` |
| M13 | D2 undone: only directories refused | Windows, WSL | `test_a_directory_or_device_is_refused_before_reading` |
| M14 | A5 undone: `ENAMETOOLONG` not mapped | WSL | `test_a_name_too_long_for_the_os_is_an_invalid_part` |
| M15 | A6 undone: `__future__` import in `__init__` | Windows | `test_the_package_exposes_only_its_public_names` |
| M16 | A6 undone: always "members" | Windows | `test_one_member_is_counted_in_the_singular` |
| M17 | E3: `_require_regular` check `if False` | Windows, WSL | `test_only_regular_files_pass_the_final_check` |
| M18 | F3: `stat` for any spelling, not only case variants | Windows | `test_only_a_case_variant_of_the_base_is_asked_to_the_os` (survived until this contract) |
| M19 | F3 undone in `_settle` only (lexical compare) | Windows | `test_each_layer_refuses_the_escapes_on_its_own` (survived until the contract used a case-sensitive sibling) |

All 19 killed. M8, M18 and M19 first survived because another layer refused the same input; each
layer now has its own contract, and each was re-run against its mutation and killed.

Round 2, at the final code (0c75dd5, then d0a106e which only adds a skip to a test fixture): the 19
above re-applied to the new code plus the lens e survivors of round 2 and every C1/B1 fix undone.
Windows: 3.13.2, full suite with `-x`. WSL: Ubuntu, Python 3.14.4, for the POSIX paths.

| # | Mutation | Where run | Killed by |
| --- | --- | --- | --- |
| M1 | `safe_link_target` final link check `if False` | WSL | `test_a_link_loop_below_the_member_is_refused` (on Windows the prescreen now refuses the loop first, so this check is a second layer there) |
| M2 | `_step` vanished component `is_link=False` | WSL | `test_a_component_that_vanishes_mid_walk_is_a_link_error` |
| M3 to M12, M15 to M19 | as above | Windows (M9, M12, M17 also WSL) | same contracts as above (M9 now first by `test_the_scan_folds_names_fully_not_just_lower_case`) |
| M13 | scan pre-check refuses only directories | Windows, WSL | `test_the_scan_never_opens_a_device` (new: the `fstat` check after the open refused the device too, so the pre-check had no contract of its own) |
| M14 | `ENAMETOOLONG` not mapped | WSL | `test_a_name_too_long_for_the_os_is_an_invalid_part` |
| M20 | E5: lexical fold by `.upper()` | Windows | `test_lexical_windows_containment_folds_ascii_letters_only` |
| M21 | E6: scan key by `.lower()` | Windows, WSL | `test_the_scan_folds_names_fully_not_just_lower_case` |
| M22 | E7/B1: no identity check in the prescreen | Windows | `test_a_link_target_spelled_through_an_alias_of_the_base_is_inside` |
| M23 | E8: hard link from the member's folder | Windows, WSL | `test_a_hard_link_target_is_relative_to_the_archive_root` |
| M24 | C1: `is_within` skips the prescreen | Windows | `test_no_public_function_connects_to_a_linked_pipe` |
| M25 | C1: `safe_link_target` skips the prescreen | Windows | `test_no_public_function_connects_to_a_linked_pipe` |
| M26 | C1: a share other than the base's walked | Windows | `test_a_link_to_an_unroutable_share_is_refused_without_contacting_it` |
| M27 | C1: device anchor accepted | Windows | `test_no_public_function_connects_to_a_linked_pipe` |
| M28 | C1: `\\.\` link target read as a disk path | Windows | `test_device_link_targets_have_no_disk_path` |
| M29 | C1: mapped network drive treated as local | Windows | `test_a_mapped_network_drive_counts_as_another_share` |
| M30 | C1: `safe_join` skips the prescreen | Windows | `test_no_public_function_connects_to_a_linked_pipe` |
| M31 | an unreadable name outside the base raises instead of counting as outside | Windows | `test_a_link_to_an_unusable_name_outside_is_a_traversal` (survived until this contract) |

Old-code proof for the round 2 pins: on 2600df6 with the new tests copied in, E5 `.upper()`, E6
`.lower()`, E7 `bases[:1]` and E8 each fail their pin, and the unmutated 2600df6 passes them.
All 31 killed; M1, M2 and M14 are POSIX paths and equivalent on Windows (M2 needs the injected
POSIX race, M14 `ENAMETOOLONG`, which Windows reports as an invalid name).

## Packaging and end-to-end (items 8, 10, 14)

- Built from a clean clone of GitHub at c5132a4 with `python -m build`; `twine check --strict`
  PASSED for both. Wheel sha256 `e86eb92e...` (byte-identical to the build at f2ce45a; the later
  commit touches tests only), sdist sha256 `726b290f...`.
- Wheel: `__init__`, `__main__`, `_archive`, `_cli`, `_errors`, `_inside`, `_join`, `_modes`,
  `_open`, `_paths`, `_prescreen`, `_rules`, `_scan`, `_text`, `_winfinal`, `py.typed`,
  `licenses/LICENSE`, metadata and the `safejoin` entry point.
- sdist (54 entries): `src`, `tests` with the OS captures and the sources `MANIFEST.json` only,
  `scripts/capture_os_names.py`, `scripts/fetch_sources.py`, README, GUIDE, CHANGELOG,
  CONTRIBUTING, LICENSE, pyproject, `.gitignore`. No third-party text, no scratch files.

### Interpreter matrix

Per interpreter: the wheel in a clean venv, the suite run from the extracted sdist with `src`
removed and `SAFEJOIN_WHEEL` pointing at the same wheel (the import is checked to come from
`site-packages`), `test_typing` against the installed wheel, then a second venv with PyPI 0.2.0
probed, upgraded in place to the wheel and probed again. 3.10.19, 3.11.9 and 3.13.2 ran at d0a106e, the
others at 0c75dd5: same wheel byte for byte (sha256 `828345c9...`), d0a106e only adds a skip to the
case-sensitive fixture.

| Interpreter | Suite | Upgrade from PyPI 0.2.0 |
| --- | --- | --- |
| 3.10.19 (uv) | 440 passed, 11 skipped | as below |
| 3.11.9 | 439 passed, 12 skipped | as below |
| 3.12.12 (uv) | 441 passed, 10 skipped | as below |
| 3.13.2 | 441 passed, 10 skipped | as below |
| 3.13.17 | 441 passed, 10 skipped | as below |
| 3.14.2 (uv) | 441 passed, 10 skipped | as below |
| 3.14.2t (uv, GIL disabled) | 441 passed, 10 skipped | as below |
| WSL2 Ubuntu, Linux 6.6.87.2, Python 3.14.4 | 419 passed, 32 skipped | 0.2.0 to 1.0.0 in place, `--version` and `check` by subprocess |

Upgrade probe on every Windows interpreter: with 0.2.0, `safe_link_target` and an alias-spelled
`is_within` made 4 connections to a planted pipe and an alias-spelled link inside the base raised
`TraversalError`; after the upgrade, 0 connections and the link lands at `sub\f.txt` inside the base.

At 0c75dd5, 3.11.9 failed the two case-sensitive contracts: `fsutil file setCaseSensitiveInfo`
started answering "access denied" for new folders in the scratch folder on the D: drive while still exiting 0,
so
`DATA` could not be created next to `data`. d0a106e skips when the folder refuses the flag; the same
two contracts pass on 3.11.9 in a folder that accepts it (`%TEMP%`). At 89eeb56, 3.10 and 3.11 failed
the alias contract for `\\?\Volume{GUID}\` spellings: pathlib before 3.12 cuts that drive short, so the
prescreen refused it as a device path (safe, but B1 unmet there). 0c75dd5 splits it with `ntpath`.

The first matrix run, at f2ce45a, failed the new loop contract on 3.10 and 3.11: there
`Path.resolve()` raises on the loop itself (`SymlinkError`) where later versions leave the link for
the final check (`TraversalError`). c5132a4 accepts either; M1 is still killed on 3.13.2.

Skips: platform-only tests (POSIX on Windows, Windows on Linux), the four source tests whose
third-party copies are not shipped, `test_typing` where mypy is not installed in the venv, and on
3.10 the pyproject contract (no `tomllib`). Not runnable here: the uv 3.13t trampoline; 3.8 and
3.9 are below `requires-python`.

## Gates (item 15)

Each command run alone in a clean clone at d0a106e, Windows, Python 3.13.2:

| Command | Result |
| --- | --- |
| `ruff format --check .` | exit 0, 51 files already formatted |
| `ruff check .` | exit 0 |
| `mypy --strict src tests` | exit 0, 43 source files |
| `pytest` | exit 0, 441 passed, 10 skipped |
| `python -m build`, `twine check --strict` | both PASSED |

## Pending

- Item 16: independent reviewer.
- Item 17: PR #3 merge and PyPI publish, by the maintainer.
- Item 19: re-verification of the fixes by the five lenses.
