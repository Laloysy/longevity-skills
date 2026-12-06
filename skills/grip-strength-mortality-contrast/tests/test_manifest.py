"""Printed contrast: Fig 1 and supplementary Table F, all-cause, Model 4."""
import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from personal_report import contrast, calculate, levers
from presets import INPUT_UNITS


def test_printed_five_kg_contrast():
    # Fig 1: "per 5 kg lower grip strength"; All cause mortality:
    # "Women 1.20 (1.17 to 1.23)"; "Men 1.16 (1.15 to 1.17)".
    # The printed input is a difference, not invented individual grip values.
    assert contrast(5, 'female') == pytest.approx((1.20, 1.17, 1.23), abs=1e-12)
    assert contrast(5, 'male') == pytest.approx((1.16, 1.15, 1.17), abs=1e-12)


def test_manifest_units():
    manifest = json.loads((ROOT / 'skill.json').read_text())
    assert {s['key']: s.get('unit') for s in manifest['inputs']} == INPUT_UNITS


def run_cli(tmp_path, rows=None, age='55', sex='female', targets=None):
    source = tmp_path / 'measurements.csv'
    with source.open('w') as f:
        writer = csv.writer(f)
        writer.writerow(['marker', 'value', 'unit'])
        writer.writerows(rows if rows is not None else [
            ('mean_grip_kg', 25, 'kg'), ('reference_grip_kg', 30, 'kg')])
    out = tmp_path / 'out'
    cmd = [sys.executable, str(ROOT / 'scripts/personal_report.py'),
           '--measurements', str(source), '--out', str(out)]
    for flag, value in [('--age', age), ('--sex', sex)]:
        if value is not None:
            cmd += [flag, value]
    if targets is not None:
        path = tmp_path / 'targets.csv'
        path.write_text('marker,value,unit\n' + targets)
        cmd += ['--targets', str(path)]
    return subprocess.run(cmd, text=True, capture_output=True), out


def test_cli_printed_contrast_and_card(tmp_path):
    # Synthetic absolute measurements give the paper's printed 5 kg contrast.
    proc, out = run_cli(tmp_path)
    assert proc.returncode == 0, proc.stderr
    result = json.loads((out / 'result.json').read_text())['outputs']
    assert result['all_cause_hr']['value'] == pytest.approx(1.20)
    assert result['all_cause_hr_ci_low']['value'] == pytest.approx(1.17)
    assert result['all_cause_hr_ci_high']['value'] == pytest.approx(1.23)
    report = (out / 'report.md').read_text()
    assert report.index('论文卡片') < report.index('你的结果')
    assert '边界:' in report and '不能据此开始或停止用药' in report
    assert '死亡概率' in report and '训练收益' in report


@pytest.mark.parametrize('rows,age,sex,targets', [
    ([('mean_grip_kg', 25, 'N'), ('reference_grip_kg', 30, 'kg')], '55', 'female', None),
    ([('mean_grip_kg', 151, 'kg'), ('reference_grip_kg', 30, 'kg')], '55', 'female', None),
    ([('reference_grip_kg', 30, 'kg')], '55', 'female', None),
    ([('mean_grip_kg', 'nan', 'kg'), ('reference_grip_kg', 30, 'kg')], '55', 'female', None),
    ([('mean_grip_kg', 25, 'kg'), ('mean_grip_kg', 24, 'kg'), ('reference_grip_kg', 30, 'kg')], '55', 'female', None),
    ([('握力均值', 25, ''), ('reference_grip_kg', 30, 'kg')], '55', 'female', None),
    (None, None, 'female', None), (None, 'nan', 'female', None),
    (None, '39', 'female', None), (None, '70', 'female', None),
    (None, '55', None, None), (None, '55', 'unknown', None),
    (None, '55', 'female', 'mean_grip_kg,151,kg\n'),
    (None, '55', 'female', 'mean_grip_kg,30,N\n'),
    (None, '55', 'female', 'reference_grip_kg,40,kg\n'),
    (None, '55', 'female', 'unknown,30,kg\n'),
    (None, '55', 'female', ''),
])
def test_invalid_exit3_clears_stale(tmp_path, rows, age, sex, targets):
    assert run_cli(tmp_path)[0].returncode == 0
    proc, out = run_cli(tmp_path, rows, age, sex, targets)
    assert proc.returncode == 3, proc.stderr
    assert (out / 'problems.json').exists()
    assert not (out / 'result.json').exists()
    assert not (out / 'levers.json').exists()
    report = (out / 'report.md').read_text()
    assert '这次没有计算' in report and '论文卡片' in report
    assert '你的结果' not in report


def test_unit_conversion_and_aliases(tmp_path):
    proc, out = run_cli(tmp_path, [('握力均值', 25000, 'g'),
                                 ('参照握力', 30 / 0.45359237, 'lb')], sex='女')
    assert proc.returncode == 0, proc.stderr
    assert json.loads((out / 'result.json').read_text())['outputs']['all_cause_hr']['value'] == pytest.approx(1.20)


def test_targets_reproduce_printed_contrast(tmp_path):
    # Current equals reference; target is 5 kg lower, the printed contrast.
    proc, out = run_cli(tmp_path, [('mean_grip_kg', 30, 'kg'),
                                 ('reference_grip_kg', 30, 'kg')],
                        targets='mean_grip_kg,25,kg\n')
    assert proc.returncode == 0, proc.stderr
    value = json.loads((out / 'levers.json').read_text())
    assert value['targets']['outputs']['all_cause_hr'] == pytest.approx(1.20)
    assert value['levers'][0]['outputs']['all_cause_hr'] == pytest.approx(1.20)
    assert value['sensitivity'][0]['hr_per_kg'] < 0


def test_direction_and_ci_order():
    # Algebraic invariants, not additional paper examples.
    for sex in ('female', 'male'):
        assert contrast(0, sex) == (1, 1, 1)
        hr, low, high = contrast(5, sex)
        reverse = contrast(-5, sex)
        assert reverse == pytest.approx((1 / hr, 1 / high, 1 / low))
        assert contrast(10, sex) == pytest.approx((hr ** 2, low ** 2, high ** 2))


def test_sensitivity_matches_numerical_derivative():
    values = {'mean_grip_kg': 25, 'reference_grip_kg': 30}
    got = levers(values, 'female', {})['sensitivity']
    for item in got:
        high = calculate(values | {item['key']: values[item['key']] + 1e-4}, 'female')['all_cause_hr']
        low = calculate(values | {item['key']: values[item['key']] - 1e-4}, 'female')['all_cause_hr']
        assert item['hr_per_kg'] == pytest.approx((high - low) / 2e-4)
