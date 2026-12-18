"""Tests for `harness red` through the real launcher (design H-0001 §4.6 `red`, §4.4 the record format)."""
import time
import unittest

from tests.support import GREEN_TEST, RED_TEST, SampleRepo, red_key, toml

FAKE = "python3 fake_runner.py {actions} -- python3 -I {{harness}}/harness/unittest_junit.py {{junit}} {{file}}"


class RedTest(unittest.TestCase):
    def repo(self, text=None):
        repo = SampleRepo(text)
        self.addCleanup(repo.close)
        return repo

    def test_failing_test_writes_record_keyed_by_path_and_content(self):
        repo = self.repo()
        repo.write("tests/test_red.py", RED_TEST)
        repo.write("tests/test_twin.py", RED_TEST.replace("RedTest", "RedTest"))
        out = repo.run("red", "tests/test_red.py", "tests/test_twin.py")
        self.assertEqual(out.returncode, 0, out.stderr)
        head = repo.git("rev-parse", "HEAD")
        lines = repo.record("tests/test_red.py").read_text().splitlines()
        self.assertEqual(lines[0], f"HEAD {head}")
        self.assertIn("FAILED tests/test_red.py::RedTest::test_fails", lines)
        self.assertIn("PASSED tests/test_red.py::RedTest::test_passes", lines)
        twin = repo.record("tests/test_twin.py").read_text()
        self.assertIn("FAILED tests/test_twin.py::RedTest::test_fails", twin)
        self.assertIn("tests/test_red.py::RedTest::test_fails", out.stdout)

    def test_green_run_writes_no_record(self):
        repo = self.repo()
        repo.write("tests/test_green.py", GREEN_TEST)
        out = repo.run("red", "tests/test_green.py")
        self.assertEqual(out.returncode, 1)
        self.assertIn("GREEN", out.stderr)
        self.assertFalse(repo.record("tests/test_green.py").exists())

    def test_collection_error_is_not_a_red_proof(self):
        repo = self.repo()
        repo.write("tests/test_broken.py", "import nosuchmodule\n")
        out = repo.run("red", "tests/test_broken.py")
        self.assertEqual(out.returncode, 1)
        self.assertIn("not a proof", out.stderr)
        self.assertFalse(repo.record("tests/test_broken.py").exists())

    def test_file_changed_during_run_writes_nothing(self):
        repo = self.repo(toml(FAKE.format(actions="edit=tests/test_red.py")))
        repo.write("tests/test_red.py", RED_TEST)
        before = (repo.root / "tests/test_red.py").read_bytes()
        out = repo.run("red", "tests/test_red.py")
        self.assertEqual(out.returncode, 1)
        self.assertIn("changed during the run", out.stderr)
        self.assertFalse((repo.harness_dir() / "red" / red_key("tests/test_red.py", before)).exists())
        self.assertFalse(repo.record("tests/test_red.py").exists())

    def test_timeout_refuses_and_releases_lock(self):
        repo = self.repo(toml(FAKE.format(actions="sleep=30"), timeout=1))
        repo.write("tests/test_red.py", RED_TEST)
        start = time.monotonic()
        out = repo.run("red", "tests/test_red.py", timeout=20)
        self.assertLess(time.monotonic() - start, 15)
        self.assertEqual(out.returncode, 1)
        self.assertIn("timed out after 1 s", out.stderr)
        again = repo.run("red", "tests/test_red.py", timeout=20)
        self.assertIn("timed out", again.stderr)
        self.assertNotIn("waiting for the harness lock", again.stderr)

    def test_non_test_file_exits_2(self):
        repo = self.repo(toml(FAKE.format(actions="exit=1")))
        repo.write("app/notatest.py", '"""x"""\n')
        out = repo.run("red", "app/notatest.py")
        self.assertEqual(out.returncode, 2)
        self.assertIn("app/notatest.py is not a test file of any red-capable runner", out.stderr)


if __name__ == "__main__":
    unittest.main()
