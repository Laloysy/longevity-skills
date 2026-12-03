"""Fried et al. 2001, Table 1 (M148), Methods (M148–149), Appendix (M156).

No activity-to-energy weights are reconstructed. Activity input is the
dimensionless ratio of an existing short-Minnesota result to 1 kcal/week.
"""

GRIP_BANDS = {
    "male": ((None, 24, 29), (24.1, 26, 30), (26.1, 28, 30), (28, None, 32)),
    "female": ((None, 23, 17), (23.1, 26, 17.3), (26.1, 29, 18), (29, None, 21)),
}
HEIGHT_CUTOFFS = {"male": 173, "female": 159}
WALK_TIME_SHORT = 7
WALK_TIME_TALL = 6
ACTIVITY_CUTOFFS = {"male": 383, "female": 270}
EXHAUSTION_CODES = (2, 3)
FRAIL_MIN = 3
MAX_SCORE = 5
STUDY_AGES = (65, 101)
MEASUREMENTS = {
    "unintentional_weight_loss_over10lb": ("1", (0, 1)),
    "effort_response_code": ("score", (0, 3)),
    "get_going_response_code": ("score", (0, 3)),
    "bmi_kg_m2": ("kg/m^2", (10, 80)),
    "height_cm": ("cm", (100, 230)),
    "dominant_grip_mean_kg": ("kg", (0, 120)),
    "walk_15ft_time_s": ("s", (0.1, 300)),
    "minnesota_activity_energy_ratio": ("1", (0, 30000)),
}
INTEGER_KEYS = ("unintentional_weight_loss_over10lb", "effort_response_code", "get_going_response_code")
COMPONENT_LABELS = {
    "weight_loss_score": "非自主体重下降",
    "exhaustion_score": "自报疲惫",
    "weakness_score": "握力偏低",
    "slowness_score": "步行缓慢",
    "low_activity_score": "低活动量",
}
CATEGORY_ZH = {"robust": "无衰弱表型（0项）", "prefrail": "中间状态／衰弱前期（1–2项）", "frail": "衰弱表型（3–5项）"}
BOUNDARY = "本结果仅按 Fried 2001 基线定义计算衰弱表型，不替代临床诊断，不估计个人死亡概率或寿命，也不能据此开始或停止药物。"
WEIGHT_NOTE = "体重项采用表1与附录的基线题干：过去一年非自主下降超过10磅（不因节食或运动），恰好10磅不满足；正文另写≥10磅，本实现未混用随访的≥5%规则。"
ACTIVITY_NOTE = "活动量必须来自短版明尼苏达休闲活动问卷的规范 kcal/周结果，回顾过去两周；不能替换为手环热量、总能量消耗、MET分钟或IPAQ分数。本技能不从活动时长推算热量。"
