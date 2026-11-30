"""Frozen FRIEND treadmill data: Kaminsky et al., Mayo Clin Proc 2015, Table 3."""

TITLE = "跑台心肺运动测试摄氧量参考分档"
BOUNDARY = "边界: 本报告只将符合条件的跑台 CPX 实测摄氧量与美国 FRIEND 年龄、性别参考表比较；不诊断疾病，不预测个人寿命或死亡风险，不制定运动处方，也不能据此开始或停止用药。"
INPUT_UNITS = {"vo2max_ml_kg_min": "mL/kg/min", "peak_rer": "1"}
PERCENTILES = (5, 10, 25, 50, 75, 90, 95)
AGE_RANGE = (20, 79)
MIN_RER = 1.00  # Methods, Cohort
PROTOCOL = "treadmill-cpx-maximal"
REFERENCE_POPULATION = "no-cvd-copd"

# Each row is a decade starting at the dictionary key; units mL O2/kg/min.
# Only the original FRIEND measurements, never the Cooper Clinic estimates.
FRIEND = {
    "male": {
        20: (29.0, 32.1, 40.1, 48.0, 55.2, 61.8, 66.3),
        30: (27.2, 30.2, 35.9, 42.4, 49.2, 56.5, 59.8),
        40: (24.2, 26.8, 31.9, 37.8, 45.0, 52.1, 55.6),
        50: (20.9, 22.8, 27.1, 32.6, 39.7, 45.6, 50.7),
        60: (17.4, 19.8, 23.7, 28.2, 34.5, 40.3, 43.0),
        70: (16.3, 17.1, 20.4, 24.4, 30.4, 36.6, 39.7),
    },
    "female": {
        20: (21.7, 23.9, 30.5, 37.6, 44.7, 51.3, 56.0),
        30: (19.0, 20.9, 25.3, 30.2, 36.1, 41.4, 45.8),
        40: (17.0, 18.8, 22.1, 26.7, 32.4, 38.4, 41.7),
        50: (16.0, 17.3, 19.9, 23.4, 27.6, 32.0, 35.9),
        60: (13.4, 14.6, 17.2, 20.0, 23.8, 27.0, 29.4),
        70: (13.1, 13.6, 15.6, 18.3, 20.8, 23.1, 24.1),
    },
}


def reference_row(age, sex):
    if not AGE_RANGE[0] <= age <= AGE_RANGE[1] or int(age) != age:
        raise ValueError("Use completed integer age 20–79 only.")
    return FRIEND[sex][int(age) // 10 * 10]


def calculate(age, sex, vo2):
    row = reference_row(age, sex)
    low_p = high_p = low_v = high_v = None
    for p, v in zip(PERCENTILES, row):
        if vo2 == v:
            low_p = high_p = p
            low_v = high_v = v
            break
        if vo2 > v:
            low_p, low_v = p, v
        else:
            high_p, high_v = p, v
            break
    if low_p == high_p:
        band = f"等于表列 P{low_p} 参考值"
    elif low_p is None:
        band = f"低于表列 P{high_p} 参考值"
    elif high_p is None:
        band = f"高于表列 P{low_p} 参考值"
    else:
        band = f"介于表列 P{low_p} 与 P{high_p} 参考值之间"
    decade = int(age) // 10 * 10
    return {
        "age_group": f"{decade}–{decade + 9}",
        "percentile_band": band,
        "percentile_lower": low_p,
        "percentile_upper": high_p,
        "threshold_lower_ml_kg_min": low_v,
        "threshold_upper_ml_kg_min": high_v,
        "reference_p50_ml_kg_min": row[3],
    }
