---
name: phenoage-eight-component
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Computes the eight-component PhenoAge refit without CRP from eight routine blood
  measurements and chronological age, using Simhal et al. medRxiv 2026 Supplementary Table S2. Use for
  requests about the eight-test PhenoAge method, no-CRP refitted phenotypic age, or interpretation of
  this blood clock in cancer. Reports a Chinese personal readout and optional user-specified target
  scenarios, with explicit limits on disease-burden and aging interpretation.
---

# 八项版表型年龄

使用 Simhal 等，medRxiv 2026，doi:10.64898/2026.10.15.26365671 的补表 S2(a) 八项重拟合参数。预印本，未经同行评审。

```bash
python3 scripts/personal_report.py --biomarkers blood.csv --age 60 --out out
```

`blood.csv` 表头为 `marker,value,unit`。需要同一次采血的白蛋白、肌酐、葡萄糖、淋巴细胞百分比、MCV、RDW-CV、碱性磷酸酶及白细胞计数，另需采血时实足年龄。接受中英文报告名称，单位和范围见 `skill.json`。RDW-SD 不能代替 RDW-CV，淋巴细胞绝对计数不能代替百分比。

八项版在 NHANES III 中删除 CRP 后重新拟合；不能拿原始九项公式简单删掉 CRP 冒充本方法。若用户要原始九项版，使用 `accelerated-biological-aging-risk`。不得补零、用均值填缺项，或混用两种模型的参数。

可选 `--targets targets.csv`，格式与化验表相同，只写用户已有的八项血检目标。脚本输出每项敏感度、每个目标单独代入和全部代入的变化。不得根据权重推荐目标值，也不得将模型变化解释为因果效果。`--sex` 可接收上下文但不进入公式；年龄不能作为目标。

技能已冻结所需参数；不要向用户索要论文 PDF、补表、NHANES 或作者代码。运行不联网。缺项、单位错误、超范围或非法目标时退出 3 并生成 `out/problems.json`，向用户说明需补充或更正哪些测量。

输出 `out/report.md`、`out/result.json` 和 `out/levers.json`。报告开头保留论文卡片和预印本状态。没有论文印出的个人算例，数值实现仍在验证；范围是输入错误筛查范围，不是健康目标区间。研究对象是未经术前系统治疗、接受原发肿瘤切除的人群，不外推个人生存率、复发风险或分期。

每份报告必须原样保留：

边界: 预印本，未经同行评审；八项版表型年龄是血液指标的模型读数，在癌症中可能反映疾病负担，不能据此认定真实生物年龄、衰老速度、肿瘤分期或个人预后，也不能据此开始或停止任何药物。

参数出处、转换步骤和验证缺口见 `references/contract.md`；全文与补充材料核查见 `references/claims.md`。
