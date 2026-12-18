# Coding standards

Mechanical wherever possible: a rule a script checks is a rule that holds.

## Size and shape (the complexity budget)
- Functions **≤ 25 lines** (anything over 40 is split, not trimmed). Nesting **≤ 2**.
- One file, one concern. One function, one job.
- No new abstraction without a second real consumer (`01-principles.md` §4).

## Where the reasoning lives
- **One header block per file** says what the file does and **why** — all rationale lives there, beside the name of
  the function it explains.
- **No comments inside function or class bodies**, except lint markers (e.g. `# noqa`, `# type:`, `# pragma`,
  `# allowlist: <reason>`, `# ponytail: <ceiling and upgrade path>`).
- **Docstrings on public surfaces only:** one verb-led sentence, the non-obvious parameters, at most one gotcha.
  Private helpers get none.
- A rationale moved during a refactor is **preserved** in the header, never lost.

## Names
- Per the project glossary; level and lane in every name where both exist (`01-principles.md` §10).
- A rename is taken only at a touch that already justifies the edit — never smuggled into unrelated work.

## Errors and boundaries
- Fail loud, fail early. Never swallow an error silently; a "never raise" wrapper has exactly one owner.
- Contracts at boundaries: typed, immutable values across module seams — not raw dicts, booleans or `None`.
- Coerce external input (config, requests, third-party data) once, at the boundary.
- Numbers with units (money, percentages, time) have one type per layer and round **once**, where the value leaves
  the computation that produces it.

## Configuration
- One key, one job (`01-principles.md` §5). Live-editable ⇒ every consumer updates together, or the key splits.
- Boot-only keys say so and have no live-edit control.
- Never discard a reload call's status.

## Caches and module state
Every module-level cache documents its owner and its invalidation in the module header. Metadata about an object
lives on the object, not in a sibling dict.

## File writes by agents and programs
Agents change repo files only through the editor tools, never via shell redirection, `sed -i`, `tee` or ad-hoc
scripts. Programs write source files atomically through one helper, preserving permissions.

## Simplifications
A deliberate shortcut with a known ceiling carries an inline `ponytail:` marker naming the ceiling and the upgrade
path. They are harvested into a debt ledger, not forgotten.
