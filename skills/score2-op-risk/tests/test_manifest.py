"""Printed expectations transcribed before implementation, Supplementary Methods Table 3.

Cambridge supporting information p.14, DOI 10.1093/eurheartj/ehab312.
Both: age 75, TC 5.5 mmol/L, HDL 1.3 mmol/L, SBP 140 mmHg,
current smoker, no diabetes; low risk region.
The regional example conflicts with the general rescaling table; strict xfails
retain the unmet published expectations without inventing replacement numbers.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import personal_report as report
import presets

VALUES = {'sbp_mmhg': 140, 'tc_mmol_l': 5.5, 'hdl_mmol_l': 1.3}


@pytest.mark.parametrize('sex,expected', [
    ('female', [14, 18, 28, 44]), ('male', [16, 21, 24, 37]),
])
def test_graphical_abstract_all_regions(sex, expected):
    # Published Graphical Abstract, individual example (not the manuscript's
    # body-text non-HDL example): age 75, smoker, no diabetes, SBP 140,
    # Cholesterol 4.5 mmol/L, HDL-c 1.4 mmol/L. Outputs are integer percents.
    for region, printed in zip(('low', 'moderate', 'high', 'very_high'), expected):
        result = report.compute({'sbp_mmhg': 140, 'tc_mmol_l': 4.5, 'hdl_mmol_l': 1.4},
                                75, sex, True, False, region)
        assert result['risk_10y_pct'] == pytest.approx(printed, abs=0.5)


@pytest.mark.parametrize('sex,expected', [('female', 24.4), ('male', 29.7)])
def test_printed_unrecalibrated_examples(sex, expected):
    # Printed: "= 0.2442 = 24.4%" and "= 0.2966 = 29.7%".
    result = report.compute(VALUES, 75, sex, True, False, 'low')
    assert result['unrecalibrated_risk_10y_pct'] == pytest.approx(expected, abs=0.05)


@pytest.mark.xfail(strict=True, reason='Methods Table 1 rescaling conflicts with Table 3; known inconsistent printed example')
@pytest.mark.parametrize('sex,expected', [('female', 14), ('male', 19.3)])
def test_printed_regional_examples(sex, expected):
    # Printed: "= 0.1397 = 14%" and "= 0.1930 = 19.3%".
    result = report.compute(VALUES, 75, sex, True, False, 'low')
    assert result['risk_10y_pct'] == pytest.approx(expected, abs=0.05)


def test_manifest_units():
    manifest = json.loads((ROOT / 'skill.json').read_text())
    specs = {s['key']: s for s in manifest['inputs']}
    assert {key: specs[key]['unit'] for key in presets.MEASUREMENT_UNITS} == presets.MEASUREMENT_UNITS
    assert manifest['validation']['status'] == 'reproduced'


def run(tmp_path, rows=None, extra=(), omit=()):
    path = tmp_path / 'input.csv'
    path.write_text('marker,value,unit\n' + (rows if rows is not None else
                    '收缩压,140,mmHg\n总胆固醇,5.5,mmol/L\nHDL-C,1.3,mmol/L\n'))
    options = {'--age': '75', '--sex': 'female', '--smoker': 'yes',
               '--diabetes': 'no', '--prior-cvd': 'no', '--region': 'low'}
    args = [sys.executable, str(ROOT / 'scripts/personal_report.py'),
            '--measurements', str(path), '--out', str(tmp_path / 'out')]
    for key, value in options.items():
        if key not in omit:
            args += [key, value]
    return subprocess.run(args + list(extra), text=True, capture_output=True)


def test_cli_printed_example_and_conversion(tmp_path):
    result = run(tmp_path)
    assert result.returncode == 0, result.stderr
    output = json.loads((tmp_path / 'out/result.json').read_text())['outputs']
    assert output['unrecalibrated_risk_10y_pct']['value'] == pytest.approx(24.4, abs=0.05)
    text = (tmp_path / 'out/report.md').read_text()
    assert text.index('论文卡片') < text.index('## 个人结果')
    assert presets.BOUNDARY in text and '图形摘要' in text
    assert '10.1093/eurheartj/ehab312' in text
    converted = run(tmp_path, f'SBP,{140/7.500617},kPa\nTC,{5.5*38.665},mg/dL\nHDL-C,{1.3*38.665},mg/dL\n')
    assert converted.returncode == 0, converted.stderr
    new = json.loads((tmp_path / 'out/result.json').read_text())['outputs']
    for key in ('risk_10y_pct', 'unrecalibrated_risk_10y_pct', 'linear_predictor'):
        assert new[key]['value'] == pytest.approx(output[key]['value'])


@pytest.mark.parametrize('rows,extra,omit', [
    ('SBP,140,mg/dL\nTC,5.5,mmol/L\nHDL-C,1.3,mmol/L\n', (), ()),
    ('SBP,900,mmHg\nTC,5.5,mmol/L\nHDL-C,1.3,mmol/L\n', (), ()),
    ('SBP,140,mmHg\nTC,5.5,mmol/L\n', (), ()),
    ('SBP,nan,mmHg\nTC,5.5,mmol/L\nHDL-C,1.3,mmol/L\n', (), ()),
    ('SBP,140,mmHg\nTC,1,mmol/L\nHDL-C,1.3,mmol/L\n', (), ()),
    (None, (), ('--smoker',)), (None, (), ('--region',)),
    (None, (), ('--prior-cvd',)), (None, ('--prior-cvd', 'yes'), ()),
    (None, ('--sex', 'unknown'), ()), (None, ('--diabetes', 'unknown'), ()),
    (None, ('--region', 'China'), ()), (None, ('--age', '69'), ()),
    (None, ('--age', '90'), ()), (None, ('--age', 'nan'), ()),
    (None, ('--age', 'abc'), ()),
])
def test_bad_inputs_exit_three(tmp_path, rows, extra, omit):
    assert run(tmp_path).returncode == 0
    result = run(tmp_path, rows, extra, omit)
    assert result.returncode == 3, result.stderr
    out = tmp_path / 'out'
    assert json.loads((out / 'problems.json').read_text())['problems']
    assert not (out / 'result.json').exists()
    assert not (out / 'levers.json').exists()
    text = (out / 'report.md').read_text()
    assert '论文卡片' in text and presets.BOUNDARY in text
    assert '这次没有计算' in text


def test_targets_reproduce_printed_raw_risk(tmp_path):
    target = tmp_path / 'targets.csv'
    target.write_text('marker,value,unit\nSBP,140,mmHg\nTC,5.5,mmol/L\nHDL-C,1.3,mmol/L\n')
    result = run(tmp_path, 'SBP,160,mmHg\nTC,6,mmol/L\nHDL-C,1,mmol/L\n', ('--targets', str(target)))
    assert result.returncode == 0, result.stderr
    changes = json.loads((tmp_path / 'out/levers.json').read_text())
    assert changes['targets']['unrecalibrated_risk_10y_pct'] == pytest.approx(24.4, abs=0.05)
    assert len(changes['levers']) == 3
    assert len(changes['sensitivity']) == 3
    for item in changes['sensitivity']:
        current = {'sbp_mmhg':160, 'tc_mmol_l':6, 'hdl_mmol_l':1}
        k = item['key']
        high = report.compute({**current, k: current[k]+0.0001}, 75, 'female', True, False, 'low')['risk_10y_pct']
        low = report.compute({**current, k: current[k]-0.0001}, 75, 'female', True, False, 'low')['risk_10y_pct']
        assert item['per_unit'] == pytest.approx((high-low)/0.0002, rel=1e-6)


@pytest.mark.parametrize('rows', ['age,70,a\n', 'smoker,0,1\n', 'TC,9000,mmol/L\n',
                                 'SBP,140,mg/dL\n', 'HDL-C,6,mmol/L\n', ''])
def test_invalid_targets(tmp_path, rows):
    target = tmp_path / 'targets.csv'
    target.write_text('marker,value,unit\n'+rows)
    result = run(tmp_path, extra=('--targets', str(target)))
    assert result.returncode == 3, result.stderr
    assert not (tmp_path / 'out/result.json').exists()


def test_unreadable_input(tmp_path):
    result = run(tmp_path, extra=('--measurements', str(tmp_path/'missing.csv')))
    assert result.returncode == 3
