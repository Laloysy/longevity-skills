"""Local calvarial BMA inference using exactly exported upstream weights."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

# Avoid excessive BLAS threads on a single subject; user overrides are respected.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np
import skillkit
from paper_card import lines as paper_card_lines
from presets import (N_LAYERS, MAX_INTENSITY, VERTEX_SUM_CUTOFF, MIN_VERTICES,
                     MAX_OB_SD, MD_CUTOFF, MAX_OUTLIER_PERCENT, BOUNDARY, COMMIT,
                     POPULATION)
ROOT = Path(__file__).resolve().parents[1]
TITLE = "颅骨骨髓脂肪代理值"


class InputProblem(Exception):
    def __init__(self, problems):
        self.problems = problems


def problem(key, text, kind="format"):
    return InputProblem([skillkit.Problem(key, "头颅 MRI 数据", kind, text)])


def read_layers(path, unit, manifest):
    """Matrix format is numeric semicolon CSV, as in compileLayers.m.

    Unit conversion and numeric range checks use the manifest via skillkit;
    matrix layout is validated separately because skillkit reads scalar tables.
    """
    spec = skillkit.spec_by_key(manifest, "intensity_au")
    factor = skillkit.unit_factor(spec, unit)
    if factor is None:
        raise problem("intensity_au", "需要已按 FreeSurfer 流程处理的无量纲 T1 强度（单位 1）；不能换算其他单位。", "unit")
    try:
        data = np.loadtxt(path, delimiter=";", ndmin=2, dtype=np.float64)
    except (OSError, ValueError) as exc:
        raise problem("intensity_au", f"无法读取分号分隔的数值矩阵：{exc}") from exc
    if data.size == 0:
        raise problem("intensity_au", "强度矩阵为空。", "missing")
    if data.shape[1] != N_LAYERS:
        if data.shape[0] == N_LAYERS:
            data = data.T
        else:
            raise problem("intensity_au", "每个顶点需要恰好 50 个由皮肤向内、间隔 0.5 mm 的强度。")
    data *= factor
    if not np.isfinite(data).all():
        raise problem("intensity_au", "强度包含缺失值、NaN 或无穷大；不补零。", "parse")
    errors = (skillkit.check_scalar(manifest, "intensity_au", float(data.min())) +
              skillkit.check_scalar(manifest, "intensity_au", float(data.max())))
    if errors:
        raise InputProblem(errors)
    return data


def load_weights():
    path = ROOT / "data" / "weights.npz"
    provenance = json.loads((ROOT / "data" / "provenance.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != provenance["weights_sha256"]:
        raise problem("model", "模型权重校验失败；请恢复技能内的已发布权重。", "model")
    with np.load(path, allow_pickle=False) as z:
        return [(z[f"kernel_{i}"], z[f"bias_{i}"]) for i in range(4)]


def predict_continuous(data):
    weights = load_weights()
    result = []
    # Chunking changes no per-vertex inputs; contextual features stay zero.
    for start in range(0, len(data), 2048):
        block = data[start:start + 2048]
        x = np.zeros((len(block), N_LAYERS * 3), dtype=np.float32)
        x[:, :N_LAYERS] = (block / MAX_INTENSITY).astype(np.float32)
        for i, (kernel, bias) in enumerate(weights):
            x = x @ kernel + bias
            if i != len(weights) - 1:
                x = np.maximum(x, 0)
        result.append(x * N_LAYERS)
    return np.vstack(result) if result else np.empty((0, 6))


def predict_bounds(data):
    return np.rint(np.clip(predict_continuous(data), 1, N_LAYERS)).astype(int)


def qc_reasons(n, ob_sd, outlier_percent):
    reasons = []
    if n < MIN_VERTICES:
        reasons.append("颅顶部有效顶点少于论文要求。")
    if ob_sd is not None and ob_sd > MAX_OB_SD:
        reasons.append("外板强度的顶点间标准差超过论文上限。")
    if outlier_percent is not None and outlier_percent > MAX_OUTLIER_PERCENT:
        reasons.append("骨髓定位异常点比例超过论文上限。")
    return reasons


def summarise(data, bounds):
    keep = data.sum(axis=1) > VERTEX_SUM_CUTOFF
    data, bounds = data[keep], bounds[keep]
    n = len(data)
    # Match R a:b inclusive indexing even if a predicted interval is reversed.
    means = np.empty((n, 3), dtype=float)
    for i, (row, b) in enumerate(zip(data, bounds)):
        for j in range(3):
            low, high = sorted((int(b[2*j]), int(b[2*j+1])))
            means[i, j] = row[low-1:high].mean()
    ob_sd = float(means[:, 0].std(ddof=1)) if n > 1 else None
    md = np.full(n, np.nan)
    fraction = None
    if n > 2:
        variables = np.column_stack((bounds[:, 2], means[:, 1]))
        centered = variables - variables.mean(axis=0)
        covariance = centered.T @ centered / (n - 1)
        try:
            md = np.einsum("ij,ij->i", centered, np.linalg.solve(covariance, centered.T).T)
            if not np.isfinite(md).all() or np.any(md < 0):
                raise np.linalg.LinAlgError("invalid distances")
            # R exports MD rounded to 1 decimal. Keep both for transparent QC.
            fraction = float(np.mean(md > MD_CUTOFF) * 100)
        except np.linalg.LinAlgError:
            md[:] = np.nan
    reasons = qc_reasons(n, ob_sd, fraction)
    if fraction is None:
        reasons.append("无法计算马氏距离质控（顶点不足或协方差矩阵奇异），不能确认定位有效。")
    outputs = {"bma_proxy_au": None if reasons else float(means[:, 1].mean()),
               "calvarial_vertices": n, "outer_table_sd_au": ob_sd,
               "md_outlier_percent": fraction, "qc_status": "fail" if reasons else "pass"}
    vertex = np.column_stack((np.flatnonzero(keep) + 1, bounds, means, md, np.round(md, 1)))
    return {**outputs, "reasons": reasons}, vertex


def save_report(out, manifest, summary):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    skillkit.write_result(out, manifest, {k: v for k, v in summary.items() if k != "reasons"})
    lines = [f"# {TITLE}", "", *paper_card_lines(), "", "## 你的读数", ""]
    if summary["qc_status"] == "pass":
        lines += [f"骨髓平均 T1 信号代理值：**{summary['bma_proxy_au']:.3f}**（无量纲，原始归一化强度尺度）。",
                  "", "通过论文数值质控。它不能直接与不同扫描协议、设备或归一化流程的数值比较；仍需检查定位图像。"]
    else:
        lines += ["**本次未通过质控，不提供可解释的骨髓脂肪代理值。**", "", *summary["reasons"]]
    def fmt(value):
        return "无法计算" if value is None else f"{value:.3f}"
    lines += ["", f"有效顶点：{summary['calvarial_vertices']}；外板强度标准差：{fmt(summary['outer_table_sd_au'])}；异常顶点：{fmt(summary['md_outlier_percent'])}%。",
              "", POPULATION,
              "", "本实现为暂定版：尚未复现论文印出的个人输入—输出示例。模型数值移植核对不等于临床验证。",
              "", f"边界: {BOUNDARY}"]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def fail(out, problems):
    for name in ("result.json", "vertices.csv", "run.json"):
        (out / name).unlink(missing_ok=True)
    skillkit.write_problems(out, problems, "输入需补充", BOUNDARY)
    path = out / "report.md"
    body = path.read_text()
    path.write_text("\n".join([f"# {TITLE}", "", *paper_card_lines(), "", body]), encoding="utf-8")
    return skillkit.EXIT_INPUT_PROBLEM


def main(argv=None):
    parser = argparse.ArgumentParser(description=TITLE)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--layers", type=Path, help="作者流程生成的 *_layers.csv（分号，无表头）")
    group.add_argument("--t1", type=Path, help="原始 3T T1 NIfTI/MGZ；需要 FreeSurfer 5.3、FSL、MATLAB")
    parser.add_argument("--intensity-unit", default="1")
    parser.add_argument("--age")
    parser.add_argument("--sex", default="unknown")
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args(argv)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for name in ("result.json", "problems.json", "report.md", "vertices.csv", "run.json"):
        (out / name).unlink(missing_ok=True)
    manifest = skillkit.load_manifest(__file__)
    try:
        if args.age is not None:
            try:
                args.age = float(args.age)
            except ValueError as exc:
                raise problem("age", "年龄必须是以岁为单位的数值。", "parse") from exc
        if args.sex not in ("female", "male", "unknown"):
            raise problem("sex", "性别参数接受 female、male 或 unknown。", "parse")
        errors = skillkit.check_scalar(manifest, "age", args.age)
        if errors:
            raise InputProblem(errors)
        if args.layers is None and args.t1 is None:
            raise problem("intensity_au", "请提供本人 3T T1 头颅 MRI（--t1），或由作者流程提取的强度矩阵（--layers）。", "missing")
        source = args.layers
        if args.t1 is not None:
            from preprocess import extract
            source = extract(args.t1.resolve(), out)
        data = read_layers(source, args.intensity_unit, manifest)
        bounds = predict_bounds(data)
        summary, vertices = summarise(data, bounds)
        save_report(out, manifest, summary)
        np.savetxt(out / "vertices.csv", vertices, delimiter=",", comments="", fmt="%.10g",
                   header="vertex,ob_first,ob_last,bm_first,bm_last,ib_first,ib_last,ob_mean,bm_mean,ib_mean,md_squared,md_squared_rounded")
        (out / "run.json").write_text(json.dumps({"upstream_commit": COMMIT,
            "source_sha256": hashlib.sha256(Path(source).read_bytes()).hexdigest(),
            "age_context_only": args.age, "sex_context_only": args.sex,
            "normalization": "FreeSurfer nu.mgz; caller must verify provenance",
            "qc_mahalanobis": "squared distance, sample covariance, unrounded for >25 threshold"}, indent=2) + "\n")
    except InputProblem as exc:
        return fail(out, exc.problems)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        return fail(out, [skillkit.Problem("pipeline", "MRI 处理", "processing", f"处理未完成：{exc}；请核查输入和运行环境。")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
