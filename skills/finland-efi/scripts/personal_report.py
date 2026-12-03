"""Recalculate Finland eFI from reviewed, time-aligned binary item states."""
import argparse
import json
from pathlib import Path

import skillkit
from paper_card import lines as paper_card_lines
from presets import (ITEMS, ITEM_BY_KEY, REQUIRED_ITEMS, TEXT_ITEMS,
                     RESETTABLE_ITEMS, CUTPOINTS, SCALE, CATEGORY_NAMES)

TITLE = "芬兰电子衰弱指数"
BOUNDARY = ("本报告是预印本方法的研究性重算，不是衰弱诊断、个人死亡或发病概率，"
            "不复现病历文本提取模型；不能据此开始、停止或调整药物。"
            "目标情景只表示同一组条目下的数学变化，不代表干预效果。")


def encode_text_state(value):
    """Literal coding printed for items 35–44, not free-text NLP."""
    return {"No problem": 0, "Problem present": 1}[value]


def category(score):
    for cutoff, name in zip(CUTPOINTS, ("non_frail", "mild", "moderate")):
        if score <= cutoff:
            return name
    return "severe"


def calculate(values):
    if not set(REQUIRED_ITEMS) <= values.keys() or not values.keys() <= ITEM_BY_KEY.keys():
        raise ValueError("Expected the reviewed eFI item set")
    if any(value not in (0, 1) for value in values.values()):
        raise ValueError("eFI deficits must be binary")
    present, available = int(sum(values.values())), len(values)
    score = SCALE * present / available
    return {"efi_score": score, "frailty_category": category(score),
            "present_deficits": present, "available_deficits": available}


def read_items(path, manifest, partial=False):
    problems = []
    try:
        rows = skillkit.read_rows(path) if path is not None else []
    except (OSError, ValueError, TypeError) as exc:
        return {}, [skillkit.Problem("measurements", "条目表", "file", f"无法读取条目表：{exc}")]
    aliases = skillkit.alias_index(skillkit.input_specs(manifest, "measurements"))
    for row in rows:
        if not {"marker", "value", "unit"} <= row.keys():
            return {}, [skillkit.Problem("measurements", "表头", "header", "请使用 marker,value,unit 三列表头。")]
        name, raw = row["marker"], row["value"]
        if not name or not raw:
            problems.append(skillkit.Problem("measurements", "空白条目", "missing",
                "条目名和值均需填写；已确认不可用的化验条目请整行省略，不能留空值或填0。"))
            continue
        hit = next((aliases[v] for v in skillkit.name_variants(name) if v in aliases), None)
        if hit and hit[0]["key"] in TEXT_ITEMS and raw in ("No problem", "Problem present"):
            row["value"] = str(encode_text_state(raw))
    collected = skillkit.collect_measurements(rows, manifest)
    problems += [p for p in collected.problems if not (partial and p.kind == "missing")]
    if collected.unmatched:
        problems.append(skillkit.Problem("measurements", "条目名称", "unknown",
            "无法识别：" + "、".join(collected.unmatched) + "。此工具接收已编码条目，不接收原始化验值。"))
    for key, value in collected.values.items():
        if value not in (0, 1):
            problems.append(skillkit.Problem(key, ITEM_BY_KEY[key]["label_zh"], "binary",
                "条目只能为0或1，不接受部分分数。"))
    if partial and not collected.values and not problems:
        problems.append(skillkit.Problem("targets", "目标条目", "missing", "目标表至少需要一项已评估的可重置条目。"))
    return collected.values, problems


def levers(values, targets):
    current = calculate(values)
    result = {"schema": "longevity-levers/1", "model": "finland-efi", "model_zh": TITLE,
              "current": current, "sensitivity": [], "levers": [],
              "note_zh": "分母固定。二元条目翻转的数学差值不是治疗获益；可重置不等于可逆或可治疗。历史记录不会因目标值而消失。"}
    for key, value in values.items():
        result["sensitivity"].append({"key": key, "unit": "1", "value": value,
            "efi_score_per_unit": SCALE / len(values), "target_allowed": key in RESETTABLE_ITEMS})
    if targets:
        moved = calculate({**values, **targets})
        result["targets"] = {"values": targets, **moved,
                             "efi_score_delta": moved["efi_score"] - current["efi_score"]}
        for key, target in targets.items():
            individual = calculate({**values, key: target})
            result["levers"].append({"key": key, "unit": "1", "from": values[key], "to": target,
                "efi_score_delta": individual["efi_score"] - current["efi_score"],
                "frailty_category": individual["frailty_category"]})
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age")
    parser.add_argument("--sex", help="背景信息；性别相关阈值须在条目编码时核对")
    parser.add_argument("--targets", type=Path)
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("report.md", "result.json", "problems.json", "levers.json"):
        (args.out / name).unlink(missing_ok=True)
    values, problems = read_items(args.measurements, manifest)
    try:
        age = float(args.age) if args.age is not None else None
        problems += skillkit.check_scalar(manifest, "age", age)
    except ValueError:
        age = None
        problems.append(skillkit.Problem("age", "实足年龄", "parse", "年龄须填写数字，单位为岁。"))
    targets = {}
    if args.targets is not None:
        targets, more = read_items(args.targets, manifest, partial=True)
        problems += more
        for key in targets:
            if key not in values:
                problems.append(skillkit.Problem(key, ITEM_BY_KEY[key]["label_zh"], "target",
                    "目标必须与当前已评估条目一致，不能通过新增化验条目改变分母。"))
            if key not in RESETTABLE_ITEMS:
                problems.append(skillkit.Problem(key, ITEM_BY_KEY[key]["label_zh"], "target",
                    "论文将此诊断视为永久记录，不能作为可消除的目标条目。"))
    heading = [f"# {TITLE}", "", *paper_card_lines(), ""]
    if problems:
        path = skillkit.write_problems(args.out, problems, TITLE, BOUNDARY)
        body = path.read_text().split("\n", 2)[2]
        path.write_text("\n".join(heading) + "\n" + body)
        return skillkit.EXIT_INPUT_PROBLEM
    result = calculate(values)
    absent_labs = [i["label_zh"] for i in ITEMS if i["number"] > 44 and i["key"] not in values]
    present = [ITEM_BY_KEY[key]["label_zh"] for key, value in values.items() if value == 1]
    lines = heading + ["## 你的结果", "",
        f"年龄：{age:g} 岁，仅用于核对研究范围。",
        f"已记录缺陷 {result['present_deficits']} 项 / 可用条目 {result['available_deficits']} 项。",
        f"eFI：{result['efi_score']:.4f}（0–100标度）；研究分档：{CATEGORY_NAMES[result['frailty_category']]}。",
        "分档按未舍入的指数计算；这是研究定义，不能单独判断你是否需要照护。",
        "已记录的缺陷：" + ("、".join(present) if present else "本次核对的条目中未记录缺陷。"),
        "化验条目不可用：" + ("、".join(absent_labs) if absent_labs else "无。"),
        "未纳入的化验不按正常计分。病历里未记录不等于身体没有问题，医疗接触及检测频率也会影响指数。",
        "本结果依赖预先核对的三年基线条目状态，包含时间窗、两年重置及性别相关化验阈值；程序不能核验原始病历，也不能用一次体检替代该记录窗口。",
        "研究来源为芬兰公共医疗病历；在其他地区、语言和记录体系中的适用性尚未验证。"]
    if targets:
        lines += ["", "目标情景已写入 levers.json；保持同一条目集合，不能将这一数学比较解释为近期健康改善。"]
    lines += ["", f"边界：{BOUNDARY}"]
    (args.out / "report.md").write_text("\n".join(lines) + "\n")
    skillkit.write_result(args.out, manifest, result)
    (args.out / "levers.json").write_text(json.dumps(levers(values, targets), ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
