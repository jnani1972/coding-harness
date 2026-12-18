"""Every record's path, format, write and read, and the lock — the one grammar (design H-0001 §4.3, §4.4).

Red / KEEP record: `red/<key>`, key = sha256 of `<repo-relative path>` NUL `<file bytes>` (red team L1: two files
with equal bytes never share a record). The NAME is the key, so an edited test simply finds no record — nothing is
ever invalidated. Lines: `HEAD <40-hex>`, `KEEP` (KEEP records only), then `FAILED <id>` / `PASSED <id>`.
`proves(id)` accepts `FAILED <id>` or `FAILED <id>[…` (a parametrised case proves its un-parametrised row);
`keep_proves` needs `KEEP`, `HEAD <head>` and `PASSED <id>` likewise.

Writes go through `_write` (temp file in the same dir, then `os.replace`) so a crash never leaves half a record.
`lock()` is one fcntl lock per checkout serialising red / keep / suite; a busy lock prints
`waiting for the harness lock` once, then blocks (the kernel drops it when the holder dies, so a killed run never
wedges the next).

Suite record: `suite/<sha256 of the inputs block>` — named by what it describes (the gated tree's hash, the applied
migration head, each `[suite] inputs` output), so any input change simply finds no record. Body: `<UTC stamp> HEAD
<sha>`, `INPUTS <k=v …>`, one `<runner>: exit 0` per runner, then `MEMBERS <id> …` for a merge train.
`applied_head()` is the newest `migrations/*-apply.log` name whatever its result (a failed apply may have half
written, so any attempt moves the head — fail closed).

Passed-gate record (code review HIGH-2): `passed/<tree sha>`, written by a passing REAL check-commit for the tree
it judged (`git write-tree` of the index). deploy refuses a shipped commit whose tree has none — the one mechanism
that catches every way past the hook (--no-verify and its abbreviations, revert / cherry-pick, plumbing, aliases,
a hooksPath override). Keyed by tree, so a commit that recreates an already-passed tree is accepted.

`write_atomic` is the ONE atomic writer (arch C10): temp file in the same dir, the existing mode kept (0644 new),
`os.replace`; init uses it for settings.json too.

Deploy record: `deploy/last-<service>`, one line — the full HEAD sha read ONCE before the deploy's first check,
plus ` DIRTY` iff the dirty refusal fired and was overridden in that run. Migration log:
`migrations/<UTC stamp>-<file name>-<dry-run|apply>.log` (the stamp first, so names sort by time): header lines,
the command's output, then the result line `DRY-RUN OK` / `DRY-RUN FAILED exit N` / `APPLY OK` / `APPLY FAILED
exit N`. This module owns the whole format (arch C1): `begin_migration_log` writes the header atomically BEFORE the
command runs — a harness killed mid-apply still leaves the apply log, so the applied head moves (fail closed; code
review MED-5) — and `end_migration_log` appends. `dry_run_ok(sha)` needs a dry-run log whose HEADER line (the 4th)
is `sha256 <sha>` — not the command's own output (LOW-2) — and whose LAST line is `DRY-RUN OK`.
"""
import datetime
import contextlib
import fcntl
import hashlib
import os
import sys
import tempfile
from pathlib import Path

from .proc import harness_dir


def red_key(path, data):
    """Return the red / KEEP record key for repo-relative `path` holding bytes `data`."""
    return hashlib.sha256(path.encode() + b"\0" + data).hexdigest()


def write_atomic(path, text):
    """Write `text` to `path` atomically (temp file in the same dir, then os.replace), keeping its mode (new: 0644)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def write_red(top, key, head, outcomes, keep=False):
    """Write the red (or KEEP) record `key`: HEAD, KEEP when asked, one `<word> <id>` line per outcome."""
    lines = [f"HEAD {head}"] + (["KEEP"] if keep else []) + [f"{o.word} {o.id}" for o in outcomes]
    write_atomic(harness_dir(top) / "red" / key, "\n".join(lines) + "\n")


def write_passed(top, tree):
    """Record that the commit gate passed the tree `tree` (a real, non-dry run)."""
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    write_atomic(harness_dir(top) / "passed" / tree, f"PASSED {stamp}\n")


def has_passed(top, tree):
    """Return whether the commit gate passed the tree `tree`."""
    return (harness_dir(top) / "passed" / tree).is_file()


def read_red(top, key):
    """Return the lines of record `key`, or () when there is none."""
    path = harness_dir(top) / "red" / key
    return tuple(path.read_text().splitlines()) if path.is_file() else ()


def _has(lines, word, test_id):
    return any(line == f"{word} {test_id}" or line.startswith(f"{word} {test_id}[") for line in lines)


def proves(lines, test_id):
    """Return whether record `lines` prove `test_id` red."""
    return _has(lines, "FAILED", test_id)


def keep_proves(lines, test_id, head):
    """Return whether record `lines` are a KEEP proof of `test_id` at `head`."""
    return "KEEP" in lines and f"HEAD {head}" in lines and _has(lines, "PASSED", test_id)


def suite_path(top, inputs):
    """Return the suite record path for the input lines `inputs`."""
    return harness_dir(top) / "suite" / hashlib.sha256("\n".join(inputs).encode()).hexdigest()


def suite_log(top, runner):
    """Return the path of the last suite run's output for `runner`."""
    path = harness_dir(top) / "suite" / f"last-{runner}.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_suite(path, head, inputs, runners, members):
    """Write suite record `path`: stamp + HEAD, the inputs, each runner's exit line, MEMBERS when any."""
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    pairs = " ".join(line.replace(" ", "=", 1) for line in inputs)
    lines = [f"{stamp} HEAD {head}", f"INPUTS {pairs}"] + [f"{r}: exit 0" for r in runners]
    write_atomic(path, "\n".join(lines + ([f"MEMBERS {' '.join(members)}"] if members else [])) + "\n")


def members(path):
    """Return the MEMBERS ids of suite record `path` (none when it or the line is absent)."""
    lines = path.read_text().splitlines() if path and path.is_file() else []
    return tuple(next((ln.split()[1:] for ln in lines if ln.startswith("MEMBERS ")), ()))


def applied_head(top):
    """Return the newest migration apply log's name, or `none`."""
    logs = sorted((harness_dir(top) / "migrations").glob("*-apply.log"))
    return logs[-1].name if logs else "none"


def write_deploy(top, service, head, dirty):
    """Write the last-deploy record of `service`."""
    write_atomic(harness_dir(top) / "deploy" / f"last-{service}", head + (" DIRTY" if dirty else "") + "\n")


def last_deploy(top, service):
    """Return (sha, dirty) of `service`'s last deploy, or None."""
    path = harness_dir(top) / "deploy" / f"last-{service}"
    words = path.read_text().split() if path.is_file() else []
    return (words[0], words[1:] == ["DIRTY"]) if words else None


def begin_migration_log(top, rel, mode, head, sha, order, overrides):
    """Write a migration log's header atomically BEFORE the command runs; return its path."""
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = harness_dir(top) / "migrations" / f"{stamp}-{Path(rel).name}-{mode}.log"
    header = [f"mode {mode}", f"HEAD {head}", f"path {rel}", f"sha256 {sha}", f"order {order}"]
    write_atomic(path, "\n".join(header + ([f"overrides {' '.join(overrides)}"] if overrides else [])) + "\n")
    return path


def end_migration_log(path, mode, output, code):
    """Append the command's output and the result line to migration log `path`; return the result line."""
    verdict = f"{mode.upper()} OK" if code == 0 else f"{mode.upper()} FAILED exit {code}"
    with open(path, "a") as fh:
        fh.write(output + ("" if output.endswith("\n") or not output else "\n") + verdict + "\n")
    return verdict


def dry_run_ok(top, sha):
    """Return whether a dry-run log whose HEADER names sha256 `sha` ended `DRY-RUN OK`."""
    for log in (harness_dir(top) / "migrations").glob("*-dry-run.log"):
        lines = log.read_text().splitlines()
        if lines[3:4] == [f"sha256 {sha}"] and lines[-1:] == ["DRY-RUN OK"]:
            return True
    return False


@contextlib.contextmanager
def lock(top):
    """Hold the checkout's harness lock for the block."""
    path = harness_dir(top) / "lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("waiting for the harness lock", file=sys.stderr, flush=True)
            fcntl.flock(fh, fcntl.LOCK_EX)
        yield
