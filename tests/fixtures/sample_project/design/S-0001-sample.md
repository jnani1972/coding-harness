---
name: S-0001 — the sample project's work item, filled so every gate passes
description: The fixture the harness's own tests commit against.
status: APPROVED
parent: —
---

# S-0001 — the sample work item

## 6. Test list (red first)
| test id | behaviour | the mutation that must make it fail |
|---|---|---|
| `tests/test_calc.py::CalcTest::test_add` KEEP | add adds | subtract |

## 12. Reviews
### Architecture pass (design) — by a non-author; report path; each candidate ADOPTED / FILED / RULED
Done; report design/reviews/S-0001-review.md.
### Design red team — blind; report path; each finding's disposition
Done; report design/reviews/S-0001-review.md.
### Architecture pass (code)
Done; report design/reviews/S-0001-review.md.
### Code review — blind; report path; each finding FIXED or DISMISSED with a checkable reason
Done; report design/reviews/S-0001-review.md.

## 14. Approval
DIFF RECONFIRMED 2026-12-18
design approved 2026-12-18
