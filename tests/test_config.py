"""Tests for harness/config.py through the real launcher: a bad harness.toml exits 2 naming its fault (§4.2)."""
import unittest

from tests.support import SampleRepo, toml


class ConfigTest(unittest.TestCase):
    def run_red(self, text, file="tests/test_calc.py"):
        repo = SampleRepo(text)
        self.addCleanup(repo.close)
        return repo.run("red", file)

    def test_unknown_key_is_refused(self):
        out = self.run_red(toml(extra="[standards]\nmax_lenght = 3\n"))
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("standards.max_lenght", out.stderr)

    def test_todo_value_is_refused(self):
        out = self.run_red(toml().replace('id_prefix = "S-"', 'id_prefix = "TODO"'))
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("id_prefix", out.stderr)
        self.assertIn("TODO", out.stderr)

    def test_file_in_two_runners_is_refused(self):
        second = '[[runners]]\nname = "other"\nkind = "unittest"\ntests = ["tests/**/*.py"]\n' \
                 'run = "true"\nsuite = "true"\n'
        out = self.run_red(toml(extra=second))
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("two runners", out.stderr)

    def test_red_on_unsupported_kind_exits_2(self):
        out = self.run_red(toml().replace('kind = "unittest"', 'kind = "nextest"'))
        self.assertEqual(out.returncode, 2, out.stderr)
        self.assertIn("not a test file of any red-capable runner", out.stderr)


if __name__ == "__main__":
    unittest.main()
