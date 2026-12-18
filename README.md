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
| `skills/workflow/SKILL.md` | the Claude Code skill that loads the above |

## Adopting it in a project
1. Make the skill available to Claude Code (copy or symlink `skills/workflow` into the project's
   `.claude/skills/`; a plugin package comes with the scripts).
2. Create the project's deferred-items list from `templates/deferred-items.md` and a docs folder for design docs.
3. In the project's agent file: point at the skill, and keep only project-specific rules there (domain
   invariants, glossary, the fact-owners table, quiet hours).

## Roadmap
1. **Documents** — this release.
2. **Gate scripts** (`design/H-0001-gate-scripts.md`), driven by one per-project config file (`harness.toml`: test commands, deploy surface,
   deploy and migration commands, docs location, ID prefix, quiet hours, size limits):
   - red / keep proof records per test file (content-hashed);
   - the suite runner whose record is keyed to its inputs;
   - the commit gate (design doc, reviews, approval token, proofs, standards) with a **dry-run** mode;
   - the deploy guard (dirty tree, ungated work item, quiet hours);
   - the migration runner (dry run first, logged, ordered before / after deploy);
   - the standards checker (function length, nesting, header block, comments in bodies);
   - the tool guardrail (no shell writes into the repo, no unscoped stash, …);
   - a "waiting on you" notification hook.
3. **Plugin packaging** for one-command install.
