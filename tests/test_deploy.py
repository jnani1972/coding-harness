"""Tests for `harness deploy <service>` through the real launcher (design H-0001 §4.6 `deploy`, §4.4 the deploy
record). The sample's `app` service runs deploy_cmd.py (appends to control/deployed.txt; control/FAIL fails it),
its quiet-hours command is quiet.py (control/QUIET means "not now")."""
import os
import unittest

from tests.support import SampleRepo

CODE = '"""Changed code."""\n\n\ndef add(a, b):\n    return b + a\n'
OTHER = "design/S-0002-other.md"


class DeployTest(unittest.TestCase):
    def repo(self):
        repo = SampleRepo()
        self.addCleanup(repo.close)
        return repo

    def ready(self):
        repo = self.repo()
        self.assertEqual(repo.run("suite").returncode, 0)
        return repo

    def record(self, repo, service="app"):
        path = repo.harness_dir() / "deploy" / f"last-{service}"
        return path.read_text().strip() if path.is_file() else ""

    def deployed(self, repo, out):
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("app", repo.control("deployed.txt"))

    def refused(self, repo, out, says):
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn(says, out.stderr)
        self.assertEqual(repo.control("deployed.txt"), "")

    def test_dirty_tree_refused_and_force_marks_dirty(self):
        repo = self.repo()
        repo.write("app/extra.py", '"""Untracked work."""\n')
        self.assertEqual(repo.run("suite").returncode, 0)
        self.refused(repo, repo.run("deploy", "app"), "the gated tree does not match HEAD: app/extra.py")
        out = repo.run("deploy", "app", env={"HARNESS_FORCE_DIRTY": "1"})
        self.deployed(repo, out)
        self.assertEqual(self.record(repo), repo.git("rev-parse", "HEAD") + " DIRTY")
        self.assertEqual(len(repo.overrides()), 1)
        self.assertIn("HARNESS_FORCE_DIRTY", repo.overrides()[0])

    def test_force_dirty_on_clean_tree_marks_nothing(self):
        repo = self.ready()
        self.deployed(repo, repo.run("deploy", "app", env={"HARNESS_FORCE_DIRTY": "1"}))
        self.assertEqual(self.record(repo), repo.git("rev-parse", "HEAD"))
        self.assertEqual(repo.overrides(), [])

    def test_record_is_head_read_before_checks(self):
        repo = self.repo()
        toml = (repo.root / "harness.toml").read_text().replace(
            'command = "python3 deploy_cmd.py app"',
            f'command = "python3 fake_runner.py commit={repo.root} -- python3 deploy_cmd.py app"')
        repo.write("harness.toml", toml)
        before = repo.commit("S-0001: a deploy command that commits")
        self.assertEqual(repo.run("suite").returncode, 0)
        self.deployed(repo, repo.run("deploy", "app"))
        self.assertNotEqual(repo.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.record(repo), before)

    def test_no_suite_record_refused_and_force_logged(self):
        repo = self.repo()
        self.refused(repo, repo.run("deploy", "app"), "no green suite record for this tree and these inputs")
        self.deployed(repo, repo.run("deploy", "app", env={"HARNESS_FORCE_SUITE": "1"}))
        self.assertEqual(len(repo.overrides()), 1)
        self.assertIn("HARNESS_FORCE_SUITE", repo.overrides()[0])

    def test_needs_suite_false_skips_suite_check(self):
        repo = self.repo()
        out = repo.run("deploy", "proxy")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("proxy", repo.control("deployed.txt"))

    def test_ungated_item_in_range_refused_no_status_exemption(self):
        for status in ("DESIGN", "CLOSED"):
            with self.subTest(status=status):
                repo = self.repo()
                repo.write(OTHER, (repo.root / OTHER).read_text().replace("status: DESIGN", f"status: {status}"))
                repo.write("app/calc.py", CODE)
                repo.commit("S-0002: unreviewed code")
                self.assertEqual(repo.run("suite").returncode, 0)
                self.refused(repo, repo.run("deploy", "app"), "s-0002: §12 Architecture pass (design) still reads")
        out = repo.run("deploy", "app", env={"HARNESS_FORCE_GATES": "1"})
        self.deployed(repo, out)
        self.assertIn("HARNESS_FORCE_GATES", repo.overrides()[0])

    def test_id_less_gated_commit_in_range_refused(self):
        repo = self.ready()
        self.deployed(repo, repo.run("deploy", "app"))
        repo.write("app/calc.py", CODE)
        sha = repo.commit("wip")
        self.assertEqual(repo.run("suite").returncode, 0)
        out = repo.run("deploy", "app")
        self.assertEqual(out.returncode, 1)
        self.assertIn(f'{sha[:8]} "wip" changes gated files but names no work item', out.stderr)

    def test_no_record_range_starts_at_harness_toml(self):
        repo = self.repo()
        repo.write("app/calc.py", CODE)
        repo.commit("wip")
        repo.write("app/calc.py", CODE.replace("b + a", "a + b"))
        repo.commit("S-0001: fix")
        self.assertEqual(repo.run("suite").returncode, 0)
        self.refused(repo, repo.run("deploy", "app"), '"wip" changes gated files but names no work item')

    def test_unknown_last_sha_refused(self):
        repo = self.ready()
        (repo.harness_dir() / "deploy").mkdir(parents=True)
        (repo.harness_dir() / "deploy" / "last-app").write_text("0123456789abcdef0123456789abcdef01234567\n")
        self.refused(repo, repo.run("deploy", "app"), "last deploy 0123456789ab is not in this history")

    def test_quiet_hours_refused(self):
        repo = self.ready()
        repo.write("control/QUIET", "x")
        self.refused(repo, repo.run("deploy", "app"), "quiet hours: python3 quiet.py exited 3")
        self.deployed(repo, repo.run("deploy", "app", env={"HARNESS_FORCE_QUIET": "1"}))
        self.assertIn("HARNESS_FORCE_QUIET", repo.overrides()[0])

    def test_failed_command_writes_no_record(self):
        repo = self.ready()
        repo.write("control/FAIL", "x")
        out = repo.run("deploy", "app")
        self.assertEqual(out.returncode, 1)
        self.assertIn("deploy FAILED — app command exit 1", out.stderr)
        self.assertEqual(self.record(repo), "")

    def test_worktree_refused(self):
        repo = self.ready()
        repo.git("worktree", "add", "-q", str(repo.tmpdir / "wt"))
        out = repo.run("deploy", "app", cwd=repo.tmpdir / "wt")
        self.assertEqual(out.returncode, 1)
        self.assertIn("run from the main checkout, not a git worktree", out.stderr)

    def test_chmod_of_gated_file_voids_suite_record_at_deploy(self):
        repo = self.ready()
        os.chmod(repo.root / "fake_runner.py", 0o755)
        repo.commit("S-0001: mode change")
        self.refused(repo, repo.run("deploy", "app"), "no green suite record")


if __name__ == "__main__":
    unittest.main()
