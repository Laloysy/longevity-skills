"""Printed per-task maxima reproduce the printed 30-point ceiling, not a patient.

Source: Nasreddine et al. 2005, p.697, Montreal Cognitive Assessment.
Other fixtures are synthetic software checks, not validation examples.
"""

import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

# All these task maxima are printed on p.697; fluency appears only once.
PRINTED_MAXIMA = {
    "trail_making_score": 1, "cube_copy_score": 1, "clock_drawing_score": 3,
    "naming_score": 3, "digits_forward_score": 1, "digits_backward_score": 1,
    "vigilance_score": 1, "serial_subtraction_score": 3,
    "sentence_repetition_score": 2, "verbal_fluency_score": 1,
    "abstraction_score": 2, "delayed_recall_score": 5, "orientation_score": 6,
}


def test_printed_maximum():
    from personal_report import calculate

    result = calculate({**PRINTED_MAXIMA, "education_years": 12})
    assert result["moca_raw_score"] == 30
    assert result["moca_adjusted_score"] == 30


def test_manifest_matches_presets():
    from presets import ITEM_MAXIMA, EDUCATION_RANGE, ITEM_UNIT

    manifest = json.loads((ROOT / "skill.json").read_text())
    specs = {s["key"]: s for s in manifest["inputs"] if s["from"] == "measurements"}
    assert ITEM_MAXIMA == PRINTED_MAXIMA
    assert set(specs) == set(PRINTED_MAXIMA) | {"education_years"}
    for key, maximum in PRINTED_MAXIMA.items():
        assert specs[key]["range"] == [0, maximum]
        assert specs[key]["unit"] == ITEM_UNIT
        assert specs[key]["required"] and specs[key]["accept"] == {}
    assert specs["education_years"]["range"] == list(EDUCATION_RANGE)
    assert specs["education_years"]["unit"] == "a"
    assert specs["education_years"]["accept"] == {"year": 1}


# Synthetic person: all maxima except delayed recall = 0, raw total = 25.
VALID = [(k, str(0 if k == "delayed_recall_score" else v), "score")
         for k, v in PRINTED_MAXIMA.items()] + [("education_years", "12", "a")]


def run_report(tmp_path, rows=VALID, extra=()):
    source = tmp_path / "measurements.csv"
    source.write_text("marker,value,unit\n" + "\n".join(",".join(row) for row in rows) + "\n")
    out = tmp_path / "out"
    run = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                          "--measurements", str(source), "--out", str(out), *extra],
                         capture_output=True, text=True)
    return run, out


def test_result_and_report(tmp_path):
    run, out = run_report(tmp_path)
    assert run.returncode == 0, run.stderr
    outputs = json.loads((out / "result.json").read_text())["outputs"]
    assert outputs["moca_raw_score"]["value"] == 25
    assert outputs["education_bonus_score"]["value"] == 1
    assert outputs["moca_adjusted_score"]["value"] == 26
    assert outputs["screening_category"]["value"] == "at_or_above_cutoff"
    text = (out / "report.md").read_text()
    assert text.index("## 论文卡片") < text.index("## 你的结果")
    assert "边界:" in text and "不是诊断" in text
    assert not (out / "problems.json").exists()


@pytest.mark.parametrize("education,recall,bonus,total,category", [
    (12, 0, 1, 26, "at_or_above_cutoff"),
    (12.5, 0, 0, 25, "below_cutoff"),
    (12, 5, 0, 30, "at_or_above_cutoff"),
    (0, 4, 1, 30, "at_or_above_cutoff"),
    (13, 1, 0, 26, "at_or_above_cutoff"),
])
def test_education_and_cutoff_rules(education, recall, bonus, total, category):
    from personal_report import calculate

    result = calculate({**PRINTED_MAXIMA, "delayed_recall_score": recall,
                        "education_years": education})
    assert result["education_bonus_score"] == bonus
    assert result["moca_adjusted_score"] == total
    assert result["screening_category"] == category


@pytest.mark.parametrize("key,value,unit", [
    ("trail_making_score", "1", "mg/dL"),
    ("trail_making_score", "2", "score"),
    ("trail_making_score", "-1", "score"),
    ("trail_making_score", "0.5", "score"),
    ("trail_making_score", "nan", "score"),
    ("trail_making_score", "inf", "score"),
    ("trail_making_score", "bad", "score"),
    ("education_years", "41", "a"),
    ("education_years", "12", "score"),
])
def test_invalid_input_exits_three(tmp_path, key, value, unit):
    rows = [(k, value, unit) if k == key else (k, v, u) for k, v, u in VALID]
    run, out = run_report(tmp_path, rows)
    assert run.returncode == 3, run.stderr
    assert json.loads((out / "problems.json").read_text())["problems"]
    assert not (out / "result.json").exists()
    text = (out / "report.md").read_text()
    assert "## 论文卡片" in text and "边界:" in text and "## 你的结果" not in text


@pytest.mark.parametrize("missing", ["education_years", "delayed_recall_score"])
def test_missing_and_stale_results(tmp_path, missing):
    assert run_report(tmp_path)[0].returncode == 0
    run, out = run_report(tmp_path, [r for r in VALID if r[0] != missing])
    assert run.returncode == 3 and not (out / "result.json").exists()
    problems = json.loads((out / "problems.json").read_text())["problems"]
    assert any(p["key"] == missing and p["kind"] == "missing" for p in problems)
    assert run_report(tmp_path)[0].returncode == 0
    assert not (out / "problems.json").exists()


def test_aliases_and_year_unit(tmp_path):
    specs = json.loads((ROOT / "skill.json").read_text())["inputs"]
    by_key = {s["key"]: s for s in specs}
    rows = [(by_key[k]["aliases"][0], v, "year" if k == "education_years" else u)
            for k, v, u in VALID]
    run, out = run_report(tmp_path, rows)
    assert run.returncode == 0, run.stderr
    assert json.loads((out / "result.json").read_text())["outputs"]["moca_adjusted_score"]["value"] == 26


def test_conflicting_duplicate(tmp_path):
    run, out = run_report(tmp_path, [*VALID, ("trail_making_score", "0", "score")])
    assert run.returncode == 3 and not (out / "result.json").exists()


@pytest.mark.parametrize("extra", [("--age", "bad"), ("--age", "17"), ("--sex", "bad")])
def test_bad_context(tmp_path, extra):
    run, out = run_report(tmp_path, extra=extra)
    assert run.returncode == 3 and (out / "problems.json").exists()


def test_missing_file(tmp_path):
    out = tmp_path / "out"
    run = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                          "--measurements", str(tmp_path / "absent.csv"), "--out", str(out)],
                         capture_output=True, text=True)
    assert run.returncode == 3 and (out / "problems.json").exists()
