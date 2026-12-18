"""Tests for `harness check-commit` and hooks/commit-msg through the real launcher (design H-0001 §4.6 check-commit,
§4.7 the doc conventions). Most cases use `--dry-run -m MSG` (the same checks, nothing written); the cases about
the message file, the override log and the hook run the real thing.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import GREEN_TEST, HARNESS, SampleRepo, red_key

CODE = '"""Changed code."""\n\n\ndef add(a, b):\n    return b + a\n'
MUL_CODE = '"""Arithmetic."""\n\n\ndef add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n'
MUL_TEST = '''"""mul multiplies."""
import unittest

import app.calc as calc


class MulTest(unittest.TestCase):
    def test_mul(self):
        self.assertEqual(getattr(calc, "mul", lambda a, b: None)(2, 3), 6)
'''
MUL_ROW = "| `tests/test_mul.py::MulTest::test_mul` | mul multiplies | add instead |\n"
KEEP_ROW = "| `tests/test_calc.py::CalcTest::test_add` KEEP | add adds | subtract |\n"
DOC = "design/S-0001-sample.md"
OTHER = "design/S-0002-other.md"
HEADINGS = ("Architecture pass (design)", "Design red team", "Architecture pass (code)", "Code review")
REVIEW = "Done; report design/reviews/S-0001-review.md.\n"


def text(out):
    return out.stdout + out.stderr


class Case(unittest.TestCase):
    def repo(self, toml_text=None):
        repo = SampleRepo(toml_text)
        self.addCleanup(repo.close)
        return repo

    def doc(self, repo, path=DOC):
        return (repo.root / path).read_text()

    def edit_doc(self, repo, old, new, path=DOC):
        body = self.doc(repo, path)
        self.assertIn(old, body)
        repo.stage(path, body.replace(old, new, 1))

    def add_rows(self, repo, rows, path=DOC):
        self.edit_doc(repo, "|---|---|---|\n", "|---|---|---|\n" + rows, path)

    def green_change(self, repo, code=CODE):
        repo.stage("app/calc.py", code)
        self.assertEqual(repo.run("suite").returncode, 0)

    def mul_proven(self, repo, red=True):
        repo.write("tests/test_mul.py", MUL_TEST)
        if red:
            self.assertEqual(repo.run("red", "tests/test_mul.py").returncode, 0)
        repo.stage("app/calc.py", MUL_CODE)
        repo.git("add", "tests/test_mul.py")
        self.add_rows(repo, MUL_ROW)
        self.assertEqual(repo.run("suite").returncode, 0)

    def passes(self, out):
        self.assertEqual(out.returncode, 0, text(out))

    def refused(self, out, *says):
        self.assertEqual(out.returncode, 1, text(out))
        for s in says:
            self.assertIn(s, text(out))


class MessageTest(Case):
    def test_id_in_verbose_diff_does_not_count(self):
        repo = self.repo()
        self.green_change(repo)
        msg = repo.tmpdir / "MSG"
        msg.write_text("chore: tidy up\n# S-0001 in a comment\n"
                       "# ------------------------ >8 ------------------------\nS-0001: in the diff\n")
        self.refused(repo.run("check-commit", str(msg)), "names no work item")
        msg.write_text("S-0001: tidy up\n")
        self.passes(repo.run("check-commit", str(msg)))

    def test_merge_needs_suite_record(self):
        repo = self.repo()
        repo.git("checkout", "-q", "-b", "side")
        repo.write("app/calc.py", CODE)
        repo.commit("S-0001: side code")
        repo.git("checkout", "-q", "main")
        repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
        self.refused(repo.gate(""), "no green suite record")
        self.assertEqual(repo.run("suite").returncode, 0)
        self.passes(repo.gate(""))


class DocTest(Case):
    def test_staged_doc_must_be_named(self):
        repo = self.repo()
        self.edit_doc(repo, "Not run.", "Notes.", OTHER)
        self.refused(repo.gate("S-0001: unrelated"), "the message does not name — add: s-0002")
        self.passes(repo.gate("S-0002: notes"))

    def test_added_doc_with_taken_id_refused(self):
        repo = self.repo()
        repo.stage("design/S-0002-dup.md", self.doc(repo, OTHER))
        self.refused(repo.gate("S-0002: dup"), "s-0002 is claimed by two design docs", "next free: S-0003")

    def test_claim_with_not_run_review_refused(self):
        repo = self.repo()
        self.edit_doc(repo, "status: DESIGN", "status: IMPLEMENTED", OTHER)
        self.refused(repo.gate("S-0002: done"), "claims IMPLEMENTED while", "still reads Not run")

    def test_claim_with_undefined_test_refused(self):
        repo = self.repo()
        self.add_rows(repo, "| `tests/test_missing.py::X::test_y` | gone | none |\n")
        self.edit_doc(repo, "status: APPROVED", "status: IMPLEMENTED")
        self.refused(repo.gate("S-0001: done"), "claims IMPLEMENTED while", "tests/test_missing.py::X::test_y")

    def test_untouched_template_copy_claim_refused(self):
        repo = self.repo()
        body = (HARNESS / "templates" / "design-doc.md").read_text()
        body = body.replace("<ID>", "S-0003").replace("status: STUB | DESIGN | REVIEWED | APPROVED | IMPLEMENTED "
                                                         "| DEPLOYED | CLOSED | OBSOLETE", "status: IMPLEMENTED")
        repo.stage("design/S-0003-copy.md", body)
        self.refused(repo.gate("S-0003: done"), "claims IMPLEMENTED while", "is missing or empty")

    def test_docs_only_commit_passes_without_gates(self):
        repo = self.repo()
        repo.stage("README.md", "notes\n")
        self.edit_doc(repo, "Not run.", "Notes, not run yet.", OTHER)
        self.passes(repo.gate("S-0002: notes"))

    def test_doc_read_from_index_not_work_tree(self):
        repo = self.repo()
        repo.write("design/S-0003-new.md", self.doc(repo).replace("S-0001", "S-0003"))
        self.green_change(repo)
        self.refused(repo.gate("S-0003: code"), "s-0003 resolves to no design doc")
        repo = self.repo()
        repo.write(OTHER, self.doc(repo).replace("S-0001", "S-0002"))
        self.green_change(repo)
        self.refused(repo.gate("S-0002: code"), "still reads Not run")


class GateTest(Case):
    def test_tests_alone_then_code_needs_red_proof(self):
        repo = self.repo()
        repo.stage("tests/test_green.py", GREEN_TEST)
        self.add_rows(repo, "| `tests/test_green.py::GreenTest::test_add` | adds | none |\n")
        self.refused(repo.gate("S-0001: tests first"), "tests/test_green.py::GreenTest::test_add has no red proof")

    def test_gated_commit_without_id_refused(self):
        repo = self.repo()
        self.green_change(repo)
        self.refused(repo.gate("tidy up"), "names no work item — put S-NNNN in the subject")

    def test_doc_resolved_by_frontmatter_not_filename(self):
        repo = self.repo()
        repo.stage("design/S-0003-notes.md", self.doc(repo).replace("name: S-0001", "name: S-0004"))
        self.green_change(repo)
        self.refused(repo.gate("S-0003 S-0004: code"), "s-0003 resolves to no design doc")

    def test_each_review_heading_gates(self):
        for heading in HEADINGS:
            with self.subTest(heading=heading):
                repo = self.repo()
                lines = self.doc(repo).split(REVIEW)
                index = HEADINGS.index(heading)
                repo.stage(DOC, REVIEW.join(lines[:index + 1]) + "Not run.\n" + REVIEW.join(lines[index + 1:]))
                self.green_change(repo)
                self.refused(repo.gate("S-0001: code"), f"§12 {heading}")

    def test_review_must_cite_report_in_index(self):
        for body in ("Done.\n", "Done; report design/reviews/missing.md.\n"):
            with self.subTest(body=body):
                repo = self.repo()
                self.edit_doc(repo, REVIEW, body)
                self.green_change(repo)
                self.refused(repo.gate("S-0001: code"), "cites no review report in the repo")

    def test_approval_and_reconfirm_tokens_gate(self):
        cases = (("design approved 2026-12-18\n", "", 'lacks "design approved'),
                 ("DIFF RECONFIRMED 2026-12-18\n", "Notes first.\nDIFF RECONFIRMED 2026-12-18\n",
                  'first line lacks "DIFF RECONFIRMED'))
        for old, new, says in cases:
            with self.subTest(says=says):
                repo = self.repo()
                self.edit_doc(repo, old, new)
                self.green_change(repo)
                self.refused(repo.gate("S-0001: code"), says)

    def test_hidden_tokens_do_not_count(self):
        tokens = "DIFF RECONFIRMED 2026-12-18\ndesign approved 2026-12-18\n"
        hidden = {"backticks": f"Notes.\n\n```\n{tokens}```\n", "tildes": f"Notes.\n\n~~~\n{tokens}~~~\n",
                  "indented": "Notes.\n\n    DIFF RECONFIRMED 2026-12-18\n    design approved 2026-12-18\n",
                  "comment": f"Notes.\n<!--\n{tokens}-->\n"}
        for name, body in hidden.items():
            with self.subTest(name=name):
                repo = self.repo()
                self.edit_doc(repo, tokens, body)
                self.green_change(repo)
                self.refused(repo.gate("S-0001: code"), 'lacks "design approved')

    def test_unstaged_gated_refused_unless_train_member(self):
        repo = self.repo()
        repo.write("app/extra.py", '"""Another item\'s work."""\n')
        self.green_change(repo)
        self.refused(repo.gate("S-0001: code"), "gated changes not staged: app/extra.py")
        self.assertEqual(repo.run("suite", "--members", "S-0001", "S-0002").returncode, 0)
        self.passes(repo.gate("S-0001: code"))

    def test_no_suite_record_refused(self):
        repo = self.repo()
        repo.stage("app/calc.py", CODE)
        self.refused(repo.gate("S-0001: code"), "no green suite record for this tree — run harness suite")


class TestListTest(Case):
    def test_staged_test_file_not_in_test_list_refused(self):
        for mode in ("added", "modified"):
            with self.subTest(mode=mode):
                repo = self.repo()
                if mode == "modified":
                    repo.write("tests/test_green.py", GREEN_TEST)
                    repo.commit("S-0001: a test")
                repo.stage("tests/test_green.py", GREEN_TEST + "\n")
                self.refused(repo.gate("S-0001: code"), "staged test file tests/test_green.py is not in s-0001's")

    def test_deleted_test_file_needs_delete_row(self):
        repo = self.repo()
        repo.write("tests/test_green.py", GREEN_TEST)
        repo.commit("S-0001: a second test, so the suite still runs one")
        repo.git("rm", "-q", "tests/test_calc.py")
        self.edit_doc(repo, KEEP_ROW, "")
        self.assertEqual(repo.run("suite").returncode, 0)
        self.refused(repo.gate("S-0001: drop"), "staged test file tests/test_calc.py is not in s-0001's")
        self.edit_doc(repo, "|---|---|---|\n", "|---|---|---|\n| DELETE `tests/test_calc.py::CalcTest::test_add` "
                                               "| gone | none |\n")
        self.passes(repo.gate("S-0001: drop"))

    def test_sweep_word_grants_nothing(self):
        repo = self.repo()
        repo.stage("tests/test_calc.py", (repo.root / "tests/test_calc.py").read_text() + "\n")
        self.assertEqual(repo.run("suite").returncode, 0)
        self.refused(repo.gate("S-0002: SWEEP"), "still reads Not run")


class ProofTest(Case):
    def test_red_row_needs_failed_line_for_staged_blob(self):
        repo = self.repo()
        self.mul_proven(repo, red=False)
        self.refused(repo.gate("S-0001: mul"), "tests/test_mul.py::MulTest::test_mul has no red proof")
        repo = self.repo()
        self.mul_proven(repo)
        self.passes(repo.gate("S-0001: mul"))
        repo.write("tests/test_mul.py", MUL_TEST + "\n")
        self.assertNotIn("no red proof", text(repo.gate("S-0001: mul")))

    def test_parametrised_failure_proves_plain_row(self):
        repo = self.repo()
        self.mul_proven(repo, red=False)
        data = (repo.root / "tests/test_mul.py").read_bytes()
        rec = repo.harness_dir() / "red" / red_key("tests/test_mul.py", data)
        rec.parent.mkdir(parents=True, exist_ok=True)
        rec.write_text("HEAD 0\nFAILED tests/test_mul.py::MulTest::test_mul[1]\n")
        self.passes(repo.gate("S-0001: mul"))

    def test_keep_row_needs_keep_record_at_current_head(self):
        repo = self.repo()
        repo.write("tests/test_green.py", GREEN_TEST)
        repo.commit("S-0001: the test exists at HEAD")
        repo.stage("tests/test_green.py", GREEN_TEST + "\n")
        self.add_rows(repo, "| `tests/test_green.py::GreenTest::test_add` KEEP | adds | none |\n")
        self.assertEqual(repo.run("keep", "tests/test_green.py").returncode, 0)
        self.assertEqual(repo.run("suite").returncode, 0)
        self.passes(repo.gate("S-0001: keep"))
        moved = repo.git("commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "S-0001: moves HEAD")
        repo.git("update-ref", "HEAD", moved)
        self.refused(repo.gate("S-0001: keep"), "(KEEP) has no KEEP proof at the current HEAD")

    def test_file_mixing_red_and_keep_rows_refused(self):
        repo = self.repo()
        self.mul_proven(repo)
        self.add_rows(repo, "| `tests/test_mul.py::MulTest::test_other` KEEP | x | y |\n")
        self.refused(repo.gate("S-0001: mul"), "tests/test_mul.py mixes red and KEEP rows")

    def test_delete_row_binds_nothing(self):
        repo = self.repo()
        self.mul_proven(repo)
        self.add_rows(repo, "| DELETE `tests/test_mul.py::MulTest::test_old` | gone | none |\n")
        self.passes(repo.gate("S-0001: mul"))

    def test_row_without_id_naming_staged_test_refused(self):
        repo = self.repo()
        self.mul_proven(repo)
        self.add_rows(repo, "| tests/test_mul.py covers more | x | y |\n")
        self.refused(repo.gate("S-0001: mul"), "§6 row names tests/test_mul.py without a test id")

    def test_only_this_docs_rows_bind(self):
        repo = self.repo()
        repo.write("tests/test_other.py", GREEN_TEST.replace("GreenTest", "OtherTest").replace("test_add",
                                                                                                "test_other"))
        repo.stage("app/calc.py", CODE)
        self.assertEqual(repo.run("suite", "--members", "S-0001", "S-0002").returncode, 0)
        self.passes(repo.gate("S-0001: code"))


class StandardsTest(Case):
    def test_staged_blob_is_judged_not_work_tree(self):
        repo = self.repo()
        repo.stage("app/bad.py", "def f():\n    return 1\n")
        repo.write("app/bad.py", '"""Fixed in the work tree only."""\n\n\ndef f():\n    return 1\n')
        self.assertIn("app/bad.py: no header block", text(repo.gate("S-0001: code")))
        repo.stage("app/bad.py", '"""Good when staged."""\n')
        repo.write("app/bad.py", "def f():\n    return 1\n")
        self.assertNotIn("standards:", text(repo.gate("S-0001: code")))

    def test_exception_line_rules(self):
        other = "name: S-0002 — a second, unreviewed work item"
        cases = (("STANDARDS EXCEPTION: app/bad.py → S-0002", "status: DESIGN", None),
                 ("STANDARDS EXCEPTION: app/bad.py → S-0002", "status: CLOSED", "S-0002 is CLOSED"),
                 ("STANDARDS EXCEPTION: app/bad.py → S-0001", "status: DESIGN", "points at this work item"),
                 ("STANDARDS EXCEPTION: app/bad.py", "status: DESIGN", "cannot parse"))
        for line, status, says in cases:
            with self.subTest(line=line, status=status):
                repo = self.repo()
                self.edit_doc(repo, other, other + " (owns app/bad.py)", OTHER)
                self.edit_doc(repo, "status: DESIGN", status, OTHER)
                self.edit_doc(repo, "design approved 2026-12-18\n", f"design approved 2026-12-18\n{line}\n")
                repo.stage("app/bad.py", "def f():\n    return 1\n")
                self.green_change(repo)
                out = repo.gate("S-0001 S-0002: code")
                self.passes(out) if says is None else self.refused(out, says)


class IncidentTest(Case):
    def test_incident_needs_incident_line_and_is_logged(self):
        repo = self.repo()
        self.edit_doc(repo, "design approved 2026-12-18\n", "")
        self.green_change(repo)
        msg = repo.tmpdir / "MSG"
        msg.write_text("S-0001: hotfix\n")
        env = {"HARNESS_FORCE_INCIDENT": "1"}
        self.refused(repo.run("check-commit", str(msg), env=env), 'lacks "design approved')
        self.edit_doc(repo, "DIFF RECONFIRMED 2026-12-18\n",
                      "DIFF RECONFIRMED 2026-12-18\nINCIDENT 2026-12-18: live damage stopped\n")
        self.assertEqual(repo.run("suite").returncode, 0)
        self.passes(repo.run("check-commit", str(msg), env=env))
        log = (repo.harness_dir() / "overrides.log").read_text().splitlines()
        self.assertEqual(len(log), 1)
        self.assertIn("HARNESS_FORCE_INCIDENT", log[0])


class DryRunTest(Case):
    def test_dry_run_reports_and_writes_nothing(self):
        repo = self.repo()
        self.edit_doc(repo, "design approved 2026-12-18\n", "")
        self.edit_doc(repo, "DIFF RECONFIRMED 2026-12-18\n",
                      "DIFF RECONFIRMED 2026-12-18\nINCIDENT 2026-12-18: live damage stopped\n")
        self.green_change(repo)
        before = sorted(p.relative_to(repo.harness_dir()) for p in repo.harness_dir().rglob("*"))
        self.refused(repo.gate("S-0001: code"), 'lacks "design approved')
        out = repo.gate("S-0001: code", env={"HARNESS_FORCE_INCIDENT": "1"})
        self.passes(out)
        self.assertIn("would PASS", text(out))
        self.assertEqual(sorted(p.relative_to(repo.harness_dir()) for p in repo.harness_dir().rglob("*")), before)


class HookTest(Case):
    def link_hook(self, repo, hook):
        target = repo.root / ".git" / "hooks" / "commit-msg"
        target.parent.mkdir(exist_ok=True)
        os.symlink(hook, target)

    def commit(self, repo, message):
        return subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo.root, env=repo.env,
                              capture_output=True, text=True)

    def test_hook_script_calls_check_commit(self):
        repo = self.repo()
        self.link_hook(repo, HARNESS / "hooks" / "commit-msg")
        self.green_change(repo)
        out = self.commit(repo, "tidy up")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("names no work item", text(out))
        good = self.commit(repo, "S-0001: code")
        self.assertEqual(good.returncode, 0, text(good))

    def test_hook_fails_closed_when_harness_missing_or_crashing(self):
        lonely = Path(tempfile.mkdtemp(prefix="harness-test-")) / "hooks"
        lonely.mkdir()
        shutil.copy(HARNESS / "hooks" / "commit-msg", lonely / "commit-msg")
        self.addCleanup(shutil.rmtree, lonely.parent)
        for hook, toml_text in ((lonely / "commit-msg", None), (HARNESS / "hooks" / "commit-msg", "id_prefix = 3\n")):
            with self.subTest(hook=str(hook)):
                repo = self.repo(toml_text)
                self.link_hook(repo, hook)
                repo.stage("app/calc.py", CODE)
                self.assertNotEqual(self.commit(repo, "S-0001: code").returncode, 0)
                self.assertEqual(repo.git("rev-list", "--count", "HEAD"), "1")


if __name__ == "__main__":
    unittest.main()
