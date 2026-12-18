"""Tests for `harness migrate <file> --dry-run | --apply` through the real launcher (design H-0001 §4.6 `migrate`).
The sample's commands are db_cmd.py (records `<mode> <file>` in control/db.txt; control/FAIL makes it exit 1)."""
import unittest

from tests.support import SampleRepo

AFTER = "-- a migration (after-deploy by default)\nSELECT 1;\n"
BEFORE = "-- ORDER: before-deploy\nSELECT 1;\n"
CODE = '"""Changed code."""\n\n\ndef add(a, b):\n    return b + a\n'
FILE = "migrations/001_add.sql"


class MigrateTest(unittest.TestCase):
    def repo(self, body=AFTER):
        repo = SampleRepo()
        self.addCleanup(repo.close)
        repo.write(FILE, body)
        repo.commit("S-0001: a migration")
        return repo

    def logs(self, repo):
        folder = repo.harness_dir() / "migrations"
        return sorted(p.name for p in folder.glob("*.log")) if folder.is_dir() else []

    def applied(self, repo):
        return [ln for ln in repo.control("db.txt").splitlines() if ln.startswith("apply")]

    def deployed_at_head(self, repo):
        (repo.harness_dir() / "deploy").mkdir(parents=True, exist_ok=True)
        (repo.harness_dir() / "deploy" / "last-app").write_text(repo.git("rev-parse", "HEAD") + "\n")

    def test_uncommitted_or_changed_file_refused(self):
        repo = self.repo()
        repo.write("migrations/002_new.sql", AFTER)
        out = repo.run("migrate", "migrations/002_new.sql", "--dry-run")
        self.assertEqual(out.returncode, 1)
        self.assertIn("migrations/002_new.sql is not committed", out.stderr)
        repo.write(FILE, AFTER + "SELECT 2;\n")
        out = repo.run("migrate", FILE, "--dry-run")
        self.assertEqual(out.returncode, 1)
        self.assertIn(f"{FILE} differs from HEAD — commit it first", out.stderr)
        self.assertEqual(repo.control("db.txt"), "")

    def test_apply_needs_dry_run_for_same_sha(self):
        repo = self.repo()
        out = repo.run("migrate", FILE, "--apply")
        self.assertEqual(out.returncode, 1)
        self.assertIn("no successful dry run for sha256", out.stderr)
        self.assertEqual(repo.run("migrate", FILE, "--dry-run").returncode, 0)
        repo.write(FILE, AFTER + "SELECT 2;\n")
        repo.commit("S-0001: the migration changed")
        self.assertIn("no successful dry run", repo.run("migrate", FILE, "--apply").stderr)
        self.assertEqual(repo.run("migrate", FILE, "--dry-run").returncode, 0)
        out = repo.run("migrate", FILE, "--apply")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(self.applied(repo), [f"apply {FILE}"])

    def test_failed_dry_run_does_not_license_apply(self):
        repo = self.repo()
        repo.write("control/FAIL", "x")
        self.assertEqual(repo.run("migrate", FILE, "--dry-run").returncode, 1)
        (repo.root / "control" / "FAIL").unlink()
        out = repo.run("migrate", FILE, "--apply")
        self.assertEqual(out.returncode, 1)
        self.assertIn("no successful dry run", out.stderr)

    def test_refused_apply_writes_no_log(self):
        repo = self.repo()
        refusals = (lambda: None, lambda: repo.write("control/QUIET", "x"))
        for make in refusals:
            make()
            before = self.logs(repo)
            self.assertEqual(repo.run("migrate", FILE, "--apply").returncode, 1)
            self.assertEqual(self.logs(repo), before)
            self.assertEqual(repo.run("migrate", FILE, "--dry-run").returncode, 0)

    def test_after_deploy_waits_for_pending_deploy(self):
        repo = self.repo()
        self.deployed_at_head(repo)
        repo.write("app/calc.py", CODE)
        repo.commit("S-0001: code not yet deployed")
        dry = repo.run("migrate", FILE, "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("app: 1 deployable change(s) since", dry.stderr)
        out = repo.run("migrate", FILE, "--apply")
        self.assertEqual(out.returncode, 1)
        self.assertIn("deploy pending: app: 1 deployable change(s)", out.stderr)
        out = repo.run("migrate", FILE, "--apply", env={"HARNESS_FORCE_ORDER": "1"})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("HARNESS_FORCE_ORDER", repo.overrides()[0])
        first = self.repo(BEFORE)
        self.deployed_at_head(first)
        first.write("app/calc.py", CODE)
        first.commit("S-0001: code not yet deployed")
        self.assertEqual(first.run("migrate", FILE, "--dry-run").returncode, 0)
        self.assertEqual(first.run("migrate", FILE, "--apply").returncode, 0)

    def test_only_exact_before_token_reads_before(self):
        repo = self.repo("-- ORDER: before deploy\nSELECT 1;\n")
        self.deployed_at_head(repo)
        repo.write("app/calc.py", CODE)
        repo.commit("S-0001: code not yet deployed")
        self.assertEqual(repo.run("migrate", FILE, "--dry-run").returncode, 0)
        out = repo.run("migrate", FILE, "--apply")
        self.assertEqual(out.returncode, 1)
        self.assertIn("deploy pending", out.stderr)

    def test_dirty_last_deploy_blocks_after_deploy_apply(self):
        repo = self.repo()
        self.deployed_at_head(repo)
        path = repo.harness_dir() / "deploy" / "last-app"
        path.write_text(path.read_text().strip() + " DIRTY\n")
        self.assertEqual(repo.run("migrate", FILE, "--dry-run").returncode, 0)
        out = repo.run("migrate", FILE, "--apply")
        self.assertEqual(out.returncode, 1)
        self.assertIn("app: its last deploy was dirty — deploy it clean first", out.stderr)

    def suite_voided(self, repo):
        repo.stage("app/calc.py", CODE)
        self.assertEqual(repo.run("suite").returncode, 0)
        self.assertEqual(repo.gate("S-0001: code").returncode, 0)
        self.assertEqual(repo.run("migrate", FILE, "--dry-run").returncode, 0)
        return repo.run("migrate", FILE, "--apply")

    def test_apply_moves_suite_inputs(self):
        repo = self.repo(BEFORE)
        self.assertEqual(self.suite_voided(repo).returncode, 0)
        self.assertIn("no green suite record", repo.gate("S-0001: code").stderr)

    def test_failed_apply_still_moves_head(self):
        repo = self.repo(BEFORE)
        repo.write("control/FAIL", "x")
        (repo.root / "control" / "FAIL").unlink()
        out = repo.run("migrate", FILE, "--dry-run")
        self.assertEqual(out.returncode, 0)
        repo.stage("app/calc.py", CODE)
        self.assertEqual(repo.run("suite").returncode, 0)
        repo.write("control/FAIL", "x")
        self.assertEqual(repo.run("migrate", FILE, "--apply").returncode, 1)
        self.assertIn("no green suite record", repo.gate("S-0001: code").stderr)


if __name__ == "__main__":
    unittest.main()
