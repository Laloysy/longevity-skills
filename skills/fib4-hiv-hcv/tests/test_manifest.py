"""Paper examples precede implementation; no fitted constants or synthetic expected scores."""
import json
import math
from pathlib import Path
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def test_printed_example_one():
    # Results, Development of a Novel Model to Predict Fibrosis, example before Fig. 1.
    # Printed inputs: age 45 years, AST 110 U/L, PLT 99 × 10^9/L, ALT 100 U/L; output 5.
    from presets import fib4
    assert fib4(dict(age_years=45, ast_u_l=110, platelets_10e9_l=99, alt_u_l=100)) == pytest.approx(5, abs=1e-12)


def test_printed_example_two():
    # Same paragraph: age 35, AST 75, PLT 263, ALT 100; printed FIB-4 1.0.
    # Tolerance is half of the last printed decimal place, not a fitted constant.
    from presets import fib4
    assert fib4(dict(age_years=35, ast_u_l=75, platelets_10e9_l=263, alt_u_l=100)) == pytest.approx(1.0, abs=0.05)


def test_table5_boundaries():
    from presets import classify, classify_moderate
    for fn, low, high in [(classify, 1.45, 3.25), (classify_moderate, 0.6, 1.0)]:
        assert fn(low) == 'low'
        assert fn(high) == 'high'
        assert fn(math.nextafter(low, math.inf)) == 'indeterminate'
        assert fn(math.nextafter(high, -math.inf)) == 'indeterminate'
        assert fn(math.nextafter(low, -math.inf)) == 'low'
        assert fn(math.nextafter(high, math.inf)) == 'high'


def test_manifest_matches_presets():
    from presets import INPUTS
    manifest = json.loads((ROOT / 'skill.json').read_text())
    assert {s['key']: (s['unit'], tuple(s['range'])) for s in manifest['inputs']} == INPUTS
    assert manifest['validation']['status'] == 'reproduced'
    assert manifest['inputs_status'] == 'verified'


VALID = 'marker,value,unit\nAST,110,U/L\nALT,100,U/L\nPLT,99,10^9/L\n'


def run_report(tmp_path, content=VALID, age='45', targets=None):
    path = tmp_path / 'labs.csv'
    path.write_text(content)
    out = tmp_path / 'out'
    args = [sys.executable, str(ROOT / 'scripts/personal_report.py'), '--measurements', str(path), '--out', str(out)]
    if age is not None:
        args += ['--age', age]
    if targets is not None:
        target = tmp_path / 'targets.csv'
        target.write_text(targets)
        args += ['--targets', str(target)]
    return subprocess.run(args, capture_output=True, text=True), out


def test_paper_example_end_to_end(tmp_path):
    run, out = run_report(tmp_path)
    assert run.returncode == 0, run.stderr
    outputs = json.loads((out / 'result.json').read_text())['outputs']
    assert outputs['fib4_index']['value'] == pytest.approx(5, abs=1e-12)
    assert outputs['fib4_category']['value'] == 'high'
    assert outputs['moderate_fibrosis_category']['value'] == 'high'
    report = (out / 'report.md').read_text()
    assert report.index('## 论文卡片') < report.index('## 你的结果')
    assert '边界:' in report and '不能据此开始或停止用药' in report
    assert 'HIV/HCV' in report and '表 5B' in report


@pytest.mark.parametrize('old,new', [
    ('110,U/L', '110,mg/dL'), ('99,10^9/L', '0,10^9/L'),
    ('100,U/L', '0,U/L'), ('110,U/L', 'nan,U/L'),
    ('110,U/L', '110,'), ('99,10^9/L', '99000,10^9/L'),
    ('PLT,99,10^9/L\n', ''), ('100,U/L', 'abc,U/L'),
])
def test_bad_measurements_exit_three(tmp_path, old, new):
    run, out = run_report(tmp_path, VALID.replace(old, new))
    assert run.returncode == 3, run.stderr
    assert (out / 'problems.json').exists()
    assert not (out / 'result.json').exists() and not (out / 'levers.json').exists()
    report = (out / 'report.md').read_text()
    assert '## 论文卡片' in report and '边界:' in report
    assert '## 你的结果' not in report


@pytest.mark.parametrize('age', [None, 'unknown', 'nan', '17', '130'])
def test_missing_or_invalid_age(tmp_path, age):
    run, out = run_report(tmp_path, age=age)
    assert run.returncode == 3 and (out / 'problems.json').exists()


def test_unit_conversion_and_stale_outputs(tmp_path):
    alternative = '项目,结果,单位\n谷草转氨酶,1.8333333333333333,ukat/L\n谷丙转氨酶,100,IU/L\n血小板计数,99000,/uL\n'
    run, out = run_report(tmp_path, alternative)
    assert run.returncode == 0, run.stderr
    assert json.loads((out / 'result.json').read_text())['outputs']['fib4_index']['value'] == pytest.approx(5)
    run, out = run_report(tmp_path, age=None)
    assert run.returncode == 3 and not (out / 'result.json').exists()
    run, out = run_report(tmp_path)
    assert run.returncode == 0 and not (out / 'problems.json').exists()


def test_targets_reproduce_second_printed_example(tmp_path):
    # Fix age to printed second example and replace labs by that example's labs.
    run, out = run_report(tmp_path, age='35', targets='marker,value,unit\nAST,75,U/L\nPLT,263,10^9/L\nALT,100,U/L\n')
    assert run.returncode == 0, run.stderr
    result = json.loads((out / 'levers.json').read_text())
    assert result['targets']['fib4_index'] == pytest.approx(1.0, abs=0.05)
    assert len(result['levers']) == 3
    slopes = {x['key']: x['score_per_unit'] for x in result['sensitivity']}
    assert slopes['ast_u_l'] > 0 and slopes['alt_u_l'] < 0 and slopes['platelets_10e9_l'] < 0


@pytest.mark.parametrize('target', ['ALT,0,U/L', 'AST,20,mg/dL', 'age,40,a', 'unknown,2,1', ''])
def test_invalid_targets(tmp_path, target):
    run, out = run_report(tmp_path, targets='marker,value,unit\n' + target + '\n')
    assert run.returncode == 3 and (out / 'problems.json').exists()
    assert not (out / 'result.json').exists()


def test_outside_original_population_is_explicit(tmp_path):
    run, out = run_report(tmp_path, VALID.replace('99,10^9/L', '69,10^9/L'))
    assert run.returncode == 0
    assert '低于原研究入组下限' in (out / 'report.md').read_text()


def test_missing_file_is_input_problem(tmp_path):
    out = tmp_path / 'out'
    run = subprocess.run([sys.executable, str(ROOT / 'scripts/personal_report.py'), '--measurements', str(tmp_path / 'absent.csv'), '--age', '45', '--out', str(out)])
    assert run.returncode == 3 and (out / 'problems.json').exists()
