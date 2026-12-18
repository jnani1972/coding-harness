# Before you touch the code

A gate, not advice. No code — not even a "small fix" — until every item below has an answer written in the
design doc. Most expensive mistakes in a mature codebase are reasoning failures made before the first edit.

## 1. Understand the path, not the file
Read end to end: every file the change touches and the actual call flow — A → B → C → D. Not the file you were
pointed at; the path through it. **Never guess.**

## 2. Three reachability checks — all three, before writing the problem statement
1. **Does this code run?** Grep its callers; check wiring, feature flags, "disabled" comments. Code nothing calls
   cannot cause a live bug.
2. **Does anything consume its output?** A value nobody reads is not a defect in behaviour.
3. **Has the condition ever occurred?** Measure it (logs, rows, counts) — do not infer it from source structure.
*The failure this prevents:* reasoning from what the source looks like to a claim about what the system does.

## 3. Verify live state — never assert from memory
- Read live state through the system's own reads (its API, its database), read-only.
- A fresh process (`python -c`, a REPL, a script) shows **code defaults**, not the running system's state.
- Memory, notes and old documents describe the past. Check the current code and data before recommending.
- The **code is the truth**; docstrings and documents lag it.

## 4. Enumerate the writers, then the consumers
Before changing how a value is computed: grep every place that **writes** it. More than one writer, and they
disagree? The real defect is the missing single owner, not the call site you were pointed at. Then list every
**consumer** — each one moves with the change or is shown not to need to.

## 5. Reuse census
For every module / route / job / table / setting / process the change needs, one row:

| thing | reused / extended / new | why (for "new": why the existing one cannot be extended) | owner of each fact it reads or writes |
|---|---|---|---|

Also count near-duplicates of what you are about to write (same logical shape, 5+ lines). Three or more already?
Consolidate first, in its own change. Zero to two? Inline is fine — do not invent a helper for a second copy.

## 6. One concern check
Name the primary concern of each file you will change, and the concern of the new code. If they differ, the code
belongs elsewhere.

## 7. Refactor first
Scan the touched files for adjacent structural problems (a second producer, a cross-concern bolt-on, ≥3 copies,
dead code). If present, the refactor lands **first**, as its own work item. No new code on top of a broken
structure.

## 8. Rewrite is the default for a mostly-dead file
If a file holds both code that should go and the live flow, write a clean new file with only what the new flow
needs, repoint every consumer and delete the whole old file — in one change. The old file never survives in
reduced form.

## 9. Know the data shape and identity
Before writing code over data: what is one row, what identifies it, what can be null, what is the unit.

## 10. Write the design doc first
`templates/design-doc.md`. One work item = one design doc; never fold different issues together (duplicates
only). The doc exists before the first line of code.
