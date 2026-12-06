"""McFarland & Valera, medRxiv 2026, Table S12 pp.47–48.

Positive factors are years per standard-score DEFICIT (100 minus score).
No fitting, coefficient reconstruction, or raw-score conversion is performed.
"""
DOMAINS = {
    "simple_attention": ("简单注意", "Simple attention", 32.79),
    "reaction_time": ("反应时间", "Reaction time", 2.04),
    "verbal_memory": ("言语记忆", "Verbal memory", 5.31),
    "motor_speed": ("运动速度", "Motor speed", 4.50),
    "composite_memory": ("综合记忆", "Composite memory", 4.14),
    "cognitive_flexibility": ("认知灵活性", "Cognitive flexibility", 2.24),
    "executive_function": ("执行功能", "Executive function", 2.19),
    "psychomotor_speed": ("心理运动速度", "Psychomotor speed", 1.77),
    "visual_memory": ("视觉记忆", "Visual memory", 4.57),
    "reasoning": ("推理", "Reasoning", 5.65),
    "complex_attention": ("复杂注意", "Complex attention", 4.41),
    "processing_speed": ("信息处理速度", "Processing speed", 1.30),
    "social_acuity": ("社会知觉", "Social acuity", 25.46),
    "working_memory": ("工作记忆", "Working memory", 6.31),
    "sustained_attention": ("持续注意", "Sustained attention", 6.45),
}
NORM_MEAN = 100
AGE_BOUNDS = (18, 90)
# Score range is an implementation plausibility guard, not a paper cutoff.
INPUTS = {
    "cns_standard_score": ("score", (-1000, 200)),
    "cns_validity": ("1", (0, 1)),
    "age": ("a", AGE_BOUNDS),
}
BOUNDARY = "预印本，未经同行评审；认知年龄只是测验表现的年龄等价换算，不是大脑真实年龄、脑损伤诊断、痴呆风险或个人能力判断，不能据此开始或停止用药。"
SCENARIO_NOTE = "目标分数仅作数学情景，不代表可达到的改善或任何干预效果；不应以练习测验来追求年龄数值。"


def unbounded_gap(domain, score):
    return DOMAINS[domain][2] * (NORM_MEAN - score)


def cognitive_age(domain, score, age):
    gap = unbounded_gap(domain, score)
    unbounded = age + gap
    bounded = min(AGE_BOUNDS[1], max(AGE_BOUNDS[0], unbounded))
    status = "lower" if unbounded < AGE_BOUNDS[0] else "upper" if unbounded > AGE_BOUNDS[1] else "none"
    return {"domain": domain, "standard_score": score,
            "cognitive_age_years": bounded, "cognitive_age_gap_years": bounded - age,
            "unbounded_gap_years": gap, "bound_status": status}
