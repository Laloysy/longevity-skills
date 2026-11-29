"""Offline OSTA plus dominant-hand mean grip screening; standard library only."""
import argparse
from decimal import Decimal
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BOUNDARY, GRIP_BELOW_KG, OSTA_FACTOR, OSTA_HIGH_BELOW, OSTA_POSSIBLE_AT_MOST

TITLE = 'OSTA 与握力联合筛查'
SEX_ALIASES = {'female': 'female', '女': 'female', '0': 'female',
               'male': 'male', '男': 'male', '1': 'male'}


def classify_osta(index):
    if index < OSTA_HIGH_BELOW:
        return '高风险'
    return '中风险' if index <= OSTA_POSSIBLE_AT_MOST else '低风险'


def low_grip(grip, sex):
    return grip < GRIP_BELOW_KG[sex]


def calculate(values, age, sex):
    # Do not truncate the OSTA index or round before classification.
    index = Decimal(OSTA_FACTOR) * (Decimal(str(values['body_weight_kg'])) - Decimal(str(age)))
    bone = index <= OSTA_POSSIBLE_AT_MOST
    muscle = low_grip(values['dominant_grip_mean_kg'], sex)
    label = lambda flag: '符合' if flag else '不符合'
    return {'osta_index': float(index), 'osta_category': classify_osta(index),
            'possible_osteoporosis': label(bone), 'possible_sarcopenia': label(muscle),
            'possible_osteosarcopenia': label(bone and muscle)}


def collect(path, manifest, age_raw, sex_raw):
    try:
        collected = skillkit.collect_file(path, manifest)
        values, problems = dict(collected.values), list(collected.problems)
        for name in collected.unmatched:
            problems.append(skillkit.Problem(name, name, 'unknown', f'无法识别项目「{name}」，请核对输入名称。'))
    except (OSError, ValueError, UnicodeError, AttributeError) as exc:
        values = {}
        problems = [skillkit.Problem('file', '测量文件', 'file', f'无法读取测量文件：{exc}')]
    age = None
    try:
        age = None if age_raw is None else skillkit.parse_number(age_raw)
        problems += skillkit.check_scalar(manifest, 'age', age)
    except ValueError:
        problems.append(skillkit.Problem('age', '年龄', 'parse', '请提供年龄（岁），必须是有限数值。'))
    sex = SEX_ALIASES.get(str(sex_raw).strip().lower())
    if sex is None:
        problems.append(skillkit.Problem('sex', '性别', 'missing' if sex_raw is None else 'value',
                                        '请提供论文握力切点所需性别：female/女/0 或 male/男/1。'))
    return values, age, sex, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--age', help='年龄（岁）；研究入组范围60–105岁')
    parser.add_argument('--sex', help='female/女/0 或 male/男/1')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ('result.json', 'problems.json', 'report.md'):
        (args.out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    values, age, sex, problems = collect(args.measurements, manifest, args.age, args.sex)
    if problems:
        path = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        path.write_text('\n'.join(paper_card_lines()) + '\n\n' + path.read_text(encoding='utf-8'), encoding='utf-8')
        return skillkit.EXIT_INPUT_PROBLEM
    result = calculate(values, age, sex)
    lines = [*paper_card_lines(), '', f'# {TITLE}', '', '## 你的结果', '',
             f"年龄：{age:g}岁；性别：{'女' if sex == 'female' else '男'}；体重：{values['body_weight_kg']:g} kg。",
             f"优势手两次握力均值：{values['dominant_grip_mean_kg']:g} kg。", '',
             '| 项目 | 结果 |', '|---|---|',
             f"| OSTA 指数 | {result['osta_index']:.6g} |",
             f"| OSTA 骨质疏松风险分档 | {result['osta_category']} |",
             f"| 可能骨质疏松筛查定义 | {result['possible_osteoporosis']} |",
             f"| 可能肌少症筛查定义 | {result['possible_sarcopenia']} |",
             f"| 可能骨肌减少症联合筛查定义 | {result['possible_osteosarcopenia']} |", '',
             f'OSTA = {OSTA_FACTOR} ×（体重kg − 年龄岁）；<{OSTA_HIGH_BELOW}为高风险，'
             f'{OSTA_HIGH_BELOW}至{OSTA_POSSIBLE_AT_MOST}（含端点）为中风险，>{OSTA_POSSIBLE_AT_MOST}为低风险。',
             f'本次握力切点为严格小于{GRIP_BELOW_KG[sex]} kg；等于切点不满足低握力定义。'
             '同时符合中/高 OSTA 风险与低握力，才符合联合筛查定义。', '',
             '## 如何理解', '']
    if result['possible_osteosarcopenia'] == '符合':
        lines.append('符合论文的联合筛查定义，可把测量记录带给医生，讨论是否需要进一步评估骨密度、肌肉量与身体功能。')
    else:
        lines.append('未同时满足两项筛查条件；这不能排除骨骼或肌肉问题，单项异常也值得与医生讨论。')
    lines += ['研究对象为新加坡社区老年人，入组年龄60–105岁；其他地区或人群的适用性尚不能由这项研究确定。',
              '握力应来自优势手两次测量的均值。论文使用弹簧式握力计，每次记录到0.5 kg；'
              '不能把最大握力、非优势手数值或起立测试替代这个均值。',
              '这是筛查分档，不是适合设定增重或握力目标的治疗模型；分档变化不等于健康获益。',
              '验证状态：暂定（draft）；公式和切点已核对，但未复现论文印出的个人完整算例。',
              '', f'边界: {BOUNDARY}']
    (args.out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    skillkit.write_result(args.out, manifest, result)
    print(args.out / 'report.md')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
