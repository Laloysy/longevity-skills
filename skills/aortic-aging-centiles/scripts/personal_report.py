#!/usr/bin/env python3
"""Read AGT preprint-v1 measurements and report matched AAC centiles."""
import argparse
import csv
import io
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BOUNDARY, MEASURES, PROTOCOL, TITLE, calculate


def read_measurements(path, manifest):
    if path is not None:
        text = path.read_text(encoding="utf-8-sig")
        delimiter = "\t" if text[:2048].count("\t") > text[:2048].count(",") else ","
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter, strict=True))
        if rows and any(row and len(row) != len(rows[0]) for row in rows[1:]):
            raise ValueError("数据行列数与表头不一致")
    return skillkit.collect_file(path, manifest)


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age", help="影像检查时年龄，18–99 岁，可有小数")
    parser.add_argument("--sex", help="参考分层：male 或 female")
    parser.add_argument("--protocol", help="核实为论文 v1 定义的 AGT 输出后填 agt-preprint-v1")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        collected = read_measurements(args.measurements, manifest)
    except (OSError, UnicodeError, ValueError, csv.Error) as exc:
        collected = skillkit.Collected(problems=[skillkit.Problem(
            "measurements", "AGT 测量表", "file", f"测量表无法读取：{exc}。请提供 marker,value,unit 三列表格。")])
    problems = list(collected.problems)
    if not collected.values and not problems:
        problems.append(skillkit.Problem("measurements", "AGT 测量", "missing",
            "缺少可用测量。请从已有 AGT v1 结果中提供至少一项本技能支持的分段平均直径、中心线长度、弓高或弓宽，注明单位；不要用普通 CT 报告的最大直径代替。"))
    if collected.unmatched:
        problems.append(skillkit.Problem("measurements", "测量项目", "unknown",
            "本次不支持或无法识别的项目：" + "、".join(collected.unmatched) + "。请核对部位及指标名称；本技能只接收文档列出的十项测量。"))
    age = None
    try:
        age = skillkit.parse_number(args.age) if args.age is not None else None
        problems += skillkit.check_scalar(manifest, "age", age)
    except (ValueError, OverflowError):
        problems.append(skillkit.Problem("age", "检查时年龄", "number", "检查时年龄须为 18–99 岁的有限数值。"))
    if args.sex not in ("male", "female"):
        problems.append(skillkit.Problem("sex", "参考分层性别", "category", "请提供原研究分层 male（男）或 female（女）；缺失时不能猜测。"))
    if args.protocol != PROTOCOL:
        problems.append(skillkit.Problem("protocol", "测量定义", "protocol",
            "请核实测量采用该预印本的 AGT v1 定义后填写 --protocol agt-preprint-v1；平均直径由距离变换计算。手工最大直径、超声直径和修订版 AGT v2 的截面直径不能直接套用。"))
    card = [f"# {TITLE}", "", *paper_card_lines(), ""]
    if problems:
        skillkit.write_problems(args.out, problems, TITLE, BOUNDARY.removeprefix("边界: "))
        skillkit.write_result(args.out, manifest, {spec["key"]: None for spec in manifest["outputs"]})
        lines = card + ["## 输入没有通过检查", "", "这次没有计算。", ""]
        lines += [f"- {p.message_zh}" for p in problems]
        lines += ["", BOUNDARY]
        (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return skillkit.EXIT_INPUT_PROBLEM

    result = calculate(collected.values, age, args.sex)
    skillkit.write_result(args.out, manifest, result)
    (args.out / "problems.json").unlink(missing_ok=True)
    sex_label = "男性" if args.sex == "male" else "女性"
    lines = card + ["## 你的参考位置", "",
        f"影像检查时年龄 {age:g} 岁，采用{sex_label}参考曲线。仅计算已提供的项目。", "",
        "| 测量项目 | 实测 cm | 百分位 P | 正态等效 z | 参考 P2.5–P97.5 cm | 参考 P50 cm |",
        "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for key, value in collected.values.items():
        p = result[key + "_centile"]
        # Upstream clips extreme probabilities to 1e-7 and 1-1e-7.
        shown = "<0.01" if p < 0.01 else ">99.99" if p > 99.99 else f"{p:.2f}"
        lines.append(f"| {MEASURES[key][0]} | {value:.4g} | {shown} | {result[key + '_z']:.3f} | "
                     f"{result[key + '_p025']:.4g}–{result[key + '_p975']:.4g} | {result[key + '_p50']:.4g} |")
    lines += ["", "## 怎样理解", "",
        "P50 是同年龄、同性别参考分布的中位数。P90 表示约九成参考值低于该测量；百分位高低不等于健康好坏。",
        "P2.5–P97.5 是参考分布的中央范围，不是你个人结果的置信区间，也不是临床诊断切点。z 是百分位对应的标准正态分数。",
        "参考人群来自美国 PMBB 和土耳其 CT-RATE 的临床 CT 检查，排除了已记录的主动脉疾病；这不代表完全健康或中国人群标准。",
        "按作者公开方法在相邻年龄网格间插值分布参数，使用总体固定效应参考，不对医院或扫描仪作个体校正。极端尾部的 z 有数值截断。",
        "年龄曲线描述人群差异，不能反推你的血管年龄、未来变化速度或寿命，也不能计算主动脉瘤、夹层等疾病概率。",
        "不同版本、部位或测量定义的数值不能互换；这份报告只解释已有测量。", "", BOUNDARY]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
