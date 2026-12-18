# Design — the Ponytail ladder, the architecture pass, the blind red team

## 1. The Ponytail ladder — the smallest design that works
The **initial design of every work item is drafted by a Ponytail agent** — a fresh agent that loads the Ponytail
skill (deletion first, then this ladder) and still does the evidence work of `02-before-you-touch-code.md`. A draft
written any other way gets a Ponytail design pass before the owner is asked anything. Only then the architecture pass
and the blind red team.

Climb it *after* you understand the problem (see `02-before-you-touch-code.md`), never instead of it. Stop at the
first rung that holds:

1. **Does this need to exist at all?** A speculative need is skipped, in one written line (YAGNI).
2. **Is it already in the codebase?** A helper, type or pattern a few files away → reuse it.
3. **Does the standard library do it?** Use it.
4. **Does the platform do it?** A native element over a library, CSS over JS, a database constraint over app code.
5. **Does an installed dependency do it?** Use it. Never add a dependency for what a few lines can do.
6. **Can it be one line?** One line.
7. **Only then:** the minimum code that works.

Two rungs work → take the higher one. A bug fix is the **root-cause** fix: one guard in the shared function all
callers route through, not a guard in the caller the report happened to name.

Never simplified away: validation at trust boundaries, error handling that prevents data loss, security,
accessibility basics, anything the owner explicitly asked for.

Every design doc ends with a **Simplicity** section: what was deliberately *not* built, and when to add it.

## 2. The options
At least two real options, each with its cost and its failure mode, and a recommendation. "Do nothing" is often
one of them.

## 3. The architecture pass — on the design, by someone other than the author
Vocabulary: **module**, **interface**, **depth** (a lot of behaviour behind a small interface), **seam**,
**adapter**, **locality**, **leverage**.
- **Deletion test:** delete the module in your head. Does complexity *concentrate* (it was earning its place) or
  just *move* (it was shallow)?
- **One adapter is a hypothetical seam; two are a real one.** No abstraction for a single implementation.
- **Locality:** can a reader find the whole rule in one place?
- **One owner:** does any fact gain a second producer?
- Each candidate the pass raises is **ADOPTED** (into the design), **FILED** (its own work item) or **RULED**
  (the owner decides). None is left floating.
The pass is run by a non-author (a fresh agent, a colleague). A self-run pass does not open the gate.

## 4. The design red team — blind
A fresh reviewer gets **the artifact and the spec only** — never the author's conclusions, never a document that
already states the verdicts (a committed design doc quoting its own review defeats blindness).
They answer:
1. Does the mechanism hold when **traced in the code**, or only as described?
2. Would each planned test pass on a **wrong** implementation? Name one per test.
3. Every fact read or written: its producer. Any second producer, any copy?
4. Every **new** row in the reuse census: could an existing thing carry it by a small extension?
5. What can be deleted, or done more simply, with the same safety?
Each finding: severity, the quoted line, a concrete failure scenario, the smallest fix. Every NEEDS-CHANGES item
is fixed **in the design** before approval.

## 5. Approval
Questions for the owner are written in plain language, each with a recommendation; the answers are recorded
verbatim with the date. The design is approved by the owner's explicit words ("design approved"), recorded in the
doc. No build before it.

## 6. Build order
Before the first line of code, a build order: landmarks that are each independently green, the targeted test
command for each, and what breaks if they are done out of order. Land landmark N before starting N + 1, so a
partial tree is still usable.

## 7. The two-revision rule
If a guard needs a second patch, the mechanism is wrong. Re-ask the question; do not widen the guard.
