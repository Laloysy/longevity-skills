"""Printed NfL upper limits: Extended Data Table 1, Lorenz et al., 2026.

Input ranges are engineering validation bounds, not clinical reference ranges.
Table 8 is frozen verbatim numerically; no fitted model coefficients are inferred.
"""
TITLE = "超高龄血浆 NfL 队列参照"
BOUNDARY = ("预印本，未经同行评审；本报告仅把血浆 NfL 放入超高龄研究队列参照，"
            "不是你的个人死亡概率或剩余寿命，也不能诊断阿尔茨海默病。"
            "队列关联不等于降低 NfL 可以延寿，不能据此开始或停止任何药物。")
INPUT_SPECS = {
    "plasma_nfl_pg_ml": ("pg/mL", (0.01, 100000)),
    "cohort_code": ("1", (1, 3)),
    "assay_code": ("1", (1, 2)),
    "horizon_years": ("a", (1, 6)),
    "age": ("a", (92, 107)),
}
COHORTS = {
    1: {"label": "荷兰认知健康百岁队列", "cutoffs": (40.8, 63.6),
        "observed": (11.9, 378.6), "assay": 1, "horizons": (1, 2, 3)},
    2: {"label": "丹麦1915 West百岁队列", "cutoffs": (42.0, 59.8),
        "observed": (22.0, 460.9), "assay": 2, "horizons": (1, 2, 3)},
    3: {"label": "丹麦1905九旬队列", "cutoffs": (29.6, 45.3),
        "observed": (13.9, 384.7), "assay": 2, "horizons": (2, 4, 6)},
}
ASSAYS = {1: "血浆 Simoa N4PE（HD-X）", 2: "血浆 Simoa NF-Light Advantage（HD-1/HD-X）"}
