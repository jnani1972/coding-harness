# coding-harness

A project-agnostic harness for building software with AI coding agents (Claude Code first) under strict
engineering discipline: understand before touching, design before code, the smallest design that works, blind
review, tests proven red first, one suite, the owner's explicit approvals, and a verified deploy.

It holds the **how** of writing changes. Each project keeps its own **what** — domain rules, glossary,
fact-owners table — in its own agent file.

## Contents
| path | what |
|---|---|
| `docs/01-principles.md` | extend don't add; one owner per fact (one producer, many consumers); a new source enumerates every consumer; public at the second consumer; one function / module / key, one job; settings not numbers; delete wins; names carry level and lane; leave nothing behind; rulings come from words |
| `docs/02-before-you-touch-code.md` | the gate before the first edit: the path end to end, three reachability checks, live state not memory, writers then consumers, the reuse census, one concern, refactor first, rewrite over patching |
| `docs/03-design.md` | the Ponytail ladder, options, the architecture pass (deletion test, depth, locality), the blind design red team, approval, build order, the two-revision rule |
| `docs/04-coding-standards.md` | the complexity budget, header blocks, no comments in bodies, boundaries, configuration, caches, safe file writes, `ponytail:` markers |
| `docs/05-testing.md` | the test list, red-first proofs, KEEP tests, observable behaviour, mutation as proof, test verdicts on change, suite discipline, golden journeys |
| `docs/06-workflow.md` | the twelve stages with artifacts and stop conditions; modes; incidents; working with agents |
| `docs/07-review-briefs.md` | ready-to-send blind briefs: architecture pass, design red team, code review, standards checklist |
| `templates/design-doc.md` | the design-doc skeleton |
| `templates/deferred-items.md` | the one list of everything open |
| `templates/harness.toml` | the per-project config skeleton `harness init` writes |
| `bin/harness`, `harness/`, `hooks/commit-msg`, `tests/` | the gate scripts, their commit hook and their tests |
| `skills/workflow/SKILL.md` | the Claude Code skill that loads the above |

## Adopting it in a project
1. Clone this harness once beside your projects (Python 3.11+, standard library only). In the project's work-tree
   top run `<harness>/bin/harness init`: it writes `harness.toml` (edit every `TODO`), links the commit hook and the
   workflow skill, adds the guard and notify hooks and the permissions to `.claude/settings.json`, and creates
   `.git/harness/`, the design dir and the deferred-items list. It is idempotent and keeps what it does not own.
2. **Git-ignore build caches** (`__pycache__/`, `node_modules/`, `dist/` …): the suite record hashes every
   untracked, non-ignored gated file, so a cache the suite writes would void the suite's own record.
3. In the project's agent file: point at the skill, and keep only project-specific rules there (domain
   invariants, glossary, the fact-owners table, quiet hours).

## The gate scripts — `bin/harness <subcommand>`
| subcommand | what |
|---|---|
| `red <tests…>` / `keep <tests…>` | prove a test file red on the work tree / green on HEAD's code; record it |
| `suite [--members ID ID …]` | every runner's suite; a green record keyed by its inputs (a merge train with `--members`) |
| `check-commit <msgfile>` / `--dry-run -m MSG` | the commit gate (called by `hooks/commit-msg`, which fails closed) |
| `deploy <service>` | dirty tree, suite record, every commit since the last deploy through its gates, quiet hours, then the command |
| `migrate <file> --dry-run \| --apply` | committed, dry run first for the same content, ordered before / after deploy, logged |
| `standards [files…]` | function length, nesting, header block, comments in bodies (Python) |
| `guard` / `notify` | Claude Code hooks: block bypasses and shell writes into the repo / "waiting on you" |
| `init` | install into the current project |

**Threat model.** The gates stop MISTAKES AND SHORTCUTS — a skipped test, an unreviewed commit, a deploy of a dirty
tree, an agent reaching for `--no-verify`. They are **not a security boundary against a hostile agent running as the
same OS user**: such an agent can forge the records under `.git/harness/` with a path the guard does not follow
(a script file, a path built at run time). The cheap and common bypasses are closed, above all: `deploy` refuses
any commit without a passed-gate record (so a commit made past the hook never ships). A real boundary — gate state
owned by a separate OS user or a server — is H-0006 in `deferred-items.md`.

**Adoption notes.** The commit that adds `harness.toml` cannot pass `check-commit` (no gates exist yet, and an
unborn HEAD exits 2), so the owner makes it with `--no-verify`; `deploy` treats it as the baseline. `check-commit`
refuses in every linked `git worktree` (the hook is shared; records belong to the main checkout): commit from the
main checkout.

Exit codes: 0 pass, 1 refused, 2 usage or config error. Overrides (`HARNESS_FORCE_<NAME>=1`) are the owner's, typed in
their own terminal and logged; the guard blocks any agent command holding one. Records live under the project's
`.git/harness/` and are never committed.

Each test runner writes JUnit for ONE file (`{file}` → `{junit}`):
| kind | `run` command |
|---|---|
| `pytest` | `python -m pytest -q -p no:cacheprovider -o junit_family=xunit1 --junitxml={junit} {file}` |
| `unittest` | `python3 -I {harness}/harness/unittest_junit.py {junit} {file}` |
| `vitest` | `node_modules/.bin/vitest run --reporter=junit --outputFile.junit={junit} {file}` |
| `jest` | `jest --runTestsByPath {file}` (so the path is not a regex) with jest-junit, `JEST_JUNIT_OUTPUT_FILE={junit}`, `JEST_JUNIT_CLASSNAME="{filepath}"`, `JEST_JUNIT_TITLE="{classname} > {title}"`, `JEST_JUNIT_ANCESTOR_SEPARATOR=" > "`, `JEST_JUNIT_ADD_FILE_ATTRIBUTE=true` (shape not yet verified on a real run) |
| `gotestsum` | `gotestsum --junitfile {junit} -- ./<package of {file}>` (shape not yet verified on a real run) |
| other | suite only — no red / keep |

## Roadmap
1. **Documents**.
2. **Gate scripts** (`design/H-0001-gate-scripts.md`) — built (see above), driven by one per-project config file
   (`harness.toml`: test runners, the ungated paths, deploy services and migration commands, docs location, ID
   prefix, quiet hours, size limits):
   - red / keep proof records per test file (content-hashed);
   - the suite runner whose record is keyed to its inputs;
   - the commit gate (design doc, reviews, approval token, proofs, standards) with a **dry-run** mode;
   - the deploy guard (dirty tree, ungated work item, quiet hours);
   - the migration runner (dry run first, logged, ordered before / after deploy);
   - the standards checker (function length, nesting, header block, comments in bodies);
   - the tool guardrail (no shell writes into the repo, no unscoped stash, …);
   - a "waiting on you" notification hook.
3. **Plugin packaging** for one-command install.
