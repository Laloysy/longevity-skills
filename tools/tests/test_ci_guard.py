"""tools/ci/guard.py: the repository is clean, every rule fires on a planted line, benign uses pass,
and the overlap check finds a shared fragment. All planted text is synthetic and built at run time."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tools.ci import guard  # noqa: E402

U = "un" + "certain"
PLANTED = [
    "see item LB-" + "0421 for details",
    "drug cases from " + "J" + "archow et al.",
    "这是" + "考" + "场" + "上的写法",
    "这道" + "考" + "题",
    '{"week' + '_6": 3.1}',
    "visit: follow" + "_up",
    "if unsure, emit " + U,
    '"answer": "' + U + '"',
    'verdict = "' + U + '"',
    "value " + "cannot" + "_tell",
    'if reply == "' + U + '":',
    "always answer " + U + " when in doubt",
]
BENIGN = [
    "--" + U + " F003,F004",
    '"' + U + '": bool(x)',
    "provenance_" + U + " = True",
    "a wide honest range beats a narrow guess; say how " + U + " it is",
    "follow the steps below",
    "week 6 of the trial",
]
SENTENCE = ("Synthetic guard fixture sentence that is long enough to be hashed as one fragment of text here")


class RepositoryIsClean(unittest.TestCase):
    def test_no_forbidden_text(self) -> None:
        self.assertEqual(guard.forbidden(), [])


class Rules(unittest.TestCase):
    def scan(self, lines):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent").mkdir()
            (root / "agent" / "x.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
            (root / "data").mkdir()
            (root / "data" / "benchmarks.json").write_text(lines[0], encoding="utf-8")  # excluded
            return guard.forbidden(root)

    def test_every_planted_line_is_found(self) -> None:
        for line in PLANTED:
            self.assertGreaterEqual(len(self.scan([line])), 1, line)

    def test_benign_lines_pass(self) -> None:
        for line in BENIGN:
            self.assertEqual(self.scan([line]), [], line)

    def test_excluded_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            (root / "data" / "benchmarks.json").write_text(PLANTED[0], encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "notes.md").write_text(PLANTED[1], encoding="utf-8")
            self.assertEqual(guard.forbidden(root), [])


class Overlap(unittest.TestCase):
    def make(self, tmp: Path, repo_text: str, with_parquet: bool = False):
        home, root = tmp / "home", tmp / "repo"
        (home / "longevity-bench-eval" / "jarchow").mkdir(parents=True)
        (home / "longevity-bench-eval" / "jarchow" / "benchmark_longevity_data.yaml").write_text(
            "cases:\n  - text: " + SENTENCE + "\n", encoding="utf-8")
        if with_parquet:
            import pyarrow as pa
            import pyarrow.parquet as pq
            (home / "longevity-bench-eval" / "data" / "benchmark").mkdir(parents=True)
            table = pa.table({"messages": [[{"role": "user", "content": "Another synthetic parquet sentence, also long enough to count as a fragment."}]]})
            table = table.replace_schema_metadata({"canary": "SYNTHETIC CANARY 7f3a"})
            pq.write_table(table, home / "longevity-bench-eval" / "data" / "benchmark" / "x.parquet")
        (root / "agent").mkdir(parents=True)
        (root / "agent" / "a.json").write_text(repo_text, encoding="utf-8")
        return root, home

    def test_shared_fragment_is_found_inside_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, home = self.make(Path(tmp), json.dumps({"prompt": "Intro line.\n" + SENTENCE + "\nmore"}))
            findings, _, n = guard.overlap(root, home)
            self.assertGreaterEqual(n, 1)
            self.assertEqual(len(findings), 1)
            self.assertNotIn(SENTENCE.casefold(), findings[0].casefold())  # never echoes the text

    def test_unrelated_text_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, home = self.make(Path(tmp), "A completely different sentence that is also quite long, about blood pressure.")
            self.assertEqual(guard.overlap(root, home)[0], [])

    def test_no_benchmark_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            findings, notes, n = guard.overlap(Path(tmp), Path(tmp))
            self.assertEqual((findings, n), ([], 0))
            self.assertTrue(notes)

    def test_parquet_text_and_canary(self) -> None:
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            self.skipTest("pyarrow not installed")
        with tempfile.TemporaryDirectory() as tmp:
            text = "x\nAnother synthetic parquet sentence, also long enough to count as a fragment.\nsynthetic canary 7F3A\n"
            root, home = self.make(Path(tmp), text, with_parquet=True)
            findings = guard.overlap(root, home)[0]
            self.assertEqual(len(findings), 2, findings)


if __name__ == "__main__":
    unittest.main()
