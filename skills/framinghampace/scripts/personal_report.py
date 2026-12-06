#!/usr/bin/env python3
"""Complete-input, single-sample FraminghamPACE research calculation.

Python implementation of the released projector's complete-background path.
No imputation, training, age/sex substitution, or invented calibration.
The reference vectors and weights retain the author's research-only licence.
"""
import argparse
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BACKGROUND, BOUNDARY, PARAMETERS, TITLE, WEIGHTS


def normalize(betas):
    """Map average ranks to the sorted author's reference distribution.

    Both vectors have the complete background length. As in preprocessCore's
    normalize.quantiles.use.target, a tied rank falls on either one target
    value or the mean of its two adjacent values. It is NOT the mean of all
    target values spanned by the tied block. See references/contract.md.
    """
    target = sorted(BACKGROUND.values())
    ordered = sorted(BACKGROUND, key=betas.__getitem__)
    normalized = {}
    start = 0
    while start < len(ordered):
        stop = start + 1
        while stop < len(ordered) and betas[ordered[stop]] == betas[ordered[start]]:
            stop += 1
        rank_twice = start + stop - 1  # zero-based average rank, multiplied by 2
        lower = rank_twice // 2
        value = target[lower]
        if rank_twice % 2:
            value = (value + target[lower + 1]) / 2
        for index in range(start, stop):
            normalized[ordered[index]] = value
        start = stop
    return normalized


def score(normalized, model):
    constants = PARAMETERS[model]
    fixed = PARAMETERS["fixed_covariates"]
    return (
        constants["model_intercept"]
        + math.fsum(normalized[p] * weight for p, weight in WEIGHTS[model].items())
        + fixed["age"] * constants["age_weight"]
        + fixed["female"] * constants["female_weight"]
    )


def with_paper_card(text):
    first, _, rest = text.partition("\n")
    return "\n".join([first, "", *paper_card_lines(), "", rest.lstrip("\n")])


def report(measurements, out):
    out.mkdir(parents=True, exist_ok=True)
    # A rejected rerun must not leave the previous score available to callers.
    for name in ("result.json", "problems.json", "report.md"):
        (out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    try:
        collected = skillkit.collect_file(measurements, manifest)
    except (OSError, UnicodeError, ValueError, AttributeError) as exc:
        collected = skillkit.Collected(problems=[skillkit.Problem(
            "measurements", "甲基化测量文件", "file",
            f"无法读取单人甲基化表：{exc}。请提供 marker,value,unit 三列表格。",
        )])
    if collected.problems:
        path = skillkit.write_problems(out, collected.problems, TITLE, BOUNDARY)
        path.write_text(with_paper_card(path.read_text(encoding="utf-8")), encoding="utf-8")
        return skillkit.EXIT_INPUT_PROBLEM

    betas = {p: collected.values[p + "_beta"] for p in BACKGROUND}
    normalized = normalize(betas)
    values = {model + "_pace": score(normalized, model) for model in WEIGHTS}
    values["predictive_coverage_pct"] = 100.0  # complete background is required
    skillkit.write_result(out, manifest, values)
    lines = [
        f"# {TITLE}", "", *paper_card_lines(), "", "## 你的结果", "",
        f"你的 ElasticNet 衰老速度读数：**{values['elasticnet_pace']:.6f}**（主模型）。",
        f"你的 Ridge 衰老速度读数：**{values['ridge_pace']:.6f}**（敏感性分析模型）。", "",
        "两个模型分别报告，不合并成一个分数。读数按生物变化年/日历年解释，"
        "不是已经老了多少岁，也不是患病概率。论文的原始衰老速度表型以 1 为队列参照；"
        "这里不据此划定临床正常范围或同龄人百分位。", "",
        "## 输入与覆盖", "",
        f"已使用 {len(BACKGROUND):,} 个完整背景位点进行参照分位数归一化，"
        f"其中 ElasticNet 使用 {len(WEIGHTS['elasticnet']):,} 个评分位点，"
        f"Ridge 使用 {len(WEIGHTS['ridge']):,} 个评分位点。",
        "样本及本次单人数据集的预测覆盖率均为 100%；未填补任何缺失值。",
        "数值输入应来自已质控的全血甲基化数据；此计算不能验证实验室质控或样本组织来源。",
    ]
    if collected.unmatched:
        lines.append(f"另有 {len(collected.unmatched):,} 行不属于本模型输入，未参与计算。")
    lines += [
        "", "## 如何理解", "",
        "验证人群：模型在美国弗雷明汉心脏研究子代队列第 8 次随访的全血样本中开发"
        "（n=2,069；来自马萨诸塞州单一城镇，几乎全为欧洲裔白人）；"
        "技术重复性在 LOLIPOP 与 CARDIA 重复样本中评估，随年龄变化在 CARDIA 中评估，"
        "寿命与健康寿命预测在美国 HRS（n=3,483）和 WHI（n=1,835）中评估，"
        "干预反应在 CALERIE 热量限制试验中观察。论文未报告在东亚人群中的验证。",
        "这次结果仍在验证：可获得材料未提供完整个人输入及印出的预测值，"
        "因此未完成个人得分的论文示例复现。两模型的差异不表示任一模型对个人更准确。",
        "单个 CpG 不是可直接设定的生活方式目标。这里不从位点权重推导饮食、补剂或用药措施。",
        "重复测量之间的变化可能受技术条件影响，不能直接解释为延寿或干预获益。",
        "", f"边界: {BOUNDARY}", "",
    ]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path, help="单人的 marker,value,unit CSV/TSV")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    return report(args.measurements, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
