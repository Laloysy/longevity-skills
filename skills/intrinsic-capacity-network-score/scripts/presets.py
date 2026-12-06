"""Frozen transcription: Cacciatore et al., GeroScience 2026, Tables S1/S2.

S2 printed weights are used literally, with no inferred extra precision or
renormalization. Their sum is 0.999; the weighted output is labelled approximate.
"""
ITEMS = {
    'sppb_score': dict(domain='locomotion', label='活动能力（SPPB）', maximum=12, reverse=False),
    'cps_score': dict(domain='cognition', label='认知（CPS）', maximum=6, reverse=True),
    'mds_drs_score': dict(domain='psychological', label='心理（MDS-DRS）', maximum=14, reverse=True),
    'mna_sf_score': dict(domain='vitality', label='活力／营养（MNA-SF）', maximum=14, reverse=False),
    'vision_score': dict(domain='vision', label='视力（MDS-HC d1）', maximum=4, reverse=True),
    'hearing_score': dict(domain='hearing', label='听力（MDS-HC c1）', maximum=3, reverse=True),
}
# Supplementary Table S2, "Normalized weight", NOT strength-derived replacements.
WEIGHTS = dict(vitality=0.261, cognition=0.212, psychological=0.206,
               locomotion=0.155, vision=0.086, hearing=0.079)
SCORE_MAX = 100  # S1 POMP 0–100
DOMAIN_COUNT = 5  # Methods: mean of five domains, sensory is hearing/vision mean.
SENSORY_COUNT = 2
INPUT_UNITS = {**dict.fromkeys(ITEMS, '1'), 'age': 'a', 'sex': '1'}
TOTAL_KEYS = ('ic_unweighted_score', 'ic_weighted_rounded_score')
TITLE = '内在能力：领域评分与网络加权评分'
BOUNDARY = ('这是社区高龄人群观察性研究的能力评分，不能计算个人死亡概率、剩余寿命或干预收益，'
            '不能用于诊断，也不能据此开始、停用或调整药物。')
ROUNDING_NOTE = ('加权分数按补充表S2印出的三位小数权重直接相加；权重合计0.999，'
                 '因此理论上限99.9，属于近似值，未自行补齐权重或重新归一化。')
VALIDATION_NOTE = ('仍在验证：正文及补充材料没有完整的个人输入—IC总分示例；'
                   '量表端点与权重核对不能替代个人总分的外部验证。')
TARGET_NOTE = ('目标比较只表示分数变化，不表示可实现的治疗效果或死亡风险变化；'
               '目标值须来自同一量表，不能用减少助具或改变评分记录来替代能力改善。')
