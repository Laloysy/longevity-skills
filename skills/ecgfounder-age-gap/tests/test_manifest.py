"""Contract tests, not a reproduction of a printed waveform prediction.

Figure 2 prints: 'AI-ECG correct (-6 ≤ Age gap ≤ 6)'.
The paper does not release the numerical waveform of its Figure 5 case.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import personal_report as report
import presets
import skillkit


def test_figure2_printed_category_boundaries():
    # Printed endpoints, not an invented patient or an inference example.
    assert report.category(-6) == "correct_prediction"
    assert report.category(6) == "correct_prediction"
    assert report.category(np.nextafter(-6.0, -np.inf)) == "underestimation"
    assert report.category(np.nextafter(6.0, np.inf)) == "overestimation"


def test_manifest_units_and_preprint_status():
    manifest = skillkit.load_manifest(report.__file__)
    inputs = {item["key"]: item for item in manifest["inputs"]}
    assert inputs["sampling_interval_s"]["unit"] == "s"
    assert inputs["sampling_interval_s"]["accept"]["ms"] == 0.001
    assert inputs["sampling_interval_s"]["range"] == list(presets.SAMPLE_INTERVAL_SANITY_RANGE)
    assert inputs["age"]["unit"] == "a"
    assert inputs["age"]["range"] == list(presets.ACCEPTED_AGE_RANGE)
    assert manifest["validation"]["status"] == "draft"
    assert manifest["validation"]["gap_zh"].startswith("预印本，未经同行评审")


@pytest.fixture
def files(tmp_path):
    # Synthetic signal exercises file handling; it is not a clinical ECG.
    signal = np.random.default_rng(42).normal(size=(12, 5000))
    ecg = tmp_path / "ecg.npz"
    np.savez(ecg, signal=signal, leads=np.array(presets.LEADS),
             unit="mV", preprocessing="raw")
    measurements = tmp_path / "metadata.csv"
    measurements.write_text("marker,value,unit\n采样间隔,2,ms\n")
    return ecg, measurements, signal


def run_cli(tmp_path, files, age="63.94"):
    ecg, measurements, _ = files
    out = tmp_path / "out"
    result = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
        "--ecg", str(ecg), "--measurements", str(measurements), "--age", age,
        "--out", str(out)], capture_output=True, text=True)
    return result, out


@pytest.mark.parametrize("row,age", [
    ("采样间隔,2,kg", "63.94"),
    ("采样间隔,2,ms", "150"),
    ("采样间隔,4,ms", "63.94"),
    ("采样间隔,2,ms", "nan"),
    ("采样间隔,2,ms", "unknown"),
    ("", "63.94"),
])
def test_invalid_inputs_exit3_without_readout(tmp_path, files, row, age):
    files[1].write_text("marker,value,unit\n" + row + "\n")
    completed, out = run_cli(tmp_path, files, age)
    assert completed.returncode == 3, completed.stderr
    assert json.loads((out / "problems.json").read_text())["problems"]
    assert all(x["value"] is None for x in json.loads((out / "result.json").read_text())["outputs"].values())
    text = (out / "report.md").read_text()
    assert text.index("## 论文卡片") < text.index("## 输入没有通过检查")
    assert "边界:" in text
    assert "你的 ECG 年龄：" not in text


@pytest.mark.parametrize("defect", ["shape", "nan", "flat", "leads", "unit", "processed", "object"])
def test_bad_waveform_is_refused_before_model_download(tmp_path, files, defect):
    ecg, _, signal = files
    leads, unit, preprocessing = np.array(presets.LEADS), "mV", "raw"
    if defect == "shape": signal = signal.T
    if defect == "nan": signal[0, 0] = np.nan
    if defect == "flat": signal[0] = 0
    if defect == "leads": leads = leads[::-1]
    if defect == "unit": unit = "mmHg"
    if defect == "processed": preprocessing = "filtered"
    if defect == "object": signal = np.array([object()], dtype=object)
    np.savez(ecg, signal=signal, leads=leads, unit=unit, preprocessing=preprocessing)
    completed, out = run_cli(tmp_path, files)
    assert completed.returncode == 3, completed.stderr
    assert (out / "problems.json").exists()


def test_missing_arguments_exit3(tmp_path):
    out = tmp_path / "out"
    assert report.main(["--out", str(out)]) == 3
    assert (out / "problems.json").exists()


def test_corrupt_npz_exit3(tmp_path, files):
    files[0].write_bytes(b"PK\x03\x04broken")
    completed, out = run_cli(tmp_path, files)
    assert completed.returncode == 3, completed.stderr
    assert json.loads((out / "problems.json").read_text())["problems"][0]["key"] == "ecg"


def test_result_serializes_supplied_prediction_and_removes_stale_errors(tmp_path, files, monkeypatch):
    # Serialization test with a sentinel, NOT a claimed model prediction.
    # 63.94 is Table 1's printed development-cohort mean chronological age.
    sentinel = 63.94
    monkeypatch.setattr(report, "predict_age", lambda *args: sentinel)
    ecg, measurements, _ = files
    out = tmp_path / "out"
    out.mkdir()
    (out / "problems.json").write_text("{}")
    args = ["--ecg", str(ecg), "--measurements", str(measurements),
            "--age", str(sentinel), "--out", str(out)]
    assert report.main(args) == 0
    outputs = json.loads((out / "result.json").read_text())["outputs"]
    assert outputs["ecgfounder_age_years"]["value"] == sentinel
    assert outputs["ecgfounder_age_gap_years"]["value"] == sentinel - sentinel
    assert outputs["ecgfounder_gap_category"]["value"] == "correct_prediction"
    assert not (out / "problems.json").exists()
    text = (out / "report.md").read_text()
    assert text.index("## 论文卡片") < text.index("## 你的结果")
    assert "未经同行评审" in text and "边界:" in text
    assert "外部队列" in text and "发病概率" in text
    assert report.main(["--out", str(out)]) == 3
    assert all(x["value"] is None for x in json.loads((out / "result.json").read_text())["outputs"].values())
