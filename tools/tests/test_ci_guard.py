"""tools/ci/guard.py: the repository is clean, every rule fires on a planted line, benign uses pass,
and the overlap check finds a shared fragment. All planted text is synthetic and built at run time."""
from __future__ import annotations

import io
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
    "--bands: " + "option" + " ranges as numbers",
    "宿主把" + "选项" + "的区间抄成数值区间",
    "independent check about 87% " + "correct on public " + "benchmark pairs",
    "在 Longevity" + "Bench 上准确率 0.61",
    "基准" + "成绩门槛 4.37",
]
BENIGN = [
    "--" + U + " F003,F004",
    '"' + U + '": bool(x)',
    "provenance_" + U + " = True",
    "a wide honest range beats a narrow guess; say how " + U + " it is",
    "follow the steps below",
    "week 6 of the trial",
    "the benchmark registry lives in data/benchmarks.json",
    "five-fold accuracy 0.76 within GTEx donors",
    "options: see --help",
]
SENTENCE = ("Synthetic guard fixture sentence that is long enough to be hashed as one fragment of text here")


class RepositoryIsClean(unittest.TestCase):
    def test_no_forbidden_text(self) -> None:
        self.assertEqual(guard.forbidden(), [])

    def test_ci_mode_exits_zero(self) -> None:
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(guard.main(["--no-overlap"]), 0)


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
            self.assertEqual(guard.forbidden(root), [])

    def test_docs_and_skills_are_scanned(self) -> None:
        for top in ("docs", "skills/some-skill/references"):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / top).mkdir(parents=True)
                (root / top / "notes.md").write_text(PLANTED[1] + "\n" + PLANTED[-1] + "\n", encoding="utf-8")
                self.assertEqual(len(guard.forbidden(root)), 2, top)

    def test_benchmark_name_only_in_runtime_code_and_agent(self) -> None:
        name = "Longevity" + "Bench"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("tools/lk/x.py", "agent/skills/a.md", "docs/a.md", "skills/s/SKILL.md", "tools/reference/b.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(f"# not a {name} source\n", encoding="utf-8")
            found = sorted(f.split(":")[0] for f in guard.forbidden(root))
            self.assertEqual(found, ["agent/skills/a.md", "tools/lk/x.py"])

    def test_pending_entries_do_not_fail_and_stale_ones_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools" / "lk").mkdir(parents=True)
            (root / "tools" / "lk" / "cli.py").write_text('help="option" + " ranges"\nhelp="' + "option" + ' ranges as numbers"\n',
                                                         encoding="utf-8")
            pending = {("tools/lk/cli.py", "option-ranges wording"), ("tools/lk/mcp.py", "option-ranges wording")}
            failing, held, stale = guard.forbidden_report(root, pending)
            self.assertEqual(failing, [])
            self.assertEqual(len(held), 1)
            self.assertEqual(stale, ["tools/lk/mcp.py: option-ranges wording"])


class TestIndividuals(unittest.TestCase):
    """Synthetic exclusion list (made-up ids built here), never the real one."""

    def make(self, tmp: Path):
        home, root = tmp / "home", tmp / "repo"
        listed = {"nhanes_seqn": [90001, 90002, 90003], "geo_gsm": ["GSM" + "9900001"], "gtex_donors": ["GTEX-" + "ZZ9Z"],
                  "gtex_samples": ["GTEX-" + "ZZ8Z-0011-R10A-SM-ZZZZ"]}
        path = guard.exclusion_list_path(home)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(listed), encoding="utf-8")
        (root / "skills" / "s").mkdir(parents=True)
        return root, home

    def test_ids_in_text_tables_and_json_are_found_without_echoing_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, home = self.make(Path(tmp))
            (root / "skills" / "s" / "a.md").write_text(
                "worked example (NHANES " + "SEQN 90001, male)\nrows SE" + "QN 90002 and 90003\nnot an id: 90001 mg\n",
                encoding="utf-8")
            (root / "skills" / "s" / "b.json").write_text('{"se' + 'qn": 90002, "sample": "GSM' + '9900001"}', encoding="utf-8")
            (root / "skills" / "s" / "c.csv").write_text("SE" + "QN,age\n90003,50\n12,40\n", encoding="utf-8")
            (root / "skills" / "s" / "d.txt").write_text("donor GTEX-" + "ZZ9Z-0126 and GTEX-" + "ZZ8Z, GTEX-" + "AAAA\n",
                                                        encoding="utf-8")
            findings, allowed, _notes, n = guard.individuals(root, home)
            self.assertEqual(n, 3 + 1 + 2)
            self.assertEqual(allowed, [])
            per_file = sorted(f.split(":")[0] for f in findings)
            self.assertEqual(per_file, ["skills/s/a.md", "skills/s/a.md", "skills/s/a.md", "skills/s/b.json", "skills/s/b.json",
                                        "skills/s/c.csv", "skills/s/d.txt", "skills/s/d.txt"])
            self.assertFalse(any(x in " ".join(findings) for x in ("90001", "90002", "9900001", "ZZ9Z")))

    def test_allowed_place_and_unlisted_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, home = self.make(Path(tmp))
            (root / "tests" / "reference_repro").mkdir(parents=True)
            (root / "tests" / "reference_repro" / "rows.py").write_text("# SE" + "QN 90001\n", encoding="utf-8")
            (root / "skills" / "s" / "a.md").write_text("SE" + "QN 12345, GSM" + "1234567\n", encoding="utf-8")
            findings, allowed, _notes, _n = guard.individuals(root, home)
            self.assertEqual((findings, len(allowed)), ([], 1))

    def test_no_list_on_this_machine(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            findings, allowed, notes, n = guard.individuals(Path(tmp), Path(tmp))
            self.assertEqual((findings, allowed, n), ([], [], None))
            self.assertTrue(notes)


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
