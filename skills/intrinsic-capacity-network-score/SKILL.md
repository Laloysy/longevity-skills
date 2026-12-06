---
name: intrinsic-capacity-network-score
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Calculates unweighted intrinsic capacity and an approximate network-weighted score from
  completed SPPB, CPS, MDS-DRS, MNA-SF and MDS-HC vision/hearing assessments. Use when a person asks
  to calculate 内在能力 or compare geriatric assessment scores and target values. Reports domain scores
  and score changes in Chinese.
---

# 内在能力与网络加权评分

把一个人的六项已完成评估分数换算为内在能力。依据 Cacciatore 等，GeroScience 2026，DOI: 10.1007/s11357-026-02370-0。

用户命令：**“用我的体能、认知、营养、心理、视力和听力评估，算内在能力；如果给了目标分数，也比较变化。”**

## 输入与执行

只向用户要自己的测量，不要索取论文PDF、补充表、队列数据或代码。所需规则已经冻结在 `scripts/presets.py`，来源及精度限制见 `references/contract.md`。

准备 `marker,value,unit` 三列CSV，单位 `1` 表示量表分数：

| marker | 原始量表范围 | 注意 |
|---|---|---|
| sppb_score | 0–12 | SPPB总分，不是步速或完成时间 |
| cps_score | 0–6 | CPS总分，不用MMSE或MoCA替代 |
| mds_drs_score | 0–14 | MDS-DRS总分，不用PHQ-9或GDS替代 |
| mna_sf_score | 0–14 | MNA-SF总分，不是完整版MNA或BMI |
| vision_score | 0–4 | MDS-HC D1等级，不是视力表读数 |
| hearing_score | 0–3 | MDS-HC C1等级，不是听阈分贝 |

六项均须为整数；不知道的项目保持缺失，不补0。不要根据自由描述自行拼出CPS、MDS-DRS、MNA-SF或SPPB总分。专业评估报告中的中英文别名见 `skill.json`。

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 85 --sex female --out out
```

年龄和性别可省略，不进入评分公式；年龄用于提示研究适用性。给了目标时加 `--targets targets.csv`，同样使用三列CSV，可仅填写需要比较的项目，其他项目保留当前值。只比较用户提供的目标，不自动设定目标。

成功输出 `out/report.md`、`out/result.json`、`out/levers.json`。目标文件缺少未指定项目是允许的；当前测量缺项或任一文件有错单位、超范围、非整数、冲突值时退出3，并输出带论文卡片和边界的报告及 `out/problems.json`，不输出评分。纠正或补齐项目后再运行。

## 解释结果

- 报告先放论文卡片，再给个人结果。分数越高代表能力越好，不是死亡概率。
- 未加权IC：听力与视力先取均值，再与另外四个领域共同平均。
- 网络加权IC：六项分别使用表S2印出的权重，合计0.999，故直接点积的理论上限为99.9。必须标为近似值，不自行重新归一化，不声称恢复了作者的未舍入实现。
- 该研究是意大利社区居住、80岁及以上人群的观察性研究，无独立外部验证队列。其他年龄及情境不能表述为已验证适用。
- 仍在验证：没有完整个人输入—总分印出示例。端点和权重核对不等于已复现个人示例。
- 不提供未印出的风险分层、百分位、绝对死亡风险、剩余寿命或因果干预效益；不要把表3/S4的人群危险比套在个人目标变化上。

每份报告保留原句：

**边界: 这是社区高龄人群观察性研究的能力评分，不能计算个人死亡概率、剩余寿命或干预收益，不能用于诊断，也不能据此开始、停用或调整药物。**

目标比较只表示同一公式下的分数变化，不表示能否实现目标或实现后的治疗效果。敏感度以每增加一个原量表分数造成的总分变化表示；反向量表为负值。
