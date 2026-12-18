"""`harness suite [--members ID ID …]` — when the suite record is written; `current_record()` — the one reader of
"the current suite record" (design H-0001 §4.4, §4.6 `suite`).

Inputs, in order: `gated <paths.gated_hash>`, `migration <records.applied_head>`, then each `[suite] inputs`
command's stripped stdout as `input<n> <value>`. A failing input command refuses the suite, and at a gate makes
the record unfindable (`current_record` returns None — fail closed). The inputs are computed before the run and
again after it: any change voids the result (a test that edits a gated file, a migration applied mid-run), and no
record is written. A red runner (non-zero, or past `timeout_s`) deletes the record for these inputs. Runners run
one after another under the checkout's lock; each one's output goes to `suite/last-<runner>.log`.

MEMBERS (a merge train, G1): two or more distinct IDs, each resolving to exactly one design doc in the INDEX; a
plain re-run over the same inputs keeps the MEMBERS line of the record it replaces.
"""
import sys

from . import designdoc, proc, records
from .paths import gated_hash
from .refusal import Refused, Usage


def inputs(top, cfg):
    """Return the suite record's input lines for the current tree; Refused when an input command fails."""
    lines = [f"gated {gated_hash(top, cfg)}", f"migration {records.applied_head(top)}"]
    for n, command in enumerate(cfg.tables["suite"]["inputs"], 1):
        result = proc.run(command, top, 60)
        if result.code or result.timed_out:
            raise Refused(f'suite input "{command}" failed (exit {result.code})')
        lines.append(f"input{n} {result.output.strip()}")
    return lines


def current_record(top, cfg):
    """Return the path of the green suite record for the current inputs, or None (also when an input fails)."""
    try:
        path = records.suite_path(top, inputs(top, cfg))
    except Refused:
        return None
    return path if path.is_file() else None


def _members(top, cfg, given):
    ids = [designdoc.norm_id(i) for i in given]
    if given and len(set(ids)) < 2:
        raise Usage("--members needs two or more work items")
    docs = designdoc.index_docs(top, cfg.design_dir, proc.z(top, "ls-files")) if ids else {}
    for the_id in ids:
        if not designdoc.id_pattern(cfg.id_prefix).fullmatch(the_id):
            raise Usage(f"{the_id} is not a work-item ID ({cfg.id_prefix}NNNN)")
        if len(designdoc.resolve(cfg.id_prefix, docs, the_id)) != 1:
            raise Usage(f"{the_id} resolves to no design doc (or to two) in the index")
    return ids


def _red(path, runner, result, log):
    path.unlink(missing_ok=True)
    what = f"timed out after {runner.timeout_s} s" if result.timed_out else f"exit {result.code}"
    print(f"harness suite: RED — {runner.name} {what} (log: {log})", file=sys.stderr)
    return 1


def _first_red(top, cfg):
    for runner in cfg.runners:
        log = records.suite_log(top, runner.name)
        result = proc.run(runner.suite, top / runner.cwd, runner.timeout_s, log=log)
        if result.code or result.timed_out:
            return runner, result, log
    return None


def run(top, cfg, given):
    """Run every runner's suite; on green write the suite record for these inputs; return the exit code."""
    ids = _members(top, cfg, given or [])
    before = inputs(top, cfg)
    path, head = records.suite_path(top, before), proc.git(top, "rev-parse", "HEAD")
    with records.lock(top):
        red = _first_red(top, cfg)
        if red:
            return _red(path, *red)
        if inputs(top, cfg) != before:
            raise Refused("an input of the record changed during the run (gated files, migration head or a "
                          "[suite] input) — result void, no record written")
        records.write_suite(path, head, before, [r.name for r in cfg.runners], ids or records.members(path))
    print(f"harness suite: GREEN — record {path.name[:12]}")
    return 0
