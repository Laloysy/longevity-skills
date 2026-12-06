"""Frozen AAC references; see references/contract.md for provenance and scope."""
from functools import lru_cache
from pathlib import Path
import math

from aac_reference import load_table, centile_score, value_at_centile

TITLE = "主动脉几何年龄与性别参考百分位"
BOUNDARY = "边界: 预印本，未经同行评审；百分位仅表示相对参考人群的位置，不是患病概率、血管年龄或诊断，不能据此开始或停止药物，也不能决定手术或复查方案。"
PROTOCOL = "agt-preprint-v1"
COMMIT = "1e83c6dfd061118353792ee5b72cdeb8b9c374d3"
AGE_RANGE = (18, 99)
DATA = Path(__file__).resolve().parents[1] / "data" / "reference_curves.csv"
# All measures below use cm. Ranges are input guards, not paper cutoffs.
MEASURES = {
    "overall_mean_diameter_cm": ("胸主动脉整体平均直径", 0.1, 15),
    "ascending_aorta_mean_diameter_cm": ("升主动脉平均直径", 0.1, 15),
    "aortic_arch_mean_diameter_cm": ("主动脉弓平均直径", 0.1, 15),
    "descending_aorta_mean_diameter_cm": ("降胸主动脉平均直径", 0.1, 15),
    "overall_centerline_length_cm": ("胸主动脉整体中心线长度", 1, 100),
    "ascending_aorta_centerline_length_cm": ("升主动脉中心线长度", 0.1, 60),
    "aortic_arch_centerline_length_cm": ("主动脉弓中心线长度", 0.01, 40),
    "descending_aorta_centerline_length_cm": ("降胸主动脉中心线长度", 0.1, 80),
    "arch_height_cm": ("主动脉弓高度", 0.001, 30),
    "arch_width_cm": ("主动脉弓宽度", 0.01, 40),
}


@lru_cache(maxsize=1)
def load_reference():
    return load_table(str(DATA))


def _validate(key, sex, age):
    if key not in MEASURES or sex not in ("male", "female"):
        raise ValueError("不支持的测量项目或性别分层")
    if not math.isfinite(age) or not AGE_RANGE[0] <= age <= AGE_RANGE[1]:
        raise ValueError("年龄须在 18–99 岁参考范围内")


def reference_value(key, sex, age, centile):
    _validate(key, sex, age)
    if not math.isfinite(centile) or not 0 < centile < 100:
        raise ValueError("参考百分位须在 0 与 100 之间")
    return value_at_centile(load_reference(), key, sex, age, centile)


def score(key, sex, age, value):
    _validate(key, sex, age)
    if not math.isfinite(value) or not MEASURES[key][1] <= value <= MEASURES[key][2]:
        raise ValueError("测量值超出输入保护范围")
    return centile_score(load_reference(), key, sex, age, value)


def calculate(values, age, sex):
    result = {}
    for key, value in values.items():
        scored = score(key, sex, age, value)
        result[key + "_centile"] = scored["centile"]
        result[key + "_z"] = scored["z"]
        for name, pct in (("p025", 2.5), ("p50", 50), ("p975", 97.5)):
            result[key + "_" + name] = reference_value(key, sex, age, pct)
    return result
