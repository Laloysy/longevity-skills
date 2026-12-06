"""GBD 2021 Appendix 1 dietary Table 1 pp.170–172, Table 8 pp.185–186.

Every endpoint is printed. Ranges for input error detection are engineering
limits, not published clinical cutoffs. Table S9 female calcium differs.
"""
BOUNDARY = '本报告仅计算记录与GBD 2021人群研究参考范围的算术差值；范围不是个人最优摄入量或安全区间，不预测疾病风险、寿命或改变饮食的收益，不构成营养处方，也不能据此开始、停止或调整药物及补充剂。'
POPULATION = '保护性项目及钙、牛奶的范围由GBD 2021相对风险分析所用多国成人队列研究的暴露分布推得（按全球各结局死亡数加权）；红肉和反式脂肪由死亡加权相对风险曲线的最小值抽样得出；加工肉和含糖饮料按严格有害设为0；尿钠1–5克/日来自文献综述与GBD科学委员会决定；均为人群层面的参考值，未在个人层面验证。适用于25岁及以上成人的同口径记录；年龄只用于核对适用范围。牛奶与钙按论文的男性或女性分层，不推断未提供的性别。'
FEMALE_CALCIUM_S9 = (1.06, 1.2)

# key: label, prefix, unit, bounds (or sex-specific bounds), input maximum, definition
_ROWS = [
 ('fruits_g_d', '水果', 'fruits', 'g/d', (340,350), 5000,
  '包括鲜、冻、熟、罐装或干水果；排除果汁及盐渍或腌制水果。'),
 ('vegetables_g_d', '蔬菜', 'vegetables', 'g/d', (306,372), 5000,
  '包括鲜、冻、熟、罐装或干蔬菜；排除豆类、腌菜、蔬菜汁、坚果种子及土豆、玉米等淀粉类蔬菜。'),
 ('whole_grains_g_d', '全谷物', 'whole_grains', 'g/d', (160,210), 3000,
  '麸皮、胚芽、胚乳保持天然比例的全谷物部分；不能把混合食品总重全部计入。'),
 ('nuts_seeds_g_d', '坚果和种子', 'nuts_seeds', 'g/d', (19,24), 1000,
  '包括树坚果、种子及花生。'),
 ('fibre_g_d', '膳食纤维', 'fibre', 'g/d', (22,25), 200,
  '来自水果、蔬菜、谷物、豆类等所有来源的膳食纤维总摄入量。'),
 ('legumes_g_d', '豆类', 'legumes', 'g/d', (100,110), 3000,
  '包括鲜、冻、熟、罐装或干豆类和杂豆。'),
 ('omega6_energy_pct', 'Omega-6供能比', 'omega6', '%', (9,10), 100,
  'Omega-6多不饱和脂肪酸占总能量的百分比；不是全部脂肪或食物质量百分比。'),
 ('seafood_omega3_g_d', '海产品EPA和DHA', 'seafood_omega3', 'g/d', (470/1000,660/1000), 20,
  'EPA与DHA摄入量之和，不能用鱼肉重量、鱼油总重或ALA代替；表中470–660 mg/day按1000 mg=1 g换算。'),
 ('processed_meat_g_d', '加工肉', 'processed_meat', 'g/d', (0,0), 2000,
  '经烟熏、腌制、盐渍或加入化学防腐剂保存的肉。'),
 ('urinary_sodium_g_d', '24小时尿钠', 'urinary_sodium', 'g/d', (1,5), 30,
  '完整24小时尿钠排泄质量，不是膳食钠、食盐、随机尿或尿钠浓度；不进行这些量之间的推算。'),
 ('sugar_sweetened_beverages_g_d', '含糖饮料', 'sugar_sweetened_beverages', 'g/d', (0,0), 15000,
  '每226.8克至少50千卡的饮料，包括汽水、能量饮料及果味饮料，排除纯果蔬汁；输入饮料总质量，不是糖质量。'),
 ('red_meat_g_d', '红肉', 'red_meat', 'g/d', (0,200), 3000,
  '未加工牛、猪、羊、山羊等红肉，排除加工肉、禽、鱼、蛋；参考端点为模型TMREL的95%不确定区间；约50次抽样的相对风险曲线单调下降，最小值落在暴露上限200克/日（附录1图6），上端点因此不是独立估计的最适量。'),
 ('trans_fat_energy_pct', '反式脂肪供能比', 'trans_fat', '%', (0,1.1), 100,
  '所有来源反式脂肪酸占总能量的百分比；参考端点为模型TMREL的95%不确定区间。'),
 ('calcium_g_d', '膳食钙', 'calcium', 'g/d', {'male':(0.72,0.86),'female':(1.1,1.2)}, 10,
  '所有来源钙的摄入量，不是血钙；女性另列S9的1.06–1.2 g/day，保留原文差异。'),
 ('milk_g_d', '牛奶', 'milk', 'g/d', {'male':(280,340),'female':(500,610)}, 10000,
  '包括脱脂、低脂和全脂乳；排除植物奶、发酵乳制品及奶酪等其他乳制品。'),
]
FOODS = {key: dict(label=label, prefix=prefix, unit=unit, bounds=interval,
                  maximum=maximum, definition=definition)
         for key,label,prefix,unit,interval,maximum,definition in _ROWS}


def bounds(key, sex):
    interval = FOODS[key]['bounds']
    return interval[sex] if isinstance(interval, dict) else interval
