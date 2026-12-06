# 论文与实现核查

**论文**：Beeche 等，*Aortic Geometric Atlas: Centile-Based Reference Charts and Pathological Signatures Across the Adult Lifespan*，medRxiv，2026；DOI `10.64898/2026.06.25.26356450`。v1 页面发布日期为 2026-07-08，DOI 中的日期不是发表日期。预印本，未经同行评审。

**研究设计**：人体回顾性多机构影像队列；参考图谱基于年龄与几何表型的群体关联，另有重复检查稳定性分析、现患疾病分类的外部验证，以及发现／复制分割的事件随访分析。不是随机干预试验。`evidence=cohort` 对应疾病随访主结论；参考图谱本身不能代表个人随年龄的因果变化。

**物种**：人（原文 participants / adults；human）。没有动物或细胞实验。

**样本组**（正文 Results、Methods，DC2 S1/S3/S9）：

- 初始分析合计 63,920 人、147,167 检查、393,948 CT volumes：PMBB 42,621 人、121,482 检查、343,777 volumes；CT-RATE 21,299 人、25,685 检查、50,171 volumes。
- CT-RATE 原始发布集为 21,304 人、25,692 检查、50,188 volumes；质控后才成为以上分析组，不能混用。
- 成功提取 AGP：62,366 人、140,319 检查；其中 PMBB 41,106 人／114,682 检查，CT-RATE 21,260 人／25,637 检查。未完成提取多因视野不完整。
- 无已记录主动脉疾病的参考组：35,648 人、59,588 检查；PMBB 20,703 人／42,344 检查，CT-RATE 14,945 人／17,244 检查。S3 参考组年龄均为 18–99 岁。PMBB 同时按历史诊断排除，CT-RATE 仅按影像报告排除。
- 参考曲线以按年龄／性别分层的 50:50 发现／复制分割评估稳定性；另对 cohort 与 scanner×cohort 随机效应比较。不是另一个独立人口参考样本。
- 现患病表型组：粥样硬化 19,180 人、动脉瘤 2,263 人、夹层 274 人、缩窄 44 人（Fig. 4 正文）。这些是分别的疾病组，不能相加当作互斥总人数。
- 疾病分类 S9：训练／内部交叉验证 PMBB 为 40,343 人、111,793 检查；外部 CT-RATE 为 20,838 人、25,090 检查。动脉瘤阳性人数为 1,654／609，粥样硬化为 13,649／5,531，夹层为 270／4，前后分别是 PMBB／CT-RATE。
- 事件随访和疾病特征模型来自 PMBB，按疾病排除已患病者后作分层 50:50 分割，故每个 phecode 的参与者和事件数不同，见 S10/S12 对应列；不能把 62,366 当作每种风险模型样本量。S12 列出 144 个循环系统疾病，143 个产生 AGP signature。

**利益冲突**：已核对正文 Disclosure。J.A. Chirinos 披露 NIH 资助；近期为 Bayer、Fukuda-Denshi、Bristol-Myers Squibb、Biohaven Pharmaceuticals、Johnson & Johnson、Edwards Life Sciences、Merck、NGM Biopharmaceuticals、S2N Health、Health Advances、Emory University、University of Delaware 提供咨询；机构收到 NIH、Fukuda-Denshi、Bristol-Myers Squibb、Microsoft、Abbott 研究资助；为宾夕法尼亚大学有关无机硝酸盐／亚硝酸盐治疗 HFpEF 和 HFpEF 生物标志物的专利发明人；收到 AHA、ACC、Elsevier、Wiley 编辑报酬及多所机构学术工作报酬；有 Atcor Medical、Fukuda-Denshi、Unex、Uscom、NDD Medical Technologies、Microsoft、MicroVision Medical 的设备借用。不能写为“无利益冲突”。其他作者资助见 Funding；原文没有在此给出全部作者统一的“无冲突”声明。

| 论文声称什么 | 补充材料实际有什么 | 公开代码实际算什么 | 同名／相关但非同一方法 |
| --- | --- | --- | --- |
| 用人体影像建立性别分层连续年龄参考图谱 | S6 有各百分位曲线的极值、年龄、bootstrap CI；S14 定义与单位 | aging_charts 发布完整分布参数与九个表列百分位，并有 CDF／逆 CDF 和插值 | 其他主动脉“年龄”方程不能代替 AAC 百分位 |
| 分段直径、长度具有不同年龄轨迹 | S6 的指定年龄值可与公开 CSV 对上 | 本技能仅使用十项一阶尺寸；不是全部 38 项 | AGT v2 的截面直径与预印本 v1 的距离变换平均直径不同 |
| 几何特征与现患主动脉疾病相关 | S8 是各疾病组的百分位分布汇总，S9 是分类性能和样本数 | 本技能不作分类 | 队列 median centile 不是个人患病概率 |
| 非直径几何信息具有预后价值 | S10/S11 有逐表型关联 HR、CI、P、C-index；不是个人可直接使用的完整疾病模型 | 本技能不从 HR 构建风险分数 | 单变量或调整后 HR 不等于完整多变量预测模型 |
| AGP signatures 可区分未来事件风险 | S12 有 model_terms 和评估指标；没有可直接运行个人模型所需的完整系数、训练均值／SD、基线生存率组合 | 当前克隆仓库提供几何提取和参考图谱，未发现疾病 signature 的完整成品预测对象 | riskRegression、PheCodeX 是分析工具／分类编码，不是这篇论文的拟合模型 |
| 对重测和敏感性分析有补充结果 | DC1 内容未能读到；S4/S5/S7 可读取 | 不宣称复现未读的 DC1 分析 | 附件打不开不等于该附件没公布任何参数 |

正文对 torsion 存在表述差异：Results/Fig. 2 描述其年龄曲线，而 Methods 写其因重测稳定性差而排除下游 centile 分析；公开 CSV 仍含 torsion。这里不实现扭率，因此不替作者解决该不一致。
正文将升主动脉最大中位直径粗述为“by age 83”，S6 的男女精确极值年龄不同；实现使用作者 CSV 的年龄函数，不把文字中的近似极值年龄硬编码成统一切点。

## 补充材料读取结果

发布者附件地址及状态均在 `skill.json.paper.supplements` 与 `contract.md`。
DC2 经 Jina 从发布者文件转为文本，S1–S15 均有内容；DC3 是团队贡献名单。
DC1 返回访问限制、空文档或转换错误；Europe PMC ZIP 仅收录 DC3，因此未能核对 DC1。
下面列出实际读到的 DC2 表头，便于复核哪些信息足够计算，哪些仅能描述研究性能。

### S1

Characteristic | PMBB | CT_RATE | Combined

### S2

Cohort | Penn Medicine Biobank (PMBB) | CT-RATE
Metric | Canon | GE | Hitachi | Philips | Siemens | Toshiba |  | Philips | PNMS | Siemens

### S3

Characteristic | PMBB | CT_RATE | Combined

### S4

phenotype | category | sex | centile_R | centile_R2 | centile_MAD | centile_RMSE | rate_R | rate_R2 | rate_MAD | rate_RMSE

### S5

phenotype | category | sex | centile_R | centile_R2 | centile_MAD | centile_RMSE | rate_R | rate_R2 | rate_MAD | rate_RMSE

### S6

phenotype | category | sex | curve_type | centile | statistic | value | age_at_value | ci_lo | ci_hi | age_ci_lo | age_ci_hi

### S7

phenotype | category | group | n_pairs | median_abs_diff | iqr_lo | iqr_hi | pct_gt_005 | pct_gt_010 | pearson_r

### S8

phenotype | category | disease | sex | mean_centile | median_centile | sd_centile | iqr_lo | iqr_hi | pct_below_5th | pct_below_10th | pct_above_90th | pct_above_95th | cohens_d | wilcox_p

### S9

disease | n_PMBB_accessions | n_PMBB_positive_accessions | n_PMBB_subjects | n_PMBB_positive_subjects | PMBB_cv_auc | PMBB_cv_auc_ci_lo | PMBB_cv_auc_ci_hi | PMBB_cv_brier | PMBB_cv_brier_ci_lo | PMBB_cv_brier_ci_hi | n_ct_rate_accessions | n_positive_ct_rate_accessions | n_ct_rate_subjects | n_positive_ct_rate_subjects | ct_rate_auc | ct_rate_auc_ci_lo | ct_rate_auc_ci_hi | ct_rate_brier | ct_rate_brier_ci_lo | ct_rate_brier_ci_hi | n_agps_in_model

### S10

phecode | description | group | phenotype | pheno_category | n_people_disc | n_events_disc | n_people_rep | n_events_rep | hr_disc | ci_low_disc | ci_high_disc | p_disc | hr_rep | ci_low_rep | ci_high_rep | p_rep

### S11

phecode | description | group | phenotype | pheno_category | n_people_disc | n_events_disc | n_people_rep | n_events_rep | cidx_baseline_disc | cidx_baseline_rep | hr_disc_orig | ci_low_disc_orig | ci_high_disc_orig | p_disc_orig | cidx_full_disc_orig | delta_cidx_disc_orig | hr_rep_orig | ci_low_rep_orig | ci_high_rep_orig | p_rep_orig | cidx_full_rep_orig | delta_cidx_rep_orig | p_geomean_orig | mean_delta_cidx_orig

### S12

phecode | description | group | n_participants | n_events | prevalence_pct | model | n_events_val | cidx_train | cidx_val | cidx_val_lo | cidx_val_hi | auc_1yr | auc_1yr_lo | auc_1yr_hi | auc_3yr | auc_3yr_lo | auc_3yr_hi | auc_5yr | auc_5yr_lo | auc_5yr_hi | brier_1yr | brier_1yr_lo | brier_1yr_hi | brier_3yr | brier_3yr_lo | brier_3yr_hi | brier_5yr | brier_5yr_lo | brier_5yr_hi | hr_enrichment | logrank_p | model_terms | delta_auc_sig_vs_base_1yr | p_auc_sig_vs_base_1yr | delta_auc_sig_vs_base_3yr | p_auc_sig_vs_base_3yr | delta_auc_sig_vs_base_5yr | p_auc_sig_vs_base_5yr | delta_auc_sig_vs_cal_1yr | p_auc_sig_vs_cal_1yr | delta_auc_sig_vs_cal_3yr | p_auc_sig_vs_cal_3yr | delta_auc_sig_vs_cal_5yr | p_auc_sig_vs_cal_5yr

### S13

icd_prefix | category | description

### S14

Phenotype | Unit | Eq. | Description

### S15

Structure | Label ID | Pipeline Use
