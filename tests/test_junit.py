"""Tests for harness/junit.py: each runner kind's JUnit report → test ids, and every refusal (design H-0001 §4.5).

Reports are the captured (or, where marked VERIFY in the fixture, hand-written) files under fixtures/junit/. The
SOURCE_* texts are the test files those reports came from — case_defined reads them. Harness modules are imported
inside test bodies so a missing name fails the test, not the collection.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import HARNESS, JUNIT

SOURCE_X = '''import pytest

class TestC:
    @pytest.mark.parametrize("v", [1])
    def test_y(self, v):
        assert v == 2

@pytest.mark.parametrize("n", [1, 2])
def test_p(n):
    assert n == 1

def test_z():
    pass
'''
SOURCE_VITEST = "describe('outer', () => { describe('inner', () => { it('does x', ...) }); it('does y') })\n" \
                "it('top level')\n"
SOURCE_JEST = "describe('outer', () => { it('does x'); it('does z') })\nit('does y')\n"
SOURCE_SUB = '''import unittest


class SubTest(unittest.TestCase):
    def test_sub(self):
        with self.subTest(n=1):
            self.assertEqual(1, 2)
'''
SOURCE_GO ="package calc\n\nfunc TestAdd(t *testing.T) {\n\tt.Run(\"zero\", nil)\n}\n"


SCRATCH = tempfile.TemporaryDirectory(prefix="harness-test-junit-")


def tearDownModule():
    SCRATCH.cleanup()


def scratch():
    return Path(tempfile.mkdtemp(dir=SCRATCH.name))


def read(name, kind, file, cwd=".", text=SOURCE_X):
    from harness import junit
    return [tuple(o) for o in junit.read(JUNIT / name, kind, file, cwd, text)]


def write_report(body):
    path = scratch() / "report.xml"
    path.write_text(f'<?xml version="1.0"?><testsuites><testsuite name="s">{body}</testsuite></testsuites>')
    return path


PYTEST_IDS = [("tests/test_x.py::TestC::test_y[1]", "FAILED"), ("tests/test_x.py::test_p[1]", "PASSED"),
              ("tests/test_x.py::test_p[2]", "FAILED"), ("tests/test_x.py::test_z", "PASSED")]


class MapTest(unittest.TestCase):
    def test_pytest_xunit1_class_and_module_ids(self):
        self.assertEqual(read("pytest_xunit1.xml", "pytest", "tests/test_x.py"), PYTEST_IDS)

    def test_pytest_xunit2_without_file_attribute(self):
        self.assertEqual(read("pytest_xunit2.xml", "pytest", "tests/test_x.py"), PYTEST_IDS)

    def test_pytest_rootdir_differs_from_cwd(self):
        ids = read("pytest_rootdir.xml", "pytest", "backend/tests/test_x.py", cwd="backend")
        self.assertIn(("backend/tests/test_x.py::TestC::test_y[1]", "FAILED"), ids)
        self.assertIn(("backend/tests/test_x.py::test_z", "PASSED"), ids)

    def test_vitest_title_path_ids(self):
        self.assertEqual(read("vitest.xml", "vitest", "frontend/src/a.test.js", "frontend", SOURCE_VITEST), [
            ("frontend/src/a.test.js::outer > inner > does x", "FAILED"),
            ("frontend/src/a.test.js::outer > does y", "PASSED"),
            ("frontend/src/a.test.js::top level", "PASSED")])

    def test_jest_junit_stated_config_ids(self):
        ids = read("jest_junit.xml", "jest", "src/a.test.js", ".", SOURCE_JEST)
        self.assertIn(("src/a.test.js::outer > does x", "FAILED"), ids)
        self.assertIn(("src/a.test.js::does y", "PASSED"), ids)

    def test_gotestsum_package_cases_filtered_to_file(self):
        self.assertEqual(read("gotestsum.xml", "gotestsum", "calc/calc_test.go", ".", SOURCE_GO), [
            ("calc/calc_test.go::TestAdd/zero", "FAILED"), ("calc/calc_test.go::TestAdd", "FAILED")])

    def test_unittest_junit_ids_and_imports(self):
        out = scratch() / "r.xml"
        cwd = HARNESS / "tests" / "fixtures" / "sample_project"
        run = subprocess.run([sys.executable, "-I", str(HARNESS / "harness" / "unittest_junit.py"), str(out),
                              "tests/test_calc.py"], cwd=cwd, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        from harness import junit
        ids = [tuple(o) for o in junit.read(out, "unittest", "tests/test_calc.py", ".",
                                            (cwd / "tests" / "test_calc.py").read_text())]
        self.assertEqual(ids, [("tests/test_calc.py::CalcTest::test_add", "PASSED")])

    def test_unittest_junit_subtest_failure_fails_its_test(self):
        cwd = scratch()
        (cwd / "tests").mkdir()
        (cwd / "tests" / "__init__.py").write_text("")
        (cwd / "tests" / "test_sub.py").write_text(SOURCE_SUB)
        out = cwd / "r.xml"
        run = subprocess.run([sys.executable, "-I", str(HARNESS / "harness" / "unittest_junit.py"), str(out),
                              "tests/test_sub.py"], cwd=cwd, capture_output=True, text=True)
        self.assertEqual(run.returncode, 1, run.stderr)
        from harness import junit
        ids = [tuple(o) for o in junit.read(out, "unittest", "tests/test_sub.py", ".", SOURCE_SUB)]
        self.assertEqual(ids, [("tests/test_sub.py::SubTest::test_sub", "FAILED")])


class RefuseTest(unittest.TestCase):
    def refuses(self, path, kind="pytest", file="tests/test_x.py", cwd=".", text=SOURCE_X, says=""):
        from harness import junit
        from harness.refusal import Refused
        with self.assertRaises(Refused) as ctx:
            junit.read(path, kind, file, cwd, text)
        self.assertIn(says, str(ctx.exception))

    def test_error_element_refuses(self):
        self.refuses(write_report('<testcase classname="tests.test_x" name="test_z"><error/></testcase>'),
                     says="not a proof")

    def test_load_error_reported_as_failure_refuses(self):
        cases = [("pytest_load_error.xml", "pytest", "tests/test_load.py", "import nosuchmodule\n"),
                 ("vitest_load_error.xml", "vitest", "src/load.test.js", "import x from './nope.js'\nit('a')\n"),
                 ("jest_load_error.xml", "jest", "src/a.test.js", SOURCE_JEST),
                 ("gotestsum_load_error.xml", "gotestsum", "calc/calc_test.go", SOURCE_GO),
                 ("unittest_load_error.xml", "unittest", "tests/test_broken.py", "import nosuchmodule\n")]
        for name, kind, file, text in cases:
            with self.subTest(kind=kind):
                self.refuses(JUNIT / name, kind, file, ".", text, says="no record")

    def test_other_file_attribute_refuses(self):
        self.refuses(write_report('<testcase classname="tests.test_x" name="test_z" file="tests/test_o.py"/>'),
                     says="attributes a test to tests/test_o.py")

    def test_duplicate_id_refuses(self):
        case = '<testcase classname="tests.test_x" name="test_z"/>'
        self.refuses(write_report(case + case), says="duplicate test id tests/test_x.py::test_z")

    def test_newline_in_name_refuses(self):
        self.refuses(write_report('<testcase classname="tests.test_x" name="test_z&#10;x"/>'), says="newline")

    def test_missing_report_refuses(self):
        self.refuses(scratch() / "none.xml", says="does the runner's run command write it?")


if __name__ == "__main__":
    unittest.main()
