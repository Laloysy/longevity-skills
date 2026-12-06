"""Engineering checks; the integration check compares the author's code.

No output from synthetic input is claimed as a printed paper example.
Set ECG_AGE_TEST_CACHE, ECG_AGE_REFERENCE_ROOT, ECG_FOUNDER_REFERENCE_ROOT
to run the optional full-checkpoint integration test without network access.
"""
import ast
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
from scipy.signal import butter, filtfilt, iirnotch, medfilt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import model_runtime
import presets


def test_modified_cache_is_rejected_before_import(tmp_path, monkeypatch):
    (tmp_path / "net1d.py").write_text("raise AssertionError('must not run')")
    monkeypatch.setattr(model_runtime.urllib.request, "urlopen",
                        lambda *a, **k: pytest.fail("must not download over corrupted cache"))
    with pytest.raises(RuntimeError, match="校验失败"):
        model_runtime.ensure_asset(tmp_path, "net1d.py")


def test_preprocessing_rejects_flat_signal():
    with pytest.raises(ValueError, match="没有有效变化"):
        model_runtime.preprocess(np.zeros((12, 5000)))


def test_full_checkpoint_matches_published_upstream_and_cli(tmp_path):
    paths = [os.environ.get(k) for k in (
        "ECG_AGE_TEST_CACHE", "ECG_AGE_REFERENCE_ROOT", "ECG_FOUNDER_REFERENCE_ROOT")]
    if not all(paths):
        pytest.skip("optional full checkpoint check: supply the three documented local paths")
    cache, age_root, founder_root = map(Path, paths)
    import torch
    torch.set_num_threads(2)
    source = age_root / "inference.py"
    assert model_runtime.sha256(source) == "adc3891c5bdc61e251c27eab5ba71cdb4e51e6f572be19077f45c507757da939"
    assert model_runtime.sha256(age_root / "model/net1d.py") == presets.ASSETS["net1d.py"][1]
    util_path = founder_root / "util.py"
    assert model_runtime.sha256(util_path) == "79972b6c8e769f75e1fa766879ce7de50125e621fb0b0dcce1af45e3bfac4184"
    # Run only the actual published filtering function, avoiding unrelated
    # classification-metric imports in util.py. No transcription of its body.
    tree = ast.parse(util_path.read_text())
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "filter_bandpass")
    namespace = dict(np=np, butter=butter, filtfilt=filtfilt, iirnotch=iirnotch, medfilt=medfilt)
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(util_path), "exec"), namespace)
    sys.path.insert(0, str(age_root))
    spec = importlib.util.spec_from_file_location("published_ecg_age_inference", source)
    upstream = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(upstream)
    model = upstream.build_model()
    weights = torch.load(cache / "ecg_age_model.pth", map_location="cpu", weights_only=True)
    model.load_state_dict(weights, strict=True)
    model.eval()
    # Synthetic validation fixture; no diagnostic interpretation.
    signal = np.random.default_rng(42).normal(size=(12, 5000))
    reference_processed = upstream.preprocess_ecg(namespace["filter_bandpass"](signal, 500))
    np.testing.assert_array_equal(model_runtime.preprocess(signal), reference_processed)
    expected = float(upstream.predict(model, torch.from_numpy(reference_processed))[0])
    actual = model_runtime.predict_age(signal, cache)
    # Engineering tolerance for CPU kernels, not paper rounding.
    assert actual == pytest.approx(expected, abs=1e-5)
    ecg = tmp_path / "ecg.npz"
    np.savez(ecg, signal=signal, leads=np.array(presets.LEADS), unit="mV", preprocessing="raw")
    metadata = tmp_path / "metadata.csv"
    metadata.write_text("marker,value,unit\nsampling_interval_s,0.002,s\n")
    out = tmp_path / "out"
    completed = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
        "--ecg", str(ecg), "--measurements", str(metadata), "--age", "63.94",
        "--cache-dir", str(cache), "--out", str(out)], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    outputs = json.loads((out / "result.json").read_text())["outputs"]
    assert outputs["ecgfounder_age_years"]["value"] == pytest.approx(expected, abs=1e-5)
    assert outputs["ecgfounder_age_gap_years"]["value"] == pytest.approx(expected - 63.94, abs=1e-5)
    expected_category = "underestimation" if expected - 63.94 < -6 else "overestimation" if expected - 63.94 > 6 else "correct_prediction"
    assert outputs["ecgfounder_gap_category"]["value"] == expected_category
