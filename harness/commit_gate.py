"""`harness check-commit <msgfile> | --dry-run [-m MSG]` — the commit verdict (design H-0001 §4.6 check-commit).

Everything is read from the INDEX — harness.toml, every design doc, every staged blob — never from the work tree
(red team M3: an untracked doc or an unstaged token never satisfies a gate). The message is cleaned first
(designdoc.clean_message: no verbose diff, no `#` lines).

Order: a CLEAN merge — MERGE_HEAD present and the staged tree equal to `git merge-tree --write-tree HEAD
MERGE_HEAD` — is judged on U1 and the suite record only (red team H6). Any other merge (conflicts resolved by hand,
or an edit slipped in) is judged like every commit (code review HIGH-1: a docs-only side branch merged with a gated
edit skipped every gate). Otherwise the doc checks run on EVERY commit, docs-only included — D1 a staged doc whose
ID the message does not name, D2 a staged (added or modified) doc whose ID another doc claims (with the next free ID;
MED-6), D3 a
status CHANGED to IMPLEMENTED / DEPLOYED / CLOSED while gate_problems or unresolved §6 ids remain (a template copy
fails G1: its review bodies equal the template's). A commit with no gated staged path stops there. A gated one
needs an ID with exactly one doc, then G1–G3 (designdoc.gate_problems), T1 every staged runner test file in THIS
doc's §6 (a DELETE row for a deletion — this replaced the source's SWEEP shortcut, red team H4), R1–R3 the proofs
of this doc's rows whose file is staged (E1 file-granular: a file is proven as a whole, so red and KEEP rows never
share one; a KEEP row's case must already be in HEAD's file — a new test is red first, MED-3), S1 standards on the
staged blobs (the file set is `standards.judged` with status A/C/M, the same as `harness standards`; arch C6), minus
valid `STANDARDS EXCEPTION` lines, and U1: gated files flagged assume-unchanged / skip-worktree refuse (HIGH-6);
unstaged gated changes refuse unless the current suite record's MEMBERS holds this ID; with none, the suite record
must exist.

A passing REAL run writes `passed/<git write-tree>` (records): deploy refuses a shipped commit whose tree has none,
which catches every commit made past this hook (code review HIGH-2).

INCIDENT: HARNESS_FORCE_INCIDENT=1 is honoured only under a §14 `INCIDENT YYYY-MM-DD:` line; it relaxes G, T1, R
and S1 — never U1 or the suite record, unless also HARNESS_FORCE_SUITE=1 and that line says `owner ordered`.
Honoured overrides and exceptions are logged only after a passing REAL run; `--dry-run` writes nothing.

Every problem is collected and printed together: `REJECTED — <doc>` then one indented line each.
"""
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import config, designdoc, proc, records, standards, suite
from .junit import case_defined
from .paths import flagged, gated, runner_of
from .refusal import forced, log_overrides

DONE = ("IMPLEMENTED", "DEPLOYED", "CLOSED")
EXCEPTION_OK = ("STUB", "DESIGN", "REVIEWED", "APPROVED")
EXCEPTION = re.compile(r"^STANDARDS EXCEPTION:\s*(\S+)\s*(?:→|->)\s*(\S+)\s*$")
INCIDENT = re.compile(r"^INCIDENT \d{4}-\d{2}-\d{2}:")
TRAILER = "Run the gates. The only override is the owner's HARNESS_FORCE_INCIDENT=1 under an INCIDENT line in §14."


@dataclass(frozen=True)
class Index:
    top: Path
    cfg: config.Config
    message: str
    staged: tuple
    files: frozenset
    docs: dict

    def blob(self, path):
        return proc.git_bytes(self.top, "show", f":{path}")


def load_index(top, message):
    """Return the Index: the staged harness.toml, staged (status, path) pairs, index paths and design docs."""
    files = frozenset(proc.z(top, "ls-files"))
    cfg = config.config_at(top, "")
    flat = proc.z(top, "diff", "--cached", "--name-status", "--no-renames")
    staged = tuple(zip(flat[0::2], flat[1::2]))
    return Index(top, cfg, message, staged, files, designdoc.index_docs(top, cfg.design_dir, files))


def _head_status(ix, path):
    # ponytail: a repo with no HEAD yet (its first commit) fails closed here as a git error (exit 2); add an unborn-HEAD branch if adoption on an empty repo needs it
    if path not in proc.z(ix.top, "ls-tree", "-r", "--name-only", "HEAD", "--", path):
        return None
    return designdoc.status(proc.git_bytes(ix.top, "show", f"HEAD:{path}").decode())


def _next_free(ix):
    prefix = ix.cfg.id_prefix
    nums = [re.match(r"\d+", i[len(prefix):]).group(0) for i in
            (designdoc.doc_id(prefix, t) for t in ix.docs.values()) if i]
    high = max(nums, key=int, default="0000")
    return f"{prefix}{int(high) + 1:0{len(high)}d}"


def _duplicate(ix, path):
    the_id = designdoc.doc_id(ix.cfg.id_prefix, ix.docs[path])
    claimants = designdoc.resolve(ix.cfg.id_prefix, ix.docs, the_id) if the_id else []
    if len(claimants) < 2:
        return []
    return [f"{the_id} is claimed by two design docs: {', '.join(claimants)} — one ID, one doc; "
            f"next free: {_next_free(ix)}"]


def _unresolved(ix, text):
    out = []
    for row in designdoc.rows(text):
        file = row.test_id.split("::")[0] if row.test_id and not row.delete else None
        if file and (file not in ix.files or not case_defined(row.test_id, ix.blob(file).decode())):
            out.append(f"§6 names {row.test_id}, which the index does not define")
    return out


def _claim(ix, path):
    text, now = ix.docs[path], designdoc.status(ix.docs[path])
    if now not in DONE or now == _head_status(ix, path):
        return []
    the_id = designdoc.doc_id(ix.cfg.id_prefix, text) or ""
    problems = designdoc.gate_problems(text, ix.files, ix.cfg.design_dir, the_id) + _unresolved(ix, text)
    return [f"{path} claims {now} while: {'; '.join(problems)}"] if problems else []


def _doc_problems(ix):
    prefix = ix.cfg.id_prefix
    staged = [(s, p) for s, p in ix.staged if p in ix.docs and s in "AM"]
    unnamed = {designdoc.doc_id(prefix, ix.docs[p]) for _, p in staged} - {None}
    unnamed -= set(designdoc.ids_in(prefix, ix.message))
    out = [f"staged design docs of work items the message does not name — add: {', '.join(sorted(unnamed))}"] \
        if unnamed else []
    out += list(dict.fromkeys(q for _, p in staged for q in _duplicate(ix, p)))
    return out + [q for _, p in staged for q in _claim(ix, p)]


def _listed(rows, path, deleted):
    if deleted:
        return any(r.delete and path in r.first for r in rows)
    return any(r.test_id and r.test_id.startswith(path + "::") for r in rows)


def _test_list_problems(ix, the_id, rows):
    files = [(s, p) for s, p in ix.staged if runner_of(ix.cfg, p)]
    return [f"staged test file {p} is not in {the_id}'s §6 test list — add its rows (a repaired test is a KEEP "
            "row; a deleted one a DELETE row)" for s, p in files if not _listed(rows, p, s == "D")]


def _head_text(ix, file):
    return proc.git_bytes(ix.top, "show", f"HEAD:{file}").decode() if proc.succeeds(
        ix.top, "cat-file", "-e", f"HEAD:{file}") else ""


def _keep_problems(ix, file, rows, head):
    at_head = _head_text(ix, file)
    lines = records.read_red(ix.top, records.red_key(file, ix.blob(file)))
    out = [f"{r.test_id} (KEEP) is not in HEAD's {file} — a new test is a red row"
           for r in rows if not case_defined(r.test_id, at_head)]
    return out or [f"{r.test_id} (KEEP) has no KEEP proof at the current HEAD — harness keep {file} (re-run it if "
                   "HEAD moved)" for r in rows if not records.keep_proves(lines, r.test_id, head)]


def _file_proofs(ix, file, rows, head):
    if len({r.keep for r in rows}) == 2:
        return [f"{file} mixes red and KEEP rows — a file is proven as a whole; put survival tests in their own file"]
    if rows[0].keep:
        return _keep_problems(ix, file, rows, head)
    lines = records.read_red(ix.top, records.red_key(file, ix.blob(file)))
    return [f"{r.test_id} has no red proof for its staged content — harness red {file}"
            for r in rows if not records.proves(lines, r.test_id)]


def _proof_problems(ix, rows):
    live = {p for s, p in ix.staged if s != "D"}
    tests = sorted(p for p in live if runner_of(ix.cfg, p))
    out = [f"§6 row names {f} without a test id — write `{f}::<case>` in its first cell (harness red prints the ids)"
           for r in rows if not r.delete and not r.test_id for f in tests if f in r.line]
    bound = defaultdict(list)
    for row in (r for r in rows if r.test_id and not r.delete and r.test_id.split("::")[0] in live):
        bound[row.test_id.split("::")[0]].append(row)
    head = proc.git(ix.top, "rev-parse", "HEAD")
    return out + [q for f, rs in sorted(bound.items()) for q in _file_proofs(ix, f, rs, head)]


def _exception(ix, the_id, line):
    match = EXCEPTION.match(line)
    if not match:
        return "cannot parse — write STANDARDS EXCEPTION: <path> → <ID>", None, None
    path, raw = match.groups()
    if designdoc.norm_id(raw) == the_id:
        return "points at this work item; an exception names ANOTHER item that owns the fix", path, raw
    found = designdoc.resolve(ix.cfg.id_prefix, ix.docs, designdoc.norm_id(raw))
    if len(found) != 1:
        return f"{raw} has no design doc in the index", path, raw
    text = ix.docs[found[0]]
    if not re.search(rf"(?<![\w./-]){re.escape(path)}(?![\w./-])", designdoc.frontmatter(text).get("name", "")):
        return f"{raw}'s name: does not name {path}", path, raw
    if designdoc.status(text) not in EXCEPTION_OK:
        return f"{raw} is {designdoc.status(text)}", path, raw
    return None, path, raw


def _exceptions(ix, the_id, text):
    excused, out = {}, []
    lines = [ln.strip() for ln in (designdoc.section(text, 14) or "").splitlines()]
    for line in (ln for ln in lines if ln.startswith("STANDARDS EXCEPTION")):
        reason, path, raw = _exception(ix, the_id, line)
        if reason:
            out.append(f"{line} — {reason}")
        else:
            excused[path] = raw
    return excused, out


def _standards_problems(ix, the_id, text):
    limits = ix.cfg.tables["standards"]
    files = [p for s, p in ix.staged if s in standards.STAGED and standards.judged(limits, p)]
    excused, out = _exceptions(ix, the_id, text)
    found = [q for p in files if p not in excused for q in standards.problems(p, ix.blob(p).decode(), limits)]
    if found:
        out.append(f"standards: {len(found)} problem(s) — first 10: " + "; ".join(found[:10]))
    return out, [f"STANDARDS EXCEPTION {p} → {excused[p]}" for p in files if p in excused]


def _work_problems(ix, the_id, text):
    rows = designdoc.rows(text)
    out = designdoc.gate_problems(text, ix.files, ix.cfg.design_dir, the_id) + _test_list_problems(ix, the_id, rows)
    std, logs = _standards_problems(ix, the_id, text)
    return out + _proof_problems(ix, rows) + std, logs


def _unstaged_gated(ix):
    names = proc.z(ix.top, "diff", "--name-only", "--no-renames") + proc.z(ix.top, "ls-files", "-o",
                                                                             "--exclude-standard")
    return sorted({p for p in names if gated(ix.cfg, p)})


def _tree_problems(ix, the_id, suite_forced):
    hidden = flagged(ix.top, ix.cfg)
    if hidden:
        return [f"gated files flagged assume-unchanged / skip-worktree: {', '.join(hidden[:3])} — git hides their "
                "changes from the gate; clear the flag (git update-index --no-assume-unchanged / --no-skip-worktree)"]
    unstaged = _unstaged_gated(ix)
    record = suite.current_record(ix.top, ix.cfg)
    if unstaged and the_id not in records.members(record):
        return [f"gated changes not staged: {', '.join(unstaged[:3])} — stage them, or run \"harness suite "
                f"--members {the_id or '<ID>'} <other IDs>\" over this train; if they are another session's work, "
                "wait for it — never stash work you did not write"]
    if record is None and not suite_forced:
        return ["no green suite record for this tree — run harness suite"]
    return []


def _incident_line(text):
    lines = (ln.strip() for ln in (designdoc.section(text, 14) or "").splitlines())
    return next((ln for ln in lines if INCIDENT.match(ln)), None)


def _item_problems(ix, the_id, doc):
    text = ix.docs[doc]
    incident = _incident_line(text) if forced("INCIDENT") else None
    problems, logs = ([], ["HARNESS_FORCE_INCIDENT"]) if incident else _work_problems(ix, the_id, text)
    suite_forced = bool(incident) and forced("SUITE") and "owner ordered" in incident
    return problems + _tree_problems(ix, the_id, suite_forced), logs + (["HARNESS_FORCE_SUITE"] if suite_forced else [])


def _gated_problems(ix):
    prefix, changed = ix.cfg.id_prefix, [p for _, p in ix.staged if gated(ix.cfg, p)]
    if not changed:
        return None, [], []
    the_id = designdoc.first_id(prefix, ix.message)
    if the_id is None:
        return None, [f"this commit changes gated files ({len(changed)}, e.g. {changed[0]}) but names no work "
                      f"item — put {prefix}NNNN in the subject"], []
    doc, problem = designdoc.item_doc(prefix, ix.docs, the_id, ix.cfg.design_dir)
    if problem:
        return None, [problem + " in the index"], []
    return (doc,) + _item_problems(ix, the_id, doc)


def _verdict(ix, doc, problems, logs, dry_run, words):
    if problems:
        name = Path(doc).name if doc else "(no design doc)"
        print(f"harness check-commit: REJECTED — {name}\n" + "".join(f"  {p}\n" for p in problems) + TRAILER,
              file=sys.stderr)
        return 1
    if dry_run:
        print("harness check-commit: would PASS")
        return 0
    head = proc.git(ix.top, "rev-parse", "HEAD")
    log_overrides(proc.harness_dir(ix.top), head, words, logs)
    records.write_passed(ix.top, proc.git(ix.top, "write-tree"))
    return 0


def _clean_merge(top):
    merge_head = Path(proc.git(top, "rev-parse", "--absolute-git-dir")) / "MERGE_HEAD"
    if not merge_head.exists():
        return False
    other = merge_head.read_text().split()[0]
    if not proc.succeeds(top, "merge-tree", "--write-tree", "HEAD", other):
        return False
    return proc.git(top, "merge-tree", "--write-tree", "HEAD", other).split()[0] == proc.git(top, "write-tree")


def check(top, message, dry_run, words):
    """Judge the staged commit with `message`; print every problem; return the exit code (0 pass, 1 refused)."""
    ix = load_index(top, message)
    if _clean_merge(top):
        return _verdict(ix, None, _tree_problems(ix, None, False), [], dry_run, words)
    doc, problems, logs = _gated_problems(ix)
    return _verdict(ix, doc, _doc_problems(ix) + problems, logs, dry_run, words)
