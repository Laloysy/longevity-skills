"""Bilateral mean-grip contrast; offline, standard library only."""
import argparse
import json
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import ALL_CAUSE, STEP_KG, BOUNDARY, POPULATION_NOTE

TITLE = '握力差异与全因死亡关联'


def contrast(lower_by_kg, sex):
    """Positive difference means weaker than comparator; same covariates."""
    hr, low, high = ALL_CAUSE[sex]
    exponent = lower_by_kg / STEP_KG
    ends = sorted((low ** exponent, high ** exponent))
    return hr ** exponent, *ends


def calculate(values, sex):
    gap = values['reference_grip_kg'] - values['mean_grip_kg']
    hr, low, high = contrast(gap, sex)
    return {'mean_grip_kg': values['mean_grip_kg'],
            'reference_grip_kg': values['reference_grip_kg'],
            'grip_deficit_kg': gap, 'all_cause_hr': hr,
            'all_cause_hr_ci_low': low, 'all_cause_hr_ci_high': high}


def levers(values, sex, targets):
    current = calculate(values, sex)
    slope = current['all_cause_hr'] * math.log(ALL_CAUSE[sex][0]) / STEP_KG
    result = {'schema': 'longevity-levers/1', 'model': 'grip-strength-mortality-contrast',
              'model_zh': TITLE, 'current': current, 'sensitivity': [
                  {'key': 'mean_grip_kg', 'label_zh': '双手平均握力', 'unit': 'kg',
                   'value': values['mean_grip_kg'], 'hr_per_kg': -slope},
                  {'key': 'reference_grip_kg', 'label_zh': '参照握力（固定比较基准）', 'unit': 'kg',
                   'value': values['reference_grip_kg'], 'hr_per_kg': slope}],
              'levers': [], 'note_zh': BOUNDARY + '情景仅改变平均握力，参照值、性别及其他协变量保持不变；不自动推荐目标。'}
    if targets:
        moved = calculate(values | targets, sex)
        delta = moved['all_cause_hr'] - current['all_cause_hr']
        result['levers'] = [{'key': 'mean_grip_kg', 'label_zh': '双手平均握力', 'unit': 'kg',
                             'from': values['mean_grip_kg'], 'to': targets['mean_grip_kg'],
                             'outputs': moved, 'all_cause_hr_delta': delta}]
        result['targets'] = {'values': targets, 'outputs': moved, 'all_cause_hr_delta': delta}
    return result


def collect(path, manifest):
    try:
        got = skillkit.collect_file(path, manifest)
        problems = list(got.problems)
        for name in got.unmatched:
            problems.append(skillkit.Problem(name, name, 'unknown', f'无法识别项目「{name}」。'))
        return dict(got.values), problems
    except (OSError, ValueError, UnicodeError, AttributeError, TypeError) as exc:
        return {}, [skillkit.Problem('file', '测量文件', 'file', f'无法读取测量文件：{exc}')]


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--age')
    parser.add_argument('--sex')
    parser.add_argument('--targets', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ('result.json', 'problems.json', 'levers.json'):
        (args.out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    values, problems = collect(args.measurements, manifest)
    try:
        age = skillkit.parse_number(args.age) if args.age is not None else None
        problems += skillkit.check_scalar(manifest, 'age', age)
    except ValueError:
        problems.append(skillkit.Problem('age', '年龄', 'parse', '年龄须为有限数值，单位为岁。'))
    sex = {'female': 'female', '女': 'female', '0': 'female',
           'male': 'male', '男': 'male', '1': 'male'}.get(args.sex)
    if sex is None:
        problems.append(skillkit.Problem('sex', '研究分层性别', 'value',
                                        '请提供研究分层性别：female/女/0或male/男/1。'))
    targets = {}
    if args.targets is not None:
        target_manifest = dict(manifest, inputs=[s for s in manifest['inputs'] if s['key'] == 'mean_grip_kg'])
        targets, target_problems = collect(args.targets, target_manifest)
        for p in target_problems:
            p.message_zh = '目标文件：' + p.message_zh
        problems += target_problems
    if problems:
        report = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        first, *rest = report.read_text(encoding='utf-8').splitlines()
        report.write_text('\n'.join([first, '', *paper_card_lines(), '', *rest]) + '\n', encoding='utf-8')
        return skillkit.EXIT_INPUT_PROBLEM
    result = calculate(values, sex)
    scenarios = levers(values, sex, targets)
    lines = [f'# {TITLE}', '', *paper_card_lines(), '', '## 你的结果', '',
             f"年龄：{age:g}岁；研究分层：{'女性' if sex == 'female' else '男性'}。",
             f"双手平均握力：{values['mean_grip_kg']:g} kg；你指定的参照握力：{values['reference_grip_kg']:g} kg。",
             '输入应是左右手测量值的算术平均，不是较强手、惯用手或多次测量的最大值。',
             f"参照值减当前值：{result['grip_deficit_kg']:g} kg（正值表示当前较低）。",
             f"全因死亡关联性风险比 HR：**{result['all_cause_hr']:.3f}**；换算的95%置信区间："
             f"{result['all_cause_hr_ci_low']:.3f}–{result['all_cause_hr_ci_high']:.3f}。", '',
             '比较方向为当前握力相对于参照握力，假设其余协变量相同。HR大于1表示模型中的死亡瞬时发生率较高，'
             '小于1表示较低；它不是某段时间内死亡概率的比值。参照值由你指定，不代表理想值或临床阈值。',
             '这是对论文连续Cox模型的代数换算，未输入其他协变量进行完整个人风险预测。'
             '论文未给绝对风险计算所需的基线生存函数，因此无法计算绝对死亡风险。',
             '置信区间仅传播论文系数的不确定性，不包含握力测量误差或跨人群应用误差；很大的握力差异属于模型外推。',
             '', POPULATION_NOTE]
    if targets:
        moved = scenarios['targets']['outputs']
        lines += ['', '## 目标情景', '',
                  f"将双手平均握力设为{targets['mean_grip_kg']:g} kg，保持参照握力不变，关联性HR为{moved['all_cause_hr']:.3f}"
                  f"（95%区间{moved['all_cause_hr_ci_low']:.3f}–{moved['all_cause_hr_ci_high']:.3f}）。",
                  '这是替换输入后的模型结果，不能解释成训练带来的死亡风险下降。']
    lines += ['', f'边界: {BOUNDARY}']
    (args.out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    skillkit.write_result(args.out, manifest, result)
    (args.out / 'levers.json').write_text(json.dumps(scenarios, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
