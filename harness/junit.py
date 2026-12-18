"""A runner's JUnit XML report → per-test outcomes, or a refusal (design H-0001 §4.5, option A1).

One format for every runner; the CASE part of an id is mapped per runner kind (`_case`), the file part is always
the ONE file the run named (arch A6 — red and keep run one file per invocation). An id is
`<repo-relative test file>::<case>`. Shapes pinned by tests/fixtures/junit/ (pytest and vitest CAPTURED on the
build host; jest and gotestsum hand-written from their documented shapes and marked VERIFY there):
- pytest / unittest: classname is the file's dotted module path `M` (tried relative to the runner cwd AND to the
  repo top — pytest dots from its rootdir, which may be either); classname == M → `name`; classname starting
  `M.` → the rest's dot-parts joined by `::`, then `::name` (`TestC::test_y[1]`). A `file` attribute, when
  present, must name the run's file (relative to the top or the cwd — pytest writes it from its rootdir).
- vitest: classname is the file relative to the cwd; the case is `name` (titles joined by ` > `).
- jest (jest-junit under the stated env, run with `--runTestsByPath` so `{file}` is not a regex): classname is the
  file relative to the cwd, checked as for vitest (code review LOW-7); the case is `name`, a leading ` > ` stripped.
- gotestsum: a run reports the whole PACKAGE; a case whose top-level `TestX` is not a `func TestX` in the named
  file is dropped (the package's other files are not this file's proof).

Refusals (no record for the run): no report / not XML; any `<error>` or a suite counting errors (a collection or
load error is not a proof); zero cases; a duplicate id; a newline in an id; and a FAILED case `case_defined` cannot
find in the file's text — vitest (captured) and jest report a load failure as a `<failure>` (red team M1).

`case_defined` drops a `/sub` suffix only from a Go-shaped segment (`TestX/sub`): applied to every kind, it would
cut vitest's load-error case `src/load.test.js` to `src`, a word most test files contain — the refusal would leak.
"""
import os
import re
import xml.etree.ElementTree as ET
from collections import namedtuple

from .refusal import Refused

Outcome = namedtuple("Outcome", "id word")
GO_SUB = re.compile(r"^(Test\w*)/")


def case_defined(test_id, text):
    """Return whether `test_id`'s last name segment appears in the test file's `text`."""
    # ponytail: a substring match of the last title segment; a generated title (vitest it.each "%s") is refused, fail closed; per-runner title templates if that bites
    seg = test_id.rsplit("::", 1)[-1].rsplit(" > ", 1)[-1]
    seg = re.sub(r"\[.*\]$", "", seg)
    go = GO_SUB.match(seg)
    return (go.group(1) if go else seg) in text


def _root(report):
    if not os.path.isfile(report):
        raise Refused(f"no JUnit report at {report} — does the runner's run command write it?")
    try:
        return ET.parse(report).getroot()
    except ET.ParseError as exc:
        raise Refused(f"the JUnit report at {report} is not XML ({exc}); no record") from exc


def _dotted(path):
    return os.path.normpath(path)[:-len(os.path.splitext(path)[1]) or None].replace(os.sep, ".")


def _py_case(case, file, cwd):
    classname, name = case.get("classname", ""), case.get("name", "")
    for module in {_dotted(os.path.relpath(file, cwd)), _dotted(file)}:
        if classname == module:
            return name
        if classname.startswith(module + "."):
            return "::".join(classname[len(module) + 1:].split(".") + [name])
    raise Refused(f"the report attributes test {classname}.{name} to another module than {file}; no record")


def _case(kind, case, file, cwd, text):
    name = case.get("name", "")
    if kind in ("pytest", "unittest"):
        return _py_case(case, file, cwd)
    if kind in ("vitest", "jest") and case.get("classname") != os.path.relpath(file, cwd):
        raise Refused(f"the report attributes a test to {case.get('classname')}, not {file}; no record")
    if kind == "jest":
        return name[3:] if name.startswith(" > ") else name
    if kind == "gotestsum" and not re.search(rf"func\s+{re.escape(name.split('/')[0])}\s*\(", text):
        return None
    return name


def _check_file_attr(case, file, cwd):
    attr = case.get("file")
    if attr is not None and os.path.normpath(attr) not in (file, os.path.relpath(file, cwd)):
        raise Refused(f"the report attributes a test to {attr}, not {file}; no record")


def _word(case):
    if case.find("error") is not None:
        raise Refused(f"{case.get('name')}: an <error> — a collection / load error is not a proof; no record")
    if case.find("skipped") is not None:
        return "SKIPPED"
    return "FAILED" if case.find("failure") is not None else "PASSED"


def _outcomes(root, kind, file, cwd, text):
    out = []
    for case in root.iter("testcase"):
        _check_file_attr(case, file, cwd)
        word, name = _word(case), _case(kind, case, file, cwd, text)
        if name is not None:
            out.append(Outcome(f"{file}::{name}", word))
    return out


def _check(outcomes, file, text):
    if not outcomes:
        raise Refused(f"the report holds no test of {file}; no record")
    ids = [o.id for o in outcomes]
    dup = next((i for i in ids if ids.count(i) > 1), None)
    if dup:
        raise Refused(f"duplicate test id {dup}; no record")
    if any("\n" in i or "\r" in i for i in ids):
        raise Refused("a test name holds a newline; no record")
    bad = next((o.id for o in outcomes if o.word == "FAILED" and not case_defined(o.id, text)), None)
    if bad:
        raise Refused(f"{bad} is not a test this file defines — a load error, not a red proof; no record")


def read(report, kind, file, cwd, text):
    """Return the recorded Outcomes (skips dropped) of the run of `file`, a repo-relative path run from `cwd`.

    `text` is the test file's content (case_defined reads it). Raises Refused on any report the run cannot prove by.
    """
    root = _root(report)
    if any(int(s.get("errors", "0") or 0) for s in root.iter("testsuite")):
        raise Refused("the report counts errors — a collection / load error is not a proof; no record")
    outcomes = _outcomes(root, kind, file, cwd, text)
    _check(outcomes, file, text)
    return tuple(o for o in outcomes if o.word != "SKIPPED")
