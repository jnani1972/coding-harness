"""Reading a work item's design doc and a commit message — the doc conventions' one reader (design H-0001 §4.7).

templates/design-doc.md is their one DEFINITION; this module reads them:
- IDs: the project's prefix + 1–6 digits + an optional lowercase letter, matched case-insensitively and stored
  lower-case (`norm_id`). `first_id` reads the message after `clean_message` drops everything from a scissors line
  (`# --- >8 ---`, the verbose diff) and every `#` line — a `-v` diff once satisfied the source's ID check.
- A doc's ID is its frontmatter `name:`, which begins with the ID (then a space, `—` or `:`); the filename is never
  read (option C1: a slug citing another ID resolved wrongly in the source).
- `strip_hidden` is the ONE hidden-text stripper (red team M4), applied before any section or token is read: HTML
  comments (an unclosed `<!--` hides to the end, as CommonMark renders it), link-reference definitions such as
  `[//]: # (…)` (they never render), ``` and ~~~ fences (closed only by the same character at least as long — code
  review MED-2), and indented code blocks (≥ 4 spaces after a blank line, unless the last unindented line was a list
  item). What a reader of the rendered doc cannot see never satisfies a gate.
- `item_doc` is the one "work item → exactly one doc" rule (arch C7), read by check-commit and deploy. A review
  citation must name a file in the index under the design dir whose path holds the item's ID (code review LOW-5).
- Sections: `## <n>.`; a body runs to the next `## ` or `### ` heading; `### ` subsections likewise.
- §6 rows: the FIRST cell holds `` `<path>::<case>` `` and optionally `KEEP` after it; a first cell starting `DELETE`
  is a deleted / superseded test. The header row (the one above `|---|`) and separator rows are skipped.
- `gate_problems` = G1 (each of §12's four reviews present, not the template's body, not reading an owed word in
  its heading + first 3 non-blank lines, and citing a file the index holds), G2 (`design approved YYYY-MM-DD` in
  §14), G3 (`DIFF RECONFIRMED YYYY-MM-DD` on §14's first non-blank line). Docs come from the caller — the index
  at commit, HEAD at deploy — never the work tree.
"""
import functools
import re
from collections import namedtuple

from . import proc
from .proc import HARNESS_ROOT

REVIEWS = ("Architecture pass (design)", "Design red team", "Architecture pass (code)", "Code review")
OWED = re.compile(r"(?i)(?<![a-z])(not run|owed|tbd|todo|pending|not yet)(?![a-z])")
APPROVED = re.compile(r"(?i)design approved \d{4}-\d{2}-\d{2}")
RECONFIRMED = re.compile(r"DIFF RECONFIRMED \d{4}-\d{2}-\d{2}")
SCISSORS = re.compile(r"^# *-+ >8 -+")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
LINK_REF = re.compile(r"^ {0,3}\[[^\]]+\]:\s")
LIST_ITEM = re.compile(r"^\s*([-*+]|\d+[.)])\s")
ID_CELL = re.compile(r"`([^`|]+?::[^`|]+)`")
PATH_TOKEN = re.compile(r"[\w./-]+")
Row = namedtuple("Row", "first test_id keep delete line")


def id_pattern(prefix):
    """Return the compiled ID grammar for `prefix`."""
    return re.compile(rf"(?i)(?<![A-Za-z0-9]){re.escape(prefix)}\d{{1,6}}[a-z]?(?![A-Za-z0-9])")


def norm_id(text):
    return text.lower()


def clean_message(text):
    """Return the message without the scissors-and-below part and without `#` lines."""
    kept = []
    for line in text.splitlines():
        if SCISSORS.match(line):
            break
        kept.append(line)
    return "\n".join(line for line in kept if not line.startswith("#"))


def ids_in(prefix, message):
    """Return every work-item ID the cleaned `message` names, normalised, in order."""
    return [norm_id(m.group(0)) for m in id_pattern(prefix).finditer(clean_message(message))]


def first_id(prefix, message):
    """Return the first ID the cleaned `message` names, or None."""
    found = ids_in(prefix, message)
    return found[0] if found else None


def frontmatter(text):
    """Return the first `---` block's `key: value` pairs."""
    match = re.match(r"---\n(.*?)\n---", text, re.S)
    pairs = (line.split(":", 1) for line in (match.group(1).splitlines() if match else []) if ":" in line)
    return {k.strip(): v.strip() for k, v in pairs}


def doc_id(prefix, text):
    """Return the normalised ID that `text`'s frontmatter `name:` begins with, or None."""
    match = id_pattern(prefix).match(frontmatter(text).get("name", ""))
    return norm_id(match.group(0)) if match else None


def status(text):
    """Return the leading word of the frontmatter `status:`, upper-cased ('' when absent)."""
    words = frontmatter(text).get("status", "").split()
    return words[0].upper() if words else ""


def _drop_fences(lines):
    out, fence = [], None
    for line in lines:
        mark = FENCE.match(line)
        if fence is None and mark:
            fence = mark.group(1)
        elif fence is not None and mark and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence):
            fence = None
        elif fence is None:
            out.append(line)
    return out


def _drop_indented(lines):
    out, code, in_list, blank = [], False, False, True
    for line in lines:
        code = line.startswith("    ") and bool(line.strip()) and (code or blank) and not in_list
        if line.strip() and not line.startswith(" "):
            in_list = bool(LIST_ITEM.match(line))
        blank = not line.strip()
        if not code:
            out.append(line)
    return out


def strip_hidden(text):
    """Return `text` without HTML comments, fenced blocks and indented code blocks."""
    text = re.sub(r"<!--.*?(-->|\Z)", "", text, flags=re.S)
    lines = [ln for ln in text.splitlines() if not LINK_REF.match(ln)]
    return "\n".join(_drop_indented(_drop_fences(lines)))


def _bodies(text):
    found, heading, body = [], None, []
    for line in strip_hidden(text).splitlines():
        if line.startswith("## ") or line.startswith("### "):
            found.append((heading, "\n".join(body)))
            heading, body = line, []
        else:
            body.append(line)
    return found + [(heading, "\n".join(body))]


def section(text, number):
    """Return the visible body of `## <number>.` (to the next ##/### heading), or None."""
    return next((b for h, b in _bodies(text) if h and re.match(rf"## {number}\.", h)), None)


def subsection(text, title):
    """Return (heading, visible body) of the `### <title>…` subsection, or None."""
    return next(((h, b) for h, b in _bodies(text) if h and h.startswith(f"### {title}")), None)


def _is_separator(line):
    return re.fullmatch(r"\|[\s:|-]+\|?", line.strip()) is not None


def _row(line):
    first = line.strip().strip("|").split("|")[0].strip()
    test_id = ID_CELL.search(first)
    keep = re.search(r"`\s+KEEP\b", first) is not None
    return Row(first, test_id.group(1).strip() if test_id else None, keep, first.startswith("DELETE"), line)


def rows(text):
    """Return §6's table rows (header and separator rows skipped) as Row values."""
    lines = [ln for ln in (section(text, 6) or "").splitlines() if ln.startswith("|")]
    heads = {i - 1 for i, ln in enumerate(lines) if _is_separator(ln)}
    return [_row(ln) for i, ln in enumerate(lines) if i not in heads and not _is_separator(ln)]


@functools.lru_cache(maxsize=1)
def _template():
    return (HARNESS_ROOT / "templates" / "design-doc.md").read_text()


def _review_problems(text, name, reports):
    found = subsection(text, name)
    blank = (subsection(_template(), name) or (None, ""))[1].strip()
    if found is None or not found[1].strip() or found[1].strip() == blank:
        return [f"§12 {name} is missing or empty"]
    lines = [found[0]] + [ln for ln in found[1].splitlines() if ln.strip()][:3]
    if OWED.search("\n".join(lines)):
        return [f"§12 {name} still reads Not run"]
    if not any(tok.rstrip(".,;:)") in reports for tok in PATH_TOKEN.findall(found[1])):
        return [f"§12 {name} cites no review report in the repo — write its report path (a file under the design dir "
                "naming the work item)"]
    return []


def gate_problems(text, index_files, design_dir, the_id):
    """Return the G1–G3 problems of item `the_id`'s doc `text`; reviews must cite an `index_files` path under
    `design_dir` whose name holds the ID."""
    reports = {f for f in index_files if f.startswith(design_dir.rstrip("/") + "/") and the_id in f.lower()}
    out = [p for name in REVIEWS for p in _review_problems(text, name, reports)]
    approval = section(text, 14) or ""
    if not APPROVED.search(approval):
        out.append('§14 lacks "design approved <YYYY-MM-DD>"')
    first = next((ln for ln in approval.splitlines() if ln.strip()), "")
    if not RECONFIRMED.search(first):
        out.append("§14's first line lacks \"DIFF RECONFIRMED <YYYY-MM-DD>\" — the owner re-confirms the DIFF, "
                   "not only the design")
    return out


def index_docs(top, design_dir, files, rev=""):
    """Return {path: text} of the design docs (`*.md` under `design_dir`) among `files`, from the index or `rev`."""
    names = [f for f in files if f.startswith(design_dir.rstrip("/") + "/") and f.endswith(".md")]
    return {f: proc.git_bytes(top, "show", f"{rev}:{f}").decode() for f in names}


def resolve(prefix, docs, the_id):
    """Return the paths among `docs` (path → text) whose frontmatter names `the_id`."""
    return sorted(p for p, text in docs.items() if doc_id(prefix, text) == the_id)


def item_doc(prefix, docs, the_id, design_dir):
    """Return (the one doc path of `the_id`, None) or (None, the problem) — one item, exactly one doc."""
    found = resolve(prefix, docs, the_id)
    if len(found) == 1:
        return found[0], None
    where = f"two: {', '.join(found)}" if found else f"no design doc under {design_dir}"
    return None, f"{the_id} resolves to {where}"
