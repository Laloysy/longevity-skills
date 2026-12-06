"""Question definitions: Methods/Dietary assessment; feature order: RDS terms.

1 = selected (R factor 'y'), 0 = not selected ('n'). These are categories,
not servings, intake amounts, or a continuous nutrition score.
"""
FEATURES = (
    ("salty_foods_choice", "SaltyFoods", "咸味食物"),
    ("whole_grains_choice", "WholeGrains", "全谷物"),
    ("smoked_foods_choice", "SmokedFoods", "烟熏食物"),
    ("tubers_choice", "Tubers", "薯类"),
    ("oily_foods_choice", "OilyFoods", "油腻食物"),
    ("processed_carbs_choice", "ProcessedCarbs", "加工碳水化合物"),
    ("spicy_foods_choice", "SpicyFoods", "辛辣食物"),
    ("refined_grains_choice", "RefinedGrains", "精制谷物"),
    ("soy_choice", "Soy", "豆制品"),
    ("dairy_choice", "Dairy", "乳制品"),
    ("seafood_choice", "Seafood", "海鲜"),
    ("bitter_foods_choice", "BitterFoods", "苦味食物"),
)
INPUT_RANGE = (0, 1)
CARBOHYDRATE_FREQUENCY_PER_DAY = 2
PROTEIN_DAYS_PER_WEEK = 4
PATTERNS = {
    "DP1": "中国适应型地中海膳食模式",
    "DP2": "常规中国城市膳食模式",
    "DP3": "中国适应型西式膳食模式",
}
BOUNDARY = "这是横断面研究的膳食模式分类，不是动脉硬度、心血管风险或寿命预测；改变回答后的分类差异不代表改变饮食的疗效，不能据此开始或停用药物。"
SCENARIO_NOTE = "仅展示回答翻转或目标回答下的模型分类与投票变化；没有健康优劣排序，也不估计血管改善。"
