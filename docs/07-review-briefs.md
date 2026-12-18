# Review briefs — paste, fill the <angle> fields, send to a fresh agent

Every brief is **blind**: the artifact and the task only — never the author's conclusions, never a document that
quotes its own verdicts. It carries a named file list and the greps to run (no repo-wide exploration), a
timebox, and "at T-5 write `<state file>` (done / next / blockers)".

## Opening line of every brief
> What in this change is NEW that an existing file / function / route / job / table / key could have carried by
> extension?

## Architecture pass (design or code)
```
Using the deep-module vocabulary (module, interface, depth, seam, adapter, locality, leverage), review <design doc
or diff>. Files: <list>. Timebox <N> min. Read-only.
For each candidate: the deletion test, one owner per fact, locality, names. Mark each ADOPT / FILE / RULE-NEEDED
with its reason. Write the report to <path>; its first line names the pass.
```

## Design red team (blind)
```
Attack the design in <doc> (context, options, chosen design, test list, reuse census). Files: <list>.
Greps: <list>. Timebox <N> min. Read-only: no live writes, no restart.
1. Does the mechanism hold when TRACED in the code, or only as described?
2. Would each planned test pass on a WRONG implementation? Name one per test.
3. Every fact read or written: its producer. Any second producer, any copy?
4. Every NEW census row: could an existing one carry it by a small extension?
5. What can be deleted, or done more simply, with the same safety?
Each finding: severity, the quoted line, a concrete failure scenario, the SMALLEST fix.
Verdict: GO / GO-WITH-FIXES / NEEDS-CHANGES.
```

## Code review of the diff (blind)
```
Review `git diff <base>..` for <work item>. The spec you get: <the owner's words only>. Timebox <N> min.
Read-only: no live mutating calls, no restart, no full suite.
COVERAGE: every changed file REVIEWED or SKIPPED with a reason.
RESULT TRACE: for every changed function, what it returns / raises → every consumer, and whether each still
handles it.
Then: correctness; stale artifacts in the touched area (dead code, false comments, duplicated checks, unused
fields, stale tests); does every document still describe the code exactly; every moved rationale preserved in
the header; what can be deleted.
Each finding: the quoted line, a concrete failure scenario, the SMALLEST fix.
```

## Standards checklist (answer every item PASS / FAIL / N/A with evidence)
1. Extend, don't add — every new thing has its census justification.
2. The patterns of the file and its neighbours followed — name them.
3. Test-driven — every designed behaviour has its test, each red first (the recorded proof).
4. One producer, many consumers — every fact names its producer; none recomputed.
5. One function, one job — name each new or changed function's job.
6. Settings, not numbers — every policy value a named setting on its screen.
7. Names per the glossary (level + lane); a renamed key carries its stored value.
8. All computation on the server.
9. Every touched file: one header block; no comments inside bodies; rationale preserved.
10. Delete wins — the simpler alternative considered is named in the Simplicity section.
