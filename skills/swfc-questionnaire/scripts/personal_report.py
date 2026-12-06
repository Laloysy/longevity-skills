"""Offline scoring of the preprint's English 29-item SWFC questionnaire."""
import argparse
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BOUNDARY, ITEM_KEYS, LABELS, RESPONSE_SCORES, TOTAL_MAX

TITLE = 'SWFC 找词困难自评计分'


def score_item(response):
    """Methods 2.2.1 per-item encoding; numbers must already be valid scores."""
    if isinstance(response, str):
        return RESPONSE_SCORES[response]
    if response not in RESPONSE_SCORES.values():
        raise ValueError('每项必须为0–5整数')
    return int(response)


def calculate(values):
    scores = {key: score_item(values[key]) for key in ITEM_KEYS}
    return {**scores, 'swfc_total_score': sum(scores.values())}


def with_card(text):
    first, *rest = text.splitlines()
    return '\n'.join([first, '', *paper_card_lines(), '', *rest]) + '\n'


def collect(path, manifest, age, sex):
    try:
        collected = skillkit.collect_file(path, manifest)
        values, problems = dict(collected.values), list(collected.problems)
        for name in collected.unmatched:
            problems.append(skillkit.Problem(name, name, 'unknown', f'无法识别项目「{name}」，请核对原问卷题号。'))
    except (OSError, ValueError, UnicodeError, AttributeError) as exc:
        values = {}
        problems = [skillkit.Problem('file', '问卷文件', 'file', f'无法读取问卷表：{exc}')]
    for key, value in values.items():
        if key in ITEM_KEYS and not value.is_integer():
            problems.append(skillkit.Problem(key, key, 'value', '每项必须为0–5整数；缺答不得当作0。'))
    if age is not None:
        try:
            problems += skillkit.check_scalar(manifest, 'age', skillkit.parse_number(age))
        except ValueError:
            problems.append(skillkit.Problem('age', '年龄', 'parse', '年龄应填写有限的数值（岁）。'))
    if sex is not None and sex not in ('male', 'female', '男', '女', '1', '0'):
        problems.append(skillkit.Problem('sex', '性别', 'value', '性别可省略，或填male/男/1、female/女/0。'))
    return values, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--age', help='可选，年龄仅作背景')
    parser.add_argument('--sex', help='可选，性别仅作背景')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ('result.json', 'problems.json'):
        (args.out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    values, problems = collect(args.measurements, manifest, args.age, args.sex)
    if problems:
        report = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        report.write_text(with_card(report.read_text(encoding='utf-8')), encoding='utf-8')
        return skillkit.EXIT_INPUT_PROBLEM
    result = calculate(values)
    lines = [f'# {TITLE}', '', *paper_card_lines(), '', '## 你的结果', '',
             f"29项原始总分：**{result['swfc_total_score']} / {TOTAL_MAX}**。",
             '总分为全部项目相加；145是29×5得到的理论上限，不是论文观察到的最高分。',
             '分数越高表示自报找词困难及相关影响越频繁；没有可据此诊断或划分轻中重程度的阈值。',
             '', '| 题号与题意提示 | 分数 |', '|---|---:|']
    lines += [f'| {i}. {LABELS[key]} | {result[key]} |' for i, key in enumerate(ITEM_KEYS, 1)]
    lines += ['', '采用英文Table 2题目及方法段的作答框架：与10年前相比，报告当前相关经历的频率。',
              '中文题意提示仅帮助核对题号，不是经过验证的中文问卷，不宜据此替代原问卷施测。',
              '版本差异：英文第27项询问被他人冷落；法语补表第27项与第26项重复。本报告仅接收英文原问卷回答，不将两版混用。',
              '正文因子列表出现第34项；本报告只计算29项总分，不计算因子分、标准分、百分位或认知疾病风险。',
              '预印本，未经同行评审；已核对逐项频率计分，尚无个人整份答卷与总分的印出实例可复现。',
              '研究来自有阿尔茨海默病家族史的加拿大老年志愿者，含认知正常和轻度认知障碍人群；其他人群及中文施测的适用性尚待验证。']
    if args.age is not None:
        lines.append(f'年龄：{args.age}岁（不参与计分）。')
    if args.sex is not None:
        lines.append(f"性别：{'男' if args.sex in ('male', '男', '1') else '女'}（不参与计分）。")
    lines += ['', f'边界: {BOUNDARY}']
    (args.out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    skillkit.write_result(args.out, manifest, result)
    print(args.out / 'report.md')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
