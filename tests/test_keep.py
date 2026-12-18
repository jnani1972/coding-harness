"""Tests for `harness keep` through the real launcher: a KEEP proof runs on HEAD's code in a temp copy
(design H-0001 §4.6 `keep`)."""
import os
import tempfile
import unittest
from pathlib import Path

from tests.support import GREEN_TEST, RED_TEST, SampleRepo, toml

FAKE = "python3 fake_runner.py {actions} -- python3 -I {{harness}}/harness/unittest_junit.py {{junit}} {{file}}"
BROKEN = '"""Broken in the work tree only."""\n\n\ndef add(a, b):\n    return a - b\n'
LINKED = '''"""Sees the linked vendor dir."""
import os
import unittest


class LinkTest(unittest.TestCase):
    def test_vendor_visible(self):
        self.assertTrue(os.path.exists("vendor/marker"))
'''


class KeepTest(unittest.TestCase):
    def repo(self, text=None):
        repo = SampleRepo(text)
        self.addCleanup(repo.close)
        return repo

    def test_runs_on_head_code_not_work_tree(self):
        repo = self.repo()
        repo.write("app/calc.py", BROKEN)
        repo.write("tests/test_green.py", GREEN_TEST)
        out = repo.run("keep", "tests/test_green.py")
        self.assertEqual(out.returncode, 0, out.stderr)
        lines = repo.record("tests/test_green.py").read_text().splitlines()
        self.assertEqual(lines[:2], [f"HEAD {repo.git('rev-parse', 'HEAD')}", "KEEP"])
        self.assertIn("PASSED tests/test_green.py::GreenTest::test_add", lines)

    def test_head_read_once_when_commit_lands_mid_run(self):
        repo = self.repo()
        repo.write("harness.toml", toml(FAKE.format(actions=f"commit={repo.root}")))
        before = repo.commit("S-0001: a runner that commits mid-run")
        repo.write("tests/test_green.py", GREEN_TEST)
        out = repo.run("keep", "tests/test_green.py")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotEqual(repo.git("rev-parse", "HEAD"), before)
        self.assertEqual(repo.record("tests/test_green.py").read_text().splitlines()[0], f"HEAD {before}")

    def test_failing_on_head_writes_nothing(self):
        repo = self.repo()
        repo.write("tests/test_red.py", RED_TEST)
        out = repo.run("keep", "tests/test_red.py")
        self.assertEqual(out.returncode, 1)
        self.assertIn("a KEEP proof needs every test to pass on HEAD", out.stderr)
        self.assertFalse(repo.record("tests/test_red.py").exists())

    def test_refuses_over_a_red_proof(self):
        repo = self.repo()
        repo.write("tests/test_red.py", RED_TEST)
        self.assertEqual(repo.run("red", "tests/test_red.py").returncode, 0)
        before = repo.record("tests/test_red.py").read_text()
        out = repo.run("keep", "tests/test_red.py")
        self.assertEqual(out.returncode, 1)
        self.assertIn("holds a red proof; a KEEP record would replace it", out.stderr)
        self.assertEqual(repo.record("tests/test_red.py").read_text(), before)

    def test_copy_is_outside_git_and_removed(self):
        holder = tempfile.TemporaryDirectory(prefix="harness-test-")
        self.addCleanup(holder.cleanup)
        seen = Path(holder.name) / "cwd.txt"
        for test, code in ((GREEN_TEST, 0), (RED_TEST, 1)):
            with self.subTest(code=code):
                repo = self.repo(toml(FAKE.format(actions=f"cwd={seen}")))
                repo.write("tests/test_k.py", test)
                self.assertEqual(repo.run("keep", "tests/test_k.py").returncode, code)
                copy = Path(seen.read_text())
                self.assertTrue(str(copy).startswith(str(repo.tmpdir) + os.sep), copy)
                self.assertNotIn(".git", copy.parts)
                self.assertFalse(copy.exists())

    def test_links_are_symlinked_into_copy(self):
        repo = self.repo(toml(extra='[keep]\nlinks = ["vendor"]\n'))
        repo.write(".gitignore", "vendor/\n")
        repo.write("vendor/marker", "x")
        repo.commit("S-0001: ignore vendor")
        repo.write("tests/test_link.py", LINKED)
        out = repo.run("keep", "tests/test_link.py")
        self.assertEqual(out.returncode, 0, out.stderr)


if __name__ == "__main__":
    unittest.main()
