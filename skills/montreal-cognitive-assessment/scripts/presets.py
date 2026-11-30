"""Nasreddine et al., JAGS 2005, pp.697–698; no fitted constants."""

# p.697, Montreal Cognitive Assessment. Fluency is counted only once.
ITEM_MAXIMA = {
    "trail_making_score": 1,
    "cube_copy_score": 1,
    "clock_drawing_score": 3,
    "naming_score": 3,
    "digits_forward_score": 1,
    "digits_backward_score": 1,
    "vigilance_score": 1,
    "serial_subtraction_score": 3,
    "sentence_repetition_score": 2,
    "verbal_fluency_score": 1,
    "abstraction_score": 2,
    "delayed_recall_score": 5,
    "orientation_score": 6,
}
ITEM_LABELS = (
    "交替连线", "立方体复制", "画钟", "命名", "数字顺背", "数字倒背", "持续注意",
    "连续减法", "句子复述", "词语流畅性", "抽象", "延迟回忆", "定向",
)
ITEM_UNIT = "score"
MAX_TOTAL = 30  # p.697
EDUCATION_THRESHOLD = 12  # p.697: inclusive
EDUCATION_BONUS = 1  # p.697: only when raw total <30
SCREENING_CUTOFF = 26  # p.698: scores <=25 screen positive

# Engineering input guards, NOT clinical thresholds or validation age bounds.
EDUCATION_RANGE = (0, 40)
AGE_RANGE = (18, 120)

BOUNDARY = (
    "MoCA 是认知筛查而不是诊断；低于切点不能确诊轻度认知障碍或阿尔茨海默病，"
    "达到切点也不能排除问题；不能据此判断衰老速度、个人寿命，或开始、停用、调整药物。"
)
