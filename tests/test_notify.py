"""Tests for `harness notify`, the Claude Code Notification / Stop hook, through the real launcher (design H-0001
§4.10): the message reaches the command only through HARNESS_MESSAGE, and a notification never blocks a session."""
import json
import unittest

from tests.support import SampleRepo, toml

CAPTURE = 'python3 -c \\"import os; open(\'control/msg\', \'w\').write(os.environ[\'HARNESS_MESSAGE\'])\\"'


class NotifyTest(unittest.TestCase):
    def repo(self, command=None):
        repo = SampleRepo(toml(extra=f'[notify]\ncommand = "{command}"\n') if command else None)
        self.addCleanup(repo.close)
        (repo.root / "control").mkdir(exist_ok=True)
        return repo

    def notify(self, repo, payload):
        return repo.run("notify", stdin=json.dumps(dict(payload, cwd=str(repo.root))))

    def test_runs_command_with_message_in_env(self):
        repo = self.repo(CAPTURE)
        out = self.notify(repo, {"hook_event_name": "Notification", "message": "needs you $(touch control/owned)"})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(repo.control("msg"), f"{repo.root.name}: needs you $(touch control/owned)")
        self.assertFalse((repo.root / "control" / "owned").exists())
        self.notify(repo, {"hook_event_name": "Stop"})
        self.assertEqual(repo.control("msg"), f"{repo.root.name}: finished — waiting on you")

    def test_no_command_and_failing_command_exit_0(self):
        self.assertEqual(self.notify(self.repo(), {"hook_event_name": "Stop"}).returncode, 0)
        failing = self.repo("exit 1")
        self.assertEqual(self.notify(failing, {"hook_event_name": "Stop"}).returncode, 0)


if __name__ == "__main__":
    unittest.main()
