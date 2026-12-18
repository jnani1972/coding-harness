"""Two rows added after the review-fold mutation spot-check found surviving mutants in rows already proven
(test_review_commit.py's citation row passed with the ID check deleted; test_review_guard.py's table passed with
`cd` tracking deleted). Their own file (E1); each proven red against its mutant, then the mutant reverted."""
import json
import unittest

from tests.support import SampleRepo

CODE = '"""Changed code."""\n\n\ndef add(a, b):\n    return b + a\n'
DOC = "design/S-0001-sample.md"


class MoreTest(unittest.TestCase):
    def repo(self):
        repo = SampleRepo()
        self.addCleanup(repo.close)
        return repo

    def test_citation_under_design_dir_must_name_the_item(self):
        repo = self.repo()
        body = (repo.root / DOC).read_text().replace("design/reviews/S-0001-review.md", "design/S-0002-other.md")
        repo.stage(DOC, body)
        repo.stage("app/calc.py", CODE)
        self.assertEqual(repo.run("suite").returncode, 0)
        out = repo.gate("S-0001: code")
        self.assertIn("cites no review report", out.stdout + out.stderr)

    def test_cd_moves_the_cwd_for_later_segments(self):
        repo = self.repo()

        def guard(command):
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(repo.root)}
            return repo.run("guard", stdin=json.dumps(payload)).returncode

        deep = repo.tmpdir / "deep"
        self.assertEqual(guard(f"cd {deep} && echo x > ../../repo/.git/harness/red/k"), 2)
        self.assertEqual(guard(f"cd {repo.tmpdir} && echo x > scratch.txt"), 0)


if __name__ == "__main__":
    unittest.main()
