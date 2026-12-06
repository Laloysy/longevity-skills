"""Published expectations are recorded before implementing inference.

The paper has no printed ECG -> numeric prediction pair. These categorical
expectations come ONLY from the authors' released README, Data section:
'33217 and 24625: Labeled as HF and correctly identified as high risk by DeepHHF.'
'4623 and 15740: Labeled as non-HF and correctly identified as low risk by DeepHHF.'
This is a release check, NOT a reproduced numerical example from the paper.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import personal_report as report
import presets
import skillkit
from inference import predict, prepare_windows
from assets import get_asset

MANIFEST = json.loads((ROOT / 'skill.json').read_text())


def test_manifest_contract():
    assert MANIFEST['validation']['status'] == 'draft'
    assert MANIFEST['entry']['result_json'] is True
    assert skillkit.spec_by_key(MANIFEST, 'sample_interval_s')['unit'] == 's'
    assert skillkit.spec_by_key(MANIFEST, 'age')['unit'] == 'a'
    assert skillkit.spec_by_key(MANIFEST, 'prior_hf')['range'] == [0, 1]
    assert presets.FS == 128  # Methods, dataset elaboration
    assert presets.WINDOW_SAMPLES == 3840  # Methods, deep learning model
    assert presets.WINDOWS == 720  # Methods; Supplementary section A.2
    # Author main.py, exact released score thresholds (not calibrated risks).
    assert presets.MODERATE_THRESHOLD == 0.50390625
    assert presets.HIGH_THRESHOLD == 0.8046875


def test_author_release_categories(tmp_path):
    """No invented numeric expectation: assert the authors' published labels."""
    for sample, expected in [('4623', 'LOW'), ('33217', 'HIGH')]:
        path = get_asset('Holter_' + sample + '.npz')
        out = tmp_path / sample
        result = report.main(valid_args(path, out, tmp_path))
        assert result == 0
        data = json.loads((out / 'result.json').read_text())['outputs']
        assert data['risk_group']['value'] == expected
        assert 0 <= data['deephhf_score']['value'] <= 1
        text = (out / 'report.md').read_text()
        assert '论文卡片' in text
        assert '不是个人五年心衰发生概率' in text
        assert '边界: ' + presets.BOUNDARY in text
        assert not (out / 'problems.json').exists()
        assert not (out / 'levers.json').exists()


def valid_args(path, out, tmp_path):
    metadata = tmp_path / 'metadata.csv'
    metadata.write_text('item,value,unit\n年龄,65,a\n采样间隔,0.0078125,s\n既往心衰,0,1\n')
    return ['--ecg', str(path), '--ecg-unit', 'mV', '--lead', 'modified-ii',
            '--device', 'lifecard-cf', '--measurements', str(metadata), '--out', str(out)]


@pytest.mark.parametrize('change,kind', [('unit','unit'), ('range','range'), ('nan','parse'),
    ('short','range'), ('missing','missing'), ('sampling','sampling'), ('hf','population'),
    ('age','range'), ('channels','shape'), ('corrupt','parse'), ('device','population')])
def test_bad_input_stops_before_inference(tmp_path, monkeypatch, change, kind):
    def forbidden(*args, **kwargs):
        pytest.fail('Invalid input must not reach model or asset download')
    monkeypatch.setattr(report, 'predict', forbidden)
    path = tmp_path / 'signal.npy'
    signal = np.zeros((presets.MIN_SAMPLES, 1), dtype=np.float32)
    if change == 'range': signal[0,0] = 5000
    if change == 'nan': signal[0,0] = np.nan
    if change == 'short': signal = signal[:100]
    if change == 'channels': signal = signal.reshape(-1, 2)
    np.save(path, signal)
    out = tmp_path / 'out'
    args = valid_args(path, out, tmp_path)
    if change == 'unit': args[args.index('--ecg-unit')+1] = 'uV'
    if change == 'device': args[args.index('--device')+1] = 'watch'
    if change == 'missing': path.unlink()
    if change == 'corrupt': path.write_bytes(b'not a numpy file')
    metadata = tmp_path / 'metadata.csv'
    if change == 'sampling': metadata.write_text('item,value,unit\nage,65,a\nsample_interval_s,0.004,s\nprior_hf,0,1\n')
    if change == 'hf': metadata.write_text('item,value,unit\nage,65,a\nsample_interval_s,0.0078125,s\nprior_hf,1,1\n')
    if change == 'age': metadata.write_text('item,value,unit\nage,16,a\nsample_interval_s,0.0078125,s\nprior_hf,0,1\n')
    # Reuse an output directory to ensure errors erase previous results.
    out.mkdir(); (out / 'result.json').write_text('{"old_score": 0.9}')
    assert report.main(args) == 3
    problems = json.loads((out / 'problems.json').read_text())['problems']
    assert any(p['kind'] == kind for p in problems)
    assert all(v['value'] is None for v in json.loads((out / 'result.json').read_text())['outputs'].values())
    text = (out / 'report.md').read_text()
    assert '论文卡片' in text and '边界: ' + presets.BOUNDARY in text
    assert '本次模型分数：' not in text


def test_missing_metadata(tmp_path):
    assert report.main(['--out',str(tmp_path)]) == 3
    keys = {p['key'] for p in json.loads((tmp_path/'problems.json').read_text())['problems']}
    assert {'ecg_mv','ecg_unit','age','sample_interval_s','prior_hf','lead','device'} <= keys


def test_preprocessing_printed_dimensions_and_padding():
    # Methods: 24 hours, 128 Hz, 30 seconds per 2 minutes, 720 windows.
    x = np.ones((presets.MIN_SAMPLES, 1), dtype=np.float32)
    windows, offset = prepare_windows(x)
    assert tuple(windows.shape) == (720, 1, 3840)
    assert windows[:600].eq(1).all() and windows[600:].eq(0).all()
    again, second_offset = prepare_windows(x)
    assert windows.equal(again) and offset == second_offset


def test_released_threshold_boundaries():
    # Exact threshold values come from main.py; strict > is its printed rule.
    assert presets.risk_group(0.50390625) == 'LOW'
    assert presets.risk_group(0.8046875) == 'MODERATE'
    assert presets.risk_group(np.nextafter(0.8046875, 1)) == 'HIGH'
