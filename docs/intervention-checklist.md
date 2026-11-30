# 干预建议：宿主填写的事实清单

`longevity advise` 把规则表 `data/interventions.json` 中的每条注意事项与这个人的事实逐条核对。引擎不读自然语言、不做关键词判断：用户说的话（任何语言、任何说法）由宿主读懂后，按本清单填成结构化事实。填写规则：

1. **只填用户说过或资料里写明的事实。** 没提到的不填；引擎会把依赖它的注意事项标为 `unknown`，并在 `missing_facts` 里列出，宿主据此追问。只要还有 avoid 或 caution 级的注意事项因缺事实而无法判定，倾向就是 `needs_facts`（还缺关键事实），不会给出"可以考虑"。获益证据是否覆盖此人（纳入人群、证据未覆盖的标注）因缺事实无法判定时也是如此：未知不按"已覆盖"处理。唯一的例外是剂量：没说剂量、而且只有剂量规则依赖它时，引擎照常给出倾向，并在 `dose_limits` 列出"剂量超过多少时哪条适用"，倾向说明里写明以剂量不超过这些界限为前提。
2. **否定句照样是事实。** "已排除缺铁""没有慢性病""不吃药"表示相应项不存在：疾病和用药填空列表（`--no-conditions`、`--no-medications`），是非项填 `no`。只有用户明确表示"没有其他疾病/用药"时才填空列表；只说"没有糖尿病"时，应把已知的其他疾病列出，不能据此推断没有其他疾病。
3. **数值带单位填写。** 超出合理范围的数值（如把 g/dL 的血红蛋白 13 当作 g/L）不使用并在 `notes` 中提示；"1,200" 这类可能是千位分隔也可能是小数逗号的写法不使用；是非项只认是/否，"不确定"按未知处理。 数值可以按本清单的单位直接填，也可以连同报告上的单位一起交给引擎换算（命令行 `--fact ferritin=120 ng/mL`，JSON/MCP 写作 `"ferritin": {"value": 120, "unit": "ng/mL"}`）。引擎只换算下表列出的单位，其他单位不使用该数值并在 `notes` 中说明，不会猜测。
4. **剂量只填用户自己说的。** 用"数值 + 单位 + 频次"填写，引擎换算为每周毫克数后与说明书或已发表人体试验的范围比较。引擎从不建议剂量。
5. **诊断名称按定义归类。** 用户的说法（"肾不好""血糖高""心梗放过支架"）由宿主对照下面的定义判断归入哪一项；拿不准时不填，并向用户确认。引擎也接受常见的中英文名称（如 stroke、脑梗、肝硬化、华法林、二甲双胍，见 `tools/lk/advise.py` 的 `SYNONYMS`），以及较宽的词（见下文"较宽的词怎样读"）。**无法识别的词不会被忽略**：只要病史（或用药）列表里有一个词引擎不认识，依赖病史（或用药）的所有核对项都按未知处理，并在 `notes` 中写明。
6. **有些病况由数值直接推出**，阈值都有出处（规则表 `thresholds` 一节）：年龄 <18 岁为 child_or_adolescent（≥18 岁即不是）；成人 BMI <18.5 为 underweight、≥25 为 overweight_or_obesity（WHO）；15–65 岁男性血红蛋白 <130 g/L、非妊娠女性 <120 g/L、孕妇 <105 g/L 为 anaemia（WHO 2024）；铁蛋白 5 岁及以上 <15 µg/L、5 岁以下 <12 µg/L 为 iron_deficiency（WHO 2020 分年龄段）；血清钙 >2.60 mmol/L 为 hypercalcaemia（MSD 手册），同时给了白蛋白时先按白蛋白校正（每低于 40 g/L 1 g/L 加 0.02 mmol/L，MSD 手册），没给白蛋白时按未校正的总钙判断并在 `notes` 中写明。距最近一次心脏事件的月数（months_since_cardiac_event）按本清单的定义直接决定 recent_cardiac_event（<6 个月为有，≥6 个月为没有）；已经确定没有近 6 个月内的心脏事件时，按更短月数写的规则（如 3 个月）也随之判定为不适用，不再追问月数。eGFR <30 为 ckd_stage_4_5（KDIGO G4–G5），≥30 即不是。数值只用来推出"有"，不用来推出"没有"（年龄、上述月数与 eGFR 分期除外）。性别为男性时，pregnant 与 breastfeeding 自动按"否"处理（若输入写明男性妊娠或哺乳，或 10 岁以下妊娠，引擎保留输入并在 `notes` 中以 warning 开头提示核对）；60 岁及以上女性同样按"否"处理（WHO：绝经后不能妊娠，多数女性 45–55 岁绝经；用户说明在妊娠或哺乳时以用户为准），不再追问。BMI 另按 WHO 与中国标准并列给出分类（`facts_used.classifications`），只供宿主说明，不参与规则判断。**以 BMI 30 为肥胖界值的规则（ESPEN 老年营养指南的三条）照指南原文按 WHO 标准判断**；BMI 在 28–30 之间（按中国标准 WS/T 428—2013 已属肥胖、按 WHO 未达肥胖）时，引擎不改用中国标准，而在 `notes` 中写明两种标准的差别，由医生结合判断。

命令行示例：

```sh
longevity advise 热量限制 --age 52 --sex female --fact bmi=17.2 --fact "ferritin=8 ng/mL" \
    --condition iron_deficiency --no-medications --pregnant no --breastfeeding no
longevity advise 维生素D --dose-value 10000 --dose-unit IU --dose-per day --condition kidney_stones --no-medications
longevity advise rapamycin --input facts.json        # 与 MCP 工具 advise_intervention 字段相同
```

## 一、基本信息与是非项

| 事实 | 定义 | 取值 | 命令行 |
| --- | --- | --- | --- |
| age | 实足年龄 | 岁（数字） | `--age 52` |
| sex | 生理性别 | male / female（也接受 男、女） | `--sex female` |
| pregnant | 目前处于妊娠期 | yes / no | `--pregnant yes` |
| breastfeeding | 目前处于哺乳期 | yes / no | `--breastfeeding no` |
| smoker | 目前吸烟 | yes / no | `--smoker no` |

## 二、数值事实

| 事实 | 定义 | 引擎单位 | 可换算的单位 | 命令行 |
| --- | --- | --- | --- | --- |
| bmi | 体重指数 | kg/m2 | kg/m^2 | `--fact bmi=17.5` |
| weight_kg | 体重 | kg | lb、lbs、磅、斤、公斤、g | `--fact "weight_kg=101 lb"` |
| egfr | 估算肾小球滤过率 | mL/min/1.73m2 | mL/min/1.73 m²（只写 mL/min 的是清除率，不当作 eGFR，不使用） | `--fact egfr=24` |
| serum_creatinine | 血清肌酐 | mg/dL | µmol/L | `--fact "serum_creatinine=230 µmol/L"` |
| hba1c | 糖化血红蛋白 | %（NGSP） | mmol/mol（IFCC，按 NGSP % = 0.09148 × IFCC + 2.152 换算） | `--fact "hba1c=57 mmol/mol"` |
| fasting_glucose | 空腹血糖 | mmol/L | mg/dL | `--fact fasting_glucose=5.0` |
| ldl | 低密度脂蛋白胆固醇 | mmol/L | mg/dL | `--fact "ldl=130 mg/dL"` |
| systolic_bp / diastolic_bp | 静息收缩压 / 舒张压（多次测量的典型值） | mmHg | — | `--fact systolic_bp=186 --fact diastolic_bp=112` |
| alt | 丙氨酸氨基转移酶 | U/L | IU/L | `--fact alt=85` |
| platelets | 血小板计数 | 10^9/L | ×10^9/L、10⁹/L、10^3/µL、K/µL | `--fact platelets=62` |
| vitamin_d_25oh | 血清 25-羟维生素 D | nmol/L | ng/mL | `--fact "vitamin_d_25oh=30 ng/mL"` |
| calcium | 血清总钙 | mmol/L | mg/dL | `--fact "calcium=11.7 mg/dL"` |
| albumin | 血清白蛋白（用于校正总钙） | g/L | g/dL | `--fact albumin=32` |
| ferritin | 血清铁蛋白 | ug/L（= ng/mL） | ng/mL、µg/L、pmol/L | `--fact "ferritin=120 ng/mL"` |
| transferrin_saturation | 转铁蛋白饱和度 | % | — | `--fact transferrin_saturation=9` |
| hemoglobin | 血红蛋白 | g/L | g/dL、mmol/L | `--fact "hemoglobin=10.2 g/dL"` |
| hematocrit | 红细胞比容 | % | L/L | `--fact "hematocrit=0.53 L/L"` |
| psa | 前列腺特异性抗原 | ng/mL | µg/L | `--fact psa=5.6` |
| ejection_fraction | 左室射血分数（心超） | % | — | `--fact ejection_fraction=30` |
| months_since_cardiac_event | 距最近一次心肌梗死、急性冠脉综合征、冠脉介入或心脏手术的月数 | months | — | `--fact months_since_cardiac_event=2` |
| unintentional_weight_loss_pct | 过去 6–12 个月非刻意的体重下降占原体重的百分比 | % | — | `--fact unintentional_weight_loss_pct=9` |
| weekly_dose_mg | 用户计划或正在服用的剂量，折算为每周毫克数（一般用下面的剂量参数，由引擎换算） | mg/week | — | `--fact weekly_dose_mg=5` |

数值与单位之间有无空格都可以：命令行统一写作 `--fact "ferritin=120 ng/mL"`（`ferritin=120ng/mL` 也能读）。单位按全库共用的单位表读（`tools/lk/aliases.py`）：mg% 与 mg/100 mL 即 mg/dL，g% 与 g/100 mL、gm/dl 即 g/dL，mcg 即 µg，×10⁹/L 与 G/L 即 10^9/L，公斤、千克即 kg，斤按 0.5 kg。

剂量参数：`--dose-value 数值 --dose-unit mg|g|mcg|IU --dose-per day|week|month [--dose-times 每期次数]`，或 `--dose-every-days N`（每 N 天一次）。IU 只对规则表写明换算系数的干预可用（维生素 D：40 IU = 1 µg）。JSON/MCP 中写作 `"dose": {"value": 5, "unit": "mg", "per": "week"}`。

## 三、疾病与状态（`--condition`，可重复；全部没有时用 `--no-conditions`）

| 取值 | 定义（满足即填） |
| --- | --- |
| type_1_diabetes | 1 型糖尿病（含成人隐匿性自身免疫糖尿病） |
| type_2_diabetes | 2 型糖尿病（已诊断；"血糖偏高""糖耐量受损"不算） |
| eating_disorder | 现患或既往的进食障碍：神经性厌食、贪食、暴食障碍等 |
| underweight | 体重过低：成人 BMI < 18.5，或医生判定体重过低（填了 BMI 时引擎自行推出） |
| overweight_or_obesity | 超重或肥胖：成人 BMI ≥ 25（填了 BMI 时引擎自行推出；只用于判断某些获益证据是否适用于此人） |
| frailty | 医生评估的衰弱（如步速慢、握力低、乏力、非刻意消瘦等多项并存） |
| sarcopenia | 肌少症（医生诊断，或肌量与肌力均低） |
| osteoporosis | 骨质疏松（骨密度 T 值 ≤ −2.5 或脆性骨折） |
| chronic_kidney_disease | 慢性肾病（任何分期；同时尽量填 egfr） |
| ckd_stage_4_5 | 慢性肾病 4–5 期（KDIGO G4–G5，eGFR <30 mL/min/1.73 m²）或透析；填了 eGFR 时引擎自行推出 |
| ckd_stage_1_3 | 慢性肾病 1–3 期（eGFR ≥30）；表示确定不是 4–5 期 |
| liver_disease | 慢性肝病：肝硬化、慢性肝炎、脂肪肝、肝功能受损等 |
| hepatic_impairment | 肝功能受损（医生判定的肝功能不全或肝功能检查明显异常；说明书写 hepatic impairment 的规则只看这一项） |
| fatty_liver | 脂肪肝（非酒精性或代谢相关脂肪性肝病）；本身不等于肝功能受损 |
| cirrhosis | 肝硬化（同时填 liver_disease） |
| active_cancer | 目前患有癌症（诊断后未治愈、正在治疗或观察中） |
| prostate_cancer | 前列腺癌（现患或既往） |
| breast_cancer | 乳腺癌（现患或既往，男女均适用） |
| hormone_sensitive_cancer | 激素敏感肿瘤（如激素受体阳性乳腺癌、子宫内膜癌，现患或既往） |
| immunosuppressed | 免疫功能受抑制：器官移植后、正在使用免疫抑制剂或大剂量激素、HIV 未控制等 |
| active_infection | 目前有需要治疗的感染 |
| fever | 目前发热（体温 ≥ 37.5–38 ℃，或用户说"发烧"） |
| recent_cardiac_event | 近期（6 个月内）心肌梗死、急性冠脉综合征、冠脉支架或心脏手术；同时尽量填 months_since_cardiac_event |
| coronary_heart_disease | 冠心病（任何时间确诊） |
| unstable_angina | 不稳定型心绞痛：新发、加重或静息时发作的胸痛胸闷 |
| heart_failure | 心力衰竭（同时尽量填 ejection_fraction） |
| decompensated_heart_failure | 失代偿性心力衰竭：近期加重、静息或轻微活动即气促、水肿加重，或正在因心衰住院 |
| arrhythmia | 心律失常，包括心房颤动、扑动、室性心律失常 |
| uncontrolled_arrhythmia | 未控制、伴血流动力学障碍的心律失常（发作时头晕、晕厥、低血压） |
| severe_aortic_stenosis | 重度主动脉瓣狭窄 |
| hypertrophic_cardiomyopathy | 肥厚型心肌病 |
| stroke_history | 既往脑卒中或短暂性脑缺血发作 |
| recent_stroke | 近期（数月内）发生的脑卒中或短暂性脑缺血发作（同时填 stroke_history） |
| venous_thromboembolism | 既往深静脉血栓或肺栓塞，或已知易栓症 |
| acute_venous_thromboembolism | 目前处于急性期的深静脉血栓或肺栓塞（尚在初始治疗中） |
| uncontrolled_hypertension | 血压未控制：未治疗或治疗中仍明显升高（同时填血压数值） |
| hypotension | 低血压或经常体位性头晕、晕厥 |
| proliferative_retinopathy | 增殖期（或重度非增殖期）糖尿病视网膜病变 |
| hypoglycaemia_history | 反复或严重低血糖史 |
| diabetic_ketoacidosis_history | 既往糖尿病酮症酸中毒 |
| pancreatitis | 胰腺炎（现患或既往） |
| inflammatory_bowel_disease | 炎症性肠病：溃疡性结肠炎、克罗恩病 |
| intestinal_obstruction | 肠梗阻，或易发生肠梗阻的情况 |
| fat_metabolism_disorder | 先天性脂肪代谢障碍：脂肪酸氧化缺陷、肉碱缺乏或转运缺陷、丙酮酸羧化酶缺乏、卟啉病 |
| interstitial_lung_disease | 间质性肺病 |
| sleep_apnoea | 阻塞性睡眠呼吸暂停（不论是否治疗；未治疗时再填 untreated_sleep_apnoea） |
| untreated_sleep_apnoea | 未治疗的（中重度）阻塞性睡眠呼吸暂停 |
| chronic_lung_disease | 慢性肺病：慢阻肺、肺气肿、慢性支气管炎、哮喘等 |
| on_dialysis | 正在接受长期透析（引擎自动带上 chronic_kidney_disease 与 ckd_stage_4_5） |
| erythrocytosis | 红细胞增多症（同时尽量填 hematocrit） |
| lower_urinary_tract_symptoms | 严重下尿路症状（排尿困难、尿频尿急明显） |
| undiagnosed_vaginal_bleeding | 原因未明的异常阴道出血（含绝经后出血） |
| gallstones / kidney_stones | 胆囊或胆管结石 / 肾或尿路结石（现患或既往） |
| hypercalcaemia | 高钙血症（同时尽量填 calcium） |
| bleeding_disorder | 出血性疾病或出血倾向 |
| iron_deficiency | 医生诊断或化验提示的缺铁（同时尽量填 ferritin、transferrin_saturation）；"已排除缺铁"即不填 |
| anaemia | 贫血（同时尽量填 hemoglobin） |
| unexplained_weight_loss | 原因不明的体重下降（非刻意） |
| undiagnosed_symptoms | 尚未就诊明确的、提示疾病的症状组合，例如多饮多尿伴消瘦、劳力性胸痛或气促、晕厥、心悸、夜间盗汗伴消瘦 |
| planned_surgery | 计划近期手术 |
| wound_healing | 有未愈合的伤口或正在愈合期 |
| planning_pregnancy | 本人或伴侣正在备孕或计划生育 |
| child_or_adolescent | 未满 18 岁 |
| hyperlipidaemia | 高脂血症 |
| depression | 抑郁症 |
| fish_allergy | 对鱼或贝类过敏 |
| alcohol_use_disorder | 酒精使用障碍或长期大量饮酒 |
| recurrent_genital_infections | 反复生殖道感染（如一年多次霉菌性阴道炎、龟头炎） |
| volume_depletion | 脱水或血容量不足（腹泻呕吐、进食饮水很少） |
| raynaud | 雷诺现象 |
| cold_urticaria | 寒冷性荨麻疹 |
| epilepsy | 癫痫 |
| ketogenic_diet_or_caloric_restriction | 正在进行生酮饮食、刻意热量限制或长时间禁食（不是指这次要问的干预本身，而是已经在做的） |
| regular_resistance_training | 正在规律进行或计划开始渐进抗阻训练 |
| gluten_or_wheat_intolerance | 乳糜泻、麸质或小麦不耐受（含组胺不耐受） |
| pulmonary_hypertension | 肺动脉高压或肺源性心脏病 |
| pleural_or_pericardial_effusion | 目前有胸腔积液、心包积液或腹水 |
| peripheral_neuropathy | 周围神经病变（含糖尿病足部感觉减退） |
| autonomic_neuropathy | 心脏自主神经病变（静息心率快、体位性低血压等） |
| vertebral_fracture | 骨质疏松性椎体骨折，或多次低能量骨折 |

## 四、用药与计划中的医疗操作（`--medication`，可重复；全部没有时用 `--no-medications`）

| 取值 | 定义与常见药名 |
| --- | --- |
| insulin | 任何胰岛素 |
| sulfonylurea | 磺脲类或格列奈类促泌剂：格列美脲、格列齐特、格列吡嗪、瑞格列奈 |
| sglt2_inhibitor | SGLT2 抑制剂：达格列净、恩格列净、卡格列净 |
| metformin | 二甲双胍 |
| glp1_agonist | GLP-1 受体激动剂：司美格鲁肽、利拉鲁肽、度拉糖肽、替尔泊肽 |
| anticoagulant | 抗凝药：华法林、利伐沙班、阿哌沙班、达比加群、肝素 |
| antiplatelet | 抗血小板药：阿司匹林、氯吡格雷、替格瑞洛 |
| immunosuppressant | 免疫抑制剂：他克莫司、环孢素、吗替麦考酚酯、硫唑嘌呤、甲氨蝶呤等 |
| calcineurin_inhibitor | 钙调磷酸酶抑制剂：环孢素、他克莫司 |
| glucocorticoid | 全身用糖皮质激素：泼尼松、甲泼尼龙、地塞米松 |
| strong_cyp3a4_inhibitor | 强效 CYP3A4 抑制剂（说明书列举）：酮康唑、伏立康唑、伊曲康唑、红霉素、泰利霉素、克拉霉素、利托那韦 |
| cyp3a4_inhibitor | CYP3A4 抑制剂，强度不清楚（引擎把"是否强效"按未知处理） |
| moderate_cyp3a4_inhibitor | 中效或弱效 CYP3A4 抑制剂：地尔硫䓬、维拉帕米、氟康唑、尼卡地平、西咪替丁、大量西柚汁 |
| strong_cyp3a4_inducer | 强效 CYP3A4 诱导剂：利福平、利福布汀、卡马西平、苯妥英、苯巴比妥 |
| cyp3a4_inducer | CYP3A4 诱导剂，强度不清楚（引擎把"是否强效"按未知处理） |
| moderate_cyp3a4_inducer | 中效或弱效 CYP3A4 诱导剂：圣约翰草、利福喷丁等 |
| qt_prolonging_drug | 延长 QT 间期的药：胺碘酮、索他洛尔、美沙酮、部分抗精神病药和大环内酯类 |
| acid_reducer | 抑酸药：质子泵抑制剂（奥美拉唑等）、H2 受体拮抗剂 |
| statin | 他汀类（未说哪一种） |
| cyp3a4_metabolised_statin | 阿托伐他汀、辛伐他汀、洛伐他汀（与维生素 D 共用代谢酶，NIH ODS 点名的三种） |
| other_statin | 其他他汀：瑞舒伐他汀、普伐他汀、匹伐他汀、氟伐他汀 |
| antihypertensive | 任何降压药 |
| diuretic | 任何利尿剂（袢利尿剂、噻嗪类、保钾利尿剂） |
| thiazide | 噻嗪类利尿剂：氢氯噻嗪、吲达帕胺、氯噻酮 |
| digoxin | 地高辛 |
| lithium | 锂盐 |
| cyp3a4_substrate | 主要经 CYP3A4 代谢、治疗窗窄的药：环孢素、他克莫司、某些他汀、钙通道阻滞剂、部分抗肿瘤药 |
| orlistat | 奥利司他 |
| carbonic_anhydrase_inhibitor | 碳酸酐酶抑制剂：乙酰唑胺、托吡酯、唑尼沙胺 |
| chemotherapy | 正在接受化疗或靶向抗肿瘤治疗 |
| live_vaccine_planned | 计划接种减毒活疫苗：黄热病、麻腮风、水痘、带状疱疹活疫苗等 |
| iodinated_contrast_planned | 计划做使用碘造影剂的检查（增强 CT、血管造影） |

## 四之二、生存模型 v2 另用的病史与用药词（`assess`/`estimate-age` 的 `--condition`、`--medication`）

这些词供生存模型 v2 使用，也可传给 `advise`。**注意读法**：只要传了任何一项病史，模型就把它覆盖的其余病史当作"没有"（结果的 `background_used` 会写明）。所以要么把用户提到的病史全部传入，要么一项都不传（模型按人群平均处理），不要只传一部分。

| 取值 | 含义 |
|---|---|
| diabetes | 糖尿病（1 型或 2 型，任何时间确诊） |
| myocardial_infarction | 心肌梗死（心梗），任何时间 |
| angina | 心绞痛，任何时间确诊 |
| stroke | 脑卒中（中风），任何时间 |
| cancer_history | 恶性肿瘤病史（不含非黑色素瘤皮肤癌），任何时间 |
| copd | 慢性阻塞性肺疾病 |
| emphysema | 肺气肿 |
| chronic_bronchitis | 慢性支气管炎 |
| hypertension | 高血压（确诊，无论是否控制） |

| 取值 | 含义 |
|---|---|
| oral_antidiabetic | 口服降糖药（不限种类） |
| dpp4_inhibitor | DPP-4 抑制剂（如西格列汀） |
| ace_inhibitor | 血管紧张素转换酶抑制剂（如依那普利） |
| arb | 血管紧张素受体拮抗剂（如缬沙坦） |
| beta_blocker | β 受体阻滞剂（如美托洛尔） |
| calcium_channel_blocker | 钙通道阻滞剂（如氨氯地平） |
| loop_diuretic | 袢利尿剂（如呋塞米） |
| antianginal | 抗心绞痛药 |
| nitrate | 硝酸酯类（如硝酸甘油） |
| inhaled_respiratory | 吸入用呼吸系统药物（不限种类） |
| bronchodilator | 支气管扩张剂 |
| inhaled_corticosteroid | 吸入糖皮质激素 |
| opioid | 阿片类镇痛药 |
| antidepressant | 抗抑郁药 |
| antineoplastic | 抗肿瘤药 |
| endocrine_cancer_therapy | 肿瘤内分泌治疗（如他莫昔芬、芳香化酶抑制剂） |
| corticosteroid | 全身用糖皮质激素（口服或注射） |
| thyroid_hormone | 甲状腺激素（如左甲状腺素） |

## 五、引擎返回什么

- `checks`：所有可能适用的注意事项，每条有等级（avoid / caution / monitor）、是否适用（true / unknown / not_checkable）、理由、出处与原文引语。
- `evidence_gaps`："证据未覆盖"的标注（等级 not_studied）：某项试验排除了此类人，或说明书写明此类人群的安全性未确立。它不是禁忌，不会让倾向变成 clinician_first 或 not_advised。**适用的标注会让每条获益证据都不再推到此人身上，除非那条获益证据用原文写明它的纳入人群确实包括这类人（`represents`）**，因此任何"证据未覆盖"成立时都不会给出"可以考虑"（2026-11-30 第三轮；此前 `limits: []` 的标注不点名任何获益证据，导致过度放宽）。`limits` 仍写明标注已知针对的获益证据：单项试验正是某篇荟萃分析的纳入试验时，点名那篇荟萃分析。
- `evidence_coverage_unknown`：因缺事实而无法判定是否适用的"证据未覆盖"标注；它会影响倾向时（点名的获益证据本来还可能覆盖此人），所需事实进入 `missing_facts`。
- `benefit_coverage`：每条随机试验获益证据是否覆盖此人（covered / not_covered / unknown）及原因。获益证据写明纳入人群：`population_condition`（某类患者）与 `population_when`（如 CALERIE 2 的年龄与 BMI 范围、肌酸与高蛋白只限做抗阻训练的人）；只对某一处方剂型成立的获益（如 REDUCE-IT 的处方 EPA 乙酯）标为 `product_specific`，不推到普通产品。获益证据还可写明"人群未代表"清单（`not_represented`：纳入研究里没有这类人，例如间歇性禁食荟萃分析没有 CKD 4–5 期或透析、活动性癌症、近 6 个月内心血管事件、失代偿心衰、妊娠或备孕、肝硬化者；Cochrane ω-3 综述没有出血性疾病患者）与研究过的剂量范围（`dose_studied`，如 ω-3 每日 ≥0.5 g；陈述剂量在范围外时获益不推到此人）。
- `harm_evidence`：人体研究报告的不良结果（如热量限制的骨密度下降、处方 EPA 的房颤增加），倾向说明里会提示需要一并权衡。
- `dose_limits`：没给剂量时，与剂量有关的核对项（剂量超过多少时适用、等级）。
- `missing_facts`：补上后可能改变结论的事实，宿主据此追问。只由 avoid、caution 级核对项和获益覆盖判断产生；monitor 级核对项缺的事实只留在该行（monitor 不改变倾向）。
- `checks[].product_scope_zh`：依据只来自某一剂型（如处方 ω-3 酸乙酯说明书）时写明，不套用到普通补充剂。
- `lean`：按固定规则得出的倾向：not_advised（有 avoid 适用）、clinician_first（有 caution 适用，或是处方药）、needs_facts（还有 avoid/caution 因缺事实无法判定，或获益证据是否覆盖此人因缺事实无法判定）、reasonable_to_consider（都已判定且都不适用，且至少一条人体随机试验获益证据覆盖此人）、insufficient_human_evidence（都已判定且都不适用，但没有覆盖此人的获益证据：`lean_zh` 会区分"没有这样的证据"和"有证据但纳入人群不包括此人"）。monitor 级不改变倾向，只增加监测项目。
- `facts_used.conditions_derived`：由数值推出的病况及其阈值出处；`conditions_possible`：较宽的词意味着可能存在、尚待确认的病况；`classifications`：BMI 按 WHO 与中国标准的并列分类。
- `status: ambiguous`：名称对应多项干预（如 NAD、senolytic、运动、禁食），`candidates` 列出可选项。
- `monitoring`：开始后需要监测的项目及出处。
- `table_rows_not_loaded`：这项干预在规则表中有多少行因未能对照原文核验而没有加载。

## 六、较宽的词怎样读

| 填写的词 | 引擎的读法 |
| --- | --- |
| stroke（卒中、脑梗） | 有 stroke_history；是否 recent_stroke 未知 |
| myocardial_infarction（心梗）/ angina（心绞痛） | 有 coronary_heart_disease；是否近期事件、是否不稳定型心绞痛未知 |
| diabetes（糖尿病，未说类型） | 1 型、2 型都未知 |
| cancer_history | 是否仍在活动期、是否乳腺癌/前列腺癌/激素敏感肿瘤都未知 |
| active_cancer（癌症，未说部位） | 是否乳腺癌、前列腺癌、激素敏感肿瘤未知 |
| breast_cancer / prostate_cancer | 是否激素敏感（乳腺癌）、是否仍在活动期未知 |
| cyp3a4_inhibitor / cyp3a4_inducer（未说强度） | 是否强效未知；填 moderate_ 开头的词表示确定不是强效 |
| copd / emphysema / chronic_bronchitis，吸入用呼吸系统药物 | 有 chronic_lung_disease |
| hypertension | 是否 uncontrolled_hypertension 未知（填上血压数值可以判断数值规则） |
| chronic_kidney_disease（慢性肾病，未说分期） | 是否 ckd_stage_4_5 未知（填 eGFR 即可判断）；"CKD 4期""慢性肾病 5 期""CKD G4""stage 4 CKD"读作 ckd_stage_4_5，"CKD 1–3 期"（含 3a、3b）读作 ckd_stage_1_3，"CKD 5D"读作 on_dialysis |
| cirrhosis | 同时有 liver_disease 与 hepatic_impairment（说明书按 Child-Pugh 分级肝功能受损，Child-Pugh 即肝硬化的分级） |
| liver_disease（肝病，未说哪种） | 是否肝硬化、是否 hepatic_impairment（肝功能受损）未知 |
| fatty_liver（脂肪肝） | 有 liver_disease；是否肝功能受损未知，不会直接当作肝功能受损 |
| statin（他汀，未说哪种） | 是否阿托伐他汀/辛伐他汀/洛伐他汀未知 |
| heart_failure / venous_thromboembolism / arrhythmia | 是否失代偿、是否急性期、是否未控制未知 |
| diuretic | 是袢利尿剂还是噻嗪类未知；thiazide、loop_diuretic 都算 diuretic |
| ace_inhibitor、arb、beta_blocker、calcium_channel_blocker、thiazide | 都算 antihypertensive |
| oral_antidiabetic | 是否磺脲类、SGLT2 抑制剂、二甲双胍未知 |
| dpp4_inhibitor | 有 type_2_diabetes |
| antianginal、nitrate | 有 coronary_heart_disease |
| immunosuppressant、calcineurin_inhibitor | 有 immunosuppressed |
| endocrine_cancer_therapy | 有 hormone_sensitive_cancer |
| corticosteroid | 即 glucocorticoid |
| antidepressant / antineoplastic、chemotherapy | 是否抑郁症 / 是否活动性癌症未知 |

痛风、乳糖不耐受、非甾体抗炎药、正在使用雌激素（含口服避孕药、雌二醇）或睾酮（含其他雄激素）：规则表中没有依赖它们的注意事项，引擎认得这些词但不使用，在 `notes` 中说明，也不会因此把其余病史或用药当作未知。它们不在第四节的取值里，宿主不必为它们追问。

## 六之二、常见叫法

"运动""锻炼""exercise"对应三种训练（hiit、resistance_training、endurance_training），"禁食""断食""fasting"对应间歇性禁食与热量限制：引擎返回 `status: ambiguous` 并列出候选，宿主问清是哪一种再查。"低碳水""低碳"即 ketogenic_low_carb。"跑步""慢跑"即 endurance_training，"vit D""维D"即 vitamin_d，"OMAD""一日一餐"即 intermittent_fasting。地中海饮食、DASH 饮食不在规则表中，返回 `not_in_table`。性别还接受"先生""男的""女的"等说法（全库共用 `aliases.norm_sex`）。

输入上限：干预名称、性别、person 各 200 字符，`panel_text` 20 万字符，病史或用药各 200 条，`measurements` 2000 行；剂量折算后超过每周 7,000,000 mg（每日 1 kg）视为录入错误。超出时报 `bad_input` 并写明原因。`measurements` 必须是对象列表、`panel_text` 必须是文本，`person` 在报告里找不到时报错并列出报告里的人。

## 七、规则表的分级原则与 2026-11-30 修订

- **注意事项的等级只按原文定**：原文写禁忌、Avoid、Do not、not recommended 的为 avoid；写谨慎、需评估、需调整剂量的为 caution；只要求监测的为 monitor；只说明试验排除、说明书写"安全性未确立"、监管机构"未评估"的为 not_studied（证据未覆盖），不作为禁忌，只是不再把试验获益推到此人身上。剂量超过监管机构认定的安全量或可耐受最高摄入量为 caution；剂量超过已发表试验用过的最高剂量为 not_studied。
- **条件不比原文宽**：原文写近期卒中，就不适用于任何卒中史；原文写袢利尿剂，就不适用于任何利尿剂；原文写某类患者（如 KDIGO 针对慢性肾病），规则同时要求该类患者。
- **同一句原文在不同干预下等级一致**（如 NICE NG247 孕期不建议有意减重：热量限制与间歇性禁食都是 avoid）。
- **获益证据**：只有人体随机试验或随机试验的荟萃分析，且终点是临床结局、体重、公认的心血管代谢危险因素（血压、LDL、HbA1c、血糖、甘油三酯）或身体功能与肌力时，才记为 benefit；生物标志物（NAD+、炎症因子、基因表达等）记为 surrogate_only；同类终点结论不一致记为 mixed；队列研究的荟萃分析记为 cohort_meta-analysis，不支撑"可以考虑"。获益只在特定人群中显示时（population_condition），只对该人群计入。
- **2026-11-30 修订**（每条改动的原因写在该行的 `change_zh` 字段）：注意事项由 429 条变为 458 条。118 条只以试验未纳入、说明书"未确立"或监管机构"未评估"为依据的 caution 改为 not_studied（另新增 1 条），原先按这一模式命中的其余规则逐条核对后保留：主依据本来就是说明书或综述的警示、禁忌或剂量安全量；14 条改用指南、说明书或综述的建议原文作为主依据（如间歇性禁食的孕期改用 NICE NG247 并与热量限制一致为 avoid，糖尿病改用 ADA 2026，哺乳期、衰弱、免疫抑制改用间歇性禁食综述的建议）；27 条条件收窄到引语范围（近期卒中、急性期血栓、未控制心律失常、失代偿心衰、袢利尿剂、强效 CYP3A4 调节剂、KDIGO 要点限于慢性肾病等）；13 条按原文重新定级（达沙替尼合用强效 CYP3A4 抑制剂/诱导剂、抑酸药为 avoid 等）；3 条删除（无原文支持或与其他规则重复）；新增 32 条（雷帕霉素中效/弱效 CYP3A4 调节剂按说明书 7.4 节为 caution，EAU 指南的睾酮禁忌，运动的周围/自主神经病变、肥厚型心肌病等）；人体证据重新分级 10 处、新增 3 条随机试验荟萃分析；新增 `thresholds` 一节（8 条由数值推出病况的阈值）；新增 7 个来源。
- **2026-11-30 第二轮修订**（每条改动的原因同样写在 `change_zh`）：注意事项由 458 条变为 468 条，未删除。新增 10 条：热量限制合用胰岛素、磺脲类时按 NICE NG246"复核药物并讨论调整"为 caution；热量限制与间歇性禁食用于未成年人按 NICE NG246 1.16.4（以健康饮食为主，不用过度限制的饮食）为 caution；ESPEN 2022 老年营养指南：65 岁及以上非肥胖者减重饮食为 avoid、肥胖者为 caution、衰弱者为 caution（恢复因收窄到慢性肾病而失去的衰弱提示）；睾酮说明书对原有肾病、肝病者的水肿警示为 caution；CALERIE 2 女性年龄上限 47 岁另立证据未覆盖。修改 6 条：vitamin_d.statin 按原文 might 改为 monitor，且只限阿托伐他汀、辛伐他汀、洛伐他汀；ω-3 合用抗凝、抗血小板按说明书 Monitor 改为 monitor，抗凝一条的主依据改为适用于普通鱼油的 NIH ODS；说明书写 hepatic impairment 的三条（二甲双胍、雷帕霉素、ω-3）由任何肝病收窄为肝功能受损，脂肪肝不再直接带入。全部 120 条证据未覆盖写明 `limits`（36 条点名具体获益证据或说明书全部，其余只是单项试验的排除标准，不否掉别的获益）；8 条获益证据写明纳入人群或剂型（CALERIE 2 年龄与 BMI、间歇性禁食荟萃分析限成人且 BMI ≥18.5、高蛋白与肌酸限做抗阻训练、两篇血压荟萃分析与 Cochrane ω-3 限成人、REDUCE-IT 限处方 EPA 乙酯）。thresholds 由 8 条变为 10 条（铁蛋白按 WHO 年龄段、60 岁及以上女性不追问妊娠），高钙血症按白蛋白校正；新增 classifications 一节（BMI 的 WHO 与中国标准并列，7 条）；新增 5 个来源。中国 BMI 标准 WS/T 428—2013 原文 PDF 为扫描件，无法逐字核对，改用中国疾控中心周报对该标准界值的原文转述。
- **2026-11-30 第三轮修订**（每条改动的原因写在 `change_zh`，引语均经 `intervention_sources.py check --stamp` 核对）：注意事项由 468 条变为 495 条（新增 28 条，删除 1 条），获益证据修改 2 条，thresholds 新增 1 条，新增 1 个来源（CALERIE 2 安全性报告）。
  - **证据未覆盖不再放宽**：引擎改为任何适用的 not_studied 标注都不再把获益推到此人身上（除非获益行用原文写明纳入了这类人）；间歇性禁食 9 条依据 ADF、TREATY、TREAT 三项试验排除标准的标注，三项试验都是网络荟萃分析的纳入试验，`limits` 改为点名 intermittent_fasting.e1（also 中引用荟萃分析参考文献与试验登记的结果文献）。间歇性禁食荟萃分析新增"人群未代表"清单：CKD 4–5 期或透析、活动性癌症、近 6 个月内心血管事件、失代偿心衰、妊娠或备孕、肝硬化。
  - **原文已有的风险拆成独立规则**：间歇性禁食综述指出慢性肾病、冠心病、心衰、房颤、既往卒中、癌症、慢阻肺、静脉血栓栓塞可能增加禁食不良事件且"caution is the key"，8 条独立的 caution 不再依附 2 型糖尿病，只给 eGFR <30 时另有一条按 ckd_stage_4_5 触发；低血糖史独立成条。eGFR 一条改为病况 ckd_stage_4_5（eGFR <30 由阈值推出），删除与 recent_cardiac_event 重复的月数规则。
  - **ESPEN 老年营养指南同步**：65 岁及以上非肥胖者 avoid、肥胖者 caution、衰弱 caution、老年肌肉丢失与肌少症 caution，同一原文在热量限制、间歇性禁食、生酮/低碳水下等级一致；生酮不一定限能量，肌肉丢失两条改用 ESPEN 关于饮食限制与去脂体重丢失的原文。间歇性禁食综述 "adults of advanced age… should be dissuaded" 编码为 caution（原文未给年龄，取 ESPEN 定义的 65 岁）。
  - **其他补充**：热量限制、间歇性禁食合用 SGLT2 抑制剂按说明书"热量摄入减少是酮症酸中毒诱因"为 caution；热量限制合并活动性感染加发热、近期心脏事件、活动性癌症按 CALERIE 2 安全方案为 caution，低血糖史为 caution；睾酮在 PSA >4 ng/mL 时按说明书"开始前评估前列腺癌"为 caution；ω-3 Cochrane 综述一条标出剂型与剂量范围（每日 ≥0.5 g）并把出血性疾病列入人群未代表，出血性疾病另加 monitor；ω-3 肝功能与房颤两条标出依据是处方剂型（`product_scope_zh`）。
- **维生素 D 孕期两个来源的冲突**：麦角钙化醇处方说明书写孕期每日超过 400 单位"安全性未确立"，NIH ODS 列出的孕期可耐受最高摄入量为每日 4000 IU。说明书是旧处方制剂的措辞，表达的是未经研究而非已知危害，因此 400–4000 IU 记为证据未覆盖（not_studied），超过 4000 IU 才是 caution。

