"""`harness deploy <service>` — the one deploy path; `pending()` — "what this service has not shipped yet"
(design H-0001 §4.6 `deploy`).

HEAD is read ONCE, first (red team M6): harness.toml (`config.config_at`) and every design doc come from that commit,
and that sha is the record — a commit landing mid-deploy (the deploy command's own, say) never shifts it. Checks, in
order, each overridable only by the owner (refusal.gate): dirty — a gated path differing from HEAD (`git status
-uall`) or a gated file flagged assume-unchanged / skip-worktree (git hides its changes; code review HIGH-6), the
record then marked ` DIRTY` only because THIS refusal fired; suite — the green record for these inputs, unless the
service says `needs_suite = false`; gates — every commit since the service's last deploy (no record: from the
commit that ADDED harness.toml) that ships with the service (`paths.in_service`; a merge judged by `diff-tree
--cc`, so an edit slipped into a merge is seen — HIGH-1) must (1) have a passed-gate record for its tree — the one
mechanism that catches every commit made past the hook: --no-verify, revert, cherry-pick, plumbing, aliases (HIGH-2);
the commit that added harness.toml is the adoption baseline and is exempt, since no gate existed to pass it — and
(2) name a work item whose one doc at HEAD (`designdoc.item_doc`) passes G1–G3 (no status exempts — red team M5;
an ID-less one refuses — H6); a record naming a sha this history lacks refuses (cannot judge what ships); quiet
hours. Then the service's command, in the repo top; only exit 0 writes the record, and the dirtiness is checked
AGAIN after it: a gated change made while the command ran marks the record DIRTY (MED-7). Honoured overrides are
logged before the command runs: they were used whatever the command then does.

`pending()` (read by migrate's ordering rule): a DIRTY or unknown last deploy, or gated changes since it — committed
or in the work tree — within the service's paths, minus runner test files and the migration dir, is a problem; a
service never deployed through the harness is only a warning (nothing to judge against).
"""
import sys

from . import config, designdoc, proc, records, suite
from .paths import flagged, gated, in_service, migration_dir, runner_of
from .refusal import Usage, gate, log_overrides, quiet_problem


def _service(cfg, name):
    services = cfg.tables["deploy"]["services"]
    if name not in services:
        raise Usage(f"unknown service {name!r} (harness.toml has: {', '.join(sorted(services)) or 'none'})")
    return services[name]


def _worktree_paths(top):
    return [e[3:] for e in proc.z(top, "status", "--porcelain", "-uall", "--no-renames")]


def _dirty(top, cfg):
    return sorted({p for p in _worktree_paths(top) if gated(cfg, p)}), flagged(top, cfg)


def _dirty_problem(dirty, hidden):
    parts = ([f"the gated tree does not match HEAD: {', '.join(dirty[:5])}"] if dirty else []) + (
        [f"gated files flagged assume-unchanged / skip-worktree: {', '.join(hidden[:5])}"] if hidden else [])
    return "; ".join(parts) or None


def _known(top, sha):
    return proc.succeeds(top, "cat-file", "-e", f"{sha}^{{commit}}")


def _is_ancestor(top, old, head):
    return proc.succeeds(top, "merge-base", "--is-ancestor", old, head)


def _commits(top, service, head):
    last = records.last_deploy(top, service)
    if last and not (_known(top, last[0]) and _is_ancestor(top, last[0], head)):
        return None, last[0]
    if last:
        return proc.lines(top, "rev-list", f"{last[0]}..{head}"), None
    added = proc.lines(top, "log", "--diff-filter=A", "--format=%H", head, "--", "harness.toml")
    parents = proc.git(top, "rev-list", "--parents", "-n", "1", added[-1]).split()[1:] if added else []
    return proc.lines(top, "rev-list", head, *[f"^{p}" for p in parents]), added[-1] if added else None


def _id_problems(top, cfg, sha, docs, files):
    message = proc.git(top, "log", "-1", "--format=%B", sha)
    the_id = designdoc.first_id(cfg.id_prefix, message)
    if the_id is None:
        return [f'{sha[:8]} "{message.splitlines()[0] if message else ""}" changes gated files but names no work item']
    doc, problem = designdoc.item_doc(cfg.id_prefix, docs, the_id, cfg.design_dir)
    if problem:
        return [problem]
    return [f"{the_id}: {p}" for p in designdoc.gate_problems(docs[doc], files, cfg.design_dir, the_id)]


def _commit_problems(top, cfg, service, sha, baseline, docs, files):
    changed = proc.z(top, "diff-tree", "--cc", "--no-commit-id", "--name-only", "-r", "--no-renames", "--root", sha)
    if not any(in_service(cfg, service, p) for p in changed):
        return []
    tree = proc.git(top, "rev-parse", f"{sha}^{{tree}}")
    unpassed = [] if sha == baseline or records.has_passed(top, tree) else [
        f"{sha[:8]} has no passed-gate record for its tree — it was committed past the commit hook"]
    return unpassed + _id_problems(top, cfg, sha, docs, files)


def gate_problems(top, cfg, service, head):
    """Return the gate problems of every commit `service` would ship at `head`."""
    commits, baseline = _commits(top, service, head)
    if commits is None:
        return [f"last deploy {baseline[:12]} is not in this history — cannot judge what ships"]
    files = frozenset(proc.z(top, "ls-tree", "-r", "--name-only", head))
    docs = designdoc.index_docs(top, cfg.design_dir, files, rev=head)
    found = [p for sha in commits for p in _commit_problems(top, cfg, service, sha, baseline, docs, files)]
    return list(dict.fromkeys(found))


def _deployable(top, cfg, service, since):
    names = proc.z(top, "diff", "--name-only", "--no-renames", since) + _worktree_paths(top)
    folder = migration_dir(cfg)
    return {n for n in names if in_service(cfg, service, n) and not runner_of(cfg, n)
            and not (folder and n.startswith(folder))}


def pending(top, cfg, service):
    """Return (problem, warning) for `service` — what a migration applied now would run ahead of."""
    last = records.last_deploy(top, service)
    if last is None:
        return None, f"{service}: never deployed through harness — not judged"
    if last[1]:
        return f"{service}: its last deploy was dirty — deploy it clean first", None
    if not _known(top, last[0]):
        return f"{service}: last deploy unknown", None
    changes = _deployable(top, cfg, service, last[0])
    return (f"{service}: {len(changes)} deployable change(s) since {last[0][:8]}", None) if changes else (None, None)


def _checks(top, cfg, service, head, honoured):
    words = ["deploy", service]
    fired = gate(_dirty_problem(*_dirty(top, cfg)), "DIRTY", honoured, words)
    if _service(cfg, service)["needs_suite"] and suite.current_record(top, cfg) is None:
        gate("no green suite record for this tree and these inputs — run harness suite", "SUITE", honoured, words)
    problems = gate_problems(top, cfg, service, head)
    gate("commits in this deploy have not passed their gates: " + "; ".join(problems) if problems else None,
         "GATES", honoured, words)
    gate(quiet_problem(cfg.tables["quiet_hours"]["command"], top, proc.run), "QUIET", honoured, words)
    return fired


def _changed_during(top, cfg, before):
    if _dirty(top, cfg) == before:
        return False
    print("harness deploy: warning — the gated tree changed during the deploy; the record is marked DIRTY",
          file=sys.stderr)
    return True


def deploy(top, service):
    """Run the deploy refusals, then the service's command; on exit 0 write the last-deploy record."""
    head = proc.git(top, "rev-parse", "HEAD")
    cfg = config.config_at(top, head)
    _service(cfg, service)
    honoured = []
    dirty = _checks(top, cfg, service, head, honoured)
    log_overrides(proc.harness_dir(top), head, ["deploy", service], honoured)
    before = _dirty(top, cfg)
    result = proc.run(_service(cfg, service)["command"], top, None)
    print(result.output, end="")
    if result.code:
        print(f"harness deploy: deploy FAILED — {service} command exit {result.code}", file=sys.stderr)
        return 1
    records.write_deploy(top, service, head, _changed_during(top, cfg, before) or dirty)
    print(f"harness deploy: deployed {service} at {head[:12]}" + (f" (overrides: {', '.join(honoured)})"
                                                                  if honoured else ""))
    return 0
