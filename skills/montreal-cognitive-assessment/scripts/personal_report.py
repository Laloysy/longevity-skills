"""Aggregate professionally scored original full MoCA tasks, entirely offline."""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (
    BOUNDARY, ITEM_MAXIMA, ITEM_LABELS, MAX_TOTAL, EDUCATION_THRESHOLD,
    EDUCATION_BONUS, EDUCATION_RANGE, SCREENING_CUTOFF,
)

TITLE = "蒙特利尔认知评估（MoCA）计分"


def calculate(values):
    scores = {}
    for key, maximum in ITEM_MAXIMA.items():
        value = values[key]
        if not math.isfinite(value) or value != int(value) or not 0 <= value <= maximum:
            raise ValueError(f"{key}: expected integer score between 0 and {maximum}")
        scores[key] = int(value)
    education = values["education_years"]
    if not math.isfinite(education) or not EDUCATION_RANGE[0] <= education <= EDUCATION_RANGE[1]:
        raise ValueError("education_years: outside accepted range")
    raw = sum(scores.values())
    bonus = EDUCATION_BONUS if education <= EDUCATION_THRESHOLD and raw < MAX_TOTAL else 0
    total = raw + bonus
    return {
        **scores,
        "moca_raw_score": raw,
        "education_bonus_score": bonus,
        "moca_adjusted_score": total,
        "screening_category": "below_cutoff" if total < SCREENING_CUTOFF else "at_or_above_cutoff",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age", help="可选成人年龄（岁），不参与计分")
    parser.add_argument("--sex", help="可选性别，不参与计分")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("result.json", "problems.json"):
        (args.out / name).unlink(missing_ok=True)
    try:
        collected = skillkit.collect_file(args.measurements, manifest)
    except (OSError, ValueError, csv.Error, AttributeError, TypeError) as exc:
        collected = skillkit.Collected(problems=[skillkit.Problem(
            "measurements", "已判定的MoCA分项得分", "file",
            f"无法读取表格，请提供 marker,value,unit 格式的 CSV：{exc}",
        )])
    problems = list(collected.problems)
    for key in ITEM_MAXIMA:
        if key in collected.values and not collected.values[key].is_integer():
            problems.append(skillkit.Problem(
                key, skillkit.spec_by_key(manifest, key)["label_zh"], "integer",
                "分项须为施测者已判定的整数得分；请核实记录，不四舍五入、不代答。",
            ))
    if args.age is not None:
        try:
            problems.extend(skillkit.check_scalar(manifest, "age", skillkit.parse_number(args.age)))
        except ValueError:
            problems.append(skillkit.Problem("age", "实足年龄", "parse", "年龄须为有限数值（岁）。"))
    if args.sex is not None and args.sex.casefold() not in {
        "male", "female", "other", "unknown", "男", "女", "其他", "未知",
    }:
        problems.append(skillkit.Problem("sex", "性别", "category", "性别请填男、女、其他或未知，也可不提供。"))
    heading = [f"# {TITLE}", "", *paper_card_lines(), ""]
    if problems:
        path = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        body = path.read_text(encoding="utf-8").split("\n", 2)[2]
        path.write_text("\n".join(heading) + "\n" + body, encoding="utf-8")
        return skillkit.EXIT_INPUT_PROBLEM

    outputs = calculate(collected.values)
    skillkit.write_result(args.out, manifest, outputs)
    category = outputs["screening_category"]
    interpretation = (
        f"校正总分低于 {SCREENING_CUTOFF} 分，属于原文切点下的筛查阳性；需要结合专业认知评估理解，不能由此确诊。"
        if category == "below_cutoff" else
        f"校正总分达到或高于 {SCREENING_CUTOFF} 分，未低于原文筛查切点；若仍有记忆或日常功能变化，不能用此分数排除问题。"
    )
    report = heading + [
        "## 你的结果", "",
        f"原始总分：**{outputs['moca_raw_score']} / {MAX_TOTAL} 分**。",
        f"受教育年数：{collected.values['education_years']:g} 年；实际教育加分：{outputs['education_bonus_score']} 分。",
        f"校正总分：**{outputs['moca_adjusted_score']} / {MAX_TOTAL} 分**。", "",
        interpretation, "",
        f"教育年数不超过 {EDUCATION_THRESHOLD} 且原始总分低于 {MAX_TOTAL} 时加 {EDUCATION_BONUS} 分，满分时不再加。", "",
        "| 已判分任务 | 得分 | 满分 |", "| --- | --- | --- |",
        *[f"| {label} | {outputs[key]} | {maximum} |"
          for (key, maximum), label in zip(ITEM_MAXIMA.items(), ITEM_LABELS)], "",
        "以上分项用于核对录入，不据此判定某个认知域受损。词语流畅性只计一次；学习试次不另加分。", "",
        "本报告适用于原版完整30分制、已完成专业施测及判分的记录；字段简称不是自测题目，也不是经过验证的中文版量表。"
        "其他版本的分数不能直接套用。", "",
        "原研究来自加拿大两个记忆门诊及社区老年对照，施测语言为英语和法语；"
        "在其他语言、年龄和教育背景中的适用性需要另行评估。研究组的检出率不代表你的患病概率。", "",
        f"边界: {BOUNDARY}", "",
    ]
    (args.out / "report.md").write_text("\n".join(report), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
