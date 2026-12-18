"""Test support: a throwaway git copy of tests/fixtures/sample_project, and the real bin/harness run against it.

Every subcommand test goes through SampleRepo — copy the sample, `git init` under an isolated HOME and git config
(no host config, hooks or identity leak in), commit, then run the REAL launcher as a subprocess and observe its
exit code, its stderr and the files it writes. `red_key` recomputes the record key with hashlib here, never with
the code under test (a test that derives its expected value from the code asserts nothing).
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[1]
BIN = HARNESS / "bin" / "harness"
SAMPLE = HARNESS / "tests" / "fixtures" / "sample_project"
JUNIT = HARNESS / "tests" / "fixtures" / "junit"


def red_key(rel, data):
    return hashlib.sha256(rel.encode() + b"\0" + data).hexdigest()


class SampleRepo:
    """A temp git repo holding the sample project; `toml` replaces its harness.toml before the first commit."""

    def __init__(self, toml=None, empty=False):
        self._tmp = tempfile.TemporaryDirectory(prefix="harness-test-")
        base = Path(self._tmp.name)
        self.root = base / "repo"
        self.tmpdir = base / "tmp"
        shutil.copytree(SAMPLE, self.root, ignore=(lambda d, names: names) if empty else None)
        (base / "home").mkdir()
        self.tmpdir.mkdir()
        self.env = self._env(base)
        if toml is not None:
            self.write("harness.toml", toml)
        self.git("init", "-q", "-b", "main")
        self.commit_raw("S-0001: sample project")

    def _env(self, base):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "HARNESS_", "CLAUDECODE"))}
        env.update(HOME=str(base / "home"), GIT_CONFIG_GLOBAL=str(base / "home" / ".gitconfig"),
                   GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", TMPDIR=str(self.tmpdir))
        return env

    def close(self):
        self._tmp.cleanup()

    def git(self, *args):
        out = subprocess.run(["git", *args], cwd=self.root, env=self.env, capture_output=True, text=True)
        if out.returncode:
            raise AssertionError(f"git {args} failed: {out.stderr}")
        return out.stdout.strip()

    def commit(self, message):
        """Commit everything as if through the gate: also writes the passed-gate record the hook would."""
        sha = self.commit_raw(message)
        passed = self.harness_dir() / "passed" / self.git("rev-parse", "HEAD^{tree}")
        passed.parent.mkdir(parents=True, exist_ok=True)
        passed.write_text("test fixture\n")
        return sha

    def commit_raw(self, message):
        """Commit everything with no hook and no passed-gate record (a --no-verify / plumbing commit)."""
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run(self, *args, env=None, stdin=None, timeout=120, cwd=None):
        full = dict(self.env, **(env or {}))
        return subprocess.run([sys.executable, str(BIN), *args], cwd=cwd or self.root, env=full, input=stdin,
                              capture_output=True, text=True, timeout=timeout)

    def gate(self, message="", env=None):
        return self.run("check-commit", "--dry-run", "-m", message, env=env)

    def stage(self, rel, text):
        self.write(rel, text)
        self.git("add", "--", rel)

    def suite_records(self):
        folder = self.harness_dir() / "suite"
        return sorted(p for p in folder.glob("*") if not p.name.startswith("last-")) if folder.is_dir() else []

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def harness_dir(self):
        return self.root / ".git" / "harness"

    def overrides(self):
        log = self.harness_dir() / "overrides.log"
        return log.read_text().splitlines() if log.is_file() else []

    def control(self, name):
        path = self.root / "control" / name
        return path.read_text() if path.is_file() else ""

    def record(self, rel):
        return self.harness_dir() / "red" / red_key(rel, (self.root / rel).read_bytes())


RED_TEST = '''"""A test file with one failing and one passing case."""
import unittest


class RedTest(unittest.TestCase):
    def test_fails(self):
        self.assertEqual(1, 2)

    def test_passes(self):
        self.assertEqual(1, 1)
'''

GREEN_TEST = '''"""A test file whose cases all pass."""
import unittest

from app.calc import add


class GreenTest(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(1, 1), 2)
'''

TOML = '''id_prefix = "S-"

[[runners]]
name = "unittest"
kind = "unittest"
tests = ["tests/test_*.py"]
run = "{run}"
suite = "{suite}"
timeout_s = {timeout}
{extra}
'''

UNITTEST_RUN = "python3 -I {harness}/harness/unittest_junit.py {junit} {file}"
SUITE = "python3 -m unittest discover -s tests -t . && test ! -e control/red"


def toml(run=UNITTEST_RUN, timeout=60, extra="", suite=SUITE):
    """Return a sample harness.toml with one unittest runner whose run / suite commands are given."""
    quote = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')  # noqa: E731
    return TOML.format(run=quote(run), suite=quote(suite), timeout=timeout, extra=extra)
