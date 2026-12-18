"""Tests for harness/standards.py through the real launcher: budgets, elif chains, body comments, the header
block, and the no-argument mode that judges staged blobs (design H-0001 §4.6 `standards`)."""
import unittest

from tests.support import SampleRepo

HEADER = '"""Header block."""\n'


def function(name, lines):
    body = "".join(f"    x{i} = {i}\n" for i in range(lines - 2))
    return f"def {name}():\n{body}    return 0\n"


def nested(depth):
    lines, pad = ["def deep():\n"], "    "
    for level in range(depth):
        lines.append(f"{pad}if x{level}:\n")
        pad += "    "
    return "".join(lines) + f"{pad}return 1\n"


class StandardsTest(unittest.TestCase):
    def setUp(self):
        self.repo = SampleRepo()
        self.addCleanup(self.repo.close)

    def judge(self, text, rel="app/judged.py"):
        self.repo.write(rel, text)
        return self.repo.run("standards", rel)

    def test_budgets(self):
        out = self.judge(HEADER + function("long", 26) + "\n\n" + nested(3))
        self.assertEqual(out.returncode, 1)
        self.assertIn("long: 26 lines (budget 25)", out.stdout)
        self.assertIn("deep: nesting 3 (budget 2)", out.stdout)
        ok = self.judge(HEADER + function("fits", 25) + "\n\n" + nested(2))
        self.assertEqual(ok.returncode, 0, ok.stdout)

    def test_elif_chain_is_one_level(self):
        chain = "".join(f"        {'if' if i == 0 else 'elif'} x == {i}:\n            y = {i}\n" for i in range(10))
        out = self.judge(HEADER + "def chain(xs):\n    for x in xs:\n" + chain + "    return 0\n")
        self.assertEqual(out.returncode, 0, out.stdout)

    def test_comment_in_body_vs_marker_vs_string(self):
        out = self.judge(HEADER + 'def f():\n    # why\n    a = "#"  # noqa\n    return a\n')
        self.assertEqual(out.returncode, 1)
        self.assertIn("app/judged.py:3 comment inside a body", out.stdout)
        self.assertEqual(out.stdout.count("comment inside a body"), 1, out.stdout)

    def test_missing_header_reported(self):
        out = self.judge("def f():\n    return 1\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("app/judged.py: no header block", out.stdout)
        self.assertEqual(self.judge("def f():\n    return 1\n", "app/__init__.py").returncode, 0)

    def test_no_args_judges_staged_files(self):
        self.repo.write("app/staged.py", "def f():\n    return 1\n")
        self.repo.git("add", "app/staged.py")
        self.repo.write("app/unstaged.py", "def g():\n    return 1\n")
        out = self.repo.run("standards")
        self.assertEqual(out.returncode, 1)
        self.assertIn("app/staged.py: no header block", out.stdout)
        self.assertNotIn("unstaged", out.stdout)


if __name__ == "__main__":
    unittest.main()
