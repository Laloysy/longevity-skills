"""Printed per-item coding first; aggregate checks are synthetic invariants."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import personal_report as report
import presets


def test_printed_free_text_item_scores():
    # Supplementary Table 1, appendix p 4, items 35–44:
    # "0 = No problem, 1 = Problem present". These are printed per-item
    # scores, not a worked example of the complete eFI or NLP validation.
    assert report.encode_text_state("No problem") == 0
    assert report.encode_text_state("Problem present") == 1


def test_printed_categories():
    # Results / Sample characteristics: non-frail (≤8), mild (>8–15),
    # moderate (>15–21), severe (>21). Test exact boundaries before rounding.
    assert report.category(8) == "non_frail"
    assert report.category(15) == "mild"
    assert report.category(21) == "moderate"
    for cutoff, expected in [(8, "mild"), (15, "moderate"), (21, "severe")]:
        assert report.category(cutoff + 1e-8) == expected


def rows():
    # Synthetic fixture; it is not represented as a patient printed in the paper.
    return [(item["key"], "0", "1") for item in presets.ITEMS]


def run_cli(tmp_path, data, extra=()):
    import csv
    path = tmp_path / "items.csv"
    with path.open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["marker", "value", "unit"])
        writer.writerows(data)
    out = tmp_path / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--measurements", str(path), "--age", "65",
                           "--out", str(out), *extra], capture_output=True, text=True)
    return proc, out


def test_manifest_and_normal_result(tmp_path):
    manifest = json.loads((ROOT / "skill.json").read_text())
    specs = [x for x in manifest["inputs"] if x["from"] == "measurements"]
    assert [(x["key"], x["unit"]) for x in specs] == [(x["key"], "1") for x in presets.ITEMS]
    assert all(x["range"] == [0, 1] for x in specs)
    assert [x["required"] for x in specs] == [x["number"] <= 44 for x in presets.ITEMS]
    data = rows()
    data[34] = (data[34][0], "Problem present", "1")
    proc, out = run_cli(tmp_path, data)
    assert proc.returncode == 0, proc.stderr
    actual = json.loads((out / "result.json").read_text())["outputs"]
    assert actual["present_deficits"]["value"] == 1  # Table 1 per-item score
    assert actual["available_deficits"]["value"] == 53  # Published total
    # Formula identity, not an independently printed aggregate prediction.
    assert actual["efi_score"]["value"] * actual["available_deficits"]["value"] == pytest.approx(
        100 * actual["present_deficits"]["value"])
    text = (out / "report.md").read_text()
    assert text.index("论文卡片") < text.index("你的结果")
    assert "预印本，未经同行评审" in text and report.BOUNDARY in text


@pytest.mark.parametrize("change", ["unit", "range", "fraction", "missing", "unknown", "nan", "raw_lab", "duplicate", "blank_lab"])
def test_invalid_input_exits_three(tmp_path, change):
    data = rows()
    if change == "unit": data[0] = (data[0][0], "1", "mg/L")
    elif change == "range": data[0] = (data[0][0], "2", "1")
    elif change == "fraction": data[0] = (data[0][0], "0.5", "1")
    elif change == "missing": data.pop(0)
    elif change == "unknown": data.append(("unrecognised", "1", "1"))
    elif change == "nan": data[0] = (data[0][0], "nan", "1")
    elif change == "raw_lab": data[44] = ("HbA1c", "42", "mmol/mol")
    elif change == "duplicate": data.append((data[0][0], "1", "1"))
    elif change == "blank_lab": data[44] = (data[44][0], "", "1")
    proc, out = run_cli(tmp_path, data)
    assert proc.returncode == 3, proc.stderr
    assert json.loads((out / "problems.json").read_text())["problems"]
    assert not (out / "result.json").exists()
    assert not (out / "levers.json").exists()
    text = (out / "report.md").read_text()
    assert "你的结果" not in text and report.BOUNDARY in text
    assert "论文卡片" in text


def test_unavailable_labs_are_not_normal(tmp_path):
    proc, out = run_cli(tmp_path, rows()[:44])
    assert proc.returncode == 0, proc.stderr
    result = json.loads((out / "result.json").read_text())["outputs"]
    assert result["available_deficits"]["value"] == 44  # Printed minimum denominator
    assert "化验条目不可用" in (out / "report.md").read_text()


def test_target_scenario_and_stale_cleanup(tmp_path):
    data = rows()
    data[34] = (data[34][0], "Problem present", "1")
    target = tmp_path / "targets.csv"
    target.write_text(f"marker,value,unit\n{data[34][0]},No problem,1\n")
    proc, out = run_cli(tmp_path, data, ["--targets", str(target)])
    assert proc.returncode == 0, proc.stderr
    levers = json.loads((out / "levers.json").read_text())
    assert levers["targets"]["efi_score"] < levers["current"]["efi_score"]
    assert levers["targets"]["available_deficits"] == levers["current"]["available_deficits"]
    assert levers["targets"]["efi_score_delta"] == pytest.approx(levers["levers"][0]["efi_score_delta"])
    target.write_text(f"marker,value,unit\n{data[0][0]},0,1\n")
    proc, out = run_cli(tmp_path, data, ["--targets", str(target)])
    assert proc.returncode == 3  # Permanent diagnosis is not a target.
    assert not (out / "result.json").exists() and not (out / "levers.json").exists()


def test_cannot_add_unavailable_lab_as_target(tmp_path):
    target = tmp_path / "targets.csv"
    target.write_text(f"marker,value,unit\n{presets.ITEMS[44]['key']},0,1\n")
    proc, _ = run_cli(tmp_path, rows()[:44], ["--targets", str(target)])
    assert proc.returncode == 3


@pytest.mark.parametrize("age", ["34", "104", "nan", "not-an-age"])
def test_age_scope(tmp_path, age):
    proc, _ = run_cli(tmp_path, rows(), ["--age", age])
    assert proc.returncode == 3


def test_missing_file_and_age(tmp_path):
    out = tmp_path / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--measurements", str(tmp_path / "absent.csv"),
                           "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 3, proc.stderr
    kinds = {x["kind"] for x in json.loads((out / "problems.json").read_text())["problems"]}
    assert {"missing", "file"} <= kinds
