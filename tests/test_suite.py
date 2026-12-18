"""Tests for `harness suite` through the real launcher: the record named by its inputs, voided by any input change,
removed by a red run; MEMBERS; the lock (design H-0001 §4.4 suite record, §4.6 `suite`). check-commit --dry-run is
the observer: it is the gate that reads the record.

The deploy half of test_chmod_or_delete_of_gated_file_voids_record arrives with deploy (L4).
"""
import os
import subprocess
import sys
import unittest

from tests.support import BIN, SampleRepo, toml

CODE = '"""Changed code."""\n\n\ndef add(a, b):\n    return b + a\n'
MSG = "S-0001: change the code"


class SuiteTest(unittest.TestCase):
    def repo(self, text=None):
        repo = SampleRepo(text)
        self.addCleanup(repo.close)
        return repo

    def staged_change(self, text=None):
        repo = self.repo(text)
        repo.stage("app/calc.py", CODE)
        return repo

    def assert_no_record(self, repo):
        out = repo.gate(MSG)
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("no green suite record", out.stdout + out.stderr)

    def test_chmod_or_delete_of_gated_file_voids_record(self):
        for change in ("chmod", "delete"):
            with self.subTest(change=change):
                repo = self.staged_change()
                self.assertEqual(repo.run("suite").returncode, 0)
                if change == "chmod":
                    os.chmod(repo.root / "fake_runner.py", 0o755)
                    repo.git("add", "fake_runner.py")
                else:
                    repo.git("rm", "-q", "fake_runner.py")
                self.assert_no_record(repo)
        repo = self.staged_change()
        self.assertEqual(repo.run("suite").returncode, 0)
        repo.write("README.md", "an ungated doc edit\n")
        out = repo.gate(MSG)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_green_writes_record_named_by_inputs(self):
        repo = self.staged_change(toml(extra='[suite]\ninputs = ["cat control/input"]\n'))
        repo.write("control/input", "one\n")
        out = repo.run("suite")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("GREEN", out.stdout)
        self.assertEqual(len(repo.suite_records()), 1)
        self.assertEqual(repo.gate(MSG).returncode, 0)
        repo.write("control/input", "two\n")
        self.assert_no_record(repo)

    def test_red_removes_existing_record(self):
        repo = self.staged_change()
        self.assertEqual(repo.run("suite").returncode, 0)
        repo.write("control/red", "x")
        out = repo.run("suite")
        self.assertEqual(out.returncode, 1)
        self.assertIn("RED — unittest exit", out.stderr)
        self.assertEqual(repo.suite_records(), [])

    def test_input_changed_during_run_voids(self):
        repo = self.staged_change(toml(suite="python3 fake_runner.py edit=app/calc.py -- true"))
        out = repo.run("suite")
        self.assertEqual(out.returncode, 1)
        self.assertIn("an input of the record changed during the run", out.stderr)
        self.assertEqual(repo.suite_records(), [])

    def test_timeout_is_red(self):
        repo = self.staged_change(toml(suite="sleep 30", timeout=1))
        out = repo.run("suite", timeout=20)
        self.assertEqual(out.returncode, 1)
        self.assertIn("RED", out.stderr)
        self.assertEqual(repo.suite_records(), [])

    def test_members_line_kept_by_plain_rerun(self):
        repo = self.repo()
        self.assertEqual(repo.run("suite", "--members", "S-0001", "S-0002").returncode, 0)
        self.assertEqual(repo.run("suite").returncode, 0)
        self.assertIn("MEMBERS s-0001 s-0002", repo.suite_records()[0].read_text().splitlines())

    def test_members_needs_two_known_ids(self):
        repo = self.repo()
        cases = ((["S-0001"], "--members needs two or more work items"),
                 (["S-0001", "S-0001"], "--members needs two or more work items"),
                 (["S-0001", "S-0077"], "s-0077 resolves to no design doc"))
        for members, says in cases:
            with self.subTest(members=members):
                out = repo.run("suite", "--members", *members)
                self.assertEqual(out.returncode, 2)
                self.assertIn(says, out.stderr)
        self.assertEqual(repo.suite_records(), [])

    def test_failing_input_command_refuses(self):
        repo = self.repo(toml(extra='[suite]\ninputs = ["false"]\n'))
        out = repo.run("suite")
        self.assertEqual(out.returncode, 1)
        self.assertIn('suite input "false" failed (exit 1)', out.stderr)

    def test_second_run_waits_for_lock(self):
        repo = self.repo(toml(suite="sleep 2"))
        first = subprocess.Popen([sys.executable, str(BIN), "suite"], cwd=repo.root, env=repo.env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(first.wait)
        lock = repo.harness_dir() / "lock"
        for _ in range(100):
            if lock.exists():
                break
            subprocess.run(["sleep", "0.05"])
        second = repo.run("suite", timeout=60)
        out, err = first.communicate(timeout=60)
        self.assertIn("waiting for the harness lock", second.stderr)
        self.assertEqual((first.returncode, second.returncode), (0, 0), err + second.stderr)
        self.assertEqual(len(repo.suite_records()), 1)


if __name__ == "__main__":
    unittest.main()
