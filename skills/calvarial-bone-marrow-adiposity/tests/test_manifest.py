"""Contract/implementation tests, NOT a reproduction of a printed personal example.

No paired MRI intensity matrix and numerical BMA output is published in
Figure 1, Appendix 1 figures 1–12, tables 1–9, MDAR, or upstream v1.2.
Paper quality-control thresholds are checked below, but are not an example
of inference accuracy. Synthetic inputs below exercise software behavior only.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import presets as p
import personal_report as report


def test_manifest_and_published_parameters():
    m = json.loads((ROOT / "skill.json").read_text())
    spec = next(s for s in m["inputs"] if s["key"] == "intensity_au")
    assert spec["range"] == [0, p.MAX_INTENSITY]
    assert spec["unit"] == "1"
    assert m["validation"]["status"] == "draft"
    # Methods: 50 intensities, 0.5 mm, 5000 vertices, SD upper limit 30,
    # Mahalanobis >25, no more than 0.5% outliers. These are constants only.
    assert (p.N_LAYERS, p.STEP_MM) == (50, 0.5)
    assert (p.MIN_VERTICES, p.MAX_OB_SD, p.MD_CUTOFF, p.MAX_OUTLIER_PERCENT) == (5000, 30, 25, 0.5)


def invoke(tmp_path, *args):
    out = tmp_path / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--out", str(out), *map(str, args)], capture_output=True, text=True)
    return proc, out


@pytest.mark.parametrize("value,unit", [(256, "1"), (-1, "1"), (40, "mg/dL"), (float("nan"), "1")])
def test_bad_input_stops_without_result(tmp_path, value, unit):
    path = tmp_path / "layers.csv"
    np.savetxt(path, np.full((51, 50), value), delimiter=";")
    proc, out = invoke(tmp_path, "--layers", path, "--intensity-unit", unit)
    assert proc.returncode == 3, proc.stderr
    assert (out / "problems.json").exists()
    assert not (out / "result.json").exists()
    text = (out / "report.md").read_text()
    assert text.index("论文卡片") < text.index("输入需补充")
    assert p.BOUNDARY in text


def test_missing_input_clears_stale_result(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "result.json").write_text("stale")
    proc, out = invoke(tmp_path)
    assert proc.returncode == 3
    assert not (out / "result.json").exists()
    assert json.loads((out / "problems.json").read_text())["problems"]


def test_bad_shape_and_non_numeric(tmp_path):
    for content in ("1;2;3\n", "word;2;3\n"):
        f = tmp_path / "layers.csv"
        f.write_text(content)
        proc, _ = invoke(tmp_path, "--layers", f)
        assert proc.returncode == 3


def test_quality_control_boundaries():
    assert not report.qc_reasons(5000, 30, 0.5)
    assert report.qc_reasons(4999, 30, 0.5)
    assert report.qc_reasons(5000, 30.01, 0.5)
    assert report.qc_reasons(5000, 30, 0.51)


def test_model_orientation_and_determinism(tmp_path):
    # Synthetic engineering fixture; no expected BMA is invented or claimed.
    rng = np.random.default_rng(41)
    x = rng.uniform(0, 255, (80, 50))
    f = tmp_path / "layers.csv"
    np.savetxt(f, x.T, delimiter=";")
    m = report.skillkit.load_manifest(report.__file__)
    actual = report.read_layers(f, "1", m)
    np.testing.assert_allclose(actual, x)
    first = report.predict_bounds(actual)
    np.testing.assert_array_equal(first, report.predict_bounds(actual))
    assert first.shape == (len(x), 6)
    assert np.all((first >= 1) & (first <= 50))


def test_summary_is_equal_weighted_mean_and_json(tmp_path):
    # Synthetic repeated design: independent arithmetic definition, not a paper example.
    rng = np.random.default_rng(42)
    x = rng.uniform(40, 170, (6000, 50))
    bounds = np.tile([2, 5, 6, 14, 15, 18], (len(x), 1))
    bounds[:, 2] += np.arange(len(x)) % 3
    summary, vertex = report.summarise(x, bounds)
    expected = sum(sum(row[b[2]-1:b[3]]) / (b[3]-b[2]+1) for row, b in zip(x, bounds)) / len(x)
    assert summary["bma_proxy_au"] == pytest.approx(expected)
    m = report.skillkit.load_manifest(report.__file__)
    report.save_report(tmp_path, m, summary)
    result = json.loads((tmp_path / "result.json").read_text())
    assert result["outputs"]["bma_proxy_au"]["value"] == pytest.approx(expected)
    assert result["outputs"]["qc_status"]["value"] == "pass"
    assert p.BOUNDARY in (tmp_path / "report.md").read_text()
    assert "UK Biobank 45–82 岁" in (tmp_path / "report.md").read_text()


def test_singular_qc_withholds_bma():
    x = np.full((6000, 50), 90.)
    bounds = np.tile([2, 5, 6, 14, 15, 18], (len(x), 1))
    summary, _ = report.summarise(x, bounds)
    assert summary["qc_status"] == "fail"
    assert summary["bma_proxy_au"] is None


def test_too_few_vertices_cli(tmp_path):
    rng = np.random.default_rng(43)
    f = tmp_path / "layers.csv"
    np.savetxt(f, rng.uniform(40, 170, (80, 50)), delimiter=";")
    proc, out = invoke(tmp_path, "--layers", f)
    assert proc.returncode == 0, proc.stderr
    outputs = json.loads((out / "result.json").read_text())["outputs"]
    assert outputs["qc_status"]["value"] == "fail"
    assert outputs["bma_proxy_au"]["value"] is None
