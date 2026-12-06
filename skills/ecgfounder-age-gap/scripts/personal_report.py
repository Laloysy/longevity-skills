"""Validate a personal digital ECG locally and report the raw ECG age gap."""
import argparse
import math
import os
from pathlib import Path
from zipfile import BadZipFile

import skillkit
from paper_card import lines as paper_card_lines
import presets as p


def category(gap):
    if gap < -p.GAP_THRESHOLD_YEARS:
        return "underestimation"
    if gap > p.GAP_THRESHOLD_YEARS:
        return "overestimation"
    return "correct_prediction"


def predict_age(signal, cache):
    from model_runtime import predict_age as inference
    return inference(signal, cache)


def problem(key, label, kind, message):
    return skillkit.Problem(key, label, kind, message)


def header():
    return [f"# {p.TITLE}", "", *paper_card_lines(), ""]


def stop(out, manifest, problems, code=3):
    skillkit.write_problems(out, problems, p.TITLE, p.BOUNDARY)
    body = (out / "report.md").read_text(encoding="utf-8").splitlines()[2:]
    (out / "report.md").write_text("\n".join(header() + body) + "\n", encoding="utf-8")
    skillkit.write_result(out, manifest, {item["key"]: None for item in manifest["outputs"]})
    return code


def read_waveform(path):
    import numpy as np
    if path.suffix.lower() != ".npz":
        raise ValueError("需要带导联元数据的 .npz 数字波形；不接受 PDF、图片或单导联记录。")
    with np.load(path, allow_pickle=False) as archive:
        needed = {"signal", "leads", "unit", "preprocessing"}
        if not needed.issubset(archive.files):
            raise ValueError("波形文件缺少 signal、leads、unit 或 preprocessing。")
        signal = archive["signal"]
        leads = archive["leads"]
        if signal.shape != (len(p.LEADS), p.SAMPLES):
            raise ValueError("需要 12 个导联各 5000 点（500 Hz、10 秒）；不自动补零、截断或转置。")
        if signal.dtype.kind not in "fiu" or not np.isfinite(signal).all():
            raise ValueError("波形必须全部是有限实数，不能含缺失值或对象数组。")
        if leads.ndim != 1 or tuple(leads.tolist()) != p.LEADS:
            raise ValueError("导联顺序必须明确为 " + ", ".join(p.LEADS) + "；不猜测或自动交换导联。")
        if archive["unit"].shape != () or str(archive["unit"].item()) not in ("V", "mV", "uV", "µV", "μV"):
            raise ValueError("unit 必须为 V、mV 或 uV 的标量字符串，且所有导联使用同一电压单位。")
        if archive["preprocessing"].shape != () or str(archive["preprocessing"].item()) != "raw":
            raise ValueError("preprocessing 必须为 raw；未知或已滤波数据不能按此流程重复处理。")
        signal = signal.astype(np.float64)
        if np.any(np.ptp(signal, axis=1) == 0):
            raise ValueError("存在恒定或空白导联；请提供完整数字波形。")
        # Linear filters + per-lead z normalization cancel positive voltage scale.
        # Do not impose an invented clinical amplitude cutoff or unit conversion.
        return signal


def main(argv=None):
    parser = argparse.ArgumentParser(description=p.TITLE)
    parser.add_argument("--ecg", type=Path)
    parser.add_argument("--measurements", type=Path)
    parser.add_argument("--age")
    parser.add_argument("--sex", help="可选背景信息，不进入模型")
    parser.add_argument("--out", type=Path, default=Path("out"))
    default_cache = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "longevity-skills" / "ecgfounder-age-gap" / p.COMMIT
    parser.add_argument("--cache-dir", type=Path, default=default_cache)
    args = parser.parse_args(argv)
    manifest = skillkit.load_manifest(__file__)
    args.out.mkdir(parents=True, exist_ok=True)
    # A failed rerun must never leave a previous successful result behind.
    for name in ("result.json", "problems.json", "report.md"):
        (args.out / name).unlink(missing_ok=True)
    problems = []
    age = None
    if args.age is not None:
        try:
            age = float(args.age)
            if not math.isfinite(age):
                raise ValueError
        except ValueError:
            problems.append(problem("age", "检查时年龄", "parse", "检查时年龄必须是有限数字，单位为年。"))
    if not problems:
        problems.extend(skillkit.check_scalar(manifest, "age", age))
    try:
        collected = skillkit.collect_file(args.measurements, manifest)
        problems.extend(collected.problems)
        interval = collected.values.get("sampling_interval_s")
        if interval is not None and not math.isclose(interval, p.SAMPLE_INTERVAL_S, rel_tol=1e-12, abs_tol=0):
            problems.append(problem("sampling_interval_s", "采样间隔", "sampling", "模型只接受 500 Hz 的原始记录，即每点 2 ms；不自动重采样。"))
    except (OSError, ValueError, UnicodeError) as exc:
        problems.append(problem("measurements", "采样信息", "file", f"无法读取采样信息表：{exc}"))
    if args.ecg is None or not args.ecg.is_file():
        problems.append(problem("ecg", "十二导联数字波形", "missing", "缺少可读取的十二导联数字波形文件。"))
    if problems:
        return stop(args.out, manifest, problems)
    try:
        signal = read_waveform(args.ecg)
    except ImportError:
        return stop(args.out, manifest, [problem("runtime", "运行环境", "runtime", "请安装 scripts/requirements.txt 中的依赖。")], 4)
    except (OSError, ValueError, TypeError, KeyError, EOFError, BadZipFile) as exc:
        return stop(args.out, manifest, [problem("ecg", "十二导联数字波形", "format", str(exc))])
    try:
        predicted = predict_age(signal, args.cache_dir)
        if not math.isfinite(predicted):
            raise RuntimeError("模型返回非有限数值。")
    except ValueError as exc:
        return stop(args.out, manifest, [problem("ecg", "十二导联数字波形", "signal", str(exc))])
    except (ImportError, OSError, RuntimeError) as exc:
        return stop(args.out, manifest, [problem("model", "模型资源", "runtime", f"模型未能运行：{exc}；检查依赖、网络或模型缓存。")], 4)
    gap = predicted - age
    group = category(gap)
    skillkit.write_result(args.out, manifest, {
        "ecgfounder_age_years": predicted,
        "ecgfounder_age_gap_years": gap,
        "ecgfounder_gap_category": group,
    })
    lines = header() + ["## 你的结果", "",
        f"检查时年龄：{age:.2f} 年。",
        f"你的 ECG 年龄：{predicted:.2f} 年。",
        f"ECG 年龄差（预测年龄减检查时年龄）：{gap:+.2f} 年。",
        f"原文分档：{p.CATEGORY_ZH[group]}。", "",
        "分档使用未四舍五入的年龄差。这是英国队列中的原始年龄差分档。",
        "中国外部队列使用队列内回归校准及标准化后的年龄差，所需截距、斜率和残差标准差没有公开；本报告不计算该校准分数。",
        "研究观察到的是人群关联，不能把组间风险比当作你的发病概率，也不能用年龄差衡量生活方式改变的效果。",
        "模型主要在英国中老年参与者中开发，跨年龄、设备和人群应用仍存在不确定性。",
        "文件的格式检查不能替代心电图的质量评估或医生判读。", "",
        f"边界: {p.BOUNDARY}"]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
