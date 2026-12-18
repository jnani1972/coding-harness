"""check-commit D3 judges a completion CLAIM — a status this commit CHANGES to IMPLEMENTED / DEPLOYED / CLOSED — not
every finished doc a commit touches (design H-0001 §4.6 D3). Its own file: the row was added after test_commit_gate.py
was proven, and a file is proven as a whole (E1). Proven red against the mutant "judge every finished doc"."""
import unittest

from tests.support import SampleRepo

OTHER = "design/S-0002-other.md"


class ClaimTest(unittest.TestCase):
    def test_unchanged_done_status_is_not_rejudged(self):
        repo = SampleRepo()
        self.addCleanup(repo.close)
        text = (repo.root / OTHER).read_text().replace("status: DESIGN", "status: CLOSED")
        repo.write(OTHER, text)
        repo.commit("S-0002: closed long ago, reviews never filled")
        repo.stage(OTHER, text + "\nA later note.\n")
        out = repo.gate("S-0002: a note on a closed item")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        repo.stage(OTHER, text.replace("status: CLOSED", "status: DESIGN"))
        repo.commit("S-0002: reopened")
        repo.stage(OTHER, text)
        self.assertIn("claims CLOSED while", repo.gate("S-0002: closed again").stderr)


if __name__ == "__main__":
    unittest.main()
