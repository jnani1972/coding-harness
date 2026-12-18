# Principles

The rules every change is judged by. Each carries its reason; a rule you cannot explain is a rule you will bend.
The project's own domain rules (what the system must do) live in the project's agent file, not here — these are
*how* changes are written.

## 1. Extend, don't add
Change the code that already does the job before writing a new file, function, route, job, table, process or
setting. Anything new carries a written sentence: **why the existing one cannot be extended.**
*Why:* every new thing is one more place a reader must look and one more place a rule can diverge. Most "new"
code turns out to be a second copy of something a few files away.

## 2. One owner per fact — one producer, many consumers
Every value, rule, formula and name has exactly one owner. Every consumer reads it there; nobody recomputes it.
- A derived value is derived on read, not stored twice.
- Two writers of one value is a defect even when they agree today — they will not agree tomorrow.
- Keep a **fact-owners table** in the project's design document: fact → its one producer.
*Why:* duplicated *decisions* drift silently. Nothing errors; one path just keeps serving the old answer.

## 3. A new source means enumerating every consumer
When a change introduces a new source for a fact (a table, setting, accessor, renamed identity), grep the OLD
source's readers and repoint every one **in the same change**.
*Why:* a migration that adds a source and misses a consumer produces no error — only stale data.

## 4. Public at the second consumer
- A helper a second module needs — or one that already has a copy elsewhere — becomes **public in its owner
  module** (the module that owns the underlying fact). Every copy is deleted in the same change.
- A private helper repeating another module's job is a defect, like a second producer.
- A one-caller helper (split out only to meet the size budget) stays private: public is a promise.
- No new abstraction (interface, base class, registry, factory) without a **second real consumer**. Not a
  hypothetical one.

## 5. One function, one job — one module, one concern — one key, one job
- Name the job of every function you add or change. A function doing two things is two functions.
- Every module answers one question. New code that answers a different question belongs elsewhere.
- A setting names exactly one job. If two subsystems read it, split it — or name it at the level that owns both,
  and make **every** consumer update together on every live-edit path. Updating some is worse than none: it
  looks like it worked.

## 6. Settings, not numbers
Every policy value is a named setting, declared at birth as global or per-scope (e.g. per account / tenant), and
shown on a screen. Technical constants (timeouts, retry counts, protocol codes) stay in code, defined once by
their owner.

## 7. Compute where the data is
All computation on the server; the client displays. A client that recomputes a server value is a second producer.

## 8. Dumb code, loud invariants
Simple, boring code; fail loud and fail early; contracts at every boundary; observable state for anything that
runs unattended. Clever code is what someone decodes at 3 a.m.

## 9. Delete wins
When two fixes work, take the one that deletes code or removes a mechanism. Dead code is deleted on sight; dead
*data* gets a gravestone (archived, documented), never a silent drop.

## 10. Names carry level and lane
A name says what level it lives at (global / per-scope) and which lane it belongs to where both exist —
`global_X_enabled` / `scope_X_enabled`, never one name meaning two things by location. Words are defined once in
the project glossary. A **renamed key carries its stored value**: a bare rename silently re-defaults the switch.

## 11. Named practice, with its source
When a change applies a known practice (merge trains, the strangler fig, a numeric-tier rule), name it and cite
the source, so the next reader can check it rather than trust it.

## 12. Leave nothing behind
A work artifact whose content is committed or superseded goes in the same step: stashes, exported patches,
`.bak` / WIP copies, probes, scratch logs. Verify it is superseded, then delete it — never "it does no harm".

## 13. Rulings come from words
A decision that belongs to the owner (a policy, a deletion, an approval, a deploy) is taken only from the owner's
explicit words, recorded verbatim. A reviewer's or sub-agent's "GO" is evidence, not authority — verify its
load-bearing claim before acting on it.
