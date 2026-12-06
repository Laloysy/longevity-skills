"""Contract and implementation checks, NOT a printed personal-score reproduction.

The preprint prints model sizes, but no complete beta vector and its score.
Numerical score fixtures are deliberately not manufactured from this port.
The gold-standard vector is released model data, not a participant's sample.
"""
import csv
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import personal_report
import presets
import skillkit

MANIFEST = json.loads((ROOT / "skill.json").read_text())


def measurements(path, unit="1", change=None, omit=None, reverse=False):
    rows = [(p + "_beta", repr(v), unit) for p, v in presets.BACKGROUND.items()]
    if unit == "%":
        rows = [(p + "_beta", repr(v * 100), unit) for p, v in presets.BACKGROUND.items()]
    if change:
        rows[0] = (rows[0][0], *change)
    if omit:
        rows = [r for r in rows if r[0] != omit]
    if reverse:
        rows.reverse()
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["marker", "value", "unit"])
        writer.writerows(rows)
    return path


def run(path, out):
    return subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--measurements", str(path), "--out", str(out)],
                          capture_output=True, text=True)


def test_manifest_and_published_model_sizes():
    # Results / FraminghamPACE: "The ElasticNet model included 1,123 CpG sites."
    # Same paragraph: "The Ridge model included 14,465 CpG sites"
    assert len(presets.WEIGHTS["elasticnet"]) == 1123
    assert len(presets.WEIGHTS["ridge"]) == 14465
    assert len(presets.BACKGROUND) == 14465
    specs = MANIFEST["inputs"]
    assert [s["key"] for s in specs] == [p + "_beta" for p in presets.BACKGROUND]
    for spec in specs:
        assert spec["unit"] == "1" and spec["range"] == [0, 1]
        assert spec["accept"] == {"%": 0.01}
        assert spec["required"] and spec["unit_required"]
    assert MANIFEST["validation"]["status"] == "draft"
    assert MANIFEST["validation"]["gap_zh"].startswith("预印本，未经同行评审")
    assert MANIFEST["inputs_status"] == "draft"
    assert "examples" not in MANIFEST["validation"]


def test_released_parameter_values_and_frozen_files():
    # Exact fields of the released .rda files at the commit recorded in sources.json.
    # These verify transcription, not a person's PACE prediction.
    assert presets.PARAMETERS["elasticnet"]["model_intercept"] == 0.880140475668933
    assert presets.PARAMETERS["elasticnet"]["female_weight"] == 0.0442732427198893
    assert presets.PARAMETERS["ridge"]["model_intercept"] == 1.20302753591011
    assert presets.PARAMETERS["ridge"]["female_weight"] == 0.029265769773048
    assert presets.WEIGHTS["elasticnet"]["cg01511231"] == 0.00017121317326136
    assert presets.WEIGHTS["ridge"]["cg13938959"] == 0.00037462956631747
    for item in MANIFEST["data_files"]:
        assert hashlib.sha256((ROOT / item["path"]).read_bytes()).hexdigest() == item["sha256"]


def test_normalization_preserves_released_reference_vector():
    # Both input and target are the author's published gold_standard_means vector.
    assert personal_report.normalize(presets.BACKGROUND) == presets.BACKGROUND


def test_ties_use_average_rank_not_average_of_entire_target_interval():
    # Every output is a published reference value (or the prescribed adjacent pair).
    probes = list(presets.BACKGROUND)
    target = sorted(presets.BACKGROUND.values())
    raw = {p: (i + 1) / (len(probes) + 1) for i, p in enumerate(probes)}
    raw[probes[1]] = raw[probes[2]] = raw[probes[0]]
    normalized = personal_report.normalize(raw)
    for p in probes[:3]:
        assert normalized[p] == target[1]
    raw[probes[3]] = raw[probes[0]]
    normalized = personal_report.normalize(raw)
    for p in probes[:4]:
        assert normalized[p] == (target[1] + target[2]) / 2


@pytest.mark.parametrize("change,kind", [
    (("0.5", "mg/L"), "unit"), (("1.2", "1"), "range"),
    (("nan", "1"), "parse"), (("NA", "1"), "parse"),
])
def test_invalid_input_exits_three_without_scores(tmp_path, change, kind):
    path = measurements(tmp_path / "input.csv", change=change)
    out = tmp_path / "out"
    out.mkdir()
    (out / "result.json").write_text('{"stale": true}')
    completed = run(path, out)
    assert completed.returncode == 3, completed.stderr
    issues = json.loads((out / "problems.json").read_text())["problems"]
    assert any(p["kind"] == kind for p in issues)
    assert not (out / "result.json").exists()
    report = (out / "report.md").read_text()
    assert report.index("## 论文卡片") < report.index("## 输入没有通过检查")
    assert "你的 ElasticNet" not in report
    assert presets.BOUNDARY in report


def test_missing_background_probe_is_not_imputed(tmp_path):
    missing = next(p for p in presets.BACKGROUND if p not in presets.WEIGHTS["elasticnet"])
    path = measurements(tmp_path / "input.csv", omit=missing + "_beta")
    out = tmp_path / "out"
    assert run(path, out).returncode == 3
    issues = json.loads((out / "problems.json").read_text())["problems"]
    assert any(p["key"] == missing + "_beta" and p["kind"] == "missing" for p in issues)
    assert not (out / "result.json").exists()


def test_missing_file_is_structured_input_problem(tmp_path):
    out = tmp_path / "out"
    assert run(tmp_path / "absent.csv", out).returncode == 3
    assert (out / "problems.json").exists()
    assert not (out / "result.json").exists()


def test_cpg_alias_requires_unit():
    probe = next(iter(presets.BACKGROUND))
    result = skillkit.collect_measurements([{"marker": probe, "value": "0.5"}], MANIFEST)
    assert any(p.kind == "unit_missing" for p in result.problems)


def test_normal_result_and_percent_equivalence(tmp_path):
    # Integration and unit invariance only: no invented expected personal score.
    results = []
    for name, unit in [("fraction", "1"), ("percent", "%")]:
        path = measurements(tmp_path / (name + ".csv"), unit=unit, reverse=unit == "%")
        out = tmp_path / name
        out.mkdir()
        (out / "problems.json").write_text('{"stale": true}')
        completed = run(path, out)
        assert completed.returncode == 0, completed.stderr
        payload = json.loads((out / "result.json").read_text())
        assert payload["skill"] == "framinghampace"
        values = {k: v["value"] for k, v in payload["outputs"].items()}
        assert all(math.isfinite(v) for v in values.values())
        assert values["predictive_coverage_pct"] == 100
        report = (out / "report.md").read_text()
        for model in ("elasticnet", "ridge"):
            assert f'{values[model + "_pace"]:.6f}' in report
        assert report.index("## 论文卡片") < report.index("## 你的结果")
        assert "预印本，未经同行评审" in report and presets.BOUNDARY in report
        assert not (out / "problems.json").exists()
        results.append(values)
    assert results[0] == pytest.approx(results[1], abs=1e-12)
