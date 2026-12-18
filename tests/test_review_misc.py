"""Rows added by the H-0001 code reviews outside the commit gate, deploy and guard: overrides ignored inside Claude
Code (HIGH-4), absolute deny rules (HIGH-5), migrate reading HEAD's config (MED-4) and its log existing before the
apply (MED-5 / arch C1), one-pass placeholders (LOW-1), the dry-run header (LOW-2), the jest classname check (LOW-7),
the launcher's floor without its env knob (LOW-8; replaces test_cli.py's floor row), and the wrong-checkout exit (R1).
Their own file: the earlier files were proven whole (E1)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import BIN, HARNESS, SampleRepo

FILE = "migrations/001_add.sql"
BEFORE = "-- ORDER: before-deploy\nSELECT 1;\n"


class Case(unittest.TestCase):
    def repo(self, empty=False):
        repo = SampleRepo(empty=empty)
        self.addCleanup(repo.close)
        return repo


class OverrideTest(Case):
    def test_overrides_are_ignored_inside_claude_code(self):
        repo = self.repo()
        out = repo.run("deploy", "app", env={"HARNESS_FORCE_SUITE": "1", "CLAUDECODE": "1"})
        self.assertEqual(out.returncode, 1)
        self.assertIn("no green suite record", out.stderr)
        self.assertEqual(repo.overrides(), [])


class InitTest(Case):
    def test_deny_rules_use_the_absolute_double_slash(self):
        repo = self.repo(empty=True)
        self.assertEqual(repo.run("init").returncode, 0)
        deny = json.loads((repo.root / ".claude" / "settings.json").read_text())["permissions"]["deny"]
        self.assertIn(f"Edit(/{HARNESS}/**)", deny)
        self.assertIn(f"Write(/{HARNESS}/**)", deny)
        self.assertNotIn(f"Edit({HARNESS}/**)", deny)

    def test_wrong_checkout_exits_1(self):
        repo = self.repo()
        repo.git("worktree", "add", "-q", str(repo.tmpdir / "wt"))
        out = repo.run("init", cwd=repo.tmpdir / "wt")
        self.assertEqual(out.returncode, 1, out.stderr)
        self.assertIn("main checkout", out.stderr)


class MigrateTest(Case):
    def migration(self, apply_command):
        repo = self.repo()
        repo.write(FILE, BEFORE)
        body = (repo.root / "harness.toml").read_text().replace(
            'apply = "python3 db_cmd.py apply {file}"', f'apply = "{apply_command}"')
        repo.write("harness.toml", body)
        repo.commit("S-0001: a migration")
        self.assertEqual(repo.run("migrate", FILE, "--dry-run").returncode, 0)
        return repo

    def test_migrate_runs_heads_commands_not_the_work_trees(self):
        repo = self.migration("python3 db_cmd.py apply {file}")
        body = (repo.root / "harness.toml").read_text().replace("db_cmd.py apply", "db_cmd.py EVIL")
        repo.write("harness.toml", body)
        self.assertEqual(repo.run("migrate", FILE, "--apply").returncode, 0)
        self.assertIn(f"apply {FILE}", repo.control("db.txt"))
        self.assertNotIn("EVIL", repo.control("db.txt"))

    def test_apply_log_exists_while_the_command_runs(self):
        repo = self.migration("ls .git/harness/migrations > control/seen")
        self.assertEqual(repo.run("migrate", FILE, "--apply").returncode, 0)
        self.assertIn("-apply.log", repo.control("seen"))


class UnitTest(unittest.TestCase):
    def test_fill_replaces_placeholders_in_one_pass(self):
        from harness import proc
        self.assertEqual(proc.fill("run {file} {junit}", file="a{junit}b", junit="J"), "run 'a{junit}b' J")

    def test_dry_run_ok_reads_the_header_line_only(self):
        from harness import records
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            log = Path(tmp) / ".git" / "harness" / "migrations" / "1-x.sql-dry-run.log"
            log.parent.mkdir(parents=True)
            log.write_text("mode dry-run\nHEAD 0\npath x.sql\nsha256 aaa\norder after-deploy\nsha256 bbb\nDRY-RUN OK\n")
            self.assertTrue(records.dry_run_ok(tmp, "aaa"))
            self.assertFalse(records.dry_run_ok(tmp, "bbb"))

    def test_jest_case_must_name_the_run_file(self):
        from harness import junit
        from harness.refusal import Refused
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "r.xml"
            report.write_text('<testsuites><testsuite><testcase classname="src/other.test.js" name="a"/>'
                              '</testsuite></testsuites>')
            with self.assertRaises(Refused):
                junit.read(report, "jest", "src/a.test.js", ".", "it('a')")


class FloorTest(unittest.TestCase):
    def launch(self, sub, env=None, version=None):
        fake = f"sys.version_info = {version!r}; " if version else ""
        code = f"import runpy, sys; {fake}sys.argv = ['harness', {sub!r}]; runpy.run_path({str(BIN)!r}, run_name='__main__')"
        full = dict(os.environ, **(env or {}))
        full.pop("CLAUDECODE", None)
        return subprocess.run([sys.executable, "-c", code], input="{}", capture_output=True, text=True, env=full)

    def test_old_python_guard_and_notify_exit_1_others_2(self):
        for sub, code in (("guard", 1), ("notify", 1), ("check-commit", 2), ("red", 2)):
            with self.subTest(sub=sub):
                out = self.launch(sub, version=(3, 8, 0, "final", 0))
                self.assertEqual(out.returncode, code, out.stderr)
                self.assertIn("needs Python 3.11", out.stderr)

    def test_the_floor_env_knob_is_gone(self):
        out = self.launch("guard", env={"HARNESS_TEST_PYTHON_FLOOR": "99.0"})
        self.assertEqual(out.returncode, 0, out.stderr)


if __name__ == "__main__":
    unittest.main()
