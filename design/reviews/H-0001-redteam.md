# H-0001 — blind design red team

COVERAGE: all 854 lines of H-0001; source read: run_suite.sh, lib_guards.sh, githooks/commit-msg, deploy.sh, pretool.py (header, constants, git rules), apply_migration.sh (refusals). Not run: no code exists. JUnit dialect claims for jest / gotestsum / nextest are from runner knowledge, not captured reports. Each one is marked "verify".

## HIGH
**H1. `.git` and the harness checkout can be written from the shell.** §4.2 `[guard] unprotected` defaults to `[".git", "logs"]`. An agent can therefore run `echo "FAILED t.py::x" > .git/harness/red/<sha>`, forge a `suite/` record, delete `deploy/last-*`, `touch .git/MERGE_HEAD`, overwrite `.git/hooks/commit-msg`, or append `hooksPath` to `.git/config`. It can also `sed -i` the harness's own `commit_gate.py`, which lives outside the repo, so §4.10's "removing, reverting, moving or chmod-ing" rule does not cover it. This protection was lost in the port: the source's hook sat in the protected tree through hooksPath. *Fix:* remove `.git` from `unprotected`; add the harness checkout to `protected`; have init add `permissions.deny` entries for `Edit/Write(/.git/**)` and `(<harness>/**)`; add the matching rows to the guard table.

**H2. An agent can grant itself every override.** §4.9 reads `HARNESS_FORCE_<NAME>=1`, and an agent can type it. INCIDENT also only needs a §14 line, which the agent can write itself. *Fix:* add a guard text rule, like the secret scan, that blocks any Bash command whose text contains `HARNESS_FORCE_`. That also catches an `export` or a `>> ~/.bashrc`. Overrides then come only from the owner's own terminal.

**H3. The gated surface is opt-in, so a missed path is ungated (fails open).** §4.6 says "staged paths matching `deploy_surface`. None → exit 0". The §4.2 example omits `tests/**`, so test files, conftest and fixtures are ungated. All of them are outside `surface_hash` too, except runner `tests` files. Scenario: a commit adding an auto-skip to `conftest.py` passes as docs-only, and the suite record survives it. *Fix:* invert the model. Gate every tracked file except an `ungated` glob list (default `design_dir/**`, `deferred_items`, `**/*.md`), always gate `harness.toml`, and have U1 and `surface_hash` read that same set.

**H4. SWEEP lets an agent weaken tests with no review.** §4.6: "`SWEEP` AND every staged surface path is a runner test file → skip G1–G3, R1–R3 and S1". This works under any ID, closed items included. Separately, a staged test file that no §6 row names binds nothing. *Fix:* delete SWEEP. A repaired test is green on HEAD, so a KEEP row is exactly its proof. Then refuse any staged A/M/D runner test file that no §6 row of the doc or its members names (D needs a `DELETE` row).

**H5. The Python version check blocks every Bash call.** Risk 10 says the launcher "exits 2" below Python 3.11, and the guard hook execs that launcher, so every Bash call is blocked. Python 3.10 is the default on Ubuntu 22.04. This contradicts §4.10's fail-open rule. *Fix:* exit 1 on the version check (at least for `guard` and `notify`). Add a test.

**H6. The deploy backstop in Risk 5 is false.** Risk 5 claims "an ungated commit cannot deploy without `HARNESS_FORCE_GATES`". In fact, §4.6 deploy step 3 only collects "the first ID in the message", so a `--no-verify` "wip" commit contributes nothing and ships. Commits made with `git commit-tree` + `update-ref` or with cherry-pick never run the hook. A hand-resolved merge passes on `MERGE_HEAD`. With no record or an unknown sha, the deploy checks "HEAD alone", which fails open. *Fix:*
- Refuse a surface commit in the range that names no ID.
- With no last-deploy record, start the range at the commit that added `harness.toml`.
- On `MERGE_HEAD`, still require U1 and the suite record.
- Have the guard block `git commit-tree`, `update-ref` and `replace`.

## MED
**M1. A load error can pass as a red proof.** Refusals key on `<error>` only (§4.5 rule 3). Runners that encode a file-level failure as `<failure>` turn a broken file into a "red proof", which is the source's LOADERR protection lost. Possible cases, all to verify: a vitest import failure, a gotestsum build failure, jest-junit's `reportTestSuiteErrors`. *Fix:* in `red`, refuse a FAILED case whose final name segment does not appear in the file text (reuse the D3 resolver). Capture a load-error report for each runner as a fixture.

**M2. The id mapping in §4.5 breaks in several places.**
- `unittest_junit` writes `test_calc.CalcTest`, but M is `tests.test_calc`. Rule 2 misses, and the id becomes `tests/test_calc.py::test_add`, which is not what the test list expects.
- The `python3 -I` call drops the working directory from the import path, so `import app.calc` fails.
- pytest's classname is relative to rootdir, not `cwd`. When they differ, the class is lost and DUP refusals follow.
- A module-level pytest test has classname == M. That is not "starts with `M.`", so it maps only by falling through to the next rule.
- jest-junit by default joins describe titles with spaces and folds the classname into the name.
- go runs per package, so a sibling file's tests are credited to the named file, and subtests use `/` rather than `[`.
- nextest cannot run the unit tests in `src/` per file.

*Fix:*
- Rule 2 should read "equals M, or starts with `M.`", with M tried from both `cwd` and the repo top.
- `unittest_junit` should use `top_level_dir=cwd` and add the top directory to `sys.path`.
- Add a per-runner recipe table to the README (jest-junit `ancestorSeparator=" > "`, `addFileAttribute`), each with a captured fixture. Add pytest xunit2, the default, which has no `file` attribute.

**M3. Gates read the work tree, not the index.** C1 searches design docs on disk. An untracked doc, or tokens that were never staged, can satisfy the commit gate and never enter history. *Fix:* resolve and read docs and `harness.toml` from the index (`git ls-files`, `git show :p`) at commit time, and from HEAD at deploy time.

**M4. Tokens hidden from the rendered doc still count.** §4.7 strips only ``` fences. `<!-- design approved 2026-12-18 -->` therefore passes G2, and it also counts as §14's "first non-blank line" for G3. The same holds for `~~~` fences and indented code. For G1, writing "Done." passes. *Fix:* strip HTML comments and both fence styles in the one stripper. Require G1 bodies to cite a report path that exists in the index.

**M5. Deploy's DEPLOYED/CLOSED exemption lets a bypass through.** A hook-bypassing commit that names an old CLOSED item is exempt. *Fix:* delete the exemption. A finished doc passes G1–G3 anyway.

**M6. The deploy record can be wrong in two ways.** §4.4 says ` DIRTY` "iff this deploy took HARNESS_FORCE_DIRTY". The source (`record_deploy`) marks DIRTY only when the refusal actually fired, never from the variable alone; a variable set on a clean tree must not mark DIRTY. The source also reads HEAD at the end, which it states as a limit. *Fix:* mark DIRTY only when the dirty refusal fired. Read HEAD once before step 1 and record that sha.

## LOW
- **L1.** `red/<sha of bytes>`: two files with identical bytes share one record, and the second run overwrites the first. Key the record on path + NUL + content.
- **L2.** A guard crash is a bypass, because a crash input can be appended to any command. On an exception, block if the raw text matches `--no-verify|hooksPath|HARNESS_FORCE_|\.git/|\.env`; otherwise fail open.
- **L3.** `red` and `keep` have no timeout, so a hung test holds the lock forever. Apply `timeout_s`.
- **L4.** A single-member `--members` lets a partial commit depend on an unstaged hack; only deploy catches it. Once SWEEP is gone (its only reason), keep the source's two-member minimum.
- **L5.** §1's `apply_migration.sh` citations (`:301-302`, `:342`, `:360-363`) point past the end of the 166-line file. The real lines are `:64-65`, `:105`, `:124-126`.
- **L6.** Delete `[suite] quiet_hours` and the suite's `_QUIET`. A project can put that check inside `runners.suite`.
- **L7.** In keep, the key hash must be taken from the bytes actually copied, then re-checked after the run.

## Test list: mutants that survive today
- **keep reads HEAD once.** A commit landing mid-run (made by the fake runner) is not caught.
- **DIRTY from the variable.** Setting `HARNESS_FORCE_DIRTY=1` on a clean tree is not tested.
- **deploy reads MEMBERS of newer records.** Only the current record's MEMBERS is read.
- **pytest xunit2.** The default format, with no `file` attribute, is not tested.
- **The hook fails closed.** Nothing tests that it exits non-zero when `bin/harness` is missing or crashes.
- **init's guard command exits 1.** Nothing tests this when the harness file is missing.
- **Guard rows missing:** `.git/**` writes, `git -c core.hooksPath=…`, `HARNESS_FORCE_`, writes to the harness checkout, `commit-tree`.

## Kept correctly
- hashing before and after each run
- red: GREEN and error refusals
- keep refused over a red proof
- keep on a HEAD copy outside `.git`
- suite: void on an input change, red removes the record, MEMBERS kept
- the scissors line
- staged-blob proofs and standards
- a refused apply writes no log
- the exact before-deploy token
- worktree refusal

## Simpler with the same safety
Delete SWEEP (H4), the CLOSED exemption (M5) and suite quiet-hours (L6).

**VERDICT: NEEDS-CHANGES.** H1–H6 change the design (surface model, guard scope, deploy range). Each fix is small.
