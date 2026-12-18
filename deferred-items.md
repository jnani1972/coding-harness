# Deferred items — the ONE list of everything open (this repo's own)

| ID | item | status | blocked by | design doc |
|---|---|---|---|---|
| H-0001 | The gate scripts: one stdlib-only Python program `harness` (red / keep proofs, suite record, commit gate + dry run, deploy guard, migration runner, standards check, tool guardrail, notify hook) driven by `harness.toml`; `harness init` installs it into a project | DESIGN — owner's four decisions recorded 2026-12-18 | — | `design/H-0001-gate-scripts.md` |
| H-0002 | Plugin packaging for one-command install | STUB — after H-0001 works | H-0001 | — |
| H-0003 | A per-test fingerprint, so a test file can hold both red and KEEP rows | STUB — only if per-file proofs bite | H-0001 | — |
| H-0004 | The standards check for JS / TS (today Python only) | STUB | H-0001 | — |
| H-0005 | Running several runners' suites in parallel | STUB | H-0001 | — |
