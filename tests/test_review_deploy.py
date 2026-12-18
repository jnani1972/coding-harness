"""Rows added by the H-0001 code reviews against deploy: the passed-gate record for every shipped commit (HIGH-2),
merge commits judged with `diff-tree --cc` (HIGH-1), assume-unchanged files (HIGH-6), and dirtiness re-checked after
the command (MED-7). Their own file: test_deploy.py was proven whole (E1)."""
import unittest

from tests.support import SampleRepo

CODE = '"""Changed code."""\n\n\ndef add(a, b):\n    return b + a\n'


class ReviewDeployTest(unittest.TestCase):
    def repo(self):
        repo = SampleRepo()
        self.addCleanup(repo.close)
        return repo

    def record(self, repo):
        path = repo.harness_dir() / "deploy" / "last-app"
        return path.read_text().strip() if path.is_file() else ""

    def test_commit_without_passed_record_refused(self):
        repo = self.repo()
        repo.write("app/calc.py", CODE)
        sha = repo.commit_raw("S-0001: committed past the hook")
        self.assertEqual(repo.run("suite").returncode, 0)
        out = repo.run("deploy", "app")
        self.assertEqual(out.returncode, 1)
        self.assertIn(f"{sha[:8]} has no passed-gate record for its tree", out.stderr)
        passed = repo.harness_dir() / "passed" / repo.git("rev-parse", "HEAD^{tree}")
        passed.parent.mkdir(parents=True, exist_ok=True)
        passed.write_text("x\n")
        self.assertEqual(repo.run("deploy", "app").returncode, 0)

    def test_merge_commit_judged_with_cc(self):
        repo = self.repo()
        repo.git("checkout", "-q", "-b", "side")
        repo.write("NOTES.md", "docs only\n")
        repo.commit("S-0001: notes")
        repo.git("checkout", "-q", "main")
        repo.write("CHANGES.md", "main moved\n")
        repo.commit("S-0001: changes")
        repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
        repo.write("app/calc.py", CODE)
        repo.commit("merge side")
        self.assertEqual(repo.run("suite").returncode, 0)
        out = repo.run("deploy", "app")
        self.assertEqual(out.returncode, 1)
        self.assertIn('"merge side" changes gated files but names no work item', out.stderr)

    def test_assume_unchanged_gated_file_refused(self):
        repo = self.repo()
        self.assertEqual(repo.run("suite").returncode, 0)
        repo.git("update-index", "--assume-unchanged", "app/calc.py")
        out = repo.run("deploy", "app")
        self.assertEqual(out.returncode, 1)
        self.assertIn("assume-unchanged / skip-worktree", out.stderr)

    def test_dirty_after_the_command_marks_dirty(self):
        repo = self.repo()
        toml = (repo.root / "harness.toml").read_text().replace(
            'command = "python3 deploy_cmd.py app"',
            'command = "python3 fake_runner.py edit=app/calc.py -- python3 deploy_cmd.py app"')
        repo.write("harness.toml", toml)
        head = repo.commit("S-0001: a deploy command that edits the tree")
        self.assertEqual(repo.run("suite").returncode, 0)
        out = repo.run("deploy", "app")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.record(repo), f"{head} DIRTY")
        self.assertIn("changed during the deploy", out.stderr)


if __name__ == "__main__":
    unittest.main()
