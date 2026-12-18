"""Tests for `harness init` through the real launcher (design H-0001 §4.11): what it installs into a project, that
it is idempotent, that it keeps what it does not own, and that the guard command it installs never blocks when the
harness is missing."""
import json
import os
import subprocess
import unittest

from tests.support import HARNESS, SampleRepo


class InitTest(unittest.TestCase):
    def project(self):
        repo = SampleRepo(empty=True)
        self.addCleanup(repo.close)
        return repo

    def settings(self, repo):
        return json.loads((repo.root / ".claude" / "settings.json").read_text())

    def snapshot(self, repo):
        out = {}
        for path in sorted(repo.root.rglob("*")):
            if path.is_symlink():
                out[str(path)] = "-> " + os.readlink(path)
            elif path.is_file() and "objects" not in path.parts and path.name not in ("index", "ORIG_HEAD"):
                out[str(path)] = path.read_bytes()
        return out

    def test_fresh_project_gets_everything(self):
        repo = self.project()
        out = repo.run("init")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('id_prefix = "TODO"', (repo.root / "harness.toml").read_text())
        self.assertEqual(os.readlink(repo.root / ".git" / "hooks" / "commit-msg"), str(HARNESS / "hooks" / "commit-msg"))
        self.assertEqual(os.readlink(repo.root / ".claude" / "skills" / "workflow"), str(HARNESS / "skills" / "workflow"))
        settings = self.settings(repo)
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["matcher"], "Bash")
        self.assertIn("guard", settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
        for event in ("Notification", "Stop"):
            self.assertIn("notify", settings["hooks"][event][0]["hooks"][0]["command"])
        self.assertIn("Edit(/harness.toml)", settings["permissions"]["ask"])
        self.assertIn("Write(/.git/**)", settings["permissions"]["deny"])
        self.assertIn(f"Edit(/{HARNESS}/**)", settings["permissions"]["deny"])
        self.assertTrue((repo.root / ".git" / "harness").is_dir())
        self.assertTrue((repo.root / "design").is_dir())
        self.assertEqual((repo.root / "deferred-items.md").read_text(),
                         (HARNESS / "templates" / "deferred-items.md").read_text())

    def test_installed_guard_command_exits_1_when_harness_missing(self):
        repo = self.project()
        self.assertEqual(repo.run("init").returncode, 0)
        command = self.settings(repo)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        moved = command.replace(str(HARNESS), str(repo.tmpdir / "gone"))
        out = subprocess.run(["bash", "-c", moved], input="{}", capture_output=True, text=True)
        self.assertEqual(out.returncode, 1, out.stderr)
        self.assertIn("not blocking", out.stderr)
        live = subprocess.run(["bash", "-c", command], capture_output=True, text=True, input=json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": "git commit --no-verify"}, "cwd": str(repo.root)}))
        self.assertEqual(live.returncode, 2, live.stderr)

    def test_second_run_changes_nothing(self):
        repo = self.project()
        self.assertEqual(repo.run("init").returncode, 0)
        before = self.snapshot(repo)
        out = repo.run("init")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("kept", out.stdout)
        self.assertEqual(self.snapshot(repo), before)

    def test_existing_settings_keys_preserved(self):
        repo = self.project()
        mine = {"model": "x", "hooks": {"PreToolUse": [{"matcher": "Edit", "hooks": [{"type": "command",
                                                                                     "command": "true"}]}]},
                "permissions": {"allow": ["Bash(ls:*)"]}}
        repo.write(".claude/settings.json", json.dumps(mine))
        self.assertEqual(repo.run("init").returncode, 0)
        settings = self.settings(repo)
        self.assertEqual(settings["model"], "x")
        self.assertEqual(settings["permissions"]["allow"], ["Bash(ls:*)"])
        self.assertEqual(settings["hooks"]["PreToolUse"][0], mine["hooks"]["PreToolUse"][0])
        self.assertEqual(len(settings["hooks"]["PreToolUse"]), 2)

    def test_foreign_hook_and_hookspath_left_alone(self):
        repo = self.project()
        hook = repo.write(".git/hooks/commit-msg", "#!/bin/sh\nexit 0\n")
        out = repo.run("init")
        self.assertEqual(out.returncode, 1)
        self.assertIn("an existing commit-msg hook; merge it by hand", out.stderr)
        self.assertEqual(hook.read_text(), "#!/bin/sh\nexit 0\n")
        self.assertTrue((repo.root / "harness.toml").is_file())
        other = self.project()
        other.git("config", "core.hooksPath", "githooks")
        out = other.run("init")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("core.hooksPath is githooks", out.stdout)
        self.assertFalse(os.path.lexists(other.root / ".git" / "hooks" / "commit-msg"))


if __name__ == "__main__":
    unittest.main()
