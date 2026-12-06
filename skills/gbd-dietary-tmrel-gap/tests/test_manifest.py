"""Printed-table transcription and input-contract tests; validation stays draft.

Appendix 1 Table 8 pp.185–186, 2021 column, prints fruit 340–350,
vegetables 306–372, whole grains 160–210, nuts/seeds 19–24, fibre 22–25,
legumes 100–110 g/day; omega-6 9–10%; seafood omega-3 470–660 mg/day;
processed meat and SSBs 0 g/day; urinary sodium 1–5 g/day;
red meat 0–200 g/day; trans fat 0–1.1%; calcium 0.72–0.86 (males),
1.1–1.2 (females) g/day; milk 280–340 (males), 500–610 (females) g/day.
Table S9 p.513 instead prints female calcium 1.06–1.2 g/day.
These are printed lookup constants, NOT an independent personal gap example.
No invented gap output is used as a paper validation example.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import presets
from personal_report import calculate

# Independent transcription from Table 8; omega-3 units converted exactly.
PRINTED = {
    'fruits_g_d': (340, 350), 'vegetables_g_d': (306, 372),
    'whole_grains_g_d': (160, 210), 'nuts_seeds_g_d': (19, 24),
    'fibre_g_d': (22, 25), 'legumes_g_d': (100, 110),
    'omega6_energy_pct': (9, 10), 'seafood_omega3_g_d': (470 / 1000, 660 / 1000),
    'processed_meat_g_d': (0, 0), 'sugar_sweetened_beverages_g_d': (0, 0),
    'urinary_sodium_g_d': (1, 5), 'red_meat_g_d': (0, 200),
    'trans_fat_energy_pct': (0, 1.1),
}


def run(tmp_path, rows='水果,340,g/d\n', age='50', sex=None, targets=None):
    out = tmp_path / 'out'
    args = [sys.executable, str(ROOT / 'scripts/personal_report.py'), '--out', str(out)]
    if rows is not None:
        source = tmp_path / 'intake.csv'
        source.write_text('marker,value,unit\n' + rows, encoding='utf-8')
        args += ['--measurements', str(source)]
    if age is not None:
        args += ['--age', str(age)]
    if sex is not None:
        args += ['--sex', sex]
    if targets is not None:
        source = tmp_path / 'targets.csv'
        source.write_text('marker,value,unit\n' + targets, encoding='utf-8')
        args += ['--targets', str(source)]
    return subprocess.run(args, capture_output=True, text=True), out


def read_outputs(out):
    return {k: v['value'] for k, v in json.loads((out / 'result.json').read_text())['outputs'].items()}


def test_printed_table8_and_s9_transcription():
    for key, bounds in PRINTED.items():
        assert presets.bounds(key, None) == bounds
    assert presets.bounds('milk_g_d', 'male') == (280, 340)
    assert presets.bounds('milk_g_d', 'female') == (500, 610)
    assert presets.bounds('calcium_g_d', 'male') == (0.72, 0.86)
    assert presets.bounds('calcium_g_d', 'female') == (1.1, 1.2)
    assert presets.FEMALE_CALCIUM_S9 == (1.06, 1.2)


def test_manifest_and_input_definitions():
    manifest = json.loads((ROOT / 'skill.json').read_text())
    specs = {s['key']: s for s in manifest['inputs'] if s['from'] == 'measurements'}
    assert set(specs) == set(presets.FOODS)
    for key, row in presets.FOODS.items():
        assert specs[key]['unit'] == row['unit']
        assert specs[key]['range'] == [0, row['maximum']]
    assert manifest['validation']['status'] == 'draft'
    assert manifest['inputs_status'] == 'draft'


def test_all_printed_endpoints_through_cli(tmp_path):
    # Boundary and arithmetic identities, not claims of printed personal examples.
    rows = ''.join(f"{key},{lo},{presets.FOODS[key]['unit']}\n" for key, (lo, hi) in PRINTED.items())
    proc, out = run(tmp_path, rows)
    assert proc.returncode == 0, proc.stderr
    values = read_outputs(out)
    for key, (lo, hi) in PRINTED.items():
        prefix = presets.FOODS[key]['prefix']
        assert values[prefix + '_lower_difference'] + lo == pytest.approx(lo)
        assert values[prefix + '_upper_difference'] + lo == pytest.approx(hi)
        assert values[prefix + '_position'] == 'within'
    text = (out / 'report.md').read_text()
    assert text.index('## 论文卡片') < text.index('## 你的记录')
    assert presets.BOUNDARY in text and '仍在验证' in text


def test_female_calcium_discrepancy_is_not_hidden(tmp_path):
    proc, out = run(tmp_path, '膳食钙,1.06,g/d\n牛奶,500,g/d\n', sex='female')
    assert proc.returncode == 0, proc.stderr
    values = read_outputs(out)
    assert values['calcium_lower_difference'] + 1.06 == pytest.approx(1.1)
    assert values['calcium_s9_lower_difference'] + 1.06 == pytest.approx(1.06)
    assert values['calcium_position'] == 'below'
    assert values['calcium_s9_position'] == 'within'
    assert values['milk_lower_difference'] + 500 == 500
    text = (out / 'report.md').read_text()
    assert '1.06' in text and '1.1' in text and '不一致' in text


def test_partial_records_targets_and_exact_percent_conversion(tmp_path):
    proc, out = run(tmp_path, '水果,340,g/d\nomega-6 energy percent,0.09,1\n',
                    targets='水果,350,g/d\n')
    assert proc.returncode == 0, proc.stderr
    values = read_outputs(out)
    assert values['omega6_lower_difference'] + 9 == 9
    assert 'milk_position' not in values
    lever = json.loads((out / 'levers.json').read_text())
    assert lever['schema'] == 'longevity-levers/1'
    assert lever['targets']['outputs']['fruits_upper_difference'] + 350 == 350
    assert len(lever['levers']) == 1
    assert lever['targets']['outputs']['omega6_lower_difference'] == values['omega6_lower_difference']
    current = values['fruits_lower_difference']
    moved = lever['targets']['outputs']['fruits_lower_difference']
    assert moved - current == pytest.approx(340 - 350)


@pytest.mark.parametrize('kwargs', [
    {'rows': None}, {'rows': ''}, {'rows': '水果,,g/d\n'},
    {'rows': '水果,340,kg\n'}, {'rows': '水果,5001,g/d\n'},
    {'rows': '水果,-1,g/d\n'}, {'rows': '水果,NaN,g/d\n'},
    {'rows': '水果,340,\n'}, {'rows': '水果,340,g/d\n未知项目,1,g/d\n'},
    {'rows': '水果,340,g/d\nfruits,350,g/d\n'},
    {'age': None}, {'age': 'NaN'}, {'age': 'abc'}, {'age': '24'},
    {'rows': '牛奶,280,g/d\n'}, {'sex': 'unknown'},
    {'rows': 'omega6_energy_pct,99,%\ntrans_fat_energy_pct,9,%\n'},
    {'targets': ''}, {'targets': '水果,,g/d\n'}, {'targets': '水果,-1,g/d\n'},
    {'targets': '牛奶,500,g/d\n'}, {'targets': '未知项目,1,g/d\n'},
])
def test_bad_or_missing_input_returns_three(tmp_path, kwargs):
    proc, out = run(tmp_path, **kwargs)
    assert proc.returncode == 3, proc.stderr
    assert (out / 'problems.json').exists()
    assert not (out / 'result.json').exists()
    assert not (out / 'levers.json').exists()
    text = (out / 'report.md').read_text()
    assert '## 论文卡片' in text and presets.BOUNDARY in text
    assert '## 你的记录' not in text


def test_failed_rerun_clears_old_results_and_success_clears_problems(tmp_path):
    assert run(tmp_path)[0].returncode == 0
    proc, out = run(tmp_path, targets='水果,-1,g/d\n')
    assert proc.returncode == 3 and not (out / 'result.json').exists()
    assert run(tmp_path)[0].returncode == 0
    assert not (out / 'problems.json').exists()


def test_wrong_path(tmp_path):
    proc = subprocess.run([sys.executable, str(ROOT / 'scripts/personal_report.py'),
        '--measurements', str(tmp_path / 'absent.csv'), '--age', '50', '--out', str(tmp_path / 'out')])
    assert proc.returncode == 3


def test_direction_and_inclusive_boundaries():
    for x, label in [(0, 'below'), (340, 'within'), (350, 'within'), (372, 'above')]:
        result = calculate({'fruits_g_d': x}, None)
        assert result['fruits_position'] == label
        assert result['fruits_lower_difference'] + x == 340
        assert result['fruits_upper_difference'] + x == 350
