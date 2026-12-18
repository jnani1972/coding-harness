"""Tests for `harness guard`, the Claude Code PreToolUse hook on Bash, through the real launcher (design H-0001 §4.10).
Exit 2 blocks (one stderr line), 0 allows, 1 is the guard's own failure (non-blocking)."""
import json
import unittest

from tests.support import HARNESS, SampleRepo, toml

BLOCKED = (
    "sed -i x app/a.py", "echo x > app/a.py", "cat <<EOF > app/a.py\nhello\nEOF",
    "python3 -c \"open('app/a.py','w')\"", "git commit --no-verify", "git commit -nm x", "git reset --hard",
    "git push -f", "git stash", "git checkout .", "cat .env", "rm harness.toml", "echo FAILED > .git/harness/red/x",
    "touch .git/MERGE_HEAD", "cp x .git/hooks/commit-msg", "git -c core.hooksPath=/tmp commit -m x",
    "git commit-tree HEAD^{tree} -m x", "git update-ref refs/heads/main abc", "git replace a b",
    "HARNESS_FORCE_GATES=1 harness deploy b", "export HARNESS_FORCE_DIRTY=1",
    f"sed -i s/a/b/ {HARNESS}/harness/commit_gate.py",
)
ALLOWED = ("echo x > $TMPDIR/a", "grep -r x app/", 'git commit -m "no-verify text"', "sed -n 1p app/a.py",
           "git status")


class Case(unittest.TestCase):
    def repo(self, text=None):
        repo = SampleRepo(text)
        self.addCleanup(repo.close)
        return repo

    def guard(self, repo, command, tool="Bash", raw=None):
        payload = raw if raw is not None else json.dumps(
            {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(repo.root)})
        return repo.run("guard", stdin=payload)


class GuardTableTest(Case):
    def test_table(self):
        repo = self.repo()
        for command in BLOCKED:
            with self.subTest(blocked=command):
                out = self.guard(repo, command)
                self.assertEqual(out.returncode, 2, out.stderr)
                self.assertTrue(out.stderr.startswith("BLOCKED by harness guard: "), out.stderr)
        for command in ALLOWED:
            with self.subTest(allowed=command):
                out = self.guard(repo, command)
                self.assertEqual(out.returncode, 0, out.stderr)


class GuardTest(Case):
    def test_protected_and_unprotected_keys(self):
        repo = self.repo(toml(extra='[guard]\nprotected = ["/mnt/mirror"]\nunprotected = ["scratch"]\n'))
        self.assertEqual(self.guard(repo, "echo x > /mnt/mirror/a").returncode, 2)
        self.assertEqual(self.guard(repo, "echo x > scratch/a").returncode, 0)
        self.assertEqual(self.guard(repo, "echo x > app/a").returncode, 2)

    def test_project_refuse_rule_through_wrappers(self):
        rule = '[[guard.refuse]]\nargv = ["docker", "compose", "up"]\nwhy = "deploy only through harness deploy"\n'
        repo = self.repo(toml(extra=rule))
        out = self.guard(repo, "sudo -E docker compose up -d")
        self.assertEqual(out.returncode, 2)
        self.assertIn("deploy only through harness deploy", out.stderr)
        self.assertEqual(self.guard(repo, "docker compose ps").returncode, 0)

    def test_fails_open_on_bad_input(self):
        out = self.guard(self.repo(), None, raw="not json at all")
        self.assertEqual(out.returncode, 1)
        self.assertIn("not blocking", out.stderr)

    def test_crash_with_bypass_text_blocks(self):
        repo = self.repo()
        for command in ('git commit --no-verify -m "unterminated', 'HARNESS_FORCE_X=1 echo "unterminated'):
            with self.subTest(command=command):
                self.assertEqual(self.guard(repo, command).returncode, 2)
        out = self.guard(repo, 'echo "unterminated')
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("cannot parse", out.stderr)

    def test_non_bash_tool_ignored(self):
        self.assertEqual(self.guard(self.repo(), "rm harness.toml", tool="Edit").returncode, 0)


if __name__ == "__main__":
    unittest.main()
