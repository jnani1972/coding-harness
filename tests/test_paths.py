"""Tests for harness/paths.py: the glob grammar and the one gated() predicate (design H-0001 §4.2, option F1)."""
import unittest

from tests.support import SAMPLE


class GlobTest(unittest.TestCase):
    def test_star_does_not_cross_slash_and_doublestar_does(self):
        from harness.paths import glob_match
        self.assertFalse(glob_match("app/*.py", "app/x/y.py"))
        self.assertTrue(glob_match("app/*.py", "app/y.py"))
        self.assertTrue(glob_match("app/**/*.py", "app/y.py"))
        self.assertTrue(glob_match("app/**/*.py", "app/x/y.py"))
        self.assertFalse(glob_match("app/?.py", "app/ab.py"))


class GatedTest(unittest.TestCase):
    def test_everything_gated_except_ungated_and_toml_always(self):
        from harness import config
        from harness.paths import gated
        text = (SAMPLE / "harness.toml").read_text()
        cfg = config.parse(text)
        for path in ("tests/conftest.py", "app/a.py", "Makefile", "harness.toml"):
            self.assertTrue(gated(cfg, path), path)
        for path in ("design/x.md", "README.md", "deferred-items.md", "docs/deep/n.md"):
            self.assertFalse(gated(cfg, path), path)
        listed = config.parse('ungated = ["harness.toml", "**/*.md"]\n' + text)
        self.assertTrue(gated(listed, "harness.toml"))
        self.assertFalse(gated(listed, "x.md"))


if __name__ == "__main__":
    unittest.main()
