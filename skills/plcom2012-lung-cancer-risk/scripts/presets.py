"""PLCOm2012: Tammemägi et al. NEJM 2013, Table 2 and Table S3.

All model constants are transcribed; no fitted or reconstructed constants.
Race codes below are this interface's encoding of the printed categories.
"""
INTERCEPT = -4.532506
COEFFICIENTS = {
    'age': 0.0778868,
    'education_level': -0.0812744,
    'bmi_kg_m2': -0.0274194,
    'copd': 0.3553063,
    'personal_cancer_history': 0.4589971,
    'family_lung_cancer_history': 0.587185,
    'current_smoker': 0.2597431,
    'cigarettes_per_day_count': -1.822606,
    'smoking_duration_years': 0.0317321,
    'quit_years': -0.0308572,
}
CENTERS = {'age': 62, 'education_level': 4, 'bmi_kg_m2': 27,
           'smoking_duration_years': 27, 'quit_years': 10}
INTENSITY_SCALE = 10
INTENSITY_POWER = -1
INTENSITY_CENTER = 0.4021541613
RACE_COEFFICIENTS = {1: 0, 2: 0.3944778, 3: -0.7434744,
                     4: -0.466585, 5: 0, 6: 1.027152}
RACE_LABELS = {1: '白人', 2: '黑人', 3: '西班牙裔', 4: '亚裔',
               5: '美洲印第安人或阿拉斯加原住民', 6: '夏威夷原住民或太平洋岛民'}
EDUCATION_LABELS = {1: '未高中毕业', 2: '高中毕业', 3: '高中后职业培训',
                    4: '上过大学未毕业', 5: '大学毕业', 6: '研究生或专业学位'}
INPUT_UNITS = {
    'age': 'a', 'race_code': '1', 'education_level': 'score',
    'bmi_kg_m2': 'kg/m^2', 'copd': '1', 'personal_cancer_history': '1',
    'family_lung_cancer_history': '1', 'current_smoker': '1',
    'cigarettes_per_day_count': '1', 'smoking_duration_years': 'a', 'quit_years': 'a',
}
BINARY_KEYS = ('copd', 'personal_cancer_history', 'family_lung_cancer_history', 'current_smoker')
CATEGORIES = {'race_code': tuple(RACE_COEFFICIENTS), 'education_level': tuple(range(1, 7)),
              **{k: (0, 1) for k in BINARY_KEYS}}
# User-supplied hypothetical scenarios, never proposed or optimized targets.
TARGET_KEYS = {'bmi_kg_m2', 'current_smoker', 'cigarettes_per_day_count',
               'smoking_duration_years', 'quit_years'}
DERIVATION_AGES = (55, 74)
BOUNDARY = ('本结果是美国既往或当前吸烟人群模型的六年肺癌发生风险估计，不是肺癌诊断、寿命预测或筛查指令；'
            '不适用于从未吸烟者或已有肺癌者，未在中国人群重新校准；情景差值不是干预的因果效果，不能据此开始或停止药物。')
SCENARIO_NOTE = ('情景仅替换用户指定的输入，保持年龄及其他条件不变；吸烟强度是吸烟期间的历史平均支数，'
                 '不是戒烟后填零，也不是降低今天的支数就立即改变既往暴露。增加戒烟年数没有模拟时间流逝。'
                 'BMI的负系数不是增重建议。族群、教育和病史的敏感度只是模型关联，不是可干预目标。')
