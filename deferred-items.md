# Deferred items — the ONE list of everything open (this repo's own)

| ID | item | status | blocked by | design doc |
|---|---|---|---|---|
| H-0001 | The gate scripts: one stdlib-only Python program `harness` (red / keep proofs, suite record, commit gate + dry run, deploy guard, migration runner, standards check, tool guardrail, notify hook) driven by `harness.toml`; `harness init` installs it into a project | DESIGN — owner's four decisions recorded 2026-12-18 | — | `design/H-0001-gate-scripts.md` |
| H-0002 | Plugin packaging for one-command install | STUB — after H-0001 works | H-0001 | — |
| H-0003 | A per-test fingerprint, so a test file can hold both red and KEEP rows | STUB — only if per-file proofs bite | H-0001 | — |
| H-0004 | The standards check for JS / TS (today Python only) | STUB | H-0001 | — |
| H-0005 | Running several runners' suites in parallel | STUB | H-0001 | — |
| H-0006 | A real security boundary: gate state (proof / suite / passed-gate records) owned and written by a separate OS user or a server-side check, so a same-user agent cannot forge it (owner's threat-model ruling, 2026-12-18) | STUB | H-0001 | — |
| H-0008 | `harness init` run on the harness's OWN repo adds the guard's protection of the harness checkout and the `Edit(//<harness>/**)` deny, which blocks developing the harness itself; init should detect that the project IS the harness checkout and install only the commit hook + records (found at adoption 2026-12-18; the repo runs with the hook only meanwhile) | STUB | H-0001 | — |
| H-0009 | The design-doc stripper treats an HTML-comment opener inside an inline code span (backticks) as a real unclosed comment and hides the rest of the doc — in rendered Markdown it is visible code; skip comment markers inside inline code (found by the gate's first real run on H-0001, 2026-12-18; the doc was reworded meanwhile) | STUB | H-0001 | — |
| H-0007 | `Config.tables` deeply immutable (today only the top level is) — code architecture pass F1 | STUB | H-0001 | — |
