"""Tests for bin/harness + harness/cli.py: usage errors (design H-0001 §4.1). The Python-floor row moved to
tests/test_review_misc.py::FloorTest when code review LOW-8 deleted the env knob it drove."""
import unittest

from tests.support import SampleRepo


class CliTest(unittest.TestCase):
    def setUp(self):
        self.repo = SampleRepo()
        self.addCleanup(self.repo.close)

    def test_usage_exit_2(self):
        for args in (("frobnicate",), (), ("red",), ("keep",)):
            with self.subTest(args=args):
                self.assertEqual(self.repo.run(*args).returncode, 2)


if __name__ == "__main__":
    unittest.main()
