"""Offline arithmetic comparison with the published exploratory RET breakpoint."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (BOUNDARY, BREAKPOINT, BREAKPOINT_CI, INPUT_UNITS,
                     MIN_RET_SESSIONS_PER_WEEK, MIN_RET_WEEKS, MODEL_P,
                     POSITION_ZH, SCENARIO_NOTE, STUDIED_INTAKE_RANGE, TITLE)


def position(ratio):
    if not STUDIED_INTAKE_RANGE[0] <= ratio <= STUDIED_INTAKE_RANGE[1]:
        return "outside_studied_range"
    if ratio < BREAKPOINT:
        return "below_breakpoint"
    if ratio > BREAKPOINT:
        return "above_breakpoint"
    return "at_breakpoint"


def compute(values):
    ratio = values["total_protein_g_d"] / values["weight_kg"]
    return {"protein_g_kg_d": ratio,
            "difference_from_breakpoint_g_kg_d": ratio - BREAKPOINT,
            "breakpoint_position": position(ratio)}


def levers(values, targets):
    current = compute(values)
    weight = values["weight_kg"]
    slopes = {"total_protein_g_d": 1 / weight,
              "weight_kg": -values["total_protein_g_d"] / weight ** 2}
    payload = {"schema": "longevity-levers/1", "model": "protein-ret-breakpoint",
               "model_zh": TITLE, "current": current,
               "sensitivity": [{"key": k, "unit": unit, "value": values[k],
                                "protein_g_kg_d_per_unit": slopes[k]}
                               for k, unit in INPUT_UNITS.items()],
               "levers": [], "note_zh": SCENARIO_NOTE}
    for key, value in targets.items():
        result = compute({**values, key: value})
        payload["levers"].append({"key": key, "unit": INPUT_UNITS[key],
                                  "from": values[key], "to": value, **result,
                                  "protein_g_kg_d_delta": result["protein_g_kg_d"] - current["protein_g_kg_d"]})
    if targets:
        result = compute({**values, **targets})
        payload["targets"] = {"values": targets, **result,
                              "protein_g_kg_d_delta": result["protein_g_kg_d"] - current["protein_g_kg_d"]}
    return payload


def problem(key, message, kind="invalid"):
    return skillkit.Problem(key, key, kind, message)


def collect(path, manifest):
    try:
        collected = skillkit.collect_file(path, manifest)
    except (OSError, ValueError, UnicodeError, csv.Error) as exc:
        return {}, [problem("file", f"无法读取表格：{exc}")]
    issues = list(collected.problems)
    issues += [problem("file", f"未识别项目「{name}」，请核对项目名。") for name in collected.unmatched]
    return collected.values, issues


def fail(out, manifest, issues):
    path = skillkit.write_problems(out, issues, TITLE, BOUNDARY)
    first, rest = path.read_text(encoding="utf-8").split("\n", 1)
    path.write_text(first + "\n\n" + "\n".join(paper_card_lines()) + "\n" + rest, encoding="utf-8")
    skillkit.write_result(out, manifest, {x["key"]: None for x in manifest["outputs"]})
    return skillkit.EXIT_INPUT_PROBLEM


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age", help="年龄，岁；只检查成人适用范围")
    parser.add_argument("--sex", help="可选上下文，不改变断点")
    parser.add_argument("--study-context", help="eligible/outside/unknown；定义见 SKILL.md")
    parser.add_argument("--targets", type=Path, help="用户指定情景，与测量表同格式")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("report.md", "problems.json", "result.json", "levers.json"):
        (args.out / name).unlink(missing_ok=True)
    values, issues = collect(args.measurements, manifest)
    try:
        age = skillkit.parse_number(args.age) if args.age is not None else None
        issues.extend(skillkit.check_scalar(manifest, "age", age))
    except (TypeError, ValueError):
        issues.append(problem("age", "年龄必须是有限数值，单位为岁。"))
    context_definition = (
        f"请确认研究情境：健康成人、未限制能量，抗阻训练已持续至少 {MIN_RET_WEEKS} 周，"
        f"且每周至少 {MIN_RET_SESSIONS_PER_WEEK} 次；不能仅因有体重或蛋白记录就默认符合。"
    )
    if args.study_context in (None, "unknown"):
        issues.append(problem("study_context", context_definition, "missing"))
    elif args.study_context == "outside":
        issues.append(problem("study_context", "当前情境不符合原研究范围，不能使用其断点解释。", "not_applicable"))
    elif args.study_context != "eligible":
        issues.append(problem("study_context", "研究情境仅接受 eligible/outside/unknown。"))
    if args.sex is not None and args.sex not in ("male", "female", "男", "女", "other", "unknown"):
        issues.append(problem("sex", "性别上下文接受 male/female/男/女/other/unknown。"))
    targets = {}
    if args.targets:
        target_manifest = {**manifest, "inputs": [{**x, "required": False} for x in manifest["inputs"]]}
        targets, target_issues = collect(args.targets, target_manifest)
        issues.extend(target_issues)
        if not targets and not target_issues:
            issues.append(problem("targets", "情景文件没有可读取的体重或总蛋白摄入量。", "missing"))
    if issues:
        return fail(args.out, manifest, issues)
    result = compute(values)
    scenario = levers(values, targets)
    skillkit.write_result(args.out, manifest, result)
    (args.out / "levers.json").write_text(json.dumps(scenario, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    lines = [f"# {TITLE}", "", *paper_card_lines(), "", "## 你的读出", "",
             f"体重 {values['weight_kg']:g} kg；日均总蛋白摄入 {values['total_protein_g_d']:g} g/日（食物与补充剂中的蛋白合计）。",
             f"按体重归一化：{result['protein_g_kg_d']:.6g} g/kg/日。",
             f"相对论文断点的有符号差：{result['difference_from_breakpoint_g_kg_d']:+.6g} g/kg/日。",
             f"位置：{POSITION_ZH[result['breakpoint_position']]}。分档使用未四舍五入的比值。",
             "差值仅表示算术距离，不是需要补充或减少的量；低于断点不等于蛋白不足，高于断点也不等于有害或个人不会获益。",
             "", "## 研究参照及限制", "",
             f"图 5 的探索性断点为 {BREAKPOINT:.2f} g/kg/日，95% 置信区间 {BREAKPOINT_CI[0]:.2f}–{BREAKPOINT_CI[1]:.2f} g/kg/日。",
             f"分段模型相对线性模型的比较 p={MODEL_P:g}，未达到统计显著性；该区间描述研究断点估计的不确定性，不是个人推荐范围或安全范围。",
             f"断点分析报告的总摄入范围为 {STUDIED_INTAKE_RANGE[0]:g}–{STUDIED_INTAKE_RANGE[1]:g} g/kg/日；范围外只保留算术换算。",
             "断点来自研究组层面的未调整分析，结局是训练期间 DXA 测得的去脂体重变化；不是对个人肌肉量、力量或寿命的预测。",
             "年龄和性别不用于调整这一合并断点；不能把年龄元回归系数套在个人身上。老年人及女性的证据较少。",
             "验证状态：仍在验证。已核对全文和九份补充材料中的参照数值，但未找到可复现的个人体重与总摄入算例。"]
    if targets:
        target = scenario["targets"]
        lines += ["", "## 你指定的情景", "",
                  f"按你指定的输入，归一化摄入为 {target['protein_g_kg_d']:.6g} g/kg/日；{POSITION_ZH[target['breakpoint_position']]}。",
                  SCENARIO_NOTE]
    lines += ["", f"边界: {BOUNDARY}", ""]
    (args.out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
