"""BMJ 2018;361:k1651, Fig 1 / supplementary Table F, all-cause Model 4."""
STEP_KG = 5.0
# Printed HR, lower CI, upper CI per 5 kg lower bilateral mean grip.
ALL_CAUSE = {'female': (1.20, 1.17, 1.23), 'male': (1.16, 1.15, 1.17)}
INPUT_UNITS = {'mean_grip_kg': 'kg', 'reference_grip_kg': 'kg',
               'age': 'a', 'sex': '1'}
BOUNDARY = ('这是观察性队列的握力差异关联换算，不是个人死亡概率、寿命预测或训练收益；'
            '置信区间不是个人预测区间，不能据此开始或停止用药。')
POPULATION_NOTE = ('研究招募英国40–69岁成年人，主要为白人；这里使用跨年龄的分性别系数，'
                   '没有重新计算年龄分层效应，也未在中国人群中校准。论文报告全因死亡存在握力×年龄交互，较年轻组关联较强，跨年龄系数可能高估或低估某一年龄的关联。'
                   '模型排除随访最初两年发生的事件，不是未来两年的风险估计。')
