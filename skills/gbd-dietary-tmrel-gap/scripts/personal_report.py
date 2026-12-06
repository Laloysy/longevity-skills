"""Compare supplied adult dietary records with printed GBD 2021 endpoints."""
import argparse
import csv
import json
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BOUNDARY, FEMALE_CALCIUM_S9, FOODS, POPULATION, bounds

TITLE = 'GBD 2021饮食参考范围差值'
POSITIONS = {'below': '低于', 'within': '位于', 'above': '高于'}


def comparison(prefix, value, interval):
    lo, hi = interval
    return {prefix + '_lower_difference': lo - value,
            prefix + '_upper_difference': hi - value,
            prefix + '_position': 'below' if value < lo else 'above' if value > hi else 'within'}


def calculate(values, sex):
    outputs = {}
    for key, value in values.items():
        outputs.update(comparison(FOODS[key]['prefix'], value, bounds(key, sex)))
        if key == 'calcium_g_d' and sex == 'female':
            outputs.update(comparison('calcium_s9', value, FEMALE_CALCIUM_S9))
    return outputs


def read_input(path, manifest):
    try:
        collected = skillkit.collect_file(path, manifest)
        problems = list(collected.problems)
        if collected.unmatched:
            problems.append(skillkit.Problem('measurements', '记录项目', 'unknown',
                            '无法识别以下项目，请核对名称：' + '、'.join(collected.unmatched)))
        # Optional inputs permit a subset, but an explicitly supplied blank row
        # must not silently disappear. Matching and numeric parsing stay in skillkit.
        if path is not None:
            for row in skillkit.read_rows(path):
                if not any(row.values()):
                    continue
                one = skillkit.collect_measurements([row], manifest)
                if not one.values and not one.problems and not one.unmatched:
                    problems.append(skillkit.Problem('measurements', '记录数值', 'missing',
                                    '有一行记录缺少名称或数值；请补全，或删除该行表示未提供。'))
        if not collected.values and not problems:
            problems.append(skillkit.Problem('measurements', '摄入或尿钠记录', 'missing',
                            '至少提供一项同口径的日均摄入量或完整24小时尿钠，附名称、数值及单位。'))
        return collected.values, problems
    except (OSError, ValueError, TypeError, csv.Error) as exc:
        return {}, [skillkit.Problem('measurements', '记录表', 'file', f'无法读取记录表：{exc}')]


def energy_problems(values):
    if values.get('omega6_energy_pct', 0) + values.get('trans_fat_energy_pct', 0) > 100:
        return [skillkit.Problem('omega6_energy_pct', '脂肪酸供能比', 'range',
                'Omega-6与反式脂肪供能比之和超过100%，请核对单位和记录。')]
    return []


def make_levers(values, targets, sex):
    current = calculate(values, sex)
    sensitivity = []
    for key, value in values.items():
        row = FOODS[key]
        for suffix in ('lower_difference', 'upper_difference'):
            sensitivity.append(dict(key=key, label_zh=row['label'], unit=row['unit'], value=value,
                                    output=row['prefix']+'_'+suffix, per_unit=-1.0))
        if key == 'calcium_g_d' and sex == 'female':
            for suffix in ('lower_difference', 'upper_difference'):
                sensitivity.append(dict(key=key, label_zh=row['label']+'（表S9）', unit=row['unit'],
                                        value=value, output='calcium_s9_'+suffix, per_unit=-1.0))
    result = dict(schema='longevity-levers/1', model='gbd_dietary_tmrel_gap',
                  model_zh='与印出参考端点的算术差值', current=current,
                  sensitivity=sensitivity, levers=[],
                  note_zh='情景值由用户提供；敏感度仅表示记录变化对端点差值的影响，供能比每单位为一个百分点；不表示疾病风险或饮食改变的收益。')
    if targets:
        def numeric_changes(moved):
            return {key: moved[key] - value for key, value in current.items()
                    if isinstance(value, (int, float))}
        for key, value in targets.items():
            moved = calculate({**values, key: value}, sex)
            result['levers'].append(dict(key=key, label_zh=FOODS[key]['label'], unit=FOODS[key]['unit'],
                                       **{'from': values[key]}, to=value, outputs=moved,
                                       changes=numeric_changes(moved)))
        moved = calculate({**values, **targets}, sex)
        result['targets'] = dict(values=targets, outputs=moved, changes=numeric_changes(moved))
    return result


def result_table(values, sex):
    outputs = calculate(values, sex)
    lines = ['| 项目 | 记录 | 印出参考范围 | 下端点减记录 | 上端点减记录 | 位置 |',
             '|---|---:|---:|---:|---:|---|']
    for key, value in values.items():
        row = FOODS[key]
        interval = bounds(key, sex)
        variants = [(row['prefix'], row['label'] + ('（表1/8）' if key == 'calcium_g_d' and sex == 'female' else ''), interval)]
        if key == 'calcium_g_d' and sex == 'female':
            variants.append(('calcium_s9', '膳食钙（表S9）', FEMALE_CALCIUM_S9))
        for prefix, label, (lo, hi) in variants:
            unit = '克/日' if row['unit'] == 'g/d' else '%'
            delta_unit = '克/日' if row['unit'] == 'g/d' else '百分点'
            lines.append(f"| {label} | {value:g} {unit} | {lo:g}–{hi:g} {unit} | "
                         f"{outputs[prefix+'_lower_difference']:g} {delta_unit} | "
                         f"{outputs[prefix+'_upper_difference']:g} {delta_unit} | "
                         f"{POSITIONS[outputs[prefix+'_position']]} |")
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--targets', type=Path)
    parser.add_argument('--age')
    parser.add_argument('--sex', help='male或female；钙和牛奶必需')
    parser.add_argument('--out', type=Path, default=Path('out'))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for filename in ('report.md', 'result.json', 'problems.json', 'levers.json'):
        (args.out / filename).unlink(missing_ok=True)
    values, problems = read_input(args.measurements, manifest)
    try:
        age = None if args.age is None else float(args.age)
        if age is not None and not math.isfinite(age):
            raise ValueError('non-finite')
        problems += skillkit.check_scalar(manifest, 'age', age)
    except (ValueError, TypeError):
        problems.append(skillkit.Problem('age', '年龄', 'parse', '年龄需要以岁填写有限数值。'))
    if args.sex not in (None, 'male', 'female'):
        problems.append(skillkit.Problem('sex', '论文性别分层', 'category', '性别分层只接受male或female；无法套用时不计算钙和牛奶。'))
    if any(key in values for key in ('calcium_g_d', 'milk_g_d')) and args.sex is None:
        problems.append(skillkit.Problem('sex', '论文性别分层', 'missing', '钙和牛奶的参考范围按性别分层，需提供--sex male或female。'))
    problems += energy_problems(values)
    targets = {}
    if args.targets is not None:
        targets, target_problems = read_input(args.targets, manifest)
        for problem in target_problems:
            problem.message_zh = '情景表：' + problem.message_zh
        problems += target_problems
        for key in targets.keys() - values.keys():
            problems.append(skillkit.Problem(key, FOODS[key]['label'], 'missing',
                            '该情景项目缺少当前记录，无法计算变化。'))
        problems += energy_problems({**values, **targets})
        # Each individual scenario is also reported in levers.json.
        for key, value in targets.items():
            problems += energy_problems({**values, key: value})
    card = [f'# {TITLE}', '', *paper_card_lines(), '']
    if problems:
        path = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        body = path.read_text(encoding='utf-8').split('\n', 2)[2]
        path.write_text('\n'.join(card) + '\n' + body, encoding='utf-8')
        return skillkit.EXIT_INPUT_PROBLEM
    current = calculate(values, args.sex)
    levers = make_levers(values, targets, args.sex)
    body = ['## 你的记录', '', f'年龄：{age:g}岁。' + (f'论文性别分层：{"男性" if args.sex == "male" else "女性"}。' if args.sex else ''), '',
            *result_table(values, args.sex), '',
            '差值为参考端点减记录值：正值表示记录低于该端点，负值表示记录高于该端点。位置包含上下端点，只是数值比较。', '',
            '保护性项目及钙、牛奶的范围来自研究暴露分布；红肉和反式脂肪的范围是TMREL估计的95%不确定区间。两者都不是个人安全区间；“位于范围”不代表安全，“高于范围”不等于需要减少摄入。', '',
            POPULATION, '']
    if args.sex == 'female' and 'calcium_g_d' in values:
        body += ['原表不一致：女性钙在饮食表1和表8为1.1–1.2克/日，在表S9为1.06–1.2克/日。上表并列两种比较，不将任何一种认定为纠正后的数值。', '']
    absent = [row['label'] for key, row in FOODS.items() if key not in values]
    if absent:
        body += ['未提供、未计算：' + '、'.join(absent) + '。没有补零，也没有合计评分。', '']
    body += ['## 记录口径', '']
    for key in values:
        body += [f"- {FOODS[key]['label']}：{FOODS[key]['definition']}"]
    body += ['', '摄入量使用完整记录期间的日均值，零摄入日应纳入平均，缺失日不能当作零。原文没有提供通用生熟、干鲜、杯碗、份数或质量与体积转换，报告不做这些换算。', '',
             '验证状态：仍在验证。印出端点已核对，但没有独立个人差值算例；未复现GBD相对风险、TMREL估计过程、归因比例或疾病负担。', '']
    if targets:
        body += ['## 你提供的情景', '', '以下将指定项目替换为你提供的情景值，其余记录保持当前值；仅重算差值。', '',
                 *result_table({**values, **targets}, args.sex), '']
    body += [f'边界: {BOUNDARY}', '']
    (args.out / 'report.md').write_text('\n'.join(card + body), encoding='utf-8')
    skillkit.write_result(args.out, manifest, current)
    (args.out / 'levers.json').write_text(json.dumps(levers, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
