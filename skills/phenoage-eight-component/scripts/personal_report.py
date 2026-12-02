"""Personal readout of the frozen S2 eight-component PhenoAge refit."""
import argparse
import csv
import json
import math
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (INTERCEPT, WEIGHTS, GAMMA, AGE_INTERCEPT, LOG_SCALE,
                     AGE_SLOPE, HORIZON_MONTHS, TITLE, BOUNDARY)


def phenotypic_age(values):
    """S2 age transform evaluated in log-hazard space to avoid saturation.

    H = exp(xb) * expm1(120*gamma)/gamma; M = 1-exp(-H).
    A + log(c * -log(1-M))/S = A + (log(c) + log(H))/S.
    This is an algebraic identity, not a change to the printed constants.
    """
    xb = INTERCEPT + math.fsum(WEIGHTS[key] * values[key] for key in WEIGHTS)
    log_h = xb + math.log(math.expm1(HORIZON_MONTHS * GAMMA) / GAMMA)
    return AGE_INTERCEPT + (math.log(LOG_SCALE) + log_h) / AGE_SLOPE


def outputs(values):
    age = phenotypic_age(values)
    return {"phenoage": age, "phenoage_advance": age - values["age"]}


def levers(values, targets, manifest):
    specs = {s["key"]: s for s in manifest["inputs"]}
    current = outputs(values)
    result = {
        "schema": "longevity-levers/1", "model": "phenoage-eight-component",
        "model_zh": "八项版表型年龄（S2 无 CRP 重拟合）",
        "current": {**current, "age": values["age"]},
        "sensitivity": [
            {"key": key, "label_zh": specs[key]["label_zh"],
             "unit": specs[key]["unit"], "value": values[key],
             "years_per_unit": weight / AGE_SLOPE, "modifiable": key != "age"}
            for key, weight in WEIGHTS.items()
        ],
        "levers": [],
        "note_zh": "目标由使用者提供；这些是保持其余输入不变时的模型差值，不是治疗目标，也不代表能逆转衰老或改善生存。年龄不是可改变的目标。",
    }
    for key, target in targets.items():
        moved = outputs({**values, key: target})
        result["levers"].append({
            "key": key, "label_zh": specs[key]["label_zh"], "unit": specs[key]["unit"],
            "from": values[key], "to": target, **moved,
            "phenoage_delta": moved["phenoage"] - current["phenoage"],
        })
    if targets:
        together = outputs({**values, **targets})
        result["targets"] = {"values": targets, **together,
                             "phenoage_delta": together["phenoage"] - current["phenoage"]}
    return result


def collect(path, manifest, partial=False):
    try:
        collected = skillkit.collect_file(path, manifest)
    except (OSError, ValueError, csv.Error, AttributeError) as error:
        return {}, [skillkit.Problem("file", "目标表" if partial else "化验表", "file", f"无法读取表格：{error}")]
    problems = [p for p in collected.problems if not (partial and p.kind == "missing")]
    if partial:
        problems += [skillkit.Problem(name, name, "unknown", f"目标「{name}」不属于八项血检；年龄及其他指标不能作为目标。")
                     for name in collected.unmatched]
        if not collected.values and not problems:
            problems.append(skillkit.Problem("targets", "目标表", "missing", "目标表没有可读取的八项血检目标。"))
    return collected.values, problems


def with_card(text):
    rows = text.splitlines()
    return "\n".join([rows[0], "", *paper_card_lines(), "", *rows[1:]]) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--biomarkers", type=Path)
    parser.add_argument("--age")
    parser.add_argument("--sex", help="可选上下文，不进入公式")
    parser.add_argument("--targets", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    # A failed rerun must not leave a previous calculation available to callers.
    for name in ("result.json", "levers.json", "problems.json", "report.md"):
        (args.out / name).unlink(missing_ok=True)
    values, problems = collect(args.biomarkers, manifest)
    try:
        age = skillkit.parse_number(args.age) if args.age is not None else None
        problems += skillkit.check_scalar(manifest, "age", age)
    except (ValueError, TypeError):
        age = None
        problems.append(skillkit.Problem("age", "实足年龄", "parse", "实足年龄必须是有限的数字，单位为岁。"))
    targets = {}
    if args.targets is not None:
        targets, target_problems = collect(args.targets, manifest, partial=True)
        problems += target_problems
    if problems:
        path = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        path.write_text(with_card(path.read_text(encoding="utf-8")), encoding="utf-8")
        return skillkit.EXIT_INPUT_PROBLEM
    values["age"] = age
    result = outputs(values)
    skillkit.write_result(args.out, manifest, result)
    scenarios = levers(values, targets, manifest)
    (args.out / "levers.json").write_text(json.dumps(scenarios, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    rows = [f"# {TITLE}", "", *paper_card_lines(), "", "## 你的结果", "",
            f"实足年龄：{age:g} 岁。",
            f"八项版表型年龄：{result['phenoage']:.2f} 岁。",
            f"表型年龄减实足年龄：{result['phenoage_advance']:+.2f} 岁。", "",
            "正值表示模型读数高于实足年龄，负值表示低于实足年龄；这不是衰老速度，也不是癌症风险分档。", "",
            "## 本次输入", "", "指标 | 换算后数值 | 单位", "--- | ---: | ---"]
    for spec in skillkit.input_specs(manifest):
        rows.append(f"{spec['label_zh']} | {values[spec['key']]:g} | {spec['unit']}")
    rows += ["", "请确认这些数值来自同一次采血。八项权重是在美国一般人群 NHANES III 中以死亡为终点、删除 CRP 后重新拟合的；论文未报告这一重拟合版在一般人群中的预测表现。该研究把它用于美国纪念斯隆-凯特琳癌症中心 3,067 名接受原发肿瘤切除的结肠癌、肾癌、肺腺癌和三阴性乳腺癌患者（术前未接受系统治疗）的术前血检；治疗期或其他人群的用途尚未由该研究验证。"]
    if targets:
        rows += ["", "## 你提供的目标情景", "",
                 f"同时代入目标后的模型读数：{scenarios['targets']['phenoage']:.2f} 岁；变化 {scenarios['targets']['phenoage_delta']:+.2f} 岁。",
                 scenarios["note_zh"]]
    rows += ["", f"边界: {BOUNDARY}", ""]
    (args.out / "report.md").write_text("\n".join(rows), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
