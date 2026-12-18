"""Rows added by the H-0001 code reviews (blind design/reviews/H-0001-code-review.md, arch
design/reviews/H-0001-architecture-code.md) against check-commit and the doc reader: merges (HIGH-1), the passed-gate
record (HIGH-2), assume-unchanged / skip-worktree (HIGH-6), hidden text (MED-2), KEEP rows for new tests (MED-3),
duplicate IDs on modified docs (MED-6), review citations (LOW-5). Their own file: the earlier files were proven
whole (E1)."""
import unittest

from tests.support import GREEN_TEST, SampleRepo

CODE = '"""Changed code."""\n\n\ndef add(a, b):\n    return b + a\n'
DOC = "design/S-0001-sample.md"
OTHER = "design/S-0002-other.md"
TOKENS = "DIFF RECONFIRMED 2026-12-18\ndesign approved 2026-12-18\n"


def text(out):
    return out.stdout + out.stderr


class Case(unittest.TestCase):
    def repo(self):
        repo = SampleRepo()
        self.addCleanup(repo.close)
        return repo

    def edit_doc(self, repo, old, new, path=DOC):
        body = (repo.root / path).read_text()
        self.assertIn(old, body)
        repo.stage(path, body.replace(old, new, 1))

    def green_change(self, repo):
        repo.stage("app/calc.py", CODE)
        self.assertEqual(repo.run("suite").returncode, 0)


class MergeTest(Case):
    def merging(self):
        repo = self.repo()
        repo.git("checkout", "-q", "-b", "side")
        repo.write("NOTES.md", "a docs-only change\n")
        repo.commit("S-0001: notes")
        repo.git("checkout", "-q", "main")
        repo.write("CHANGES.md", "main moved on\n")
        repo.commit("S-0001: changes")
        repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
        return repo

    def test_merge_staged_tree_must_equal_the_merge_result(self):
        repo = self.merging()
        self.assertEqual(repo.run("suite").returncode, 0)
        self.assertEqual(repo.gate("").returncode, 0, text(repo.gate("")))
        repo.stage("app/calc.py", CODE)
        self.assertEqual(repo.run("suite").returncode, 0)
        out = repo.gate("")
        self.assertEqual(out.returncode, 1)
        self.assertIn("names no work item", text(out))


class PassedTest(Case):
    def test_real_pass_writes_the_passed_record_dry_run_does_not(self):
        repo = self.repo()
        self.green_change(repo)
        tree = repo.git("write-tree")
        self.assertEqual(repo.gate("S-0001: code").returncode, 0)
        self.assertFalse((repo.harness_dir() / "passed" / tree).exists())
        msg = repo.tmpdir / "MSG"
        msg.write_text("S-0001: code\n")
        self.assertEqual(repo.run("check-commit", str(msg)).returncode, 0)
        self.assertTrue((repo.harness_dir() / "passed" / tree).is_file())


class FlagTest(Case):
    def test_assume_unchanged_or_skip_worktree_gated_file_refused(self):
        for flag in ("--assume-unchanged", "--skip-worktree"):
            with self.subTest(flag=flag):
                repo = self.repo()
                self.green_change(repo)
                repo.git("update-index", flag, "fake_runner.py")
                out = repo.gate("S-0001: code")
                self.assertEqual(out.returncode, 1)
                self.assertIn("assume-unchanged / skip-worktree", text(out))


class HiddenTest(Case):
    def test_unclosed_comment_link_reference_and_short_fence_hide(self):
        hidden = {"unclosed": "Notes.\n<!-- " + TOKENS, "linkref": "[//]: # (" + TOKENS.replace("\n", " ") + ")\n",
                  "fence": "Notes.\n\n````\n```\n" + TOKENS + "````\n"}
        for name, body in hidden.items():
            with self.subTest(name=name):
                repo = self.repo()
                self.edit_doc(repo, TOKENS, body)
                self.green_change(repo)
                self.assertIn('lacks "design approved', text(repo.gate("S-0001: code")))


class KeepRowTest(Case):
    def test_keep_row_case_must_exist_in_heads_file(self):
        repo = self.repo()
        repo.stage("tests/test_green.py", GREEN_TEST)
        self.edit_doc(repo, "|---|---|---|\n", "|---|---|---|\n| `tests/test_green.py::GreenTest::test_add` KEEP "
                                                "| adds | none |\n")
        self.assertEqual(repo.run("keep", "tests/test_green.py").returncode, 0)
        self.assertEqual(repo.run("suite").returncode, 0)
        out = repo.gate("S-0001: a new test as KEEP")
        self.assertEqual(out.returncode, 1)
        self.assertIn("is not in HEAD's tests/test_green.py — a new test is a red row", text(out))


class DuplicateTest(Case):
    def test_modified_doc_taking_another_id_refused(self):
        repo = self.repo()
        self.edit_doc(repo, "name: S-0002", "name: S-0001", OTHER)
        out = repo.gate("S-0001: rename")
        self.assertEqual(out.returncode, 1)
        self.assertIn("s-0001 is claimed by two design docs", text(out))


class CitationTest(Case):
    def test_review_must_cite_a_design_dir_file_naming_the_item(self):
        repo = self.repo()
        repo.write("README.md", "a readme\n")
        repo.commit("S-0001: readme")
        body = (repo.root / DOC).read_text().replace("design/reviews/S-0001-review.md", "README.md")
        repo.stage(DOC, body)
        self.green_change(repo)
        self.assertIn("cites no review report", text(repo.gate("S-0001: code")))


if __name__ == "__main__":
    unittest.main()
