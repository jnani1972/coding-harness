---
name: workflow
description: The ONE ordered workflow for every code change — principles, the before-you-touch-code gate, Ponytail design, blind reviews, red-first tests, one suite, the owner's approvals, deploy and record. Use before starting, resuming or advancing any work item, and whenever a change to code, data or deploy is asked for.
---

# workflow — the coding harness

Read, in order, before planning or writing any code (paths relative to the harness root):
1. `docs/01-principles.md` — how every change is judged.
2. `docs/02-before-you-touch-code.md` — the gate before the first edit.
3. `docs/03-design.md` — the Ponytail ladder, the architecture pass, the blind red team, approval.
4. `docs/04-coding-standards.md` and `docs/05-testing.md` — what the code and its tests must look like.
5. `docs/06-workflow.md` — the stages, their artifacts and stop conditions; incidents; working with agents.
6. `docs/07-review-briefs.md` — the briefs to send to reviewers.

Then the project's own agent file (its domain rules, its glossary, its fact-owners table, its config).

Hard rules, always:
- No code before the design is approved in the owner's words; no test after its code.
- One work item = one design doc (`templates/design-doc.md`); every "later" goes in the deferred-items list.
- Reviews are blind and run by a non-author; their findings are evidence, not authority.
- No live mutating call from a diagnostic or a review; deploys and migrations only through their one command.
- Leave nothing behind.
- The gates are commands: `harness red|keep <tests>`, `harness suite`, `harness check-commit --dry-run -m MSG`,
  `harness migrate <file> --dry-run|--apply`, `harness deploy <service>` (`docs/06-workflow.md`, the commands).
