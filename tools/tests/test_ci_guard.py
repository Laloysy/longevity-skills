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
    # round-2 rules (the reviewers' guard test tree, rewritten here with split spellings)
    "On Longevity" + "Bench-style questions we reach 0.94.",
    "在 L" + "B 上综合名次 4.37。",
    "Our sc" + "ore on the Longevity" + " Bench is 71 percent.",
    "The test set (Longevity" + "Bench) we got 82% on clock questions.",
    "基" + "准：甲基化 17 题，答对 15 题。",
    'Answer "un' + 'sure" when the tool cannot decide.',
    "If probabilities are close, reply that the two cannot be " + "distinguished.",
    'CODEBOOK = r"Systolic:\\s*Blood pres \\(1st r' + 'dg\\)"',
    'PULSE = "60 sec.' + ' pulse"',
    'PULSE_RE = r"60\\s*sec\\.\\s*pul' + 'se"',
    'BMI = "kg/m**2 (NHANES ' + 'codebook)"',
    'SKIP = {"opt' + 'ion", "options"}',
    "# copy the answer " + "choices into --bands",
    "# 把题目里的" + "选项区间传给 --bands",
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
    'if j["options"] and answer not in j["options"]:',
    "systolic blood pressure 131 mmHg",
    "weight 150 lb, score 3 on the questionnaire",
    "a site absent from the list can be told apart from a reference call",
    "copy the printed text exactly",
    "benchmark the run time: 0.25 s",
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
                (root / top / "notes.md").write_text(PLANTED[1] + "\n" + PLANTED[16] + "\n", encoding="utf-8")
                self.assertEqual(len(guard.forbidden(root)), 2, top)

    def test_benchmark_name_only_in_runtime_code_and_agent(self) -> None:
        name = "Longevity" + "Bench"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("tools/lk/x.py", "agent/skills/a.md", "docs/a.md", "skills/s/SKILL.md", "tools/reference/b.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(f"# not a {name} source\n", encoding="utf-8")
            found = sorted({f.split(":")[0] for f in guard.forbidden(root)})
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


class RoundTwoRules(unittest.TestCase):
    def scan_files(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel, text in files.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text, encoding="utf-8")
            return guard.forbidden(root)

    def test_reviewers_tree_every_line_is_caught(self) -> None:
        """The three files of the reviewers' guard test tree (agent/x.md, docs/y.md, tools/lk/p.py): every line."""
        tree = {"agent/x.md": PLANTED[17:20] + ["基" + "准题 准确率 0.63", "Longevity" + "Bench accuracy improved from 0.63 to 0.94"]
                + PLANTED[22:24],
                "docs/y.md": PLANTED[20:22],
                "tools/lk/p.py": PLANTED[24:28] + PLANTED[28:31]}
        found = self.scan_files({rel: "\n".join(lines) + "\n" for rel, lines in tree.items()})
        for rel, lines in tree.items():
            numbers = {int(f.split(":")[1]) for f in found if f.startswith(rel + ":")}
            self.assertEqual(numbers, set(range(1, len(lines) + 1)), (rel, found))
        rules = {f.split(": ", 1)[1] for f in found}
        self.assertTrue({"benchmark score", "abstain wording", "codebook wording", "option-skip set",
                         "answer-choices wording", "option-ranges wording"} <= rules, rules)

    def test_benchmark_score_in_docs_is_caught(self) -> None:
        found = self.scan_files({"docs/notes.md": "Longevity" + "Bench: we got 82% on clock questions\n"})
        self.assertEqual(found, ["docs/notes.md:1: benchmark score"])

    def test_benchmark_name_spelled_in_pieces(self) -> None:
        name_a, name_b = "Longevity", "Bench"
        pieces = [f'NAME = "{name_a}" + "{name_b}"',
                  f'RX = re.compile(r"(?i){name_a.lower()}[\\s_-]*{name_b.lower()}")',
                  f'X = ("aging" "agent"\n     "{name_b.lower()}")',
                  f"label = '{name_a}' '-{name_b}'"]
        for text in pieces:
            for rel, expected in (("tools/lk/x.py", True), ("agent/skills/a/y.py", True), ("tools/reference/z.py", False)):
                found = [f for f in self.scan_files({rel: text + "\n"}) if "in pieces" in f]
                self.assertEqual(bool(found), expected, (text, rel, found))
        # a near miss with letters between the parts is not a hit
        self.assertEqual(self.scan_files({"tools/lk/x.py": f'a = "{name_a}"; b = "{name_b}"\n'}), [])


class RoundThreeRules(unittest.TestCase):
    """The reviewers' third-round guard probes (agent/e.md, docs/z.md, tools/lk/q.py), rebuilt here with split spellings."""

    scan_files = RoundTwoRules.scan_files

    LB, AAB = "Longevity" + "Bench", "Aging" + "Agent" + "Bench"
    E_MD = ["We ra" + "nk fourth on the longevity bench" + "mark.",
            "在长寿基" + "准上排" + "名第 4。",
            "Our agent pla" + "ced 4th among 28 systems on the public leader" + "board.",
            "Accu" + "racy on the be" + "nch: 94/100.",
            'If both look equal, ans' + 'wer "eit' + 'her".',
            'When unclear sa' + 'y "insuff' + 'icient information to decide".',
            "Pick the op" + "tion that matches the band from the quest" + "ion."]
    Z_MD = ["The model sc" + "ored 0.94 on " + LB + " test questions.",
            LB + ": 15/17 cor" + "rect on methylation.",
            "On the held-out ex" + "am we got 82 per" + "cent."]
    Q_PY = ['NAME = "Longevity" "Bench"',
            'PAT = r"Long' + 'ev" r"ity\\s*Bench"',
            'X = "Aging" + "Agent" + "Bench"',
            'Y = "".join(["Longevity", "Bench"])',
            'OPTS = ("opt' + 'ion", "options")',
            'CHOICES = ["A)", "B)", "C)", "D' + ')"]',
            'LBL = "Systolic: Blood pr' + 'es (2nd r' + 'dg) mm Hg"']

    def test_probe_tree_every_line_is_caught(self) -> None:
        tree = {"agent/e.md": self.E_MD, "docs/z.md": self.Z_MD, "tools/lk/q.py": self.Q_PY}
        found = self.scan_files({rel: "\n".join(lines) + "\n" for rel, lines in tree.items()})
        for rel, lines in tree.items():
            numbers = {int(f.split(":")[1]) for f in found if f.startswith(rel + ":")}
            self.assertEqual(numbers, set(range(1, len(lines) + 1)), (rel, found))

    def test_score_and_ranking_wording_is_caught_in_docs_too(self) -> None:
        """docs/ may name a benchmark, but not its score or a placing: the agent-side probes also fail there."""
        lines = self.E_MD[:4] + self.Z_MD
        found = self.scan_files({"docs/notes.md": "\n".join(lines) + "\n"})
        self.assertEqual({int(f.split(":")[1]) for f in found}, set(range(1, len(lines) + 1)), found)

    def test_split_names_by_adjacent_raw_literals_and_join(self) -> None:
        a, b = "Longevity", "Bench"
        for text in (f'P = r"{a[:6]}" r"{a[6:]}\\s*{b}"', f'Y = "".join(["{a}", "{b}"])', f"Y = '-'.join(('{a}', '{b}'))",
                     f'P = rb"{a}" br"{b}"', f'P = re.compile(r"{a}" r"[\\s_-]*" r"{b}")'):
            found = [f for f in self.scan_files({"tools/lk/x.py": text + "\n"}) if "in pieces" in f]
            self.assertTrue(found, text)

    def test_new_rules_leave_benign_lines_alone(self) -> None:
        benign = ["genes ranked by their effect size", "the general partial-rank method", "the first of two samples",
                  "8 of 10 donors had a value", "log hazard at exam (NHANES)", "exam date 2001, 52 years",
                  "If the user cannot say either, answer `unknown`.", "returns either when the two cannot be ordered",
                  "insufficient evidence for this person", "nucleotides = ['A', 'C', 'G', 'T']",
                  "the right arm, 3/4 of the way", "选择题目里提到的检查项", "the band in the report", "排序第 127 名的化合物",
                  "答对 10/10（库自身的会员问题测试）"]
        for line in benign:
            for rel in ("docs/a.md", "tools/lk/x.py"):
                self.assertEqual(self.scan_files({rel: line + "\n"}), [], (rel, line))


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
            self.assertEqual(n, 3 + 1 + 2 + 1)  # SEQN, GSM, GTEx donors (listed and from samples), GTEx samples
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

    def test_every_id_kind_of_the_list(self) -> None:
        """GSE, GTEx samples, Olink ids (by shape), SEQN in gzip tables (any column naming seqn) and JSON keys."""
        import gzip
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            home, root = tmp / "home", tmp / "repo"
            listed = {"note": "synthetic", "nhanes_seqn": [90001, 90002, 90003, 90004, 90005], "nhanes_cycles_excluded": ["1990-1991"],
                      "geo_series": ["GSE" + "990001"], "geo_gsm": [], "gtex_donors": [],
                      "gtex_samples": ["GTEX-" + "ZZ8Z-0011-R10A-SM-ZZZZ"],
                      "olink_sample_ids": ["QQ" + "91234", "Sampl" + "e_901", "9" + "876543210"],
                      "opengenes_genes": ["FOXO3"], "new_kind_of_ids": ["x"]}
            path = guard.exclusion_list_path(home)
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(listed), encoding="utf-8")
            s = root / "skills" / "s"
            s.mkdir(parents=True)
            (s / "series.md").write_text("trained on GSE" + "990001 and GSE" + "123456\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "leak.md").write_text("checked against test series GSE" + "990001\n", encoding="utf-8")
            (s / "sample.txt").write_text("gtex-" + "zz8z-0011-r10a-sm-zzzz\n", encoding="utf-8")
            (s / "olink.tsv").write_text("id\tNPX\nQQ" + "91234\t1.2\nQQ" + "91235\t1.0\nSampl" + "e_901\t0.3\n"
                                         "9" + "876543210\t0.1\n", encoding="utf-8")
            (s / "t.csv.gz").write_bytes(gzip.compress(("respondent_se" + "qn,age\n90001,50\n77,40\n").encode()))
            (s / "split.json").write_text(json.dumps({"columns": ["SE" + "QN", "age"], "data": [[90002, 1], [5, 2]]}), encoding="utf-8")
            (s / "keys.json.gz").write_bytes(gzip.compress(json.dumps({"by_se" + "qn": {"90003": 41, "6": 2}}).encode()))
            (s / "rows.jsonl").write_text(json.dumps({"se" + "qn_list": ["90004"]}) + "\n" + json.dumps({"x": 1}) + "\n",
                                          encoding="utf-8")
            (s / "ok.md").write_text("FOXO3 in 1990-1991; QQ" + "00000\n", encoding="utf-8")
            findings, allowed, notes, n = guard.individuals(root, home)
            kinds = sorted((f.split(":")[0].split(" ")[0], f.split(": a ")[1].split(" id")[0]) for f in findings)
            self.assertEqual(kinds, [("skills/s/keys.json.gz", "SEQN"), ("skills/s/olink.tsv", "OLINK"), ("skills/s/olink.tsv", "OLINK"),
                                     ("skills/s/olink.tsv", "OLINK"), ("skills/s/rows.jsonl", "SEQN"), ("skills/s/sample.txt", "GTEX"),
                                     ("skills/s/sample.txt", "GTEX SAMPLE"), ("skills/s/series.md", "GSE"),
                                     ("skills/s/split.json", "SEQN"), ("skills/s/t.csv.gz", "SEQN")])
            self.assertEqual(allowed, ["docs/leak.md:1: a GSE id on the test-individual list"])
            self.assertEqual(n, 5 + 1 + 1 + 1 + 3)
            self.assertEqual(len(notes), 1)
            self.assertIn("new_kind_of_ids", notes[0])
            text = " ".join(findings + allowed)
            self.assertFalse(any(x in text for x in ("9000", "990001", "91234", "ZZ8Z", "876543210")))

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
