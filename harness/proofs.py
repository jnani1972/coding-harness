"""`harness red` and `harness keep` — when a red or KEEP proof record is written (design H-0001 §4.6).

red: run each named test file on the WORK TREE; the record is written only for a run that failed for the right
reason — the file unchanged across the run (its key taken before, compared after), a non-zero exit that is not a
timeout, a JUnit report junit.py accepts, and at least one FAILED case. A green run, a crash (no failed case) and a
load error are each refused by name: none of them is a red proof.

keep: prove each file green on HEAD's CODE. HEAD is read ONCE (the archive and the record agree even when a commit
lands mid-run); `git archive <head>` is unpacked into `mkdtemp(prefix="harness-keep-")` in the temp dir — outside
any dot-directory (vite refuses files under `**/.git/**`) — the named files' bytes are read ONCE from the work tree,
keyed from THOSE bytes and written over the copy (red team L7); each `[keep] links` path is symlinked in. One
`finally` removes the copy on every path, refusals included; copies older than a day left by a killed run are swept
first. A file whose content already holds a red proof is refused: a KEEP record would replace it.

Both hold the checkout's harness lock for the whole run and print the recorded ids (so the author copies ids into
§6 rather than guessing them). The runner's output is shown only when a run is refused.
"""
import io
import os
import shutil
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from . import junit, proc, records
from .config import RED_KINDS
from .paths import relative, runner_of
from .refusal import Refused, Usage

DAY_S = 86400


def _resolve(top, cfg, files):
    out = []
    for f in files:
        path, rel = Path(f).resolve(), relative(top, f)
        runner = runner_of(cfg, rel) if path.is_file() else None
        if runner is None or runner.kind not in RED_KINDS:
            raise Usage(f"{rel} is not a test file of any red-capable runner in harness.toml")
        out.append((rel, runner, path.read_bytes()))
    return out


def _run(base, rel, runner, report):
    cwd = Path(base) / runner.cwd
    command = proc.fill(runner.run, file=os.path.relpath(Path(base) / rel, cwd), junit=report,
                        harness=proc.HARNESS_ROOT)
    return proc.run(command, cwd, runner.timeout_s)


def _refuse(result, reason):
    sys.stderr.write(result.output)
    raise Refused(reason)


def _run_settled(base, rel, runner, key, report):
    result = _run(base, rel, runner, report)
    path = Path(base) / rel
    if not path.is_file() or records.red_key(rel, path.read_bytes()) != key:
        _refuse(result, f"{rel} changed during the run; no record")
    if result.timed_out:
        _refuse(result, f"{runner.name} timed out after {runner.timeout_s} s; no record")
    return result


def _red_one(top, head, rel, runner, data):
    key = records.red_key(rel, data)
    with tempfile.TemporaryDirectory(prefix="harness-junit-") as tmp:
        result = _run_settled(top, rel, runner, key, Path(tmp) / "report.xml")
        if result.code == 0:
            _refuse(result, "GREEN: a red proof needs a failing test; no record")
        outcomes = junit.read(Path(tmp) / "report.xml", runner.kind, rel, runner.cwd, data.decode())
    if not any(o.word == "FAILED" for o in outcomes):
        _refuse(result, f"{runner.name} exited {result.code} but the report holds no failed test "
                        "(a crash is not a red proof); no record")
    records.write_red(top, key, head, outcomes)
    _report("red", rel, key, outcomes)


def _report(verb, rel, key, outcomes):
    failed = sum(o.word == "FAILED" for o in outcomes)
    print(f"harness {verb}: {rel} — {failed} failed, {len(outcomes) - failed} passed — record {key[:12]}")
    for o in outcomes:
        print(f"  {o.word} {o.id}")


def red(top, cfg, files):
    """Prove each test file red on the work tree and write its red record."""
    named = _resolve(top, cfg, files)
    head = proc.git(top, "rev-parse", "HEAD")
    with records.lock(top):
        for rel, runner, data in named:
            _red_one(top, head, rel, runner, data)
    return 0


def _sweep_stale():
    for old in Path(tempfile.gettempdir()).glob("harness-keep-*"):
        if time.time() - old.stat().st_mtime > DAY_S:
            shutil.rmtree(old, ignore_errors=True)


def _copy(top, head, copy, named, links):
    archive = proc.git_bytes(top, "archive", "--format=tar", head)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(copy, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    for rel, _, data in named:
        (Path(copy) / rel).parent.mkdir(parents=True, exist_ok=True)
        (Path(copy) / rel).write_bytes(data)
    for link in links:
        (Path(copy) / link).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(Path(top) / link, Path(copy) / link)


def _keep_one(top, copy, head, named_file):
    rel, runner, data = named_file
    key = records.red_key(rel, data)
    with tempfile.TemporaryDirectory(prefix="harness-junit-") as tmp:
        result = _run_settled(copy, rel, runner, key, Path(tmp) / "report.xml")
        outcomes = () if result.code else junit.read(Path(tmp) / "report.xml", runner.kind, rel, runner.cwd,
                                                         data.decode())
    if result.code or any(o.word == "FAILED" for o in outcomes) or not outcomes:
        _refuse(result, f"a KEEP proof needs every test to pass on HEAD (exit {result.code}); no record")
    records.write_red(top, key, head, outcomes, keep=True)
    _report("keep", rel, key, outcomes)


def _refuse_over_red(top, named):
    for rel, _, data in named:
        if any(line.startswith("FAILED") for line in records.read_red(top, records.red_key(rel, data))):
            raise Refused(f"{rel} holds a red proof; a KEEP record would replace it")


def _keep_in_copy(top, cfg, named):
    head = proc.git(top, "rev-parse", "HEAD")
    _sweep_stale()
    copy = tempfile.mkdtemp(prefix="harness-keep-")
    try:
        _copy(top, head, copy, named, cfg.tables["keep"]["links"])
        for named_file in named:
            _keep_one(top, copy, head, named_file)
    finally:
        shutil.rmtree(copy, ignore_errors=True)


def keep(top, cfg, files):
    """Prove each test file green on HEAD's code (a survival test) and write its KEEP record."""
    named = _resolve(top, cfg, files)
    with records.lock(top):
        _refuse_over_red(top, named)
        _keep_in_copy(top, cfg, named)
    return 0
