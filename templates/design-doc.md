---
name: <ID> — one line, the DEFECT or the NEED, not the fix
description: What is wrong or wanted, the measured evidence, and the fix — written so someone who reads nothing
  else knows whether it matters to them.
status: STUB | DESIGN | REVIEWED | APPROVED | IMPLEMENTED | DEPLOYED | CLOSED | OBSOLETE
parent: <ID> or —
---

# <ID> — <title>

<!-- A section that does not apply stays as a VISIBLE heading with one sentence saying why. Never delete one. -->

## 0. Reuse census
| thing | reused / extended / new | why (new: why the existing one cannot be extended) | owner of each fact |
|---|---|---|---|

## 1. Context — verified
The path end to end, quoting code verbatim with `file:line`. The three reachability checks (does it run, does
anything consume it, has the condition occurred — measured). Live state as measured, read-only, with the time.

## 2. Problem

## 3. Options (≥ 2)
Each: what it is, its cost, its failure mode. A recommendation.

## 4. Chosen design
Exact names, signatures, keys (level, type, default, bounds, screen label), data flow, the owner of every fact.
Questions for the owner, each in plain language with a recommendation.

## 5. Risks

## 6. Test list (red first)
| test id | behaviour | the mutation that must make it fail |
|---|---|---|
Red / keep proof records: <ids>. Verdicts for existing affected tests: KEEP / REFACTOR / DELETE.

## 7. Files and impact
Every file, function and caller touched. Build order (landmarks). As-built documents to update in the same diff.

## 8. Success
What is measured live after deploy, and the expected values.

## 9. Proportion
Why this much and no more.

## 10. Stale sweep
Every stale artifact the change touches (dead code, false docs, stale tests, wrong names) — the grep and its count.

## 11. Deferred items
Each "later" item with its tracking row in the deferred-items list. Empty is fine; untracked is not.

## 12. Reviews
### Architecture pass (design) — by a non-author; report path; each candidate ADOPTED / FILED / RULED
### Design red team — blind; report path; each finding's disposition
### Architecture pass (code)
### Code review — blind; report path; each finding FIXED or DISMISSED with a checkable reason

## 13. Simplicity
What was deliberately NOT built, and when to add it.

## 14. Approval
The owner's rulings, verbatim, dated. "design approved <date>". Later: "DIFF RECONFIRMED <date>" as the first line.
