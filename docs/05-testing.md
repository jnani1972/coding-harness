# Testing — the design is its test list

## Test-driven, proven
- The design doc's **test list** has one row per designed behaviour: `| test id | behaviour | the mutation that
  must make it fail |`.
- Every test is written and run **red first**, against the code before the change, and the run is **recorded**
  (the harness keeps a record per test file, keyed by the file's content hash). A test edited afterwards has a new
  hash and needs a new proof.
- Red means a specific assertion failing for the designed reason — not an import error or a collection crash.
  Import the not-yet-written names **inside** the test body.
- A test that must hold before *and* after the change (a survival test) is marked **KEEP** and proven **green on
  the old code**. Never mix red rows and KEEP rows in a file the runner proves as a whole.
- The commands: `harness red <file>` (prints the ids it recorded — copy them into the test list as
  `` `<path>::<case>` ``), `harness keep <file>` (runs it in a copy of HEAD). A proof is per FILE: commit a work
  item's tests in one commit; a row added to an already-proven file goes in a file of its own.
- Every test file a commit stages must appear in **that work item's own** test list: a repaired test as a KEEP
  row, a deleted one as a DELETE row. Fixing someone else's test is a small work item of its own.
- A KEEP row's test must already exist in HEAD's file: a new test is a red row, never KEEP.
- A proof is keyed on the test FILE's bytes only: editing a helper it imports (`conftest.py`, `tests/support.py`)
  after the proof leaves the proof standing. Prove again after touching shared test helpers; the harness cannot see
  it (H-0003 is the per-test fingerprint that would).
- A KEEP run that reads the live tree (an absolute path in a test) is not green-on-HEAD; the harness cannot see it.
- Build caches are git-ignored, or the suite voids its own record (see `06-workflow.md`, the commands).

## Assert observable behaviour
- Call the real entry point and observe what the system **does**. Never assert what the source **says**
  (grepping source text) or the contents of an internal list something else is free to ignore.
- Never compute the expected value with the code under test — both sides move together.
- Never patch a function, call it yourself and assert on your own argument.
- A fixture that patches only half a path can make every test pass on an empty environment. Check each test
  fails with the defect restored.
- For derived state (a hash, a summary): mutate before the derivation, assert on the derived value, and ship a
  change / revert pair.
- Routes: assert the endpoint is bound to its handler **and** its auth dependency survives, plus one HTTP-level
  test for every write.

## Mutation is the proof
A surviving mutant on a critical path is a bug in the **test**. It is not proof that the code is redundant —
strengthen the test to pin the designed property; remove designed code only with the owner's ruling.

## When behaviour changes
Every affected test gets a verdict in the **same change**: KEEP / REFACTOR (the invariant lives, the assertion is
written against a dead detail) / DELETE (behaviour gone or subsumed) / DELETE (skipped or flaky).
When a test goes red for a change you believe is correct, ask whether it is pinned to dead code or an internal
detail before you repair it.

## The suite
- Targeted test files while working. The **full suite** runs once when the build is complete and once before
  deploy — never as a debugging loop.
- Its record stays valid only while its inputs are unchanged (the deploy surface, the runtime image, the schema
  head, the date if the project has date-dependent behaviour).
- **No red left behind:** the suite is green before a commit, including failures that pre-date the change. A
  pre-existing red is fixed in the same push (its own commit, saying what it swept) or ruled on by the owner.
- A progress meter counts something monotonic (a sequence index), never retained artifacts that get cleaned up.

## End-to-end
A few **golden journeys** walk the critical user flows end to end. UI copy, wiring glue and constants are not
unit-tested.
