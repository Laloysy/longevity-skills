"""Table 30 constants and synthetic checks, NOT a published patient example.

The article, Supplementary Methods, Figures 1–7 and Tables 1–30 do not
provide a complete individual beta vector paired with a predicted score.
The zero-vector test checks the printed intercept, not clinical reproduction.
"""
import csv
import hashlib
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import presets
import skillkit
from personal_report import score

MANIFEST = json.loads((ROOT / "skill.json").read_text())


def run_report(tmp_path, rows, *args):
    table = tmp_path / "measurements.csv"
    with table.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["item", "value", "unit"])
        writer.writerows(rows)
    out = tmp_path / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--measurements", str(table), "--out", str(out), *args],
                          capture_output=True, text=True)
    result = json.loads((out / "result.json").read_text())
    return proc, out, result["outputs"]["multiageepi_score"]["value"]


def zero_rows():
    return [(cpg, 0, "1") for cpg in presets.WEIGHTS]


def test_table30_constants_and_manifest():
    # Printed Table 30 Feature / Weight cells; not predicted patient outputs.
    assert len(presets.WEIGHTS) == 309
    assert presets.INTERCEPT == 0.869177211137316
    assert presets.WEIGHTS["cg00031779"] == -0.0126046771704686
    assert presets.WEIGHTS["cg24782169"] == 0.449354495842198
    assert presets.WEIGHTS["cg27658967"] == 0.150451869970875
    specs = skillkit.input_specs(MANIFEST)
    assert [s["key"] for s in specs] == [f"{cpg}_beta" for cpg in presets.WEIGHTS]
    for spec in specs:
        assert spec["unit"] == presets.BETA_UNIT == "1"
        assert spec["range"] == list(presets.BETA_RANGE) == [0, 1]
        assert spec["required"] and spec["unit_required"]
    assert MANIFEST["validation"]["status"] == "draft"
    assert MANIFEST["validation"]["gap_zh"].startswith("预印本，未经同行评审")
    for spec in MANIFEST["data_files"]:
        assert hashlib.sha256((ROOT / spec["path"]).read_bytes()).hexdigest() == spec["sha256"]


def test_synthetic_zero_vector_is_printed_intercept(tmp_path):
    proc, out, value = run_report(tmp_path, zero_rows())
    assert proc.returncode == 0, proc.stderr
    assert value == pytest.approx(0.869177211137316, abs=1e-14)
    report = (out / "report.md").read_text()
    assert report.index("10.64898/2026.06.01.26354629") < report.index("你的结果")
    assert "0.869177" in report and "不是年龄（岁）" in report
    assert "预印本，未经同行评审" in report and presets.BOUNDARY in report


def test_synthetic_weighted_sum_decimal_reference(tmp_path):
    # Independent Decimal evaluation of the published formula; no invented
    # reference prediction or claim of a paper-provided patient example.
    raw = list(csv.DictReader((ROOT / "data/table30_weights.csv").open()))
    expected = Decimal(raw[0]["Weight"])
    rows = []
    for i, row in enumerate(raw[1:]):
        beta = Decimal((i % 9) + 1) / 10
        rows.append((row["Feature"], str(beta), "1"))
        expected += beta * Decimal(row["Weight"])
    proc, _, value = run_report(tmp_path, rows, "--age", "70", "--sex", "female")
    assert proc.returncode == 0, proc.stderr
    assert value == pytest.approx(float(expected), abs=1e-13)


@pytest.mark.parametrize("bad,kind", [("mg/L", "unit"), ("", "unit_missing")])
def test_bad_or_missing_unit_exits_3(tmp_path, bad, kind):
    rows = zero_rows()
    rows[0] = (rows[0][0], 0.2, bad)
    proc, out, value = run_report(tmp_path, rows)
    assert proc.returncode == 3 and value is None
    problems = json.loads((out / "problems.json").read_text())["problems"]
    assert any(p["kind"] == kind for p in problems)
    assert "0.869177" not in (out / "report.md").read_text()


@pytest.mark.parametrize("bad", [-0.01, 1.01, "nan", "inf", "unreadable"])
def test_invalid_beta_exits_3(tmp_path, bad):
    rows = zero_rows()
    rows[0] = (rows[0][0], bad, "1")
    proc, out, value = run_report(tmp_path, rows)
    assert proc.returncode == 3 and value is None
    assert (out / "problems.json").exists()
    assert presets.BOUNDARY in (out / "report.md").read_text()


def test_missing_cpg_is_not_zero_filled_and_stale_result_removed(tmp_path):
    proc, out, _ = run_report(tmp_path, zero_rows())
    assert proc.returncode == 0
    proc, out, value = run_report(tmp_path, zero_rows()[1:])
    assert proc.returncode == 3 and value is None
    problems = json.loads((out / "problems.json").read_text())["problems"]
    assert [p["key"] for p in problems] == ["cg00031779_beta"]
    assert "0.869177" not in (out / "report.md").read_text()


def test_percent_conversion_uses_manifest():
    row = {"item": "cg00031779", "value": "50", "unit": "%"}
    collected = skillkit.collect_measurements([row], MANIFEST)
    assert collected.values["cg00031779_beta"] == 0.5


def test_each_site_contributes_its_printed_weight():
    zero = {f"{cpg}_beta": 0.0 for cpg in presets.WEIGHTS}
    base = score(zero)
    for cpg, weight in presets.WEIGHTS.items():
        changed = dict(zero, **{f"{cpg}_beta": 1.0})
        assert score(changed) - base == pytest.approx(weight, abs=2e-15)


def test_conflicting_duplicate_exits_3(tmp_path):
    proc, out, value = run_report(tmp_path, zero_rows() + [("cg00031779", 0.5, "1")])
    assert proc.returncode == 3 and value is None
    assert "duplicate" in (out / "problems.json").read_text()


def test_unreadable_file_exits_3(tmp_path):
    out = tmp_path / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--measurements", str(tmp_path / "missing.csv"), "--out", str(out)],
                          capture_output=True, text=True)
    assert proc.returncode == 3
    assert (out / "problems.json").exists()
