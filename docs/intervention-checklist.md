# 干预建议：宿主填写的事实清单

`longevity advise` 把规则表 `data/interventions.json` 中的每条注意事项与这个人的事实逐条核对。引擎不读自然语言、不做关键词判断：用户说的话（任何语言、任何说法）由宿主读懂后，按本清单填成结构化事实。填写规则：

1. **只填用户说过或资料里写明的事实。** 没提到的不填；引擎会把依赖它的注意事项标为 `unknown`，并在 `missing_facts` 里列出，宿主据此追问。
2. **否定句照样是事实。** "已排除缺铁""没有慢性病""不吃药"表示相应项不存在：疾病和用药填空列表（`--no-conditions`、`--no-medications`），是非项填 `no`。只有用户明确表示"没有其他疾病/用药"时才填空列表；只说"没有糖尿病"时，应把已知的其他疾病列出，不能据此推断没有其他疾病。
3. **数值带单位填写。** 数值可以按本清单的单位直接填，也可以连同报告上的单位一起交给引擎换算（`--fact ferritin=120 ng/mL`）。引擎只换算下表列出的单位，其他单位不使用该数值并在 `notes` 中说明，不会猜测。
4. **剂量只填用户自己说的。** 用"数值 + 单位 + 频次"填写，引擎换算为每周毫克数后与说明书或已发表人体试验的范围比较。引擎从不建议剂量。
5. **诊断名称按定义归类。** 用户的说法（"肾不好""血糖高""心梗放过支架"）由宿主对照下面的定义判断归入哪一项；拿不准时不填，并向用户确认。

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
| weight_kg | 体重 | kg | lb、斤、g | `--fact "weight_kg=101 lb"` |
| egfr | 估算肾小球滤过率 | mL/min/1.73m2 | mL/min | `--fact egfr=24` |
| serum_creatinine | 血清肌酐 | mg/dL | µmol/L | `--fact "serum_creatinine=230 µmol/L"` |
| hba1c | 糖化血红蛋白 | % | — | `--fact hba1c=7.4` |
| fasting_glucose | 空腹血糖 | mmol/L | mg/dL | `--fact fasting_glucose=5.0` |
| ldl | 低密度脂蛋白胆固醇 | mmol/L | mg/dL | `--fact "ldl=130 mg/dL"` |
| systolic_bp / diastolic_bp | 静息收缩压 / 舒张压（多次测量的典型值） | mmHg | — | `--fact systolic_bp=186 --fact diastolic_bp=112` |
| alt | 丙氨酸氨基转移酶 | U/L | IU/L | `--fact alt=85` |
| platelets | 血小板计数 | 10^9/L | 10^3/µL | `--fact platelets=62` |
| vitamin_d_25oh | 血清 25-羟维生素 D | nmol/L | ng/mL | `--fact "vitamin_d_25oh=30 ng/mL"` |
| calcium | 血清总钙 | mmol/L | mg/dL | `--fact "calcium=11.7 mg/dL"` |
| ferritin | 血清铁蛋白 | ug/L（= ng/mL） | ng/mL、µg/L、pmol/L | `--fact "ferritin=120 ng/mL"` |
| transferrin_saturation | 转铁蛋白饱和度 | % | — | `--fact transferrin_saturation=9` |
| hemoglobin | 血红蛋白 | g/L | g/dL、mmol/L | `--fact "hemoglobin=10.2 g/dL"` |
| hematocrit | 红细胞比容 | % | L/L | `--fact "hematocrit=0.53 L/L"` |
| psa | 前列腺特异性抗原 | ng/mL | µg/L | `--fact psa=5.6` |
| ejection_fraction | 左室射血分数（心超） | % | — | `--fact ejection_fraction=30` |
| months_since_cardiac_event | 距最近一次心肌梗死、急性冠脉综合征、冠脉介入或心脏手术的月数 | months | — | `--fact months_since_cardiac_event=2` |
| unintentional_weight_loss_pct | 过去 6–12 个月非刻意的体重下降占原体重的百分比 | % | — | `--fact unintentional_weight_loss_pct=9` |
| weekly_dose_mg | 用户计划或正在服用的剂量，折算为每周毫克数（一般用下面的剂量参数，由引擎换算） | mg/week | — | `--fact weekly_dose_mg=5` |

剂量参数：`--dose-value 数值 --dose-unit mg|g|mcg|IU --dose-per day|week|month [--dose-times 每期次数]`，或 `--dose-every-days N`（每 N 天一次）。IU 只对规则表写明换算系数的干预可用（维生素 D：40 IU = 1 µg）。JSON/MCP 中写作 `"dose": {"value": 5, "unit": "mg", "per": "week"}`。

## 三、疾病与状态（`--condition`，可重复；全部没有时用 `--no-conditions`）

| 取值 | 定义（满足即填） |
| --- | --- |
| type_1_diabetes | 1 型糖尿病（含成人隐匿性自身免疫糖尿病） |
| type_2_diabetes | 2 型糖尿病（已诊断；"血糖偏高""糖耐量受损"不算） |
| eating_disorder | 现患或既往的进食障碍：神经性厌食、贪食、暴食障碍等 |
| underweight | 体重过低：成人 BMI < 18.5，或医生判定体重过低 |
| frailty | 医生评估的衰弱（如步速慢、握力低、乏力、非刻意消瘦等多项并存） |
| sarcopenia | 肌少症（医生诊断，或肌量与肌力均低） |
| osteoporosis | 骨质疏松（骨密度 T 值 ≤ −2.5 或脆性骨折） |
| chronic_kidney_disease | 慢性肾病（任何分期；同时尽量填 egfr） |
| liver_disease | 慢性肝病：肝硬化、慢性肝炎、肝功能受损 |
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
| arrhythmia | 心律失常，包括心房颤动、扑动、室性心律失常 |
| severe_aortic_stenosis | 重度主动脉瓣狭窄 |
| hypertrophic_cardiomyopathy | 肥厚型心肌病 |
| stroke_history | 既往脑卒中或短暂性脑缺血发作 |
| venous_thromboembolism | 既往深静脉血栓或肺栓塞，或已知易栓症 |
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
| untreated_sleep_apnoea | 未治疗的（中重度）阻塞性睡眠呼吸暂停 |
| erythrocytosis | 红细胞增多症（同时尽量填 hematocrit） |
| lower_urinary_tract_symptoms | 严重下尿路症状（排尿困难、尿频尿急明显） |
| undiagnosed_vaginal_bleeding | 原因未明的异常阴道出血（含绝经后出血） |
| gout / gallstones / kidney_stones | 痛风 / 胆囊或胆管结石 / 肾或尿路结石（现患或既往） |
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
| lactose_intolerance | 乳糖不耐受 |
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
| nsaid | 长期使用的非甾体抗炎药 |
| immunosuppressant | 免疫抑制剂：他克莫司、环孢素、吗替麦考酚酯、硫唑嘌呤、甲氨蝶呤等 |
| calcineurin_inhibitor | 钙调磷酸酶抑制剂：环孢素、他克莫司 |
| glucocorticoid | 全身用糖皮质激素：泼尼松、甲泼尼龙、地塞米松 |
| cyp3a4_inhibitor | 强或中效 CYP3A4 抑制剂：克拉霉素、红霉素、酮康唑、伊曲康唑、伏立康唑、利托那韦、地尔硫䓬、维拉帕米、大量西柚汁 |
| cyp3a4_inducer | CYP3A4 诱导剂：利福平、卡马西平、苯妥英、苯巴比妥、圣约翰草 |
| qt_prolonging_drug | 延长 QT 间期的药：胺碘酮、索他洛尔、美沙酮、部分抗精神病药和大环内酯类 |
| acid_reducer | 抑酸药：质子泵抑制剂（奥美拉唑等）、H2 受体拮抗剂 |
| statin | 他汀类 |
| antihypertensive | 任何降压药 |
| diuretic | 任何利尿剂（袢利尿剂、噻嗪类、保钾利尿剂） |
| thiazide | 噻嗪类利尿剂：氢氯噻嗪、吲达帕胺、氯噻酮 |
| digoxin | 地高辛 |
| lithium | 锂盐 |
| cyp3a4_substrate | 主要经 CYP3A4 代谢、治疗窗窄的药：环孢素、他克莫司、某些他汀、钙通道阻滞剂、部分抗肿瘤药 |
| orlistat | 奥利司他 |
| carbonic_anhydrase_inhibitor | 碳酸酐酶抑制剂：乙酰唑胺、托吡酯、唑尼沙胺 |
| estrogen | 雌激素（含口服避孕药与绝经激素治疗） |
| testosterone | 睾酮或其他雄激素 |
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
- `missing_facts`：补上后可能改变结论的事实，宿主据此追问。
- `lean`：按固定规则得出的倾向；monitor 级不改变倾向，只增加监测项目。
- `monitoring`：开始后需要监测的项目及出处。
- `table_rows_not_loaded`：这项干预在规则表中有多少行因未能对照原文核验而没有加载。
