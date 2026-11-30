"""Offline lookup of published nodes only. No spline reconstruction."""
import argparse
import json
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import BOUNDARY, ENDPOINTS, NODES, SOURCE_NOTE, TABLE, TITLE


def lookup(intake, endpoint):
    row = TABLE[endpoint]
    out = {"nut_intake_g_d": intake, "endpoint": endpoint,
           "lookup_status": "outside_published_points", "rr": None,
           "rr_ci_low": None, "rr_ci_high": None}
    for side in ("lower", "upper"):
        for field in ("intake_g_d", "rr", "ci_low", "ci_high"):
            out[f"{side}_{field}"] = None
    if intake in row:
        rr, low, high = row[intake]
        out.update(lookup_status="exact" if rr is not None else "unreported_cell",
                   rr=rr, rr_ci_low=low, rr_ci_high=high)
    elif NODES[0] < intake < NODES[-1]:
        lower = max(x for x in NODES if x < intake)
        upper = min(x for x in NODES if x > intake)
        # Missing cells must not be skipped to fabricate a wider interval.
        out["lookup_status"] = "between_printed_points"
        for side, node in (("lower", lower), ("upper", upper)):
            rr, low, high = row[node]
            out.update({f"{side}_intake_g_d": node, f"{side}_rr": rr,
                        f"{side}_ci_low": low, f"{side}_ci_high": high})
    return out


def collect(path, manifest):
    try:
        got = skillkit.collect_file(path, manifest)
    except (OSError, ValueError, UnicodeError) as exc:
        return {}, [skillkit.Problem("measurements", "摄入记录", "format",
                                     f"无法读取摄入记录：{exc}")]
    problems = list(got.problems)
    for name in got.unmatched:
        problems.append(skillkit.Problem("measurements", "摄入记录", "unknown",
                                         f"无法识别项目 {name}；请核对项目名。"))
    return got.values, problems


def levers(current, target, endpoint):
    result = {
        "schema": "longevity-levers/1", "model": "nut-intake-risk-lookup",
        "model_zh": TITLE, "current": current,
        "sensitivity": [{"key": "nut_intake_g_d", "unit": "g/d",
                         "value": current["nut_intake_g_d"], "rr_per_g_d": None,
                         "note_zh": "仅有离散表值，未公布可复算的样条系数，不能计算局部敏感度。"}],
        "levers": [], "note_zh": BOUNDARY + SOURCE_NOTE,
    }
    if target is not None:
        future = lookup(target, endpoint)
        delta = future["rr"] - current["rr"] if future["rr"] is not None and current["rr"] is not None else None
        result["targets"] = {"values": {"nut_intake_g_d": target}, "outputs": future, "rr_delta": delta}
        result["levers"] = [{"key": "nut_intake_g_d", "label_zh": "坚果摄入量",
                             "unit": "g/d", "from": current["nut_intake_g_d"], "to": target,
                             "outputs": future, "rr_delta": delta,
                             "note_zh": "两个摄入点的表值之差；不是改变饮食后的个人获益，不能由两端置信区间推算差值置信区间。"}]
    return result


def cell(rr, low, high):
    if rr is None:
        return "原表未报告"
    if low is None:
        return f"RR {rr:.2f}（参照；原表未印置信区间）"
    return f"RR {rr:.2f}（95% CI {low:.2f}–{high:.2f}）"


def result_lines(result):
    status = result["lookup_status"]
    if status == "exact":
        return ["与论文印出的摄入点相同：" + cell(result["rr"], result["rr_ci_low"], result["rr_ci_high"]) + "。"]
    if status == "between_printed_points":
        rows = ["你的摄入量不在已印出的点上，因此没有该摄入量的 RR。以下只显示左右相邻的原表行：", ""]
        for side in ("lower", "upper"):
            rows.append(f"- {result[side + '_intake_g_d']:g} g/d：" + cell(
                result[side + "_rr"], result[side + "_ci_low"], result[side + "_ci_high"]))
        return rows
    if status == "unreported_cell":
        return ["原表此摄入点的该结局单元格为空或破折号，没有 RR。"]
    return ["摄入量超出已印出的点范围，没有 RR；不外推、不封顶套用表值。"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--targets", type=Path)
    parser.add_argument("--age")
    parser.add_argument("--sex")
    parser.add_argument("--endpoint", default="all_cause_mortality")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("result.json", "levers.json", "problems.json", "report.md"):
        (args.out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    values, problems = collect(args.measurements, manifest)
    try:
        age = float(args.age) if args.age is not None else None
        problems += skillkit.check_scalar(manifest, "age", age)
    except ValueError:
        problems.append(skillkit.Problem("age", "年龄", "format", "年龄必须是以岁计的数值。"))
    if args.endpoint not in ENDPOINTS:
        problems.append(skillkit.Problem("endpoint", "结局", "choice",
                                         "结局必须为：" + "、".join(ENDPOINTS)))
    target = None
    if args.targets is not None:
        wanted, target_problems = collect(args.targets, manifest)
        problems += target_problems
        target = wanted.get("nut_intake_g_d")
    if problems:
        path = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        body = path.read_text().splitlines()[2:]
        path.write_text("\n".join([f"# {TITLE}", "", *paper_card_lines(), "", *body]) + "\n", encoding="utf-8")
        return skillkit.EXIT_INPUT_PROBLEM
    result = lookup(values["nut_intake_g_d"], args.endpoint)
    scenarios = levers(result, target, args.endpoint)
    label, table = ENDPOINTS[args.endpoint]
    rows = [f"# {TITLE}", "", *paper_card_lines(), "", "## 你的摄入量", "",
            f"记录的习惯性平均总坚果摄入量：{values['nut_intake_g_d']:g} g/d。",
            f"结局：{label}；来源：补充表 {table}，第 41 页；参照：0 g/d。",
            "年龄只检查成人适用范围，性别仅作上下文；两者均不调整表中的 RR。", "",
            *result_lines(result)]
    if target is not None:
        rows += ["", "## 你指定的情景", "", f"情景摄入量：{target:g} g/d。", *result_lines(scenarios["targets"]["outputs"])]
        delta = scenarios["targets"]["rr_delta"]
        if delta is not None:
            rows += [f"情景表值减当前表值：{delta:+.2f}（RR 之差，不是风险降低百分比或干预效果）。"]
    rows += ["", "RR 和置信区间来自观察性研究合并估计，不反映你的绝对风险或个人不确定范围。",
             "研究人群：20 项前瞻性研究、最多 819,448 名以成人为主的参与者（美国 9 项、欧洲 6 项、亚洲 4 项、澳大利亚 1 项）；未在中国人群单独校准。", "", f"边界: {BOUNDARY}"]
    (args.out / "report.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    skillkit.write_result(args.out, manifest, result)
    (args.out / "levers.json").write_text(json.dumps(scenarios, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
