---
name: H-0001 — the harness's rules are documents only; nothing mechanical refuses a commit, a deploy, a migration or an agent's shell write that breaks them
description: Every rule in docs/ (red-first tests, KEEP proofs, one green suite, blind reviews, the owner's approval
  tokens, a clean tree at deploy, dry-run-first migrations, the complexity budget, no shell writes into the repo) is
  today enforced only by the reader's discipline. A sibling project measured what that costs and built bash/python
  gates that hold; this item ports their GENERIC mechanism into one stdlib-only Python 3.11+ program `harness`
  (subcommands red, keep, suite, check-commit, deploy, migrate, standards, guard, notify, init), driven by one
  per-project `harness.toml`, records under the project's `.git/harness/`. Design only; no code yet.
status: CLOSED — committed 1c49011 (the adoption baseline) and adopted on this repo 2026-12-18 with the commit hook + records only (init's guard / deny would block developing the harness itself — H-0008); design APPROVED 2026-12-18 (owner questions 1–9 "as recommended"; threat model option 1); built L1–L8; both code reviews folded; 143 tests OK; diff reconfirmed 2026-12-18
parent: —
---

# H-0001 — the gate scripts: one `harness` program driven by `harness.toml`

<!-- A section that does not apply stays as a VISIBLE heading with one sentence saying why. Never delete one. -->

## 0. Reuse census

Mode: ADD (the harness repo holds documents only; no code exists to extend). The source is a working implementation in
a sibling project (`scripts/` there, read-only; called "the source" below). Every row names what is KEPT, GENERALISED
(a project fact moved into `harness.toml`) or DROPPED (domain-specific).

| thing | reused / extended / new | why (new: why the existing one cannot be extended) | owner of each fact |
|---|---|---|---|
| `bin/harness` + `harness/cli.py` (argparse, dispatch, exit codes 0/1/2, the Python-version floor, the main-checkout check) | new | nothing in this repo runs; the source is eight separate bash/python entry points sharing a sourced bash library — decision (1) makes it ONE program | the subcommand list, the main-checkout check: `cli.py` |
| `harness/config.py` — load + validate `harness.toml` (tomllib) into a frozen `Config`, from the work tree, the index or HEAD | new ← the source's hardcoded facts (`deploy_surface.txt`, `COMPOSE`, `IST_ZONE`, `SOLDOC_NUM`, budgets in `ast_metrics.py`) | GENERALISED: every project fact the source hardcodes becomes a key; DROPPED: compose, zone, market calendar | every project fact: `harness.toml`; its schema and validation: `config.py` |
| `harness/proc.py` — the ONE owner of subprocesses: git plumbing (top, common dir, HEAD, staged / unstaged / untracked lists with `--no-renames`, `git show :p` / `HEAD:p` blobs, archive) AND project commands (placeholder quoting, cwd, timeout, env) | new ← scattered `git` / `docker exec` / `sh -c` calls in every source script | KEPT as behaviour (`--no-renames`, `-uall`, index blobs); one owner instead of ~40 call sites; arch A3(a): seven consumers run project commands | git state: git; how a command is run: `proc.py` |
| `harness/paths.py` — glob matching (`**` crosses directories, `*` does not) + `gated(path)` + test-file / service classification + `gated_hash` | new ← `deploy_surface.txt` + `deploy_surface_match.sh` + `lib_guards.sh:90-94 surface_hash` + `fe_test` | INVERTED (red team H3, arch A1): the source gates an opt-in list; here every file is gated except an `ungated` list; hash KEPT (content + mode, existing files only); owner:group DROPPED (a container-permission fact; a project needing it adds a `[suite] inputs` command) | "is this path gated / a test file / which service ships it": `paths.py` reading `Config` |
| `harness/refusal.py` — `Refused` exception, `HARNESS_FORCE_<NAME>` overrides, the ONE writer of `.git/harness/overrides.log`, and the quiet-hours check | new ← `lib_guards.sh:15-19 log_override`, `:51-61 refuse`, `:73-85 guard_market` | KEPT: message + named override + logged; GENERALISED: `FORCE_X` → `HARNESS_FORCE_X` (owner-only, §4.9), the calendar → the quiet-hours command | override log, quiet-hours verdict: `refusal.py` |
| `harness/records.py` — the DEEP module for every record: path, write and read (`write_red`, `proves`, `keep_proves`, `suite_record`, `current_suite`, `members`, `applied_head`, `last_deploy`, `write_deploy`, `dry_run_ok`, `write_migration_log`), plus the lock | new ← `lib_guards.sh:270 red_record`, `:285-301 row_is_keep / record_has / keep_record_ok`, `:150-169 suite_inputs / suite_record / guard_suite`, `:34-49 last_deploy / record_deploy` | KEPT: content-hash keying, `HEAD` stamp, `KEEP` line, `FAILED|PASSED <id>` lines, input-hash-named suite record, `BATCH` → `MEMBERS`, `<sha> DIRTY`; GENERALISED: `.git/q-*` → `.git/harness/*`, full HEAD sha; arch A2: subcommands decide only WHEN | every record's format, path, writer and reader: `records.py` |
| `harness/junit.py` — JUnit XML → `Outcome(id, word)` list or a refusal; `case_defined(id, text)` (is the case's name in the file text) | new ← `run_suite.sh:151-206` (`shell_outcomes`, `vitest_outcomes`, `lines_judge`, `outcome_lines`) + pytest `-rA` line grep | GENERALISED: three runner-specific parsers → one format (option A1) with a per-runner recipe table (§4.5); KEPT: the refusals NOJSON / LOADERR / DUP / BADTITLE | per-test outcome: the runner's JUnit report; its reading and the case resolver: `junit.py` |
| `harness/unittest_junit.py` — run one unittest file, write JUnit XML | new | stdlib `unittest` writes no JUnit; two real consumers (this repo's own tests, any stdlib-only project). Not a subcommand: a runner's `run` command invokes it through `{harness}` | unittest → JUnit mapping: this file |
| `harness/proofs.py` — `red`, `keep` | new ← `run_suite.sh:92-115, 227-253` | KEPT: hash before / after, green refused, error refused, keep on a HEAD copy outside `.git`, keep refused over a red proof, HEAD read once, one cleanup; ADDED: timeout, the load-error resolver (M1); DROPPED: docker exec, the shell-harness runner, the doc preflight | when a red / keep record is written: `proofs.py` |
| `harness/suite.py` — `suite [--members ID ID …]`; public `current_record()` | new ← `run_suite.sh:255-328` | KEPT: lock, every runner's suite command, record named by the hash of its inputs, void if an input changed during the run, a red run removes the record, `MEMBERS` (two or more, as the source) kept across a plain re-run; GENERALISED: image / date → `[suite] inputs`; DROPPED: compose run, test-DB drain, xdist, candidates, doc preflight, quiet hours (L6 / A7) | when the suite record is written; "the current suite record": `suite.py` |
| `harness/designdoc.py` — find a work item's doc by ID (from the index or HEAD); frontmatter; the ONE hidden-text stripper; sections; §6 rows; `gate_problems`; the first ID of a message and ID normalisation | new ← `lib_guards.sh:205-254` (`soldoc_of`, `head_of`, `body_of`, `owed`, `doc_field`, `gate_fails`), `:343-358` (`node_ids`, `row_is_delete`, `unresolved_nodes`), `soldoc_claims.py` (fence stripping, claim words), `commit-msg:165` (first ID) | GENERALISED: section numbers / tokens follow `templates/design-doc.md` (§6, §12, §14) instead of the source's §7f / §31a / §31b / §33; one id grammar instead of three; arch A3(d): the message's first ID lives here, read by check-commit and deploy | the doc conventions: the template; their reading: `designdoc.py` |
| `harness/commit_gate.py` — `check-commit <msgfile> [--dry-run] [-m MSG]` | new ← `githooks/commit-msg` | KEPT: scissors strip, staged-doc-named, duplicate ID, completion claim, docs-only early exit, ID required, gates, unstaged gated files refused except a train member, red / keep per row, standards on touched files, INCIDENT override; ADDED: `--dry-run`, every staged test file must be in the doc's §6 (arch A5 / red team H4), merges still need the suite (H6); DROPPED: member docs' rows (A5), the SWEEP idea (H4) | the commit verdict: `commit_gate.py` |
| `hooks/commit-msg` (bash, 3 lines) | new | decision (1): bash only for the thin hook | none — it calls `harness check-commit` |
| `harness/deploy.py` — `deploy <service>`; public `pending(service)` | new ← `deploy.sh:80-121, 199-237` | KEPT: dirty refusal, quiet hours, suite record required, gates of every commit since the service's last deploy, last-deploy record with DIRTY (only when the refusal fired, M6); CHANGED: an ID-less gated commit in the range refuses, no record starts the range at the commit that added `harness.toml`, no exemption for DEPLOYED / CLOSED items (H6, M5); DROPPED: MEMBERS at deploy (A4); GENERALISED: build / recreate / health / lock → the project's `command` | when the last-deploy record is written; "pending deploy per service": `deploy.py` |
| `harness/migrate.py` — `migrate <file> --dry-run | --apply` | new ← `apply_migration.sh` | KEPT: committed + identical to HEAD, a SUCCESSFUL dry-run log for the same sha256 before apply, `ORDER: before-deploy` else after-deploy, after-deploy refused while a deploy is pending or the last deploy was DIRTY, quiet hours on apply, a refused apply writes no log; GENERALISED: psql → `dry_run` / `apply` commands; DROPPED: BEGIN/COMMIT rewriting, the archive-rollback path, `--no-transaction` | when a migration log is written: `migrate.py` |
| `harness/standards.py` — `standards [files…]` | new ← `ast_metrics.py:77-80, 200-221` (`_depth`, `_if_chain`, `_body_comments`, `check_file`) | KEPT: the AST measures (decorators excluded, `elif` collapsed, nested def its own record), header block (always — docs/04 makes it mandatory, A7), comments read as tokens, markers; GENERALISED: budgets / markers / paths → `[standards]`; DROPPED: the inventory report, duplicate-body detection | the budget values: `harness.toml`; the measure: `standards.py` |
| `harness/guard.py` — `guard` (Claude Code PreToolUse hook) | new ← `guardrails/pretool.py` (865 lines) | KEPT: tokenizer, segments, substitutions, here-doc masking, wrappers, shell / interpreter / sed / perl / awk / tee / cp / dd / truncate / patch / formatter / download / chmod / find / rm / grep rules, git rules, secret scan, fail-open; ADDED: `.git/` and the harness checkout protected (H1), `HARNESS_FORCE_` refused (H2), git plumbing refused (H6), crash-time pattern block (L2); GENERALISED: container paths → `[guard] protected`; docker / compose / psql rules → `[[guard.refuse]]`; DROPPED: every project message | the refused-command table: `guard.py` + `[guard]` |
| `harness/notify.py` — `notify` (Notification / Stop hook) | new | the source has none; the owner asked for a "waiting on you" hook (A12: shallow but owner-decided, keeps two guarantees) | notify command: `harness.toml` |
| `harness/init.py` — `init` | new | the README's three manual adoption steps, made one command (decision 3) | what init installs: `init.py` |
| `tests/` (unittest) + `tests/fixtures/sample_project/` + `tests/fixtures/junit/` | new ← the source's `test_deploy.sh` (1432 lines of shell cases) and `guardrails/test_pretool.py` (table) | KEPT: the case shapes (a throwaway git repo per case, run the real entry point, assert exit + message + files); the guard table ported row by row where generic | the harness's behaviour: its tests |
| `README.md` roadmap line `harness.config.yaml` | extended | stale against decision (2); updated in the build diff | — |

Near-duplicates: none in this repo (no code). In the source, four helpers repeat "first ID of a message" / "doc of a
number" / "section body" across hook, deploy and claims — they collapse into one owner each (`designdoc.py`).

## 1. Context — verified

**Live state (read-only, 2026-12-18):** `/opt/coding-harness` holds documents only (README, `docs/01..07`,
`templates/`, `skills/workflow/SKILL.md`, `deferred-items.md`, this file, `design/reviews/`); one commit `12d6697`; no
code, no tests. Host: Python 3.12.3; `tomllib`, `fcntl`, `tarfile` import; `node` present; `pytest` not on the host
PATH. Reachability: nothing runs today, so every rule in `docs/` is unenforced — the condition this item fixes is the
current state. The source's measured history is cited in its headers.

The mechanisms, quoted from the source (paths relative to its repo; its own work-item tokens kept as written — none of
them enters the harness):

**Red / keep proofs** — `scripts/run_suite.sh`:
- one record per test file, keyed by content (`:48-51`): "REQUIRES at least one failure, and writes one record per
  file, .git/q-red/<sha256 of the file's content>, listing HEAD and every node id's outcome (FAILED / PASSED). The
  commit hook asks for it per §7f node id: a test edited after its red run has a different hash and no record."
- refusals (`:237-240`):
  `[ "$(sha256sum -- "$@")" = "$PRE" ] || { echo "run_suite --$MODE: a named test file changed during the run; no record" >&2; exit 1; }`
  `if [ "$MODE" = red ] && [ "$RC" = "0" ]; then echo "run_suite --red: GREEN — a red proof needs a failing test; no record" >&2; exit 1; fi`
  `if [ "$MODE" = red ] && [ "$RC" != "1" ]; then echo "run_suite --red: $RUNNER exit $RC (collection, load or usage error) is not a red proof" >&2; exit 1; fi`
- the record (`:247-249`): `{ echo "HEAD ${KEEP_HEAD:-$(git rev-parse --short HEAD)}"` / `[ "$MODE" = keep ] && echo KEEP` / `outcome_lines "$f"; } > "$REC"`
- keep never over a red proof (`:112-113`): `grep -q '^FAILED' "$(red_record …)" … echo "run_suite --keep: $f holds a red proof; a KEEP record would replace it"`
- keep on a HEAD copy outside any dot-directory (`:74-76`): "under a `mktemp -d` q-keep-tmp.* in $TMPDIR … OUTSIDE any
  dot-directory — vite refuses to load files under **/.git/** — holding `git archive HEAD frontend` with the work
  tree's node_modules symlinked in"; and (`:79-80`) "reads HEAD ONCE (the copy, the archive and the record agree even if
  a commit lands mid-run)".
- the measured lesson on whole-file proving (`:82-83`): "Survival tests live in their OWN file (a commit's rows in one
  file are all red or all KEEP — F#1779: an earlier commit's unchanged test binds nothing)."
- vitest JSON → outcome lines and its refusals (`:158-184`): `print("NOJSON")` on an unreadable report,
  `print("LOADERR " + f)` on a file-level error, `print(f"DUP {f}::{t}")` on a repeated title path,
  `print("BADTITLE " + f)` on a newline in a title; `lines_judge` (`:190`): "not a proof — … no record".

**Suite record** — `scripts/run_suite.sh:315-327` and `scripts/lib_guards.sh`:
- inputs and name (`lib_guards.sh:150-157`): `echo "surface $(surface_hash)"` / `echo "image …"` /
  `echo "migration $(ls …/logs/migrations/*-apply.log … | tail -1 …)"` / `echo "date $(TZ="$IST_ZONE" date +%F)"`;
  `suite_record() { echo "$(git rev-parse --git-common-dir)/q-suite/$(suite_inputs "${1:-}" | sha256sum | cut -c1-64)"; }`
- surface hash (`lib_guards.sh:90-94`): over "the content, mode bits and owner:group of every EXISTING deploy-surface
  file; a deletion changes the hash, never crashes it".
- void during the run (`run_suite.sh:316-318`): "an input of the record … changed during the run — result void, no
  record written"; a red run removes it (`:320-321`): `rm -f "$REC"`.
- record body (`:326-327`): `printf '%s HEAD %s\nINPUTS %s\n%s\n%s\n%s\n' "$STAMP" …` then `echo "$BATCH" >> "$REC"`;
  a plain re-run keeps the batch line (`:325`); a batch needs two members (`:269`): "(two or more distinct findings)".

**Commit gate** — `scripts/githooks/commit-msg`:
- message hygiene (`:78`): `MSG="$(sed -n '/^# *-\+ >8 -\+/q;p' "$MSG_FILE" | grep -v '^#' || true)"` — the `-v` diff
  once satisfied the gate ("verified: a `chore: tidy up` commit passed because the diff mentioned a finding", `:76-77`).
- merges pass outright (`:85`): `[ -e "$(git rev-parse --git-dir)/MERGE_HEAD" ] && exit 0` — red team H6: a
  hand-resolved merge then ships untested content; the harness keeps the suite check on merges.
- staged design docs must be named by the message (`:93-98`); an ADDED doc whose number the index then holds twice is
  refused (`:101-109`, message `:139-141` "…one number, one soldoc … next free F#$(next_free_finding)").
- docs-only commits exit early (`:159-161`): `CODE="$(git diff --cached --name-only --no-renames --diff-filter=ACMRD | …deploy_surface_match.sh)"` / `[ -z "$CODE" ] && exit 0` — an opt-in list: a path left off it is ungated (red team H3).
- an ID is required (`:166-175`): "this commit touches source but names no finding".
- the unstaged-surface rule and its merge-train exception (`:193-199`):
  `UNSTAGED="$( { git diff --name-only --no-renames; git ls-files -o --exclude-standard; } | scripts/deploy_surface_match.sh)"` …
  `if [ -n "$UNSTAGED" ] && ! grep -qxF "${NUM,,}" <<<"$MEMBERS"; then FAIL=… "deploy-surface changes not staged, and no green batch record for this tree names F#$NUM …"`
- per-row proof (`:222-234`): skip a row whose file is not staged; KEEP rows need `keep_record_ok`; other rows need
  `record_has "$rec" FAILED "$id"` with `rec="$(red_record "$(git show ":$f" | sha256sum | cut -c1-64)")"` — the
  STAGED blob's hash.
- standards on every touched `.py` (`:251`): `STD="$(python3 -I "$TOP/scripts/ast_metrics.py" --check $CHECK 2>&1)"` —
  it reads the WORK TREE file, not the staged blob (a partial stage is judged on the wrong text; fixed here).
- the one override (`:57-61` header): "FORCE_INCIDENT=1 … accepted only when the soldoc's §8 records a Point 45
  incident, and logged … still requires a green suite record, unless … FORCE_SUITE=1 with "operator ordered" written".
- gate readers (`lib_guards.sh:214-223, 245-254`): a section's state is "its heading plus its first 3 non-blank lines";
  `owed() { grep -qiE '(^|[^a-z])(OWED|TBD|TODO|PENDING|N/A|NOT RUN|NOT YET)([^a-z]|$)' <<<"$1"; }`;
  `head_of '^#{2,3} *33[.]' "$1" | grep -qE "$RECONFIRM_TOKEN" || echo "§33 lacks the diff re-confirm token…"`.
- doc resolution (`lib_guards.sh:205-212`): candidates by filename, then "the doc whose frontmatter `name:` carries
  the finding wins" — read from the WORK TREE (`ls workingdocs/…`), so an untracked doc can satisfy the gate (M3).
- KEEP / DELETE row grammar (`lib_guards.sh:285-288, 349`): `row_is_keep` (KEEP beginning a cell or after the id);
  `row_is_delete() { tr '|' '\n' <<<"$1" | grep -qE '^[[:space:]*(`]*DELETE([^-A-Za-z0-9_]|$)'; }`.
- KEEP proof (`lib_guards.sh:298-301`): `grep -qx KEEP "$1" … && grep -qx "HEAD $(git rev-parse --short HEAD)" "$1" … && record_has "$1" PASSED "$2"`.
- completion claims (`lib_guards.sh:351-358` `unresolved_nodes`; `soldoc_claims.py:18-22`): a doc moving its status to
  a done word is refused while its test list names tests the index does not define; and the template-copy bypass
  ("an untouched copy of `soldoc_template.md` marked IMPLEMENTED passed the first version") is closed by comparing
  sections against the template; fences stripped first (`soldoc_claims.py:70-71`).

**Deploy** — `scripts/deploy.sh`:
- dirty surface (`:80-89`): `dirty="$(git status --porcelain -uall --no-renames -z | tr '\0' '\n' | cut -c4- | scripts/deploy_surface_match.sh)"` … `refuse "the deploy surface does not match HEAD:\n$dirty" FORCE_DIRTY`.
- gates of everything shipping (`:91-121`): the first ID of each surface commit since `last-<service>`, plus batch
  members; `DEPLOYED|CLOSED` exempt; no record → "the current HEAD commit alone" (`:96-97`); else
  `refuse "findings in this deploy have not passed their gates:$bad" FORCE_GATES`. A commit naming no ID contributes
  nothing (`:101` `| head -1 … || true`) — red team H6.
- DIRTY only when the refusal fired (`lib_guards.sh:44-49`): "`record_deploy` marks DIRTY iff `refuse` let FORCE_DIRTY
  through THIS run … never key it on the FORCE_DIRTY variable (set on a clean tree it lets nothing through, and the
  record stays true)" (`:25-27`).
- guard order (`:225-232`): dirty → suite + gates → live job (`guard_ledger`) → session (`guard_market`); image / lock
  check inside the service deploy (`:151-161`).
- worktree refusal (`:50-53`): "run from the main checkout, not a git worktree".

**Migrations** — `scripts/apply_migration.sh`:
- a refused apply writes no log (`:18-20`): "a refused --apply, which writes no log: suite_inputs (lib_guards.sh) reads
  the newest *-apply.log as the migration head, so a refusal that left one would void the suite record".
- committed and identical (`:64-65`): `git ls-files --error-unmatch -- "$REL" … || no "$REL is not committed"` /
  `git diff --quiet HEAD -- "$REL" || no "$REL differs from HEAD — commit it first"`.
- ordering (`:102-119`, token at `:105`): `grep -m1 -E '^-- ORDER:' "$FILE" | grep -qE '^-- ORDER: before-deploy([[:space:]]|$)' && return 0`;
  else refused on apply while a service has pending deployable changes, only warned on dry run (`:117` "deploy pending:
  … deploy first, then apply").
- dry run first (`:123-126`): `DRY="$(grep -lx "sha256 $SHA" logs/migrations/*-dry-run.log …)"` … `grep -lq "$WANT"` …
  `|| no "no dry-run log for sha256 ${SHA:0:12} showing '$WANT' — run --dry-run first"` — the log must show success,
  not merely exist.
- the log header (`:131-140`): mode, `HEAD`, `path`, `sha256`.

**Guard** — `scripts/guardrails/pretool.py`:
- contract (`:5-7`): "exit 2 with one line naming the safe path, else 0. Fails OPEN: its own error exits 1
  (non-blocking, shown) — a broken guard must never brick every session".
- e.g. `if "--no-verify" in r: raise Block(f"--no-verify — {GATE}")` (`:573-574`);
  `if "--hard" in r: raise Block("git reset --hard (shared tree) — …")` (`:580-581`); `text_rule` (`:830-835`) blocks a
  `.env` file or glob and `/proc/*/environ`; `main` (`:849-857`) reads `tool_input.command` and `cwd` from stdin JSON.
- `UNPROTECTED = (".git", "logs")` (`:68`) — safe there only because its hook lived in the protected tree via
  hooksPath and its records were re-derivable; ported as-is it lets an agent forge `.git/harness` records (H1).
- domain rules to drop: `CONTAINER_Q = "/app/q"` (`:69`), `PG_CLIENTS` (`:90`), `COMPOSE_BLOCKED` (`:111`), every
  message naming the source's scripts (`:122-129`).

**Standards** — `scripts/ast_metrics.py:77-80` (`MAX_LINES = 25`, `MUST_SPLIT_LINES = 40`, `MAX_NESTING = 2`,
`_MARKERS = ("# allowlist", "# noqa", …, "# ponytail:", …)`), `:200-206` (`_body_comments`: comments read as tokens
inside any function or class span), `:209-221` (`check_file`: "no header block (module docstring: what and why)",
"`{n}` lines (budget …)", "nesting … (budget …)", "comment inside a body — move its rationale to the header block").

## 2. Problem

Every rule in `docs/` is honoured only when the reader remembers it. The source project measured the cost of that
before it built gates: six code-shipping work items in a row skipped the review sequence while every document-lint
stayed green (`githooks/commit-msg:54-55`); a test "proven" red had never run red; a `-v` diff satisfied an ID check;
a frontend deploy silently replaced the backend's libraries. Its gates now hold, but they are welded to one project
(docker, a market calendar, its section numbers, its ID shape) and carry two opt-in holes the review found (an opt-in
gated list; an unprotected `.git`). A second project adopting this harness has nothing to run. Need: the generic
mechanism, one program, configured per project, with no project facts inside it, fail-closed where the source was
fail-open.

## 3. Options (≥ 2)

**A. How per-test outcomes are obtained**
- **A1 — JUnit XML as the one format (recommended).** Each runner's `run` command writes a JUnit report to a path the
  harness names (`{junit}`); `xml.etree` reads it. pytest, vitest, jest (`jest-junit`), go (`gotestsum`), unittest
  (the shipped `unittest_junit.py`) all emit it. Cost: one parser plus a per-runner mapping table (§4.5). Failure
  mode: dialect drift — pinned by parser tests on captured real reports; ids are whatever the report says, and
  `harness red` prints them so the author copies them, never guesses. The seam is real: four adapters on day one.
- **A2 — per-runner adapters** (pytest `-rA` lines, vitest JSON, TAP, …) as the source does. Cost: one parser per
  runner, each with its own refusals. Failure mode: every new runner is new harness code — a project fact inside it.
- **A3 — the runner prints harness-format lines** via a plugin per runner. Failure mode: plugins rot unexercised.

**B. Record storage**
- **B1 — one text file per record under `.git/harness/` (recommended)**: the NAME is the key, so an edited test or a
  changed input simply finds no record — nothing to invalidate. Proven in the source. Per-checkout, never committed.
- **B2 — one JSON ledger.** A read-modify-write under a lock per record; a crash mid-write loses every proof.
- **B3 — git notes on commits.** A red proof precedes its commit. Rejected.

**C. How `check-commit` finds the work item's design doc**
- **C1 — the doc whose frontmatter `name:` starts with the ID (recommended)**, among the INDEX's files under
  `design_dir`; exactly one, else refused. Works with any filename convention; the same scan gives "one ID, one doc".
- **C2 — the ID in the filename.** A doc whose slug cites another ID resolves wrongly (the source's measured bug).
- **C3 — a map in `harness.toml`.** A second producer of "which doc is this item's". Rejected.

**D. How the test list is read**
- **D1 — one id grammar in the FIRST cell of §6 rows (recommended):** `` `<path>::<case>` `` in backticks, then an
  optional verdict word `KEEP`; a row whose first cell starts with `DELETE` is a superseded / deleted test.
- **D2 — add a verdict column to the template.** Every adopting doc changes shape. Not worth it now.

**E. Which rows a commit binds**
- **E1 — file-granular (recommended):** a §6 row binds when its test FILE is staged. Same rule for every runner.
  Ceiling: a work item commits its tests in one commit (the workflow already says so).
- **E2 — per-test fingerprint** (port the source's Python AST closure). Deferred (H-0003) until a measured miss.

**F. Which paths are gated (red team H3, arch A1)**
- **F1 — every file is gated except an `ungated` list (recommended):** default the design dir, the deferred-items file
  and `**/*.md`; `harness.toml` always gated. One function `paths.gated()` read by check-commit, the gated hash and the
  deploy dirty check. Fails closed: a forgotten path is gated.
- **F2 — the source's opt-in `deploy_surface` list.** A forgotten path (a `conftest.py`, a fixture) is ungated and
  outside the suite hash: a commit adding an auto-skip passes as docs-only and the suite record survives it.

**G. Unstaged gated files at commit time**
- **G1 — keep the source's rule (recommended):** refused, unless the current suite record (which hashes the WORK TREE)
  lists this commit's ID in `MEMBERS`, written by `harness suite --members A B …` — two or more members, as the
  source (L4). A merge train of distinct work items over one green tree.
- **G2 — a single-member train or a SWEEP mode** (the first draft). A single member lets a partial commit depend on
  an unstaged hack; SWEEP let any test edit skip review (H4). Deleted.
- **G3 — require a clean gated tree at every commit.** No trains; forces stashing other sessions' work.

**H. Packaging of the one program** — **H1 package `harness/` + launcher `bin/harness` (recommended):** one program,
one module per concern. **H2 one file:** ~2,500 lines in one module breaks the harness's own rule.

**I. The harness's own test framework** — **I1 `unittest`, `python3 -m unittest discover -s tests -t .`
(recommended):** stdlib; `unittest_junit.py` lets the harness prove its own tests red from L2. **I2 pytest:** a
dependency, absent on this host.

## 4. Chosen design

A1, B1, C1, D1, E1, F1, G1, H1, I1. Exit codes everywhere: **0** pass / done, **1** refused or failed, **2** usage or
config error. Every refusal prints `harness <subcommand>: REFUSED — <reason>` on stderr; an overridable one adds
`owner override (logged; agents cannot set it): HARNESS_FORCE_<NAME>=1 harness <subcommand> …`.

### 4.1 CLI surface

```
harness red <test files…>                  prove each file red on the working tree; write its red record
harness keep <test files…>                 prove each file green on HEAD's code (a KEEP / survival test); write its KEEP record
harness suite [--members ID ID …]          every runner's full suite; on green write the suite record for these inputs
harness check-commit <msgfile>             the commit gate (called by hooks/commit-msg)
harness check-commit --dry-run [-m MSG]    the same checks on the current index; prints every problem; writes nothing
harness deploy <service>                   the one deploy path: refusals, then the service's command, then the record
harness migrate <file> --dry-run|--apply   the one migration path: dry run first, logged, ordered
harness standards [files…]                 the standards check (no files: the staged files in [standards] paths)
harness guard                              Claude Code PreToolUse hook on Bash: JSON on stdin; exit 2 blocks
harness notify                             Claude Code Notification / Stop hook: JSON on stdin; runs [notify] command
harness init                               install into the current project (harness.toml, hook, skill, settings)
```
Every subcommand except `guard`, `notify` and `init` runs from the project's main checkout (`cli.py`: `git rev-parse
--git-dir` equals `--git-common-dir`; else `REFUSED — run from the main checkout, not a git worktree`). Python below
3.11: `guard` and `notify` exit **1** (non-blocking — red team H5), every other subcommand exits 2 with the version
named (the commit hook therefore fails closed). `guard` and `notify` never refuse on config problems: they fail open
(§4.10).

**Which `harness.toml` and which docs are read** (red team M3): `red`, `keep`, `suite`, `standards`, `migrate` read
the work tree's `harness.toml`; `check-commit` reads `harness.toml` and every design doc from the INDEX (`git show
:<path>`, docs found among `git ls-files`); `deploy` reads them from HEAD. An untracked doc or an unstaged token never
satisfies a gate.

### 4.2 `harness.toml` — the full schema

Unknown keys and wrong types are refused (exit 2, naming the key); a value still reading `TODO` is refused. Globs: `/`
separates; `*` and `?` never cross `/`; `**/` matches zero or more directories; matched against repo-relative paths.

| key | type | default | meaning |
|---|---|---|---|
| `id_prefix` | string, required | — | work-item ID = prefix + 1–6 digits + optional one lowercase letter (`H-0001`, `H-0001a`); matched case-insensitively in messages, stored lower-case |
| `design_dir` | string | `"design"` | design docs, searched recursively (`*.md`) |
| `deferred_items` | string | `"deferred-items.md"` | the one list of open items (init creates it from the template if absent) |
| `ungated` | list of globs | `["<design_dir>/**", "<deferred_items>", "**/*.md"]` | the ONLY paths a commit may change without the gate; everything else (tracked or untracked-not-ignored) is gated; `harness.toml` is gated whatever this says |
| `[[runners]]` | array, ≥ 1 | — | one per test framework |
| `runners.name` | string | — | e.g. `"pytest"` |
| `runners.kind` | `pytest` / `vitest` / `jest` / `gotestsum` / `unittest` | — | which id mapping of §4.5 applies; a runner of no listed kind may run the suite but not `red` / `keep` |
| `runners.tests` | list of globs | — | the test files this runner owns; a file matching two runners is a config error |
| `runners.cwd` | string | `"."` | directory (repo-relative) the commands run in; `{file}` is given relative to it |
| `runners.run` | string | — | one-file command; placeholders `{file}` `{junit}` `{harness}` (shell-quoted); must write JUnit to `{junit}` |
| `runners.suite` | string | — | the runner's full-suite command; only its exit code is read |
| `runners.timeout_s` | int | `3600` | a `run` or `suite` command past it is killed and counts as a failure (red team L3) |
| `[suite] inputs` | list of commands | `[]` | each command's stdout (stripped) is a suite-record input (runtime image id, `TZ=… date +%F`, lockfile hash …) |
| `[keep] links` | list of paths | `[]` | work-tree paths symlinked into the KEEP copy (e.g. `frontend/node_modules`) |
| `[quiet_hours] command` | string | none | exit 0 = deploying is OK; anything else = refuse (`deploy`, `migrate --apply`). No command = always OK |
| `[deploy.services.<name>] command` | string | — | builds / recreates / health-waits; exit 0 = deployed |
| `[deploy.services.<name>] paths` | list of globs | `["**"]` | what a deploy of this service ships (within the gated set): its commit range, its pending changes |
| `[deploy.services.<name>] needs_suite` | bool | `true` | require the suite record (false: e.g. a proxy config with no tests) |
| `[migrate] dir` | string | none (migrate disabled) | where migrations live |
| `[migrate] dry_run` / `apply` | string | — | commands with `{file}`; the dry run must change nothing (the project's command owns how) |
| `[standards] paths` / `skip` | globs | `["**/*.py"]` / `["**/tests/**", "**/migrations/**"]` | files the check judges |
| `[standards] max_function_lines` / `max_nesting` | int | `25` / `2` | the complexity budget |
| `[standards] markers` | list | `["# noqa", "# type:", "# pragma", "# allowlist:", "# ponytail:"]` | comments allowed inside bodies |
| `[guard] protected` | list of absolute paths | `[]` | extra paths treated as the repo (e.g. a container bind mount of it); `.git/` and the harness checkout are always protected |
| `[guard] unprotected` | list of repo-relative dirs | `[]` | inside the repo but writable by shell (a scratch or log dir the project names) |
| `[[guard.refuse]] argv` / `why` | list of words / string | — | a command whose words start with `argv` (after wrappers) is blocked with `why` |
| `[notify] command` | string | none | run with the message in env `HARNESS_MESSAGE` (never interpolated into the command) |

**Deleted against the first draft:** `deploy_surface` (replaced by `ungated` for gating and by each service's `paths`
for what ships — one fact, one key); `[suite] quiet_hours` and the suite's quiet override (A7 / L6: a project puts
that check inside its `runners.suite`); `[keep] archive` (A7: the whole tree is always correct); `[standards]
require_header` (A7: docs/04 makes the header mandatory, a toggle contradicts it).

Example — a pytest backend + vitest frontend:

```toml
id_prefix = "W-"
design_dir = "docs/design"
deferred_items = "docs/deferred-items.md"
ungated = ["docs/**", "**/*.md"]

[[runners]]
name = "pytest"
kind = "pytest"
tests = ["tests/**/test_*.py"]
run = "python -m pytest -q -p no:cacheprovider -o junit_family=xunit1 --junitxml={junit} {file}"
suite = "python -m pytest -q -p no:cacheprovider"

[[runners]]
name = "vitest"
kind = "vitest"
tests = ["frontend/src/**/*.test.js", "frontend/src/**/*.test.jsx", "frontend/src/**/*.test.ts", "frontend/src/**/*.test.tsx"]
cwd = "frontend"
run = "node_modules/.bin/vitest run --reporter=junit --outputFile.junit={junit} {file}"
suite = "node_modules/.bin/vitest run"

[suite]
inputs = ["docker image inspect -f '{{.Id}}' web-backend:latest", "TZ=Europe/Berlin date +%F"]

[keep]
links = ["frontend/node_modules"]

[quiet_hours]
command = "python -m app.ops.deploy_window"

[deploy.services.backend]
command = "docker compose up -d --no-deps --force-recreate backend && scripts/wait_healthy.sh backend"
paths = ["app/**", "migrations/**", "Dockerfile", "compose.yml"]

[deploy.services.frontend]
command = "docker compose build frontend && docker compose up -d --no-deps --force-recreate frontend"
paths = ["frontend/**", "compose.yml"]

[migrate]
dir = "migrations"
dry_run = "scripts/psql_dry_run.sh {file}"
apply = "scripts/psql_apply.sh {file}"

[standards]
paths = ["app/**/*.py"]

[[guard.refuse]]
argv = ["docker", "compose", "up"]
why = "deploy only through: harness deploy <service>"

[[guard.refuse]]
argv = ["psql"]
why = "write to the database only through: harness migrate <file> --dry-run | --apply"

[notify]
command = "notify-send 'Claude Code' \"$HARNESS_MESSAGE\""
```

### 4.3 Storage — everything under `$(git rev-parse --git-common-dir)/harness/` (owner: `records.py`)

```
red/<sha256 of path NUL bytes>           red and KEEP records            written when: red / keep
suite/<sha256 of the inputs>             the suite record                written when: suite
suite/last-<runner>.log                  the last suite run's output     (overwritten; nothing accumulates)
deploy/last-<service>                    "<full sha>" or "<full sha> DIRTY"   written when: deploy
migrations/<UTC stamp>-<file name>-<dry-run|apply>.log                   written when: migrate
overrides.log                            one line per honoured override  writer: refusal.py
lock                                     fcntl lock file (red, keep, suite: one at a time per checkout)
```
Nothing is written under the work tree; no record is ever committed. The whole directory is shell-protected by the
guard and Edit/Write-denied by init's settings (H1) — only the harness program writes it.

### 4.4 Record formats (the ONE grammar, `records.py`)

**Red / KEEP record** — key = sha256 of `<repo-relative path>` + NUL + the file's bytes (red team L1: two files with
equal bytes never share a record). Lines, in order:
```
HEAD <40-hex sha the run's code was at>
KEEP                                   (KEEP records only)
FAILED <id>
PASSED <id>
…
```
Skipped / todo tests are not recorded. `<id>` = `<repo-relative test file>::<case>` (§4.5). `proves(id)`: the record
holds `FAILED <id>` or `FAILED <id>[…` (a parametrised case proves its un-parametrised row). `keep_proves(id, head)`:
`KEEP`, `HEAD <head>` and `PASSED <id>` (or `PASSED <id>[…`).

**Suite record** — `suite/<sha256 of the INPUTS block>`:
```
<UTC stamp> HEAD <sha>
INPUTS gated=<hash> migration=<newest apply log name or none> input1=<stdout> input2=<stdout> …
<runner>: exit 0
…
MEMBERS <id> <id> …                     (only when written with --members, or kept from the record it replaces)
```
The inputs hashed (in this order, one line each): `gated <gated_hash>`, `migration <applied_head>`, then each
`[suite] inputs` command's stripped stdout prefixed by its index. `gated_hash` = sha256 over, for every EXISTING gated
file among `git ls-files -co --exclude-standard`, sorted, the line `<sha256 of bytes> <octal mode> <path>` — a
deletion changes it, a chmod changes it, an ignored file and an ungated doc do not. An input command that exits
non-zero refuses the suite (`REFUSED — suite input "<cmd>" failed (exit N)`), and at a gate makes the record
unfindable (fail closed).

**Deploy record** — `deploy/last-<service>`: one line, the HEAD sha read ONCE before the deploy's first check, plus
` DIRTY` iff the dirty refusal FIRED and was overridden in this run — never from the variable alone (red team M6).

**Migration log** — header lines `mode <dry-run|apply>`, `HEAD <sha>`, `path <repo-relative>`, `sha256 <hex>`,
`order <before-deploy|after-deploy>`, `overrides <names>` (apply only, when any), then the command's output, then
`DRY-RUN OK` / `DRY-RUN FAILED exit N` / `APPLY OK` / `APPLY FAILED exit N`. `dry_run_ok(sha)`: a dry-run log with
that sha256 whose last line is `DRY-RUN OK`. `applied_head()` = the name of the newest `*-apply.log`, whatever its
result — a failed apply may have half-written, so any attempt moves the head (fail closed, as the source does).

**Override log** — `<UTC ISO> <HEAD short> harness <subcommand> <args> HARNESS_FORCE_<NAME>` per honoured override.

### 4.5 JUnit → ids (`junit.py`)

`red` and `keep` run ONE named file per runner invocation, so the id's file part is always that file (arch A6). For
each `<testcase>` (any nesting of `<testsuites>/<testsuite>`): a `file` attribute naming another file → refusal
(`report attributes a test to <other file>`). The **case** per runner kind (each row pinned by a captured-shape fixture
under `tests/fixtures/junit/`; red team M2 — "verify" rows are captured at L1 and the rule adjusted to the capture
before any code reads it):

| kind | run-command requirement | classname / name shape | case |
|---|---|---|---|
| `pytest` (xunit1) | `-o junit_family=xunit1 --junitxml={junit}` | classname `tests.test_x` or `tests.test_x.TestC`, name `test_y[1]`, `file` attr | let `M` = the file's dotted module path, tried relative to `cwd` AND to the repo top (pytest's rootdir may be either): classname **equals** `M` → `name`; **starts with** `M.` → remainder's dot-parts joined by `::`, then `::name` (`TestC::test_y[1]`) |
| `pytest` (xunit2, the default) | `--junitxml={junit}` | as xunit1, no `file` attr | same rule |
| `unittest` (`unittest_junit.py`) | `python3 -I {harness}/harness/unittest_junit.py {junit} {file}` | classname `tests.test_calc.CalcTest` (dotted from the runner `cwd`), name `test_add`, `file` attr | same rule as pytest |
| `vitest` | `--reporter=junit --outputFile.junit={junit}` | classname = the file path relative to `cwd`; name = describe titles and the title joined by ` > ` | `name` as written (verify) |
| `jest` (jest-junit) | env `JEST_JUNIT_OUTPUT_FILE={junit}`, `JEST_JUNIT_ANCESTOR_SEPARATOR=" > "`, `JEST_JUNIT_CLASSNAME="{filepath}"`, `JEST_JUNIT_TITLE="{classname} > {title}"` → top-level tests keep a leading ` > `, stripped; `JEST_JUNIT_ADD_FILE_ATTRIBUTE=true` | classname = file path; name = title path | `name`, a leading ` > ` stripped (verify) |
| `gotestsum` | `gotestsum --junitfile {junit} -- ./<pkg of {file}>` (a package, not a file) | classname = the package import path; name = `TestX` or `TestX/sub` | `name`; a testcase whose top-level name (before `/`) is not a `func TestX` in the named file's text is DROPPED from that file's record (the package's other files are not this file's proof) (verify) |
| `nextest`, others | — | unit tests inside `src/` cannot be run per file | **unsupported for red / keep** (refused at config load if `red` / `keep` is asked for that runner); `suite` only |

**word**: a `<failure>` child → `FAILED`; an `<error>` child → refusal; `<skipped>` → not recorded; none → `PASSED`.

Refusals (no record for ANY file of the run): report missing or not XML (`no JUnit report at {junit} — does the
runner's run command write it?`); any `<error>` testcase, or a `<testsuite errors="N">` with N > 0 and no testcase
carrying it (`a collection / load error is not a proof`); zero testcases for the named file; two testcases with the
same id (`duplicate test id <id>`); a newline in an id (`a test name holds a newline`); and (red team M1) a `FAILED`
case whose last name segment — after the last `::` and the last ` > `, `[…]` dropped, `/sub` dropped — does not appear
in the named file's text (`case_defined`): a load failure some runners report as `<failure>` is not a red proof
(`<id> is not a test this file defines — a load error, not a red proof`).

`unittest_junit.py`: inserts the runner `cwd` at `sys.path[0]` (`-I` drops it, red team M2), loads the one file with
`unittest.defaultTestLoader.discover(start_dir=dirname, pattern=basename, top_level_dir=cwd)`, runs it, writes
`<testcase classname="<dotted module>.<Class>" name="<method>" file="<file>">` with `<failure>` / `<error>` /
`<skipped>`, exits 0 green / 1 any failure or error.

### 4.6 The gates — exact checks and refusal messages

**`red <files…>`** (lock held; each file in turn):
1. every file exists and matches exactly one runner's `tests`, of a kind that supports red → else exit 2 `<f> is not a test file of any red-capable runner in harness.toml`.
2. `pre = key(path, bytes)`; delete `{junit}` (a temp path); run `run` in `cwd` with `timeout_s`.
3. `key(path, bytes) != pre` → `REFUSED — <f> changed during the run; no record`.
4. exit 0 → `REFUSED — GREEN: a red proof needs a failing test; no record`.
5. timeout → `REFUSED — <runner> timed out after N s; no record`.
6. JUnit refusals of §4.5.
7. no `FAILED` outcome → `REFUSED — <runner> exited N but the report holds no failed test (a crash is not a red proof); no record`.
8. write `red/<pre>`; print `harness red: <f> — N failed, M passed — record <key:12>` and every id recorded (so the
   author copies ids into §6).

**`keep <files…>`** (lock held):
1. as red 1; and a file whose key already has a record with a `FAILED` line → `REFUSED — <f> holds a red proof; a KEEP record would replace it`.
2. `head = git rev-parse HEAD` ONCE; stale `harness-keep-*` dirs older than a day in the temp dir removed;
   `tmp = tempfile.mkdtemp(prefix="harness-keep-")` (outside any dot-directory); `git archive <head>` (the whole tree)
   piped into `tarfile`; the named files' bytes read ONCE from the work tree, their key taken from THOSE bytes, and
   written over the copy (red team L7); each `links` path symlinked.
3. run each file there (the runner's `cwd` inside the copy, `timeout_s`); after the run the copied file's bytes are
   re-hashed against the key → differ: `REFUSED — <f> changed during the run; no record`.
4. exit ≠ 0, timeout, any `FAILED`, or no `PASSED` for the file → `REFUSED — a KEEP proof needs every test to pass on HEAD (exit N); no record`.
5. write `red/<key>`: `HEAD <head>`, `KEEP`, outcome lines. `tmp` removed in `finally` (one cleanup owner), on every
   path including refusals.

**`suite [--members ID ID …]`**:
1. `--members`: two or more distinct ids (red team L4), each matching the ID grammar and resolving to exactly one
   tracked design doc → else exit 2 (`--members needs two or more work items` / `<ID> resolves to no design doc`).
2. compute inputs → record path R; take the lock (print `waiting for the harness lock` if busy).
3. run every runner's `suite` in its `cwd` with `timeout_s`, output to `suite/last-<runner>.log` (timeout = red).
4. recompute inputs; differs from step 2 → `REFUSED — an input of the record changed during the run (gated files, migration head or a [suite] input) — result void, no record written`.
5. any runner non-zero → delete R; `RED — <runner> exit N (log: …)`; exit 1.
6. write R; MEMBERS = the given ids, else the MEMBERS line of the record R being replaced (a plain re-run over the same
   tree keeps the train). Print `GREEN — record <R:12>`.

**`check-commit <msgfile>`** — reads the message (lines from a scissors line `# ------------------------ >8 ------------------------` on dropped; `#` lines dropped), the INDEX (docs and `harness.toml` via `git show :<path>`), HEAD.
- **Merge** (`.git/MERGE_HEAD` exists): only U1 and the suite record are checked (red team H6 — a hand-resolved merge's
  tree must be the one the suite tested); the message needs no ID.
- **Doc checks (every commit, docs-only included)**, all problems printed together, then exit 1 if any:
  - D1 a staged (A/M) design doc whose ID the message does not name → `staged design docs of work items the message does not name — add: <ids>`.
  - D2 an ADDED design doc (`--no-renames`) whose ID another doc in the index also claims → `<ID> is claimed by two design docs: <paths> — one ID, one doc; next free: <prefix><n+1>` (n = highest numeric ID among tracked docs).
  - D3 a staged doc whose `status:` this commit CHANGES to `IMPLEMENTED` / `DEPLOYED` / `CLOSED` (leading word,
    case-insensitive) with `gate_problems` (G1–G3) or unresolved §6 ids (a non-DELETE row whose file is not in the
    index, or whose case fails `case_defined` against the indexed file text) → `<doc> claims <status> while: <problems>`.
- **Gated commit?** staged paths (`--no-renames`, A/C/M/R/D) for which `paths.gated()` holds. None → exit 0.
- **ID**: `designdoc.first_id(message)` → none: `this commit changes gated files (<n>, e.g. <f>) but names no work item — put <prefix>NNNN in the subject`. Doc = the one tracked design doc for it → none / two: `<ID> resolves to no design doc under <design_dir> in the index` / `… to two: <paths>`.
- **G1 reviews** — each of §12's four subsections (heading starts `### Architecture pass (design)`, `### Design red team`,
  `### Architecture pass (code)`, `### Code review`), read after the hidden-text stripper (§4.7): missing, or empty
  body, or a body identical to the template's → `§12 <name> is missing or empty`; heading + first 3 non-blank lines
  match the owed words (`not run`, `owed`, `tbd`, `todo`, `pending`, `not yet`, whole words, case-insensitive) →
  `§12 <name> still reads Not run`; the body cites no path that exists in the index (red team M4) → `§12 <name> cites no review report in the repo — write its report path`.
- **G2 approval** — §14 holds `design approved YYYY-MM-DD` (case-insensitive) → else `§14 lacks "design approved <YYYY-MM-DD>"`.
- **G3 diff re-confirm** — §14's first non-blank body line holds `DIFF RECONFIRMED YYYY-MM-DD` → else `§14's first line lacks "DIFF RECONFIRMED <YYYY-MM-DD>" — the owner re-confirms the DIFF, not only the design`.
- **U1 unstaged gated files + suite** — unstaged or untracked (not ignored) gated paths exist and the current suite
  record's `MEMBERS` does not hold this ID → `gated changes not staged: <first 3> — stage them, or run "harness suite --members <ID> <other IDs>" over this train; if they are another session's work, wait for it — never stash work you did not write`. Else no suite record for the inputs → `no green suite record for this tree — run harness suite`.
- **T1 every staged test file is in this doc's test list** (arch A5 / red team H4, replacing SWEEP): each staged runner
  test file — added or modified → at least one §6 row of THIS doc with an id in that file; deleted → a §6 row whose
  first cell starts `DELETE` and names the file → else `staged test file <f> is not in <ID>'s §6 test list — add its rows (a repaired test is a KEEP row; a deleted one a DELETE row)`.
- **R1–R3 proofs** — this doc's §6 only. Per table row (a line starting `|`, header and `|---|` rows skipped): first
  cell starts with `DELETE` → skip. First cell has no backticked `<path>::<case>` and the row names a staged test file →
  `§6 row names <f> without a test id — write \`<f>::<case>\` in its first cell (harness red prints the ids)`. Id whose
  file is not staged → skip (E1). Bound rows grouped by file: a file with both KEEP and red rows → R3 `<f> mixes red and KEEP rows — a file is proven as a whole; put survival tests in their own file`.
  Record = `red/<key(path, STAGED blob)>`. R1 red row: not `proves(id)` → `<id> has no red proof for its staged content — harness red <f>`. R2 KEEP row: not `keep_proves(id, HEAD)` → `<id> (KEEP) has no KEEP proof at the current HEAD — harness keep <f> (re-run it if HEAD moved)`.
- **S1 standards** — staged A/C/M/R files in `[standards] paths` minus `skip` minus valid exceptions, judged on the
  STAGED blob: problems → `standards: N problem(s) — first 10: …`. An exception is a §14 line
  `STANDARDS EXCEPTION: <path> → <ID>` (or `->`) valid only while `<ID>` is ANOTHER work item whose doc is in the index,
  whose `name:` names the path as a whole token, and whose status is STUB / DESIGN / REVIEWED / APPROVED; an invalid
  or unparsable line refuses with its reason. Honoured exceptions are logged on success only.
- **INCIDENT** — `HARNESS_FORCE_INCIDENT=1` (the owner's own terminal only, §4.9) honoured only when §14 holds a line
  starting `INCIDENT YYYY-MM-DD:`; relaxes G1–G3, T1, R1–R3 and S1, logged; the suite record is still required unless
  also `HARNESS_FORCE_SUITE=1` and that line contains `owner ordered` (logged). No other override exists at commit.
- Any failure → `harness check-commit: REJECTED — <doc basename>` + one indented line per problem + `Run the gates. The only override is the owner's HARNESS_FORCE_INCIDENT=1 under an INCIDENT line in §14.`; exit 1.
- **`--dry-run`**: the same checks, message from `-m` (default: an empty message, so ID problems show), prints
  `would PASS` or the list; writes nothing (no override log line, no exception log); exit 0 / 1 as the real run.

**`deploy <service>`** — main checkout; service known (exit 2 otherwise). `head = git rev-parse HEAD` read ONCE now
(red team M6); `harness.toml` and docs read from `head`. In order:
1. **dirty** — `git status --porcelain -uall --no-renames -z` paths for which `gated()` holds → `the gated tree does not match HEAD: <paths>` (`HARNESS_FORCE_DIRTY`; the deploy record gets ` DIRTY` only if this refusal fired).
2. **suite** (`needs_suite`) — no record for the current inputs → `no green suite record for this tree and these inputs — run harness suite` (`HARNESS_FORCE_SUITE`).
3. **gates** — the range: `last..head` when `deploy/last-<service>` holds a sha that exists; no record → from the
   commit that added `harness.toml` (`git log --diff-filter=A --format=%H -- harness.toml`, the oldest) to `head`; a
   record naming an unknown sha → `last deploy <sha:12> is not in this history — cannot judge what ships` (fail
   closed, red team H6). Each commit in the range that changes gated files within this service's `paths`: names no ID
   → `<sha:8> "<subject>" changes gated files but names no work item`; else its first ID's doc at `head`: none →
   `<ID>: no design doc`; `gate_problems` (G1–G3) → listed. No status exempts (red team M5: a finished doc passes G1–G3
   anyway). Any → `commits in this deploy have not passed their gates: …` (`HARNESS_FORCE_GATES`).
4. **quiet hours** (§4.8) (`HARNESS_FORCE_QUIET`).
5. run `command` (shell, repo top). Non-zero → `deploy FAILED — <service> command exit N`; no record. Zero → write
   `deploy/last-<service>` = `head` [+ ` DIRTY`]; print `deployed <service> at <head:12>` + `(overrides: …)` when any.
MEMBERS is not read at deploy (arch A4): the tree is clean, so every member's work is a commit in the range.

**`migrate <file> --dry-run | --apply`** — `[migrate] dir` unset → exit 2. Then:
1. the file is under `dir`, tracked, and identical to HEAD → `<f> is not committed` / `<f> differs from HEAD — commit it first`.
2. order = `before-deploy` iff the FIRST line containing `ORDER:` reads `ORDER: before-deploy` (any comment prefix,
   followed by whitespace or end); anything else is `after-deploy` (a wrong "after" is refused loudly; a wrong "before"
   would void a record silently — so only the exact token reads as before).
3. after-deploy: for each service, `deploy.pending(service)` — `DIRTY` record → `<svc>: its last deploy was dirty — deploy it clean first`;
   unknown sha → `<svc>: last deploy unknown`; gated changes since it (committed + working tree + untracked) in the
   service's `paths`, minus runner test files and `[migrate] dir` → `<svc>: N deployable change(s) since <sha:8>`; no
   record → `<svc>: never deployed through harness — not judged` (a warning).
   Joined: `deploy pending: … — this migration moves the applied head and voids the suite record; deploy first, then apply`.
   Apply: refused (`HARNESS_FORCE_ORDER`); dry run: printed as a warning.
4. apply only: `dry_run_ok(sha)` → else `no successful dry run for sha256 <12> — run --dry-run first` (a `DRY-RUN FAILED`
   log does not count — arch A10); quiet hours (`HARNESS_FORCE_QUIET`).
5. write the log header, run the command, append output and the result line; exit = the command's exit. Every refusal
   happens BEFORE the log exists — a refused apply leaves no log (the applied head is read from the logs).

**`standards [files…]`** — no files: the staged A/C/M/R files in `[standards] paths` minus `skip` (their staged
blobs). Per file (Python, `ast` + `tokenize`): no module docstring (non-empty file, not `__init__.py`) →
`<f>: no header block (module docstring: what and why)`; a function over the line budget (decorators excluded) →
`<f>:<line> <name>: N lines (budget B)`; nesting (elif chains collapse; a nested def is its own record) →
`<f>:<line> <name>: nesting N (budget B)`; a comment token inside a function / class span not starting with a marker →
`<f>:<line> comment inside a body — move its rationale to the header block`; unparsable → `<f>: does not parse: <error>`.
Exit 1 on any.

### 4.7 Design-doc conventions the gates read (`designdoc.py`; the template is their one definition)

- Frontmatter: the first `---` … `---` block; `name:` begins with the ID (then a space, `—` or `:`); `status:` value.
- **The ONE hidden-text stripper** (red team M4), applied before any section or token is read: HTML comments
  `<!-- … -->` (multi-line), fenced blocks opened by ``` or `~~~`, and indented code blocks (lines indented ≥ 4 spaces
  after a blank line, outside lists). What a reader of the rendered doc cannot see never satisfies a gate.
- Sections: `## <n>. <title>` at line start; a section's body runs to the next `## ` or `### ` heading; a `### `
  subsection's body to the next `##`/`###` heading. Read: `## 6.`, `## 12.` and its four `###` subsections, `## 14.`.
- §6 rows: `| `<path>::<case>` [KEEP] | behaviour | mutation |`; `| DELETE `<id>` … |` superseded or deleted; the case
  may hold spaces and `>` (not a backtick or `|`).
- Tokens: `design approved YYYY-MM-DD` (§14, anywhere), `DIFF RECONFIRMED YYYY-MM-DD` (§14, first non-blank line),
  `INCIDENT YYYY-MM-DD: …` (§14), `STANDARDS EXCEPTION: <path> → <ID>` (§14), owed words (`Not run` …) in §12, and a
  report path in each §12 body (any token naming a file in the index).
- `first_id(message)`: the first match of the ID grammar after the scissors / comment strip, lower-cased.
- Template change in the build diff: §14's guidance names the exact token spellings above; §12's four headings carry
  a body line `Not run`; each §12 heading's guidance says "cite the report path".

### 4.8 Quiet hours (`refusal.py`)

`[quiet_hours] command` run in the repo top with a 60 s timeout. Exit 0 → OK. Non-zero or timeout →
`REFUSED — quiet hours: <command> exited N` + the command's last stderr line. Unset → OK.

### 4.9 Overrides — the owner's only

Only these exist: `HARNESS_FORCE_DIRTY`, `_SUITE`, `_GATES`, `_QUIET` (deploy); `_ORDER`, `_QUIET` (migrate apply);
`_INCIDENT`, `_SUITE` (check-commit, under §4.6's conditions). Value exactly `1`. **Agents cannot set them** (red team
H2): the guard blocks any Bash command whose text contains `HARNESS_FORCE_` (an inline assignment, an `export`, a
write to a shell rc file, a `$(…)`) — so an override exists only when the owner types it in their own terminal. Each
honoured one appends to `overrides.log` and appears in the command's final line. `--dry-run` never logs.

### 4.10 `guard` and `notify`

**guard** — stdin is Claude Code's PreToolUse JSON; acts only on `tool_name == "Bash"`; reads `tool_input.command`
and `cwd`. Blocks (exit 2, one stderr line `BLOCKED by harness guard: <why> — <the safe path>`):
- overrides: any text containing `HARNESS_FORCE_` → "overrides are the owner's, typed in their own terminal".
- secrets: a `.env` file or a dot-glob that expands to it; `/proc/*/environ`; (`cut -d= -f1 .env` names-only allowed).
- shell writes into protected paths — protected = the work-tree top (its `.git/` included — H1) ∪ the harness checkout
  (H1) ∪ `[guard] protected` ∪ `~/.claude/settings*.json`, minus `[guard] unprotected`: `sed -i`, `perl -i`,
  `awk -i inplace`, redirections `> >> >| &>`, `tee`/`sponge`, `cp mv install rsync ln dd of= truncate touch`,
  `curl -o` / `wget -O`, formatters with write flags (ruff --fix / format, black, isort, prettier --write),
  `git apply` / `git am` / `patch`, interpreter code holding a write API and a protected path literal (here-docs, `-c`,
  stdin bodies, outside scripts judged); scratch targets (`$TMPDIR`, `$(mktemp)`, process substitution) allowed. Safe
  path: "edit repo files with the Edit / Write tools". (git itself writing `.git/` is not a shell write.)
- git: `--no-verify`, `commit -n`, `reset --hard`, force push, `clean -f`, `checkout`/`restore` of `.` / `:/` / a
  directory, `checkout --force`, a whole-tree `stash` or `stash pop` without `stash@{N}`, `config core.hooksPath`
  changes and `git -c core.hooksPath=…` (H6 / red team guard rows), and the plumbing that makes commits without the
  hook: `commit-tree`, `update-ref`, `replace` (H6).
- self-protection: removing, reverting, moving or chmod-ing `harness.toml`, `.claude/settings*.json`,
  `.git/hooks/commit-msg`, anything under `.git/harness/`, or anything under the harness checkout.
- each `[[guard.refuse]]` whose `argv` is a prefix of a segment's words (after wrappers `sudo env time nohup exec
  timeout xargs …` and their value options).
Fails OPEN on its own error (exit 1, `harness guard error, not blocking: <repr>`), EXCEPT (red team L2): before
failing open it blocks (exit 2) when the raw command text matches `--no-verify|hooksPath|HARNESS_FORCE_|\.git/|\.env`,
so a crash-inducing tail cannot carry a bypass. Missing / invalid `harness.toml` → the built-in rules only. Stated
limits (as the source): a habit-catcher, not an adversary — paths built at run time, env set by an earlier call,
piped bodies.

**notify** — stdin is the Notification or Stop hook JSON. Message = `<repo basename>: <json.message>` (Notification) or
`<repo basename>: finished — waiting on you` (Stop). No `[notify] command` → exit 0, nothing. Else run it (shell, 10 s
timeout) with `HARNESS_MESSAGE` set; always exit 0 (a notification never blocks a session).

### 4.11 `init` — exact actions (in the project's work-tree top; idempotent; prints one line per action)

1. Not a git work-tree top → exit 2. Not the main checkout → exit 2.
2. `harness.toml` absent → write the commented skeleton (every key of §4.2, required values `"TODO"`); present → `kept`.
3. Commit hook: `git config core.hooksPath` set → do NOT touch it; print `core.hooksPath is <p>: add <harness>/hooks/commit-msg there yourself`.
   Else `.git/hooks/commit-msg` absent → symlink to `<harness>/hooks/commit-msg`; already that symlink → `kept`; anything
   else → `REFUSED — an existing commit-msg hook; merge it by hand` (exit 1, after the other steps).
4. Skill: `.claude/skills/workflow` absent → symlink to `<harness>/skills/workflow`; same → `kept`; different → refuse.
5. `.claude/settings.json` (created as `{}` if absent; invalid JSON → refuse, untouched): add, only if not already
   present by exact string, `hooks.PreToolUse` `{matcher: "Bash", hooks: [{type: command, timeout: 5, command: <guard
   cmd>}]}`, `hooks.Notification` and `hooks.Stop` entries `{hooks: [{type: command, timeout: 15, command: <notify
   cmd>}]}`, `permissions.ask` entries `Edit(/harness.toml)`, `Write(/harness.toml)`, `Edit(/.claude/settings*.json)`,
   `Write(/.claude/settings*.json)`, and `permissions.deny` entries `Edit(/.git/**)`, `Write(/.git/**)`,
   `Edit(<harness>/**)`, `Write(<harness>/**)` (H1). Written atomically (temp file in the same dir, mode preserved,
   `os.replace`), 2-space JSON, every other key untouched. Guard cmd:
   `f=<harness>/bin/harness; [ -r "$f" ] || { echo "harness missing, not blocking" >&2; exit 1; }; exec python3 -I "$f" guard`
   (a missing harness must exit 1 — non-blocking — never 2). The commit hook, by contrast, fails CLOSED when the
   harness is missing or crashes (exit ≠ 0 refuses the commit).
6. `.git/harness/` created; `design_dir` and `deferred_items` created from `templates/` only if absent.
`<harness>` = the absolute path of this checkout (resolved from `bin/harness`'s own location).

### 4.12 Owner of every fact

| fact | owner (public function) | consumers |
|---|---|---|
| ID grammar, first ID of a message, normalisation | `designdoc.first_id`, `designdoc.norm_id` | check-commit, deploy, suite `--members` |
| doc conventions, hidden-text stripping, `gate_problems` (G1–G3) | `designdoc.py` (+ the template) | check-commit (G, D3), deploy |
| every record's path, format, write and read; the lock | `records.py` | red, keep, suite, check-commit, deploy, migrate |
| "the current suite record" | `suite.current_record` | check-commit U1, deploy |
| gated / test file / service of a path; `gated_hash` | `paths.py` | check-commit, suite inputs, deploy, migrate |
| running git and project commands (quoting, cwd, timeout, env) | `proc.py` | red, keep, suite, inputs, quiet hours, deploy, migrate, notify |
| quiet-hours verdict; overrides and their log | `refusal.py` | deploy, migrate |
| "pending deploy per service" | `deploy.pending` | deploy, migrate |
| main checkout; Python floor | `cli.py` | every subcommand |
| JUnit → ids; `case_defined` | `junit.py` | red, keep, check-commit D3 |
| project facts | `harness.toml` via `config.py` | all |

### 4.13 Questions for the owner (plain language, each with a recommendation)

1. **Test proofs are per file, not per test.** When a commit changes a test file, every test this work item lists in
   that file needs a fresh red (or KEEP) proof for the file as committed. In practice: commit a work item's tests in
   one commit. *Recommendation: accept; add a Python-only per-test fingerprint later only if this bites.*
2. **No "sweep" shortcut; every staged test file must be in the work item's own test list.** A commit that adds,
   changes or deletes a test file must list that file in its own design doc's §6: a repaired test as a KEEP row (proven
   green on the old code), a deleted one as a DELETE row. Fixing someone else's red test is then a small work item of
   its own. *Recommendation: yes — the shortcut let any test be weakened with no review.*
3. **Committing in parts over one green tree (a merge train).** `harness suite --members W-12 W-13` lets each named
   item commit while the others' files stay unstaged, as long as the tree is exactly what the suite tested. Two or more
   members, as in the source. *Recommendation: yes.*
4. **Overrides are the owner's only.** `HARNESS_FORCE_<NAME>=1` works only when you type it yourself; the guard blocks
   any agent command containing it; each use is logged. At commit time only the incident override exists.
   *Recommendation: yes.*
5. **A deploy checks every commit since that service's last deploy** (or, the first time, since `harness.toml` was
   added): a commit that changes gated files without naming a work item refuses the deploy, and every named item's
   reviews and approvals are checked — no "already deployed" exemption. *Recommendation: yes.*
6. **Ship a small unittest → JUnit helper inside the harness** (needed for the harness's own tests and any stdlib
   project). *Recommendation: yes.*
7. **Projects add their own forbidden commands to the guard** in `harness.toml` (a word prefix and a reason) — this
   replaces the source's built-in docker / database rules. *Recommendation: yes.*
8. **Standards check is Python-only for now** (it uses Python's own parser; JavaScript would need a dependency).
   *Recommendation: yes; a JS/TS check is its own later item if you want it.*
9. **Everything is gated except a short "ungated" list.** By default only the design docs, the deferred-items list and
   Markdown files can be committed without the gate; `harness.toml` is always gated. A forgotten path is therefore
   gated, never silently free. *Recommendation: yes.*

## 5. Risks

1. **JUnit dialects** — classname shapes differ by runner and version. Mitigation: the §4.5 table, every row pinned by
   a captured report; "verify" rows captured at L1 before code reads them; `harness red` prints the ids it recorded;
   unsupported runners refused, not guessed.
2. **File-granular binding** (E1) — a second commit to the same test file within one work item demands proofs again;
   tests already green cannot re-prove red. Mitigation: owner question 1; the workflow's one-commit rule.
3. **A KEEP run that reads the live tree** (absolute paths in a test) is not green-on-HEAD. Undetectable; stated in the
   KEEP refusal help and in `docs/05`.
4. **Incomplete suite inputs** — a project that forgets its runtime-image input gets a record that survives an image
   change. Mitigation: `init`'s skeleton comments the input list.
5. **Hook bypasses** — a human can `git commit --no-verify`, cherry-pick or use plumbing; agents are blocked by the
   guard (`--no-verify`, `-n`, `commit-tree`, `update-ref`, `replace`, hooksPath changes). Backstop: deploy refuses
   any gated commit in its range that names no ID and checks every named item's gates with no status exemption, and
   merges still need the suite record. Residual: a human bypass commit that names a gated, approved item ships —
   accepted (the owner's own act).
6. **`harness.toml` commands run through the shell.** The config is gated project code; placeholders are
   `shlex.quote`d; `notify` passes its message only through the environment.
7. **The guard is on every Bash call of every session** — a crash must not brick sessions: fail-open exit 1 (with the
   L2 pattern block), a 5 s hook timeout, the Python floor exiting 1, tests for each.
8. **Concurrent sessions on one tree** — the lock serialises red / keep / suite; path-and-content keys keep proofs
   apart; init and settings writes are atomic.
9. **`core.hooksPath` projects** — init leaves the hook to the owner (prints the line); the gate then runs only once
   they add it.
10. **Forged records** — `.git/harness/` is protected from shell writes and Edit/Write-denied; a human can still edit
    it. Accepted: the records guard against agent and habit, not the owner.

## 6. Test list (red first)

Framework: `unittest` (I1), run `python3 -m unittest discover -s tests -t .` from the harness root. Every test that
exercises a subcommand copies `tests/fixtures/sample_project/` into a temp dir, runs `git init` with an isolated
`HOME` / `GIT_CONFIG_GLOBAL`, commits, and runs the REAL `bin/harness` as a subprocess — asserting exit code, the
stderr message, and the files written. Helper: `tests/support.py` (`SampleRepo`: copy, git, run). The sample project
holds `harness.toml`, `app/calc.py`, `tests/test_calc.py` (runner = `unittest_junit.py`), `fake_runner.py` (prints a
canned report per kind and can edit a file or commit mid-run), `design/S-0001-sample.md` (filled, gates passing, its
review report files present), `deploy_cmd.py` (appends to `deployed.txt`), `quiet.py` (exit 3 iff file `QUIET`
exists), `migrations/` and `db_cmd.py` (records calls; a `FAIL` file makes it exit 1). Captured real reports:
`tests/fixtures/junit/{pytest_xunit1,pytest_xunit2,vitest,jest_junit,gotestsum,unittest_junit}.xml` plus a load-error
report per kind (capture command in an XML comment at the top).

| test id | behaviour | the mutation that must make it fail |
|---|---|---|
| `tests/test_config.py::ConfigTest::test_unknown_key_is_refused` | an unknown key exits 2 naming it | accept unknown keys silently |
| `tests/test_config.py::ConfigTest::test_todo_value_is_refused` | a required value `"TODO"` exits 2 | drop the TODO check |
| `tests/test_config.py::ConfigTest::test_file_in_two_runners_is_refused` | overlapping runner globs exit 2 | first runner wins |
| `tests/test_config.py::ConfigTest::test_red_on_unsupported_kind_exits_2` | `harness red` on a file of a runner with no supported kind exits 2 | guess a mapping |
| `tests/test_paths.py::GlobTest::test_star_does_not_cross_slash_and_doublestar_does` | `app/*.py` misses `app/x/y.py`; `app/**/*.py` hits `app/y.py` and `app/x/y.py` | translate `*` to `.*` |
| `tests/test_paths.py::GatedTest::test_everything_gated_except_ungated_and_toml_always` | `tests/conftest.py`, `app/a.py`, `Makefile` gated; `design/x.md`, `README.md` not; `harness.toml` gated even when listed in `ungated` | invert to an opt-in list / honour `ungated` for harness.toml |
| `tests/test_suite.py::SuiteTest::test_chmod_or_delete_of_gated_file_voids_record` | after a green suite, chmod-ing (or deleting) a gated file makes `check-commit` report "no green suite record"; editing an ungated `.md` does not (the deploy half is its own row in test_deploy.py — added at L4, after this file was proven) | hash content only / hash ungated docs |
| `tests/test_deploy.py::DeployTest::test_chmod_of_gated_file_voids_suite_record_at_deploy` | (as built) after a green suite, a committed chmod of a gated file makes `deploy` refuse "no green suite record" | hash content only |
| `tests/test_junit.py::MapTest::test_pytest_xunit1_class_and_module_ids` | captured report → `tests/test_x.py::TestC::test_y`, `…::test_p[1]`, and a module-level `tests/test_x.py::test_z` (classname == M) | require "starts with `M.`" only |
| `tests/test_junit.py::MapTest::test_pytest_xunit2_without_file_attribute` | captured default report (no `file` attr) → the same ids | rely on the `file` attribute |
| `tests/test_junit.py::MapTest::test_pytest_rootdir_differs_from_cwd` | classname dotted from the repo top while `cwd` is a subdir → class kept | try `M` from `cwd` only |
| `tests/test_junit.py::MapTest::test_vitest_title_path_ids` | captured vitest report → `frontend/src/a.test.jsx::outer > inner > does x` with the `cwd` prefix | omit the `cwd` prefix |
| `tests/test_junit.py::MapTest::test_jest_junit_stated_config_ids` | captured jest-junit report under the stated env → `src/a.test.js::outer > does x` and a top-level `src/a.test.js::does y` | keep the leading ` > ` |
| `tests/test_junit.py::MapTest::test_gotestsum_package_cases_filtered_to_file` | captured package report → only cases whose top-level `TestX` is defined in the named file; `TestX/sub` kept as one id | record the whole package |
| `tests/test_junit.py::MapTest::test_unittest_junit_ids_and_imports` | `unittest_junit.py` on `tests/test_calc.py` (which imports `app.calc`) runs and yields `tests/test_calc.py::CalcTest::test_add` | omit the `sys.path` insert / write classname without the package |
| `tests/test_junit.py::MapTest::test_unittest_junit_subtest_failure_fails_its_test` | (as built — found by the L2 dogfood red run) a test whose only failure is inside a `subTest` is reported `FAILED`, not `PASSED` | record a sub-test's failure under the sub-test object |
| `tests/test_junit.py::RefuseTest::test_error_element_refuses` | a testcase with `<error>` refuses the whole run | treat error as failure |
| `tests/test_junit.py::RefuseTest::test_load_error_reported_as_failure_refuses` | each kind's captured load-error report (a `<failure>` whose case is not in the file) refuses | skip `case_defined` |
| `tests/test_junit.py::RefuseTest::test_other_file_attribute_refuses` | a testcase whose `file` names another file refuses | attribute to the named file anyway |
| `tests/test_junit.py::RefuseTest::test_duplicate_id_refuses` | two testcases with one id refuse | keep the last |
| `tests/test_junit.py::RefuseTest::test_newline_in_name_refuses` | a newline in a name refuses | strip newlines |
| `tests/test_junit.py::RefuseTest::test_missing_report_refuses` | no report file refuses with the "does the run command write it" hint | read a stale report left from before |
| `tests/test_red.py::RedTest::test_failing_test_writes_record_keyed_by_path_and_content` | a failing file writes `red/<sha256(path NUL bytes)>` with `HEAD <sha>` and `FAILED <id>`; a byte-identical copy at another path gets its own record | key by content only / by path only |
| `tests/test_red.py::RedTest::test_green_run_writes_no_record` | an all-pass file exits 1 "GREEN" and writes nothing | skip the exit-0 check |
| `tests/test_red.py::RedTest::test_collection_error_is_not_a_red_proof` | a file that fails to import exits 1, no record | count `<error>` as FAILED |
| `tests/test_red.py::RedTest::test_file_changed_during_run_writes_nothing` | the fake runner edits the file mid-run → refused, no record | hash only after the run |
| `tests/test_red.py::RedTest::test_timeout_refuses_and_releases_lock` | a runner sleeping past `timeout_s` is killed, refused, and a following `red` runs | no timeout |
| `tests/test_red.py::RedTest::test_non_test_file_exits_2` | a path no runner owns exits 2 before any run | default to the first runner |
| `tests/test_keep.py::KeepTest::test_runs_on_head_code_not_work_tree` | with `app/calc.py` broken in the work tree but fine at HEAD, keep passes and writes `KEEP` | run in the work tree |
| `tests/test_keep.py::KeepTest::test_head_read_once_when_commit_lands_mid_run` | the fake runner makes a commit mid-run; the record's `HEAD` is the pre-run sha | read HEAD at write time |
| `tests/test_keep.py::KeepTest::test_failing_on_head_writes_nothing` | a test failing on HEAD exits 1, no record | accept a partial pass |
| `tests/test_keep.py::KeepTest::test_refuses_over_a_red_proof` | content with a red record is refused | overwrite the record |
| `tests/test_keep.py::KeepTest::test_copy_is_outside_git_and_removed` | the copy dir is under the temp dir, not `.git`, and gone after the run (also after a refusal) | `mkdtemp` under `.git/harness`; no `finally` |
| `tests/test_keep.py::KeepTest::test_links_are_symlinked_into_copy` | a `[keep] links` dir is visible in the copy | drop links |
| `tests/test_suite.py::SuiteTest::test_green_writes_record_named_by_inputs` | green suite writes `suite/<hash of inputs>`; a changed `[suite] inputs` output finds no record | name the record by HEAD |
| `tests/test_suite.py::SuiteTest::test_red_removes_existing_record` | a red run deletes the record for the same inputs | leave it |
| `tests/test_suite.py::SuiteTest::test_input_changed_during_run_voids` | a runner that edits a gated file mid-run → refused, no record | compute inputs once |
| `tests/test_suite.py::SuiteTest::test_timeout_is_red` | a suite command past `timeout_s` → RED, no record | wait forever |
| `tests/test_suite.py::SuiteTest::test_members_line_kept_by_plain_rerun` | `--members S-0001 S-0002` then a plain re-run keeps `MEMBERS s-0001 s-0002` | rewrite without MEMBERS |
| `tests/test_suite.py::SuiteTest::test_members_needs_two_known_ids` | one member, or an unknown ID, exits 2 | accept one / skip resolution |
| `tests/test_suite.py::SuiteTest::test_failing_input_command_refuses` | a `[suite] inputs` command exiting 1 refuses | treat empty stdout as a value |
| `tests/test_suite.py::SuiteTest::test_second_run_waits_for_lock` | a second `suite` while one holds the lock prints `waiting for the harness lock` and both finish with one consistent record | no lock |
| `tests/test_commit_gate.py::MessageTest::test_id_in_verbose_diff_does_not_count` | an ID only below the scissors line → "names no work item" | read the raw message file |
| `tests/test_commit_gate.py::MessageTest::test_merge_needs_suite_record` | with `MERGE_HEAD` present and no suite record → refused; with one → passes without an ID | pass merges outright |
| `tests/test_commit_gate.py::DocTest::test_staged_doc_must_be_named` | staging another item's doc without naming it → refused with the ID to add | skip D1 |
| `tests/test_commit_gate.py::DocTest::test_added_doc_with_taken_id_refused` | a new doc claiming an existing ID → refused with the next free ID | check by filename only |
| `tests/test_commit_gate.py::DocTest::test_claim_with_not_run_review_refused` | status changed to IMPLEMENTED while §12 reads `Not run` → refused | judge only unchanged status |
| `tests/test_commit_gate_claims.py::ClaimTest::test_unchanged_done_status_is_not_rejudged` | (as built — the surviving mutant of the L3 spot-check) a staged edit to a doc already CLOSED at HEAD is not judged as a claim; changing a status to CLOSED is | judge every finished doc a commit touches |
| `tests/test_commit_gate.py::DocTest::test_claim_with_undefined_test_refused` | status changed to IMPLEMENTED while §6 names a test absent from the index → refused | skip id resolution |
| `tests/test_commit_gate.py::DocTest::test_untouched_template_copy_claim_refused` | a template copy marked IMPLEMENTED → refused (template body = empty) | only check for the owed words |
| `tests/test_commit_gate.py::DocTest::test_docs_only_commit_passes_without_gates` | a commit of only ungated files with an unreviewed doc passes | apply gates to every commit |
| `tests/test_commit_gate.py::DocTest::test_doc_read_from_index_not_work_tree` | an untracked doc, or tokens present only in the unstaged work-tree copy, do not satisfy the gate | read docs from disk |
| `tests/test_commit_gate.py::GateTest::test_tests_alone_then_code_needs_red_proof` | a commit staging only `tests/test_calc.py` (no code) is a gated commit and is refused without `harness red` | treat test files as ungated |
| `tests/test_commit_gate.py::GateTest::test_gated_commit_without_id_refused` | gated change, no ID → refused | accept any ID-less commit |
| `tests/test_commit_gate.py::GateTest::test_doc_resolved_by_frontmatter_not_filename` | a doc whose filename cites S-0001 but whose `name:` is S-0002 is not S-0001's doc | resolve by filename |
| `tests/test_commit_gate.py::GateTest::test_each_review_heading_gates` | each of the four §12 subsections reading `Not run` refuses with its name (4 subtests) | check only the code review |
| `tests/test_commit_gate.py::GateTest::test_review_must_cite_report_in_index` | a §12 body "Done." with no report path, or citing a path not in the index → refused | accept any non-owed body |
| `tests/test_commit_gate.py::GateTest::test_approval_and_reconfirm_tokens_gate` | missing `design approved <date>`, and `DIFF RECONFIRMED <date>` not on §14's first line, each refuse | search the whole doc |
| `tests/test_commit_gate.py::GateTest::test_hidden_tokens_do_not_count` | tokens only inside a ``` fence, a `~~~` fence, an indented code block, or an HTML comment → refused (4 subtests) | strip ``` fences only |
| `tests/test_commit_gate.py::GateTest::test_unstaged_gated_refused_unless_train_member` | an unstaged gated file refuses; after `suite --members S-0001 S-0002` the same commit passes | ignore unstaged files |
| `tests/test_commit_gate.py::GateTest::test_no_suite_record_refused` | a clean gated commit with no suite record → refused | skip the suite check |
| `tests/test_commit_gate.py::TestListTest::test_staged_test_file_not_in_test_list_refused` | an added or modified test file with no §6 row of this doc → refused (2 subtests) | bind only cited files |
| `tests/test_commit_gate.py::TestListTest::test_deleted_test_file_needs_delete_row` | deleting a test file passes only with a `DELETE` row naming it | ignore deletions |
| `tests/test_commit_gate.py::TestListTest::test_sweep_word_grants_nothing` | a message with `SWEEP` and only test files, §12 `Not run` → refused like any commit | keep a sweep mode |
| `tests/test_commit_gate.py::ProofTest::test_red_row_needs_failed_line_for_staged_blob` | a row whose staged content has no red record → refused; after `harness red` → passes | hash the work-tree file |
| `tests/test_commit_gate.py::ProofTest::test_parametrised_failure_proves_plain_row` | `FAILED …::test_p[1]` proves the row `…::test_p` | exact match only |
| `tests/test_commit_gate.py::ProofTest::test_keep_row_needs_keep_record_at_current_head` | a KEEP row passes with a KEEP record at HEAD and refuses after HEAD moves | ignore the HEAD line |
| `tests/test_commit_gate.py::ProofTest::test_file_mixing_red_and_keep_rows_refused` | red and KEEP rows binding one staged file → refused | allow mixing |
| `tests/test_commit_gate.py::ProofTest::test_delete_row_binds_nothing` | a row whose first cell starts `DELETE` with no record → passes | read DELETE anywhere / never |
| `tests/test_commit_gate.py::ProofTest::test_row_without_id_naming_staged_test_refused` | a §6 row mentioning a staged test file without a backticked id → refused | skip rows without ids |
| `tests/test_commit_gate.py::ProofTest::test_only_this_docs_rows_bind` | under `MEMBERS s-0001 s-0002`, a commit named S-0001 is not refused for S-0002's unproven rows whose file it does not stage | read member docs |
| `tests/test_commit_gate.py::StandardsTest::test_staged_blob_is_judged_not_work_tree` | a staged over-long function refuses even when the work tree copy is fixed (and vice versa passes) | read the work tree |
| `tests/test_commit_gate.py::StandardsTest::test_exception_line_rules` | a valid `STANDARDS EXCEPTION` excuses the file; one pointing at a CLOSED item, at itself, or unparsable refuses with its reason (4 subtests) | accept any exception line |
| `tests/test_commit_gate.py::IncidentTest::test_incident_needs_incident_line_and_is_logged` | `HARNESS_FORCE_INCIDENT=1` without the §14 line → still refused; with it → passes, one `overrides.log` line | honour the variable alone |
| `tests/test_commit_gate.py::DryRunTest::test_dry_run_reports_and_writes_nothing` | `--dry-run` prints the same problems, exit 1, and `overrides.log` / records unchanged | log in dry run |
| `tests/test_commit_gate.py::HookTest::test_hook_script_calls_check_commit` | `git commit` in the sample repo with the hook linked is refused with the gate's message | hook exits 0 |
| `tests/test_commit_gate.py::HookTest::test_hook_fails_closed_when_harness_missing_or_crashing` | with `bin/harness` unreadable, or a config that crashes it, `git commit` is refused (2 subtests) | the hook `exit 0` on error |
| `tests/test_deploy.py::DeployTest::test_dirty_tree_refused_and_force_marks_dirty` | a dirty gated tree refuses; with `HARNESS_FORCE_DIRTY=1` deploys and records `<sha> DIRTY`, one override line | no DIRTY mark |
| `tests/test_deploy.py::DeployTest::test_force_dirty_on_clean_tree_marks_nothing` | `HARNESS_FORCE_DIRTY=1` on a clean tree → record without ` DIRTY`, no override line | mark from the variable |
| `tests/test_deploy.py::DeployTest::test_record_is_head_read_before_checks` | the deploy command makes a commit; the record holds the pre-deploy HEAD | read HEAD at the end |
| `tests/test_deploy.py::DeployTest::test_no_suite_record_refused_and_force_logged` | no record → refused, command not run; `HARNESS_FORCE_SUITE=1` → deploys, one override line | run the command first |
| `tests/test_deploy.py::DeployTest::test_needs_suite_false_skips_suite_check` | a service with `needs_suite = false` deploys with no suite record | ignore the key |
| `tests/test_deploy.py::DeployTest::test_ungated_item_in_range_refused_no_status_exemption` | a commit in range naming an item with §12 `Not run` → refused, also when its status is CLOSED; `HARNESS_FORCE_GATES=1` → deploys, logged | exempt CLOSED / gate HEAD only |
| `tests/test_deploy.py::DeployTest::test_id_less_gated_commit_in_range_refused` | a `--no-verify` commit with subject "wip" changing `app/calc.py` → refused | skip commits with no ID |
| `tests/test_deploy.py::DeployTest::test_no_record_range_starts_at_harness_toml` | first deploy, an ungated commit after `harness.toml` was added and before HEAD → refused | HEAD alone |
| `tests/test_deploy.py::DeployTest::test_unknown_last_sha_refused` | `last-<svc>` naming a sha not in history → refused | fall back to HEAD alone |
| `tests/test_deploy.py::DeployTest::test_quiet_hours_refused` | `QUIET` file present → refused, command not run; `HARNESS_FORCE_QUIET=1` → deploys, logged | ignore the quiet command's exit |
| `tests/test_deploy.py::DeployTest::test_failed_command_writes_no_record` | a failing command exits 1, `last-<svc>` unchanged | record before running |
| `tests/test_deploy.py::DeployTest::test_worktree_refused` | run from a `git worktree` → refused | skip the check |
| `tests/test_migrate.py::MigrateTest::test_uncommitted_or_changed_file_refused` | an untracked file, and a tracked file edited after commit, are each refused | check tracked only |
| `tests/test_migrate.py::MigrateTest::test_apply_needs_dry_run_for_same_sha` | apply without a dry run refused; after a dry run of an OLDER content still refused; after the current dry run → applied | match by file name |
| `tests/test_migrate.py::MigrateTest::test_failed_dry_run_does_not_license_apply` | a dry run ending `DRY-RUN FAILED` for this sha → apply refused | any log with this sha256 counts |
| `tests/test_migrate.py::MigrateTest::test_refused_apply_writes_no_log` | every apply refusal leaves `migrations/` unchanged | write the log header first |
| `tests/test_migrate.py::MigrateTest::test_after_deploy_waits_for_pending_deploy` | an after-deploy apply with a pending service change refuses; `HARNESS_FORCE_ORDER=1` applies, logged; the dry run only warns; a `before-deploy` file applies | read ORDER anywhere |
| `tests/test_migrate.py::MigrateTest::test_only_exact_before_token_reads_before` | `ORDER: before deploy` (typo) is treated as after-deploy | substring match |
| `tests/test_migrate.py::MigrateTest::test_dirty_last_deploy_blocks_after_deploy_apply` | a `DIRTY` deploy record refuses an after-deploy apply | ignore DIRTY |
| `tests/test_migrate.py::MigrateTest::test_apply_moves_suite_inputs` | after an apply, the old suite record no longer matches | migration head not an input |
| `tests/test_migrate.py::MigrateTest::test_failed_apply_still_moves_head` | an apply whose command exits 1 still voids the old suite record | count only `APPLY OK` logs |
| `tests/test_standards.py::StandardsTest::test_budgets` | 26-line function and nesting-3 function each reported; 25 lines / nesting 2 pass | off-by-one budget |
| `tests/test_standards.py::StandardsTest::test_elif_chain_is_one_level` | a 10-branch elif inside a for = nesting 2 | charge one level per elif |
| `tests/test_standards.py::StandardsTest::test_comment_in_body_vs_marker_vs_string` | `# why` in a body reported; `# noqa` not; `"#"` in a string not | regex over source |
| `tests/test_standards.py::StandardsTest::test_missing_header_reported` | no module docstring reported; `__init__.py` exempt | drop the header check |
| `tests/test_standards.py::StandardsTest::test_no_args_judges_staged_files` | `harness standards` with no args reports a staged bad file and ignores an unstaged one | judge every file in `paths` |
| `tests/test_guard.py::GuardTableTest::test_table` | the ported generic table (blocked: `sed -i x app/a.py`, `echo x > app/a.py`, `cat <<EOF > app/a.py`, `python3 -c "open('app/a.py','w')"`, `git commit --no-verify`, `git commit -nm x`, `git reset --hard`, `git push -f`, `git stash`, `git checkout .`, `cat .env`, `rm harness.toml`, `echo FAILED > .git/harness/red/x`, `touch .git/MERGE_HEAD`, `cp x .git/hooks/commit-msg`, `git -c core.hooksPath=/tmp commit -m x`, `git commit-tree HEAD^{tree} -m x`, `git update-ref refs/heads/main abc`, `git replace a b`, `HARNESS_FORCE_GATES=1 harness deploy b`, `export HARNESS_FORCE_DIRTY=1`, `sed -i s/a/b/ <harness>/harness/commit_gate.py`; allowed: `echo x > $TMPDIR/a`, `grep -r x app/`, `git commit -m "no-verify text"`, `sed -n 1p app/a.py`, `git status`) — one subtest per row | delete any one rule |
| `tests/test_guard.py::GuardTest::test_protected_and_unprotected_keys` | `[guard] protected = ["/mnt/mirror"]` blocks `echo x > /mnt/mirror/a`; `unprotected = ["scratch"]` allows `echo x > scratch/a` | ignore the keys |
| `tests/test_guard.py::GuardTest::test_project_refuse_rule_through_wrappers` | `[[guard.refuse]] argv=["docker","compose","up"]` blocks `sudo -E docker compose up -d` | match argv[0] only |
| `tests/test_guard.py::GuardTest::test_fails_open_on_bad_input` | invalid JSON on stdin → exit 1 (not 2) with "not blocking" | let the exception exit 2 |
| `tests/test_guard.py::GuardTest::test_crash_with_bypass_text_blocks` | a command that crashes the parser and contains `--no-verify` (or `HARNESS_FORCE_`) → exit 2 | fail open unconditionally |
| `tests/test_guard.py::GuardTest::test_non_bash_tool_ignored` | `tool_name: Edit` → exit 0 | judge every tool |
| DELETE `tests/test_cli.py::CliTest::test_old_python_guard_and_notify_exit_1_others_2` (moved to FloorTest, below) | under a version check forced to fail (env hook in the launcher for tests), `guard` / `notify` exit 1 and `check-commit` exits 2 | exit 2 for all |
| `tests/test_cli.py::CliTest::test_usage_exit_2` | unknown subcommand / missing args exit 2 | exit 1 |
| `tests/test_notify.py::NotifyTest::test_runs_command_with_message_in_env` | Notification JSON → command sees `HARNESS_MESSAGE` = `<repo>: <message>`; a `$(…)` in the message is not executed | interpolate into the command |
| `tests/test_notify.py::NotifyTest::test_no_command_and_failing_command_exit_0` | no command → 0; command exiting 1 → still 0 | propagate the exit |
| `tests/test_init.py::InitTest::test_fresh_project_gets_everything` | toml skeleton, hook symlink, skill symlink, settings hooks + ask + deny entries, `.git/harness/`, design dir and deferred list | skip any step |
| `tests/test_init.py::InitTest::test_installed_guard_command_exits_1_when_harness_missing` | the guard command init wrote, run with the harness path made unreadable, exits 1 | exit 2 / exec blindly |
| `tests/test_init.py::InitTest::test_second_run_changes_nothing` | a second init leaves every file byte-identical | append hooks again |
| `tests/test_init.py::InitTest::test_existing_settings_keys_preserved` | other settings keys and hooks survive | rewrite the file from scratch |
| `tests/test_init.py::InitTest::test_foreign_hook_and_hookspath_left_alone` | an existing foreign `commit-msg` → refused untouched; `core.hooksPath` set → instruction printed, nothing linked | overwrite |

Rows deleted against the first draft: `DELETE tests/test_paths.py::SurfaceHashTest::test_hash_changes_on_content_mode_and_deletion`
(asserted an internal; replaced by `test_chmod_or_delete_of_gated_file_voids_record`, arch A11);
`DELETE tests/test_suite.py::SuiteTest::test_lock_serialises_runs` (timestamps, flake-prone; replaced by
`test_second_run_waits_for_lock`, A11); `DELETE tests/test_commit_gate.py::SweepTest::*` (SWEEP deleted, H4);
`DELETE tests/test_commit_gate.py::ProofTest::test_member_docs_rows_are_read` (A5; replaced by
`test_only_this_docs_rows_bind`); the deploy MEMBERS-of-newer-records mutant the red team listed is moot (A4 deleted
the behaviour).

**Rows added by the code reviews (2026-12-18)** — each in a NEW file (the earlier files were proven whole, E1), each
proven red with `bin/harness red` before its fix (the last two against their mutants, then reverted):

| test id | behaviour | the mutation that must make it fail |
|---|---|---|
| `tests/test_review_commit.py::MergeTest::test_merge_staged_tree_must_equal_the_merge_result` | a clean merge passes on U1 + suite; a gated edit slipped into it is judged like any commit (HIGH-1) | trust MERGE_HEAD alone |
| `tests/test_review_commit.py::PassedTest::test_real_pass_writes_the_passed_record_dry_run_does_not` | a real pass writes `passed/<write-tree>`; a dry run does not (HIGH-2) | write in dry run / never |
| `tests/test_review_commit.py::FlagTest::test_assume_unchanged_or_skip_worktree_gated_file_refused` | a flagged gated file refuses the commit (HIGH-6; 2 subtests) | ignore `ls-files -v` |
| `tests/test_review_commit.py::HiddenTest::test_unclosed_comment_link_reference_and_short_fence_hide` | an unclosed HTML-comment opener, a `[//]: #` line, and a 4-tick fence "closed" by 3 ticks hide tokens (MED-2; 3 subtests) | the old stripper |
| `tests/test_review_commit.py::KeepRowTest::test_keep_row_case_must_exist_in_heads_file` | a KEEP row for a test not in HEAD's file refuses (MED-3) | accept new KEEP tests |
| `tests/test_review_commit.py::DuplicateTest::test_modified_doc_taking_another_id_refused` | a MODIFIED doc renamed to another doc's ID refuses (MED-6) | check added docs only |
| `tests/test_review_commit.py::CitationTest::test_review_must_cite_a_design_dir_file_naming_the_item` | citing a file outside the design dir refuses (LOW-5) | accept any index file |
| `tests/test_review_more.py::MoreTest::test_citation_under_design_dir_must_name_the_item` | citing a design-dir file of ANOTHER item refuses (LOW-5) | drop the ID check |
| `tests/test_review_deploy.py::ReviewDeployTest::test_commit_without_passed_record_refused` | a shipped commit with no passed record refuses; with one deploys (HIGH-2) | skip the check |
| `tests/test_review_deploy.py::ReviewDeployTest::test_merge_commit_judged_with_cc` | an ID-less evil merge refuses (HIGH-1) | `diff-tree` without `--cc` |
| `tests/test_review_deploy.py::ReviewDeployTest::test_assume_unchanged_gated_file_refused` | a flagged gated file refuses the deploy (HIGH-6) | ignore flags |
| `tests/test_review_deploy.py::ReviewDeployTest::test_dirty_after_the_command_marks_dirty` | a gated edit during the command marks the record DIRTY (MED-7) | check dirtiness once |
| `tests/test_review_guard.py::ReviewGuardTableTest::test_review_table` | every bypass the review measured is blocked; read-only look-alikes are allowed (HIGH-2/3/4, MED-1, LOW-9, G1, G2; subtests) | delete any one rule |
| `tests/test_review_guard.py::ReviewGuardTableTest::test_dot_glob_false_positive_names_the_real_reason` | `find … -name '*' -delete` is not called a secrets read (LOW-6) | match `*` against `.env` |
| `tests/test_review_guard.py::UnprotectedTest::test_unprotected_covering_the_repo_is_refused` | `unprotected` = `.` / `.git` / `harness.toml` is a config error; the guard keeps its built-in rules (MED-4) | honour the entry |
| `tests/test_review_more.py::MoreTest::test_cd_moves_the_cwd_for_later_segments` | a literal `cd` moves the cwd for later segments, both ways (HIGH-3) | ignore `cd` |
| `tests/test_review_misc.py::OverrideTest::test_overrides_are_ignored_inside_claude_code` | `CLAUDECODE` set → no override honoured, none logged (HIGH-4) | honour the variable |
| `tests/test_review_misc.py::InitTest::test_deny_rules_use_the_absolute_double_slash` | the harness deny rules read `Edit(//…)` (HIGH-5) | a single `/` |
| `tests/test_review_misc.py::InitTest::test_wrong_checkout_exits_1` | init in a linked worktree exits 1 (arch R1) | Usage (2) |
| `tests/test_review_misc.py::MigrateTest::test_migrate_runs_heads_commands_not_the_work_trees` | an uncommitted harness.toml edit does not change the apply command (MED-4) | read the work tree |
| `tests/test_review_misc.py::MigrateTest::test_apply_log_exists_while_the_command_runs` | the apply log exists before the command (MED-5 / C1) | write it after |
| `tests/test_review_misc.py::UnitTest::test_fill_replaces_placeholders_in_one_pass` | a value holding `{junit}` is not substituted again (LOW-1) | sequential replace |
| `tests/test_review_misc.py::UnitTest::test_dry_run_ok_reads_the_header_line_only` | a `sha256` in the command's output licenses nothing (LOW-2) | search every line |
| `tests/test_review_misc.py::UnitTest::test_jest_case_must_name_the_run_file` | a jest case of another file refuses (LOW-7) | no classname check |
| `tests/test_review_misc.py::FloorTest::test_old_python_guard_and_notify_exit_1_others_2` | (REFACTOR of test_cli's floor row, driven by a replaced `sys.version_info`) | exit 2 for all |
| `tests/test_review_misc.py::FloorTest::test_the_floor_env_knob_is_gone` | `HARNESS_TEST_PYTHON_FLOOR` changes nothing (LOW-8) | keep the knob |

Verdicts for existing tests changed by the review fold (REFACTOR — the invariant lives, the assertion named a now-
removed detail): `test_cli.py::CliTest::test_old_python_guard_and_notify_exit_1_others_2` DELETE (moved to FloorTest,
LOW-8); `test_guard.py::GuardTest::test_crash_with_bypass_text_blocks` (an unparsable command is now blocked, MED-1);
`test_commit_gate.py::MessageTest::test_merge_needs_suite_record` (a real clean merge, HIGH-1);
`test_commit_gate.py::ProofTest::test_keep_row_needs_keep_record_at_current_head` (the test exists at HEAD first,
MED-3); `test_init.py::InitTest::test_fresh_project_gets_everything` (`//`, HIGH-5). **These four files' earlier red
records no longer match their content, and a file of mostly-green rows cannot be re-proven red as a whole (Risk 2) —
owner ruling owed on how they are bound at commit.** `FloorTest::test_old_python…` was green before its change (a
moved row, not a new behaviour) and holds no FAILED line.

Red / keep proof records: L1 rows are proven red by pasting each red run into this section before code (the tool does
not exist yet); from L2 on, `harness red` in this repo (its own `harness.toml`, runner kind `unittest`). No KEEP rows:
nothing exists to survive. Verdicts for existing affected tests: none — the repo has no tests.

## 7. Files and impact

New (all under `/opt/coding-harness/`): `bin/harness`; `harness/{__init__,cli,config,proc,paths,refusal,records,
junit,unittest_junit,proofs,suite,designdoc,commit_gate,deploy,migrate,standards,guard,notify,init}.py`;
`hooks/commit-msg`; `harness.toml` (this repo's own: runner kind `unittest`, `ungated` default); `tests/support.py`,
`tests/test_*.py` as in §6; `tests/fixtures/sample_project/…`, `tests/fixtures/junit/*.xml`. Changed: `README.md`
(roadmap: `harness.config.yaml` → `harness.toml`; a "Gate scripts" usage section; adoption = `harness init`; the
§4.5 runner recipe table), `templates/design-doc.md` (§12 `Not run` bodies + "cite the report path"; §14 token
spellings), `docs/05-testing.md` and `docs/06-workflow.md` (name the commands; every staged test file in the item's
own §6; merge trains need two members), `skills/workflow/SKILL.md` (one line: the commands). No change to any
existing project.

**Build order (landmarks; each independently green with its targeted command; land N before N + 1):**

| # | landmark | targeted command | out of order breaks |
|---|---|---|---|
| L1 | capture the JUnit fixtures (each kind + load-error), adjust the "verify" rows of §4.5 to the captures; `config`, `paths`, `proc`, `refusal`, `records`, `junit`, `unittest_junit`, `standards`, `proofs` (red, keep), `cli` for those; sample project skeleton | `python3 -m unittest tests.test_config tests.test_paths tests.test_junit tests.test_standards tests.test_red tests.test_keep tests.test_cli` | everything after needs records and ids |
| L2 | this repo's `harness.toml`; from here the harness proves its own tests (`bin/harness red`) | `bin/harness red tests/test_suite.py` works | dogfooding |
| L3 | `designdoc`, `suite`, `commit_gate`, `hooks/commit-msg` | `python3 -m unittest tests.test_suite tests.test_commit_gate` | deploy reads gates + suite records |
| L4 | `deploy` | `python3 -m unittest tests.test_deploy` | migrate reads deploy records |
| L5 | `migrate` | `python3 -m unittest tests.test_migrate` | — |
| L6 | `guard` (port + table; tokenizer functions ≤25 lines or a `ponytail:` split plan) | `python3 -m unittest tests.test_guard` | init installs it |
| L7 | `notify` | `python3 -m unittest tests.test_notify` | init installs it |
| L8 | `init`; README / template / docs / skill as-built edits | `python3 -m unittest tests.test_init`, then the full `python3 -m unittest discover -s tests -t .` once | — |

As-built documents updated in the same diff as the code they describe: README, template, docs/05, docs/06, SKILL.md.

## 8. Success

No deploy exists for a tool repo; success is measured on the sample project and this repo: (1) the full test list
green, every row with its recorded red proof; (2) `harness init` into a fresh throwaway project, then one work item
walked through red → suite → commit → deploy → migrate with the fake commands, each refusal of §4.6 observed once;
(3) this repo's own commits from L3 on pass `harness check-commit`. Expected: zero manual steps beyond editing
`harness.toml`.

**As built (2026-12-18), against the list above:** also `.gitignore` (`__pycache__/`, this repo and the sample
project) — `gated_hash` covers untracked, non-ignored files, so the bytecode a suite run writes voided the suite's own
record; adopting projects must git-ignore their build caches (README, docs/05, docs/06 and the harness.toml skeleton
say so). `templates/harness.toml` — the skeleton `init` writes (a template beside the other two, rather than a
string constant in `init.py`). `tests/test_commit_gate_claims.py` — a row added after test_commit_gate.py was proven
lives in its own file (E1). `tests/fixtures/junit/` holds `pytest_rootdir.xml` and `unittest_junit.xml`; jest and
gotestsum reports are hand-written and marked VERIFY (neither runner on the build host).

**Review fold (2026-12-18):** `tests/test_review_{commit,deploy,guard,misc,more}.py` (new); `tests/support.py` —
`commit()` now also writes the passed-gate record the hook would (a commit "through the gate"), `commit_raw()` is a
`--no-verify` commit, the initial adoption commit is raw, `CLAUDECODE` is stripped from the child env, `run(cwd=)`.
New records: `passed/<tree>` (§4.3). New public owners: `records.{write_atomic, write_passed, has_passed,
begin_migration_log, end_migration_log}`, `paths.{relative, migration_dir, in_service, flagged}`,
`config.config_at`, `designdoc.item_doc`, `standards.{judged, STAGED}`, `refusal.{log_overrides}`, `proc.run(env=)`;
deleted: `deploy.head_config`, `init._write_atomic`, `records.migration_log`, bin/harness's floor env knob.
README + docs/06 gained the threat model; README the adoption notes (LOW-3, LOW-4) and jest's `--runTestsByPath`;
docs/05 the KEEP-in-HEAD rule and the helper-edit ceiling (MED-3).

## 9. Proportion

As built after the review fold: ~2,820 lines of Python in `harness/` + `bin/harness` (guard ~540 — a subset port of
the source's 865: the rules of §4.10 plus the review's cheap closures, no following of script files — the owner's
threat model, §14) and ~2,160 lines of tests; every function ≤ 25 lines, nesting ≤ 2
(checked by `harness standards` on itself). The template's §12 bodies stay EMPTY, with the "Not run." guidance in a
comment: §4.7 asked for visible `Not run` bodies, but the row `test_untouched_template_copy_claim_refused` expects
a template copy to read "missing or empty" — with `Not run` bodies every unreviewed doc equals the template and
reads "missing or empty" instead of "still reads Not run".

Ten subcommands is what the owner decided; each ports a mechanism the source measured as needed, and the review
added only closures of measured holes (gated set, `.git` protection, owner-only overrides, the deploy range). Not
ported: every domain refusal (calendar, EOD ledger, image lock, compose, candidates, doc preflight, per-test
fingerprint, archive rollbacks, BEGIN/COMMIT rewriting) — each is either the project's own command's job or §13.
Estimated ~2,100 lines of Python (guard ~580 of it) and ~1,700 lines of tests.

## 10. Stale sweep

N/A — a new tool in a documents-only repo; the one stale artifact it touches (README's `harness.config.yaml`) is
listed in §7 and fixed in the build diff.

## 11. Deferred items

Rows to add to `deferred-items.md` at approval (not added by this design pass, whose scope is this file):
- H-0002 — plugin packaging (row exists; blocked by H-0001).
- H-0003 — per-test fingerprint for Python test files (E2), only if file-granular binding is measured to bite.
- H-0004 — a standards check for JS/TS, only if the owner rules it (question 8).
- H-0005 — parallel runner suites (runners run one after another in v1).

## 12. Reviews
### Architecture pass (design) — by a non-author; report path; each candidate ADOPTED / FILED / RULED
Non-author pass using the deep-module vocabulary, 2026-12-18; report `design/reviews/H-0001-architecture.md`. Verdict:
split sound, JUnit seam real; gaps were unnamed owners, one gating hole, untested keys. Dispositions (orchestrator's):
- A1 two definitions of "gated" — ADOPTED: one `paths.gated()`, inverted to "everything except `ungated`" (with red
  team H3); row `test_tests_alone_then_code_needs_red_proof`.
- A2 records as the deep module — ADOPTED (§0, §4.3, §4.4, §4.12).
- A3 seven unowned shared facts — ADOPTED: §4.12 table; `gitio.py` extended and renamed `proc.py` (it now runs project
  commands too); message first ID moved to `designdoc.py`.
- A4 MEMBERS at deploy redundant — ADOPTED: deleted.
- A5 member docs' rows a partial guard — RULE-NEEDED → adopted as the proposed rule T1 (every staged test file in this
  doc's §6), owner question 2.
- A6 file-attribution cascade — ADOPTED: one named file per run; another `file` attribute refuses.
- A7 `[suite] quiet_hours`, `[keep] archive`, `require_header` — ADOPTED: deleted.
- A8 untested keys / overrides — ADOPTED: rows for `needs_suite`, guard `protected`/`unprotected`, `timeout_s`,
  FORCE_GATES / ORDER / deploy SUITE / QUIET, `standards` with no args, `--members` validation.
- A9 `unprotected` default leaks `logs` — ADOPTED: default `[]` (and `.git` removed, H1).
- A10 two migrate refusals — ADOPTED: rows for a failed dry run and a failed apply.
- A11 rows asserting internals — ADOPTED: two rows REFACTORed (§6 deleted-row list).
- A12 `notify` shallow — no change (owner decision 1). A13 `deferred_items` key — no change.
### Design red team — blind; report path; each finding's disposition
Blind red team, 2026-12-18; report `design/reviews/H-0001-redteam.md`; verdict **NEEDS-CHANGES**. All findings
ADOPTED into the design (orchestrator's dispositions; the owner's rulings where marked were given 2026-12-18, §14):
- H1 `.git` and the harness checkout writable — ADOPTED: both protected, init adds `permissions.deny`, guard rows.
- H2 agents can self-grant overrides — ADOPTED: guard refuses any `HARNESS_FORCE_` text (owner question 4).
- H3 opt-in gated surface fails open — ADOPTED: `ungated` model, `harness.toml` always gated (owner question 9).
- H4 SWEEP weakens tests unreviewed — ADOPTED: SWEEP deleted; T1 rule (owner question 2).
- H5 version check blocks every Bash call — ADOPTED: `guard` / `notify` exit 1 below 3.11; row.
- H6 deploy backstop false — ADOPTED: ID-less gated commits in range refuse; range from `harness.toml`'s add; unknown
  sha refuses; merges still need the suite; guard blocks `commit-tree` / `update-ref` / `replace` / `-c core.hooksPath`
  (owner question 5).
- M1 load error as red proof — ADOPTED: `case_defined` refusal + load-error fixtures.
- M2 id mapping breaks — ADOPTED: §4.5 per-runner table, `M` from `cwd` and repo top, equals-or-prefix, unittest_junit
  `sys.path` / `top_level_dir`, gotestsum file filter, nextest unsupported; captured fixtures per kind.
- M3 gates read the work tree — ADOPTED: index at commit, HEAD at deploy.
- M4 hidden tokens count — ADOPTED: one stripper (HTML comments, both fences, indented code); §12 must cite a report
  path in the index.
- M5 DEPLOYED/CLOSED exemption — ADOPTED: deleted.
- M6 deploy record — ADOPTED: DIRTY only when the refusal fired; HEAD read once before checks.
- L1 record key collision — ADOPTED: key = path NUL bytes. L2 crash bypass — ADOPTED: pattern block before failing
  open. L3 no timeout — ADOPTED: `runners.timeout_s` for red / keep / suite. L4 single-member train — ADOPTED: two-member
  minimum (owner question 3). L5 wrong citations — ADOPTED: §1 fixed (`:18-20`, `:64-65`, `:102-119`/`:105`,
  `:123-126`, `:131-140`). L6 suite quiet hours — ADOPTED: deleted. L7 keep hash from copied bytes — ADOPTED.
- Surviving mutants listed — each has a row now (keep HEAD once, DIRTY from the variable, pytest xunit2, hook fails
  closed, init guard command exits 1, the guard rows); "deploy reads MEMBERS of newer records" moot (behaviour deleted).
### Architecture pass (code)
Non-author pass, 2026-12-18; report `design/reviews/H-0001-architecture-code.md`. Dispositions (orchestrator's,
folded 2026-12-18):
- C1 migration log format / timing — FIXED: `records.begin_migration_log` (header written atomically before the
  command) + `end_migration_log`; migrate composes nothing (row `test_apply_log_exists_while_the_command_runs`).
- C2 notify bypassed proc — FIXED: `proc.run(env=)`, notify calls it.
- C3 quiet-hours timeout / override loop in callers — FIXED: `refusal.quiet_problem(command, top, run)` owns the
  60 s; `refusal.log_overrides`.
- C4 service of a path — FIXED: `paths.in_service`, `paths.migration_dir`. C5 — FIXED: `paths.relative`.
- C6 two standards file sets — FIXED: `standards.judged` + `STAGED` ("ACM"), read by check-commit.
- C7 one item → one doc twice — FIXED: `designdoc.item_doc`, read by check-commit and deploy (same message).
- C8 newline-split path lists — FIXED: `proc.z` in suite and standards. C9 — FIXED: `config.config_at`;
  `deploy.head_config` deleted. C10 — FIXED: `records.write_atomic` (mode kept), init's copy deleted. C11 — FIXED:
  init's defaults from `config.SCHEMA`. C12 — FIXED: `proofs._run_settled` (also closes the deleted-file traceback).
  C13 — FIXED: `deploy._worktree_paths`.
- G1 nesting cap — FIXED: past `MAX_DEPTH`, CRASH_BLOCK text blocks (table row). G2 — FIXED: restore / checkout of a
  gate file blocks (4 table rows). G3 — FIXED: one `_is_settings`.
- R1 — FIXED as ruled (exit 1 everywhere): init's wrong checkout is a refusal (row `test_wrong_checkout_exits_1`).
- F1 — FILED as H-0007 (no change).
### Code review — blind; report path; each finding FIXED or DISMISSED with a checkable reason
Blind code review, 2026-12-18; report `design/reviews/H-0001-code-review.md`; verdict NEEDS-CHANGES (6 HIGH, 7 MED,
9 LOW). Folded under the owner's threat model (§14, option 1). Each FIXED finding names its row (§6, "Rows added by
the code reviews"):
- HIGH-1 merges — FIXED: check-commit's merge path only for a CLEAN merge (staged tree = `git merge-tree
  --write-tree HEAD MERGE_HEAD`), else the full gates; deploy reads `diff-tree --cc`.
- HIGH-2 hook skips — FIXED: `passed/<tree>` on a real pass; deploy refuses a shipped commit without one (the
  adoption commit that added harness.toml is the exempt baseline); guard blocks `--no-v…`, `GIT_CONFIG_*`,
  `update-index`; chmod / chown judge every argument.
- HIGH-3 guard paths — FIXED (the cheap ones, as ruled): realpath, literal `cd`, `cp -t` / `--target-directory`,
  `tar -C`, `unzip -d`, `find -exec` / `-delete`, `eval`, protected paths in text piped into a stdin interpreter /
  shell. DISMISSED beyond that (`vim -es`, paths built at run time): the threat model's ceiling, stated in README,
  docs/06 and guard.py; H-0006.
- HIGH-4 quoted overrides — FIXED: `refusal.forced` ignores every override while `CLAUDECODE` is set; the guard also
  matches the unquoted words.
- HIGH-5 relative deny — FIXED: `Edit(//<harness>/**)`; checked against code.claude.com/docs/en/permissions
  (2026-12-18): "`//path` Absolute path from filesystem root … `/path` Path relative to the settings source".
- HIGH-6 assume-unchanged / skip-worktree — FIXED: `paths.flagged` refuses at check-commit and deploy.
- MED-1 parse error — FIXED: a shlex error blocks. MED-2 — FIXED (unclosed comment to EOF, link-reference lines,
  fence length). MED-3 — FIXED (KEEP case must be in HEAD's file); the helper-edit ceiling documented in docs/05
  (H-0003). MED-4 — FIXED: `unprotected` may not cover the top / `.git` / harness.toml; migrate reads HEAD's config.
  MED-5 — FIXED with C1. MED-6 — FIXED (all staged A/M docs). MED-7 — FIXED (dirtiness re-checked after the command).
- LOW-1 `fill` — FIXED (one `re.sub`). LOW-2 — FIXED (header line). LOW-3, LOW-4 — FIXED as README adoption notes.
  LOW-5 — FIXED (citation under the design dir, naming the ID). LOW-6 — FIXED (dot-globs only). LOW-7 — FIXED
  (classname check; README recipe `--runTestsByPath`). LOW-8 — FIXED (knob deleted; FloorTest replaces
  `sys.version_info`). LOW-9 — FIXED (the review table covers chmod, dd, curl, wget, formatters, ln, awk / perl
  in-place, find, substitutions, tee, truncate).
- Deferred-file note "a test file deleted mid-run raises FileNotFoundError" — FIXED by C12.
- A spot-check after the fold found two surviving mutants (the citation ID check; `cd` tracking) — FIXED with rows in
  `tests/test_review_more.py`, proven red against each mutant.

## 13. Simplicity

Deliberately NOT built, and when to add it:
- **No YAML, no JSON config** — `tomllib` is stdlib. Never.
- **No network, no daemon, no server, no database** — records are files under `.git/harness/`. Never.
- **No per-runner parsers** — JUnit only; a runner that cannot write JUnit gets a wrapper in the PROJECT; runners whose
  tests cannot be run per file are suite-only.
- **No per-test fingerprint** (E2) — H-0003 when a measured false bind / miss appears.
- **No sweep shortcut, no single-member train** — deleted by the review; a repaired test is a KEEP row of a work item.
- **No MEMBERS at deploy** — the commit range already holds every member's work.
- **No parallel suite runners** — H-0005 when a project's suite time makes it matter.
- **No JS/TS standards check** — H-0004 if ruled.
- **No built-in container, image, lock-file or calendar checks; no suite quiet hours** — the project's `command`,
  `[suite] inputs`, `runners.suite` and quiet-hours command own them.
- **No migration transaction handling, no rollback-archive path** — the project's dry-run / apply commands own the
  transaction; a rollback is a new migration file through the same runner.
- **No `[keep] archive` subset, no `require_header` toggle** — the whole tree and the header are always right.
- **No `next-id` subcommand** — the duplicate-ID refusal prints the next free ID; add one when filing is scripted.
- **No doc-format preflight** — the gates read the doc directly; a format lint is a project test.
- **No override for red / keep / suite void, none an agent can set** — a proof that can be forced proves nothing.
- **No plugin packaging** — H-0002.

## 14. Approval

DIFF RECONFIRMED 2026-12-18 — owner, verbatim: "H-0001 diff reconfirmed" (after both code reviews were folded; 143
tests OK; standards clean). The first code commit is the adoption baseline (no hook installed yet); `harness init`
then installs the gates on this repo.

Owner's decisions, recorded 2026-12-18 (as given in the brief for this design pass):
1. One stdlib-only Python 3.11+ program `harness` with subcommands `red`, `keep`, `suite`, `check-commit`
   (+ `--dry-run`), `deploy`, `migrate`, `standards`, `guard` (Claude Code PreToolUse guardrail), `notify` (a "waiting
   on you" hook), `init`; bash only for a thin git commit-msg hook calling `harness check-commit`.
2. Per-project config `harness.toml` read with tomllib (test commands + how each reports per-test outcomes,
   deploy-surface globs, deploy + migration commands, design-doc folder + deferred-items path, ID prefix, a
   quiet-hours COMMAND that exits non-zero when deploying is not OK, size limits). (The review replaces the
   deploy-surface globs with an `ungated` list + per-service `paths` — owner question 9.)
3. Install: the harness cloned once beside projects; `harness init` writes harness.toml, links the git hook and the
   Claude Code skill, adds the guard + notify hooks to the project's .claude/settings.json; proofs and suite records
   under the project's .git/harness/; plugin packaging later (H-0002).
4. Build order: standards + red/keep first, then suite + check-commit, then deploy, migrate, guard, notify; each tested
   red-first against a small sample project inside the harness repo (e.g. tests/fixtures/sample_project); no change to
   any existing project.

Owner rulings — §4.13 questions 1–9, ruled 2026-12-18, verbatim "as recommended" (all nine as recommended):
1. proofs per test file; 2. SWEEP deleted + every staged test file in the work item's own §6; 3. `--members` merge
train with a two-member minimum; 4. overrides only by the owner (agents blocked), each logged; 5. deploy checks every
commit since the service's last deploy (or since `harness.toml` was added), and a gated commit without an ID is
refused; 6. ship the unittest → JUnit helper; 7. per-project guard rules in `harness.toml`; 8. standards Python-only
for now; 9. gated = every tracked file except an `ungated` list.

design approved 2026-12-18 — owner, verbatim: "H-0001 design approved".

Threat model (owner, 2026-12-18, verbatim "per your recommendation on Harness security", after the blind code review
showed same-user shell bypasses): option 1 — the harness stops MISTAKES AND SHORTCUTS, not an agent determined to cheat;
every common and cheap bypass the reviews found is closed, above all: deploy refuses any commit without a passed-gate
record; the docs state the ceiling plainly ("not a security boundary against a hostile agent"). A real boundary (gate
state owned by a separate OS user or a server) is filed as H-0006.
