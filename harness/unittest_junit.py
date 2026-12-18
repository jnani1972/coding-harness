"""Run ONE unittest file and write its JUnit XML report (design H-0001 §4.5) — stdlib unittest writes none.

Usage (a runner's `run` command, from the runner cwd): python3 -I {harness}/harness/unittest_junit.py {junit} {file}

Standalone on purpose (no harness imports): it runs as a script under `-I`. `-I` puts THIS script's directory at
`sys.path[0]` and drops the cwd, so the cwd REPLACES `sys.path[0]` — the test's own imports (`from app.calc …`)
resolve from the project, and the harness's own module names (`config`, `paths`, …) can never shadow a project
module. The file is loaded with `discover(start_dir=<its dir>, pattern=<its name>, top_level_dir=<cwd>)`, so its
module is dotted from the cwd (`tests.test_calc`), which is the classname junit.py maps back to the file.

Each case is written `<testcase classname="<module>.<Class>" name="<method>" file="<file>">` with `<failure>`,
`<error>` or `<skipped>`; an import error surfaces as unittest's `_FailedTest` with an `<error>` (and the suite's
`errors` count), which the harness refuses as a proof. A failure or error inside a `subTest` belongs to its test
(`_owner`: the `_SubTest`'s `test_case`) — recorded under the sub-test object, a test failing only in sub-tests was
written PASSED (found by the L2 dogfood red run); precedence error > failure > skipped. Exit 0 when every test
passed, 1 otherwise.
"""
import os
import sys
import unittest
import xml.etree.ElementTree as ET


class _Result(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.seen = []

    def startTest(self, test):
        super().startTest(test)
        self.seen.append(test)


def _owner(test):
    return getattr(test, "test_case", test)


def _words(result):
    words = {id(_owner(t)): "skipped" for t, _ in result.skipped}
    words.update({id(_owner(t)): "failure" for t in [t for t, _ in result.failures] + result.unexpectedSuccesses})
    words.update({id(_owner(t)): "error" for t, _ in result.errors})
    return words


def _case(suite, test, word, file):
    classname, _, name = test.id().rpartition(".")
    case = ET.SubElement(suite, "testcase", classname=classname, name=name, file=file)
    if word:
        ET.SubElement(case, word)


def write_report(path, file, result):
    """Write `result` as a JUnit report at `path`, every case attributed to `file`."""
    words = _words(result)
    tests = result.seen + [t for t, _ in result.errors if _owner(t) not in result.seen]
    suite = ET.Element("testsuite", name=file, tests=str(len(tests)), errors=str(len(result.errors)),
                       failures=str(len(result.failures)))
    for test in tests:
        _case(suite, test, words.get(id(test)), file)
    root = ET.Element("testsuites")
    root.append(suite)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def main(argv):
    """Run the file argv[2], write the report to argv[1]; return the exit code."""
    report, file = argv[1], argv[2]
    sys.path[0] = os.getcwd()
    path = os.path.abspath(file)
    suite = unittest.defaultTestLoader.discover(os.path.dirname(path), os.path.basename(path), os.getcwd())
    result = _Result()
    suite.run(result)
    write_report(report, file, result)
    for test, trace in result.failures + result.errors:
        print(f"{'FAIL' if (test, trace) in result.failures else 'ERROR'}: {test.id()}\n{trace}", file=sys.stderr)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
