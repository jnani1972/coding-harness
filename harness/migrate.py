"""`harness migrate <file> --dry-run | --apply` — the one migration path (design H-0001 §4.6 `migrate`).

The file must sit under `[migrate] dir`, be committed, and equal HEAD (what is applied is what review saw). Its
order is `before-deploy` only when the FIRST line holding `ORDER:` reads `ORDER: before-deploy` (any comment prefix,
then whitespace or the end); anything else is after-deploy — a wrong "after" is refused loudly, a wrong "before"
would void a suite record silently, so only the exact token reads as before. An after-deploy file asks
deploy.pending() of every service: an --apply is refused while any reports a problem (HARNESS_FORCE_ORDER), a dry run
only prints it. An --apply also needs a dry-run log for the same sha256 that ENDED `DRY-RUN OK`, and passes quiet
hours (HARNESS_FORCE_QUIET).

harness.toml is read from HEAD, as deploy does (code review MED-4): the commands that run are the ones review saw,
not an uncommitted edit. Every refusal happens BEFORE the log exists: the applied head (a suite-record input) is
read from the apply logs, so a refused apply that left one would void the suite record. records owns the log: its
header is written atomically BEFORE the command runs (a killed apply still moves the head — MED-5, arch C1), then
the output and the result line are appended; any apply attempt, OK or not, moves the head.
"""
import hashlib
import re
import sys
from pathlib import Path

from . import config, deploy, proc, records
from .paths import migration_dir, relative
from .refusal import Refused, Usage, gate, log_overrides, quiet_problem

BEFORE = re.compile(r"ORDER: before-deploy(\s|$)")


def _order(text):
    line = next((ln for ln in text.splitlines() if "ORDER:" in ln), "")
    return "before-deploy" if BEFORE.search(line) else "after-deploy"


def _relative(top, cfg, file):
    folder = migration_dir(cfg)
    if not folder:
        raise Usage("[migrate] dir is not set in harness.toml — migrate is disabled")
    rel = relative(top, file)
    if not rel.startswith(folder):
        raise Usage(f"{rel} is not under the [migrate] dir {folder}")
    return rel


def _committed(top, rel):
    if not proc.succeeds(top, "ls-files", "--error-unmatch", "--", rel):
        raise Refused(f"{rel} is not committed")
    if not proc.succeeds(top, "diff", "--quiet", "HEAD", "--", rel):
        raise Refused(f"{rel} differs from HEAD — commit it first")


def _ordering(top, cfg, apply, honoured, words):
    found = [deploy.pending(top, cfg, s) for s in sorted(cfg.tables["deploy"]["services"])]
    problems, warnings = [p for p, _ in found if p], [w for _, w in found if w]
    for line in warnings + ([] if apply else problems):
        print(f"harness migrate: warning — {line}", file=sys.stderr)
    message = (f"deploy pending: {'; '.join(problems)} — this migration moves the applied head and voids the suite "
               "record; deploy first, then apply") if problems else None
    if apply:
        gate(message, "ORDER", honoured, words)
    elif message:
        print(f"harness migrate: warning — {message}", file=sys.stderr)


def _apply_checks(top, cfg, sha, honoured, words):
    if not records.dry_run_ok(top, sha):
        raise Refused(f"no successful dry run for sha256 {sha[:12]} — run --dry-run first")
    gate(quiet_problem(cfg.tables["quiet_hours"]["command"], top, proc.run), "QUIET", honoured, words)


def _run(top, cfg, rel, mode, log):
    key = "apply" if mode == "apply" else "dry_run"
    result = proc.run(proc.fill(cfg.tables["migrate"][key], file=rel), top, None)
    verdict = records.end_migration_log(log, mode, result.output, result.code)
    print(result.output, end="")
    print(f"harness migrate: {verdict} — log {log.name}", file=sys.stderr if result.code else sys.stdout)
    return 1 if result.code else 0


def migrate(top, file, apply):
    """Dry-run or apply one migration file through the project's command; return the exit code."""
    head = proc.git(top, "rev-parse", "HEAD")
    cfg = config.config_at(top, head)
    rel = _relative(top, cfg, file)
    _committed(top, rel)
    data = (Path(top) / rel).read_bytes()
    sha, order, honoured = hashlib.sha256(data).hexdigest(), _order(data.decode()), []
    mode, words = ("apply" if apply else "dry-run"), ["migrate", rel, "--apply" if apply else "--dry-run"]
    if order == "after-deploy":
        _ordering(top, cfg, apply, honoured, words)
    if apply:
        _apply_checks(top, cfg, sha, honoured, words)
    log_overrides(proc.harness_dir(top), head, words, honoured)
    log = records.begin_migration_log(top, rel, mode, head, sha, order, honoured)
    return _run(top, cfg, rel, mode, log)
