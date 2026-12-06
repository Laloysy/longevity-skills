"""Offline IC scoring from completed geriatric assessments; stdlib only."""
import argparse
import json
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (BOUNDARY, DOMAIN_COUNT, ITEMS, ROUNDING_NOTE, SCORE_MAX,
                     SENSORY_COUNT, TARGET_NOTE, TITLE, TOTAL_KEYS,
                     VALIDATION_NOTE, WEIGHTS)


def calculate(values):
    scores = {}
    for key, item in ITEMS.items():
        raw = item['maximum'] - values[key] if item['reverse'] else values[key]
        scores[item['domain'] + '_score'] = SCORE_MAX * raw / item['maximum']
    scores['sensory_score'] = (scores['hearing_score'] + scores['vision_score']) / SENSORY_COUNT
    scores['ic_unweighted_score'] = sum(scores[d + '_score'] for d in
        ('locomotion', 'cognition', 'psychological', 'vitality', 'sensory')) / DOMAIN_COUNT
    scores['ic_weighted_rounded_score'] = sum(
        weight * scores[domain + '_score'] for domain, weight in WEIGHTS.items())
    return scores


def collect(path, manifest, partial=False):
    try:
        collected = skillkit.collect_file(path, manifest)
        values = dict(collected.values)
        problems = [p for p in collected.problems if not (partial and p.kind == 'missing')]
        problems += [skillkit.Problem(name, name, 'unknown', f'无法识别项目「{name}」，请核对量表名称。')
                     for name in collected.unmatched]
    except (OSError, ValueError, UnicodeError, AttributeError, TypeError) as exc:
        return {}, [skillkit.Problem('file', '测量文件', 'file', f'无法读取测量表：{exc}')]
    for key, value in values.items():
        if not value.is_integer():
            problems.append(skillkit.Problem(key, ITEMS[key]['label'], 'value',
                f'{ITEMS[key]["label"]}必须填写原量表整数分数，不能填写百分数或队列均值。'))
    if partial and not values and not problems:
        problems.append(skillkit.Problem('targets', '目标文件', 'missing', '目标文件至少应提供一项有效目标。'))
    if partial:
        problems = [skillkit.Problem(p.key, p.label, p.kind, '目标文件：' + p.message_zh) for p in problems]
    return values, problems


def make_levers(values, targets):
    current = calculate(values)
    result = dict(schema='longevity-levers/1', model='intrinsic_capacity_network_score',
                  model_zh=TITLE, current=current, sensitivity=[], levers=[], note_zh=TARGET_NOTE)
    for key, item in ITEMS.items():
        # Exact algebraic slope of the linear POMP scoring rule; not a fitted coefficient.
        slope = SCORE_MAX / item['maximum'] * (-1 if item['reverse'] else 1)
        unweighted_slope = slope / DOMAIN_COUNT
        if item['domain'] in ('vision', 'hearing'):
            unweighted_slope /= SENSORY_COUNT
        result['sensitivity'].append(dict(
            key=key, label_zh=item['label'], unit='1', value=values[key],
            ic_unweighted_points_per_unit=unweighted_slope,
            ic_weighted_rounded_points_per_unit=slope * WEIGHTS[item['domain']]))
    for key, target in targets.items():
        moved = calculate({**values, key: target})
        result['levers'].append({
            'key': key, 'label_zh': ITEMS[key]['label'], 'unit': '1',
            'from': values[key], 'to': target, 'outputs': moved,
            'delta': {k: moved[k] - current[k] for k in TOTAL_KEYS}})
    if targets:
        together = calculate({**values, **targets})
        result['targets'] = dict(values=targets, outputs=together,
            delta={k: together[k] - current[k] for k in TOTAL_KEYS})
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument('--measurements', type=Path)
    parser.add_argument('--targets', type=Path)
    parser.add_argument('--age', help='可选年龄（岁）；不进入公式')
    parser.add_argument('--sex', help='可选：male/female/男/女/1/0；不进入公式')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ('result.json', 'problems.json', 'levers.json'):
        (args.out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    values, problems = collect(args.measurements, manifest)
    age = None
    if args.age is not None:
        try:
            age = skillkit.parse_number(args.age)
            problems += skillkit.check_scalar(manifest, 'age', age)
        except ValueError:
            problems.append(skillkit.Problem('age', '年龄', 'parse', '年龄应为有限数值，单位为岁。'))
    if args.sex is not None and args.sex not in ('male', 'female', '男', '女', '1', '0'):
        problems.append(skillkit.Problem('sex', '性别', 'value', '性别可省略，或填male/female/男/女/1/0。'))
    targets = {}
    if args.targets is not None:
        targets, target_problems = collect(args.targets, manifest, partial=True)
        problems += target_problems
    if problems:
        report = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        first, *rest = report.read_text(encoding='utf-8').splitlines()
        report.write_text('\n'.join([first, '', *paper_card_lines(), '', *rest]) + '\n', encoding='utf-8')
        return skillkit.EXIT_INPUT_PROBLEM
    scores = calculate(values)
    levers = make_levers(values, targets)
    lines = [f'# {TITLE}', '', *paper_card_lines(), '', '## 你的结果', '',
             f"未加权IC：**{scores['ic_unweighted_score']:.2f} / {SCORE_MAX}**。",
             f"网络加权IC（印出权重近似值）：**{scores['ic_weighted_rounded_score']:.2f}**。",
             '', '分数越高表示这套评估下的能力越好；论文未提供个人风险分档切点。', '',
             '| 项目 | 原始分数 | 标准化能力分数（0–100） |', '|---|---:|---:|']
    for key, item in ITEMS.items():
        lines.append(f"| {item['label']} | {values[key]:g} | {scores[item['domain'] + '_score']:.2f} |")
    lines += [f"| 感官领域（听力与视力均值） | — | {scores['sensory_score']:.2f} |", '',
              '未加权IC是五个领域的均值；加权IC对听力、视力分别赋权。',
              ROUNDING_NOTE, VALIDATION_NOTE, '',
              '适用证据来自意大利社区居住的80岁及以上人群；不代表已在年轻人、住院患者或其他地区独立验证。']
    if age is None:
        lines.append('未提供年龄，请核对是否属于上述研究人群；年龄不进入评分公式。')
    else:
        lines.append(f'年龄：{age:g}岁（不参与公式）。')
        if age < 80:
            lines.append('你的年龄低于研究纳入下限；本次只是按同一规则换算分数，不代表研究适用性已得到验证。')
    if args.sex is not None:
        lines.append(f"性别：{'男' if args.sex in ('male', '男', '1') else '女'}（不参与公式）。")
    if targets:
        lines += ['', '## 目标值比较', '', TARGET_NOTE,
                  f"同时达到所填目标时，未加权IC为{levers['targets']['outputs']['ic_unweighted_score']:.2f}，"
                  f"变化{levers['targets']['delta']['ic_unweighted_score']:+.2f}分；"
                  f"近似加权IC为{levers['targets']['outputs']['ic_weighted_rounded_score']:.2f}，"
                  f"变化{levers['targets']['delta']['ic_weighted_rounded_score']:+.2f}分。",
                  '', '| 单独改变的项目 | 当前 → 目标 | 未加权IC变化 | 近似加权IC变化 |', '|---|---:|---:|---:|']
        for lever in levers['levers']:
            lines.append(f"| {lever['label_zh']} | {lever['from']:g} → {lever['to']:g} | "
                         f"{lever['delta']['ic_unweighted_score']:+.2f} | {lever['delta']['ic_weighted_rounded_score']:+.2f} |")
    lines += ['', f'边界: {BOUNDARY}']
    (args.out / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    skillkit.write_result(args.out, manifest, scores)
    (args.out / 'levers.json').write_text(json.dumps(levers, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(args.out / 'report.md')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
