"""Rows added by the H-0001 code reviews against the guard: hook skips (HIGH-2), path resolution (HIGH-3), quoted
overrides (HIGH-4), parse errors block (MED-1), `unprotected` covering the repo (MED-4), the dot-glob false positive
(LOW-6), every command family (LOW-9), deep nesting (arch G1), reverting gate files (G2). Their own file:
test_guard.py was proven whole (E1). Ceiling (owner's threat model, §14): mistakes and shortcuts, not a hostile agent."""
import json
import os
import unittest

from tests.support import HARNESS, SampleRepo, toml

NESTED = 'git commit --no-verify -m x'


def nest(command, depth):
    for _ in range(depth):
        command = "bash -c " + json.dumps(command)
    return command


class Case(unittest.TestCase):
    def repo(self, text=None):
        repo = SampleRepo(text)
        self.addCleanup(repo.close)
        return repo

    def guard(self, repo, command):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(repo.root)})
        return repo.run("guard", stdin=payload)


class ReviewGuardTableTest(Case):
    def blocked(self, repo):
        link = repo.tmpdir / "g"
        os.symlink(repo.root / ".git", link)
        up = os.path.relpath(repo.root, "/tmp")
        return (
            "git commit --no-verif -m x", "git commit --no-v -m x",
            "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
            "export GIT_CONFIG_PARAMETERS=\"'core.hookspath=/x'\"", "git update-index --assume-unchanged app/calc.py",
            "chmod -x .git/hooks/commit-msg", "chmod 000 harness.toml", f"echo x > {link}/harness/red/k",
            f"cd /tmp && echo x > {up}/.git/harness/red/k", "cp f --target-directory=.git/harness/red",
            "cp -t.git/harness/red f", "tar -xf f.tar -C .git/harness", "unzip x.zip -d .git/hooks",
            "find .git/harness -name '*' -delete", r"find . -name '*.py' -exec sed -i s/a/b/ {} \;",
            "echo 'open(\".git/harness/x\",\"w\")' | python3", "printf 'echo x > .git/hooks/commit-msg' | bash",
            "eval 'echo x > .git/hooks/commit-msg'", "env HARNESS_FORC''E_INCIDENT=1 git commit -m x",
            f"echo $'it\\'s' ; cp /tmp/f {HARNESS}/harness/cli.py", nest(NESTED, 6),
            "git restore harness.toml", "git checkout HEAD -- harness.toml", "git restore --source=HEAD~3 harness.toml",
            "git checkout -- .claude/settings.json", "dd if=x of=app/a.py", "curl -o app/a.py http://example.invalid",
            "wget -O app/a.py http://example.invalid", "ruff format", "black app", "prettier --write app",
            "ln -sf x app/a.py", "awk -i inplace '{print}' app/a.py", "perl -pi -e s/a/b/ app/a.py",
            'echo "$(rm harness.toml)"', "tee app/a.py < /dev/null", "truncate -s 0 app/calc.py",
        )

    def test_review_table(self):
        repo = self.repo()
        for command in self.blocked(repo):
            with self.subTest(blocked=command):
                out = self.guard(repo, command)
                self.assertEqual(out.returncode, 2, out.stderr)
        for command in ("find . -name '*.py'", "find .git/harness -name '*'", "cd app && ls", "cat app/calc.py | grep x",
                        "git restore --staged app/calc.py", "ruff check app", "black --check app"):
            with self.subTest(allowed=command):
                self.assertEqual(self.guard(repo, command).returncode, 0, self.guard(repo, command).stderr)

    def test_dot_glob_false_positive_names_the_real_reason(self):
        out = self.guard(self.repo(), "find .git/harness -name '*' -delete")
        self.assertNotIn("secrets", out.stderr)


class UnprotectedTest(Case):
    def test_unprotected_covering_the_repo_is_refused(self):
        for entry in (".", ".git", "harness.toml"):
            with self.subTest(entry=entry):
                repo = self.repo(toml(extra=f'[guard]\nunprotected = ["{entry}"]\n'))
                self.assertEqual(self.guard(repo, "echo x > app/a.py").returncode, 2)
                self.assertIn("unprotected", repo.run("standards").stderr)


if __name__ == "__main__":
    unittest.main()
