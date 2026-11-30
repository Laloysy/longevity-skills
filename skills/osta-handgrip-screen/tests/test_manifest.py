"""Printed decision rules, not a reproduced age/weight/grip worked example.

Methods pp. 2–3: high (OSTA < −4), moderate (OSTA −4 to −1),
low (OSTA > −1); handgrip strength <18 kg for women and <28 kg for men.
Synthetic CLI fixtures below test software behavior only. Validation remains draft.
"""
import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from personal_report import classify_osta, low_grip


def test_printed_osta_endpoints():
    # Both endpoints are explicitly in the printed moderate category.
    assert classify_osta(-4) == '中风险'
    assert classify_osta(-1) == '中风险'


def test_printed_strict_grip_thresholds():
    # Equal to the printed cutoff does not satisfy the strict '<' definition.
    assert low_grip(18, 'female') is False
    assert low_grip(28, 'male') is False
    assert low_grip(18, 'male') is True


def run_cli(tmp_path, rows=None, age='75', sex='female'):
    path = tmp_path / 'measurements.csv'
    if rows is None:
        rows = [('body_weight_kg', 60, 'kg'), ('dominant_grip_mean_kg', 18, 'kg')]
    with path.open('w') as f:
        writer = csv.writer(f)
        writer.writerow(['marker', 'value', 'unit'])
        writer.writerows(rows)
    args = [sys.executable, str(ROOT / 'scripts/personal_report.py'),
            '--measurements', str(path), '--out', str(tmp_path / 'out')]
    if age is not None:
        args += ['--age', age]
    if sex is not None:
        args += ['--sex', sex]
    return subprocess.run(args, capture_output=True, text=True), tmp_path / 'out'


def test_manifest_contract():
    manifest = json.loads((ROOT / 'skill.json').read_text())
    assert manifest['validation']['status'] == 'draft'
    assert {i['key']: i['unit'] for i in manifest['inputs']} == {
        'age': 'a', 'sex': '1', 'body_weight_kg': 'kg', 'dominant_grip_mean_kg': 'kg'}


def test_cli_units_and_aliases(tmp_path):
    proc, out = run_cli(tmp_path)
    assert proc.returncode == 0, proc.stderr
    baseline = json.loads((out / 'result.json').read_text())['outputs']
    proc, out = run_cli(tmp_path, [('体重', 60000, 'g'), ('优势手平均握力', 18000, 'g')], sex='女')
    assert proc.returncode == 0, proc.stderr
    assert json.loads((out / 'result.json').read_text())['outputs'] == baseline
    report = (out / 'report.md').read_text()
    assert report.index('论文卡片') < report.index('你的结果')
    assert '边界:' in report and '筛查不能确诊或排除' in report
    assert '未复现' in report and '优势手' in report
    assert baseline['possible_osteosarcopenia']['value'] == '不符合'


@pytest.mark.parametrize('rows,age,sex', [
    ([], '75', 'female'),
    ([('body_weight_kg', 60, 'kg')], '75', 'female'),
    ([('body_weight_kg', 'nan', 'kg'), ('dominant_grip_mean_kg', 18, 'kg')], '75', 'female'),
    ([('body_weight_kg', 60, 'kg'), ('dominant_grip_mean_kg', -1, 'kg')], '75', 'female'),
    ([('body_weight_kg', 60, 'kg'), ('dominant_grip_mean_kg', 18, 'N')], '75', 'female'),
    ([('体重', 60, ''), ('优势手平均握力', 18, 'kg')], '75', 'female'),
    ([('body_weight_kg', 60, 'kg'), ('body_weight_kg', 61, 'kg'), ('dominant_grip_mean_kg', 18, 'kg')], '75', 'female'),
    ([('unknown', 60, 'kg')], '75', 'female'),
    (None, None, 'female'), (None, 'nan', 'female'), (None, '59', 'female'),
    (None, '106', 'female'), (None, '75', None), (None, '75', 'unknown'),
])
def test_invalid_inputs_exit3_clear_stale(tmp_path, rows, age, sex):
    assert run_cli(tmp_path)[0].returncode == 0
    proc, out = run_cli(tmp_path, rows, age, sex)
    assert proc.returncode == 3, proc.stderr
    assert json.loads((out / 'problems.json').read_text())['problems']
    assert not (out / 'result.json').exists()
    report = (out / 'report.md').read_text()
    assert '这次没有计算' in report and '论文卡片' in report and '边界:' in report


def test_missing_file(tmp_path):
    out = tmp_path / 'out'
    proc = subprocess.run([sys.executable, str(ROOT / 'scripts/personal_report.py'),
                           '--measurements', str(tmp_path / 'absent.csv'), '--out', str(out)])
    assert proc.returncode == 3
    assert (out / 'problems.json').exists()


def test_printed_osta_formula():
    # Methods: OSTA = 0.2 x [body weight (kg) - age (years)]; applied without truncation.
    from personal_report import calculate
    r = calculate({'body_weight_kg': 55, 'dominant_grip_mean_kg': 16.5}, 80, 'female')
    assert r['osta_index'] == -5.0 and r['osta_category'] == '高风险'
    r = calculate({'body_weight_kg': 70, 'dominant_grip_mean_kg': 28}, 75, 'male')
    assert r['osta_index'] == -1.0 and r['possible_osteoporosis'] == '符合'
    assert r['possible_sarcopenia'] == '不符合' and r['possible_osteosarcopenia'] == '不符合'
