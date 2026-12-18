"""The sample project's committed test: green at HEAD; imports app.calc from the runner's cwd."""
import unittest

from app.calc import add


class CalcTest(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
