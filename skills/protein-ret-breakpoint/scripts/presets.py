"""Morton et al., Br J Sports Med 2018, Fig. 5 and Discussion/Muscle mass.

Reference values are transcribed, never refitted. No FFM prediction equation.
"""
TITLE = "抗阻训练总蛋白摄入断点对照"
BREAKPOINT = 1.62
BREAKPOINT_CI = (1.03, 2.20)
MODEL_P = 0.079
STUDIED_INTAKE_RANGE = (0.9, 2.4)
MIN_RET_WEEKS = 6
MIN_RET_SESSIONS_PER_WEEK = 2
INPUT_UNITS = {"weight_kg": "kg", "total_protein_g_d": "g/d"}
POSITION_ZH = {
    "below_breakpoint": "低于论文断点点估计",
    "at_breakpoint": "等于论文断点点估计",
    "above_breakpoint": "高于论文断点点估计",
    "outside_studied_range": "超出断点分析的摄入范围，仅作算术换算，不作研究分档",
}
BOUNDARY = (
    "本报告只比较总蛋白摄入与健康、未限制能量且进行抗阻训练的成人研究中的探索性断点，"
    "不是个人蛋白需要量、缺乏诊断、安全上限或增肌与延寿预测；不提供补充剂或药物剂量，不能据此开始或停用药物。"
)
SCENARIO_NOTE = (
    "情景仅使用你指定的摄入量或体重重新计算比值及断点位置；不是推荐摄入量、减重目标或补充剂剂量，"
    "也不表示改变这些输入会带来相应肌肉或力量收益。敏感度只是比值的数学导数。"
)
