"""Printed per-item encoding is reproduced; no printed individual total case exists."""
import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from personal_report import calculate, score_item
from presets import INPUT_UNITS, ITEM_KEYS


def test_printed_response_scores():
    # Methods 2.2.1 Instructions, also Figure 1 caption, verbatim:
    # 0=never; 1=rarely, 2=sometimes, 3=frequently, 4=very frequently, 5=always
    for response, expected in [('never', 0), ('rarely', 1), ('sometimes', 2),
                               ('frequently', 3), ('very frequently', 4), ('always', 5)]:
        assert score_item(response) == expected


def test_manifest_units_and_ranges():
    manifest = json.loads((ROOT / 'skill.json').read_text())
    assert {x['key']: x['unit'] for x in manifest['inputs']} == INPUT_UNITS
    for spec in manifest['inputs']:
        if spec['key'] in ITEM_KEYS:
            assert spec['range'] == [0, 5]
    assert len(ITEM_KEYS) == 29  # Methods: 29 items retained
    assert manifest['validation']['status'] == 'draft'
    assert manifest['validation']['gap_zh'].startswith('预印本，未经同行评审')


def run_cli(tmp_path, updates=None, omit=(), extra=(), age=None, sex=None):
    # Synthetic transport fixture, NOT claimed as a printed patient example.
    values = {key: index % 6 for index, key in enumerate(ITEM_KEYS)}
    values.update(updates or {})
    path = tmp_path / 'answers.csv'
    with path.open('w') as f:
        w = csv.writer(f)
        w.writerow(['marker', 'value', 'unit'])
        for key, value in values.items():
            if key not in omit:
                w.writerow([key, *(value if isinstance(value, tuple) else (value, '1'))])
        w.writerows(extra)
    out = tmp_path / 'out'
    args = [sys.executable, str(ROOT / 'scripts/personal_report.py'),
            '--measurements', str(path), '--out', str(out)]
    if age is not None:
        args += ['--age', age]
    if sex is not None:
        args += ['--sex', sex]
    return subprocess.run(args, capture_output=True, text=True), out, values


def test_result_and_report(tmp_path):
    proc, out, values = run_cli(tmp_path)
    assert proc.returncode == 0, proc.stderr
    outputs = json.loads((out / 'result.json').read_text())['outputs']
    # Arithmetic invariant, not an invented numerical paper validation target.
    assert outputs['swfc_total_score']['value'] == sum(values.values())
    for key, value in values.items():
        assert outputs[key]['value'] == value
    report = (out / 'report.md').read_text()
    assert report.index('论文卡片') < report.index('你的结果')
    assert '边界:' in report and '未经同行评审' in report
    assert '第27项' in report and '中文' in report


@pytest.mark.parametrize('updates,omit,extra,age,sex', [
    ({'q01_score': (1, 'mg/L')}, (), (), None, None),
    ({'q01_score': 6}, (), (), None, None),
    ({'q01_score': -1}, (), (), None, None),
    ({'q01_score': 0.5}, (), (), None, None),
    ({'q01_score': 'nan'}, (), (), None, None),
    ({}, ('q29_score',), (), None, None),
    ({}, (), [('q01_score', 5, '1')], None, None),
    ({}, (), [('unknown', 0, '1')], None, None),
    ({}, (), (), 'nan', None),
    ({}, (), (), '17', None),
    ({}, (), (), None, 'unknown'),
])
def test_bad_inputs_exit3_and_clear_stale(tmp_path, updates, omit, extra, age, sex):
    assert run_cli(tmp_path)[0].returncode == 0
    proc, out, _ = run_cli(tmp_path, updates, omit, extra, age, sex)
    assert proc.returncode == 3, proc.stderr
    assert (out / 'problems.json').exists()
    assert not (out / 'result.json').exists()
    report = (out / 'report.md').read_text()
    assert '这次没有计算' in report and '论文卡片' in report and '边界:' in report
    assert '你的结果' not in report


def test_item_number_alias_and_context(tmp_path):
    proc, out, values = run_cli(tmp_path, omit=('q01_score',),
                               extra=[('SWFC item 1', 0, '1')], age='70', sex='女')
    assert proc.returncode == 0, proc.stderr
    assert json.loads((out / 'result.json').read_text())['outputs']['swfc_total_score']['value'] == sum(values.values())


def test_missing_file_exit3(tmp_path):
    out = tmp_path / 'out'
    proc = subprocess.run([sys.executable, str(ROOT / 'scripts/personal_report.py'),
                           '--measurements', str(tmp_path / 'absent.csv'), '--out', str(out)])
    assert proc.returncode == 3
    assert (out / 'problems.json').exists()
