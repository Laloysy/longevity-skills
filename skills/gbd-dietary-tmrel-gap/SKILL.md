---
name: gbd-dietary-tmrel-gap
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Compares an adult's recorded dietary intake and 24-hour urinary sodium with the GBD
  2021 dietary theoretical minimum risk exposure ranges. Use for questions about the gap between
  personal records and these published ranges, including sex-specific milk and calcium values. Reports
  endpoint differences and user-supplied scenarios, preserving the conflicting female calcium ranges.
---

# GBD 2021饮食参考范围差值

适用于25岁及以上成人。读取个人日均摄入量及完整24小时尿钠，按附录1饮食表1、表8计算与两端点的差值。女性钙还并列报告表S9结果，保留原表不一致。

```bash
python3 scripts/personal_report.py --measurements intake.csv --age 50 --sex female --out out
```

`intake.csv` 表头为 `marker,value,unit`。至少提供一项；可以只提供本人确实有记录的项目。未提供项目不计算、不补零。名称、别名、单位和输入范围以 `skill.json` 为准。食品输入为日均质量；供能比输入为总能量百分比。尿钠必须为完整24小时排泄质量，不能用食盐、膳食钠或随机尿浓度替代。

- `--age` 必填，以岁计。25岁来自论文适用人群；120岁为输入防错上限。
- `--sex male|female` 在提供牛奶或钙时必填；其他项目不依赖性别。不得猜测。
- 质量输入接受 `g/d`（及共享单位规范的等价写法）；不接受毫克/日、毫升/日或份数。若原记录为毫克/日，先按1000 mg = 1 g明确整理成克/日，不能只改单位标签。EPA+DHA不是鱼油总重，钙摄入量不是血钙。
- 供能比接受 `%`，也接受单位 `1` 的比例，精确乘100。数值键已带单位时遵循共享skillkit的单位规则；别名输入必须附单位。
- 用户提供目标时，增加 `--targets targets.csv`，表头相同。只能为有当前记录的项目提供情景；输出变化不代表风险下降。

输出 `out/report.md`、`out/result.json`、`out/levers.json`。缺少必需输入、单位不符、超范围、数值错误、未知项目或重复值冲突时退出3，写 `out/problems.json` 和带论文卡片的说明报告，不保留旧结果。

报告中的差值为“参考端点减个人记录”；供能比差值以百分点表示。没有中点目标、总分、风险预测或膳食处方。保护性项目的范围与J形风险的TMREL不确定区间含义不同，不能统一称为安全或推荐摄入区间。

不要向用户要论文、附录、GBD数据、RR曲线或代码。端点已在本技能中固定，来源和读取限制见 [sources.md](references/sources.md)，表格及冲突处理见 [contract.md](references/contract.md)。复现状态为draft：端点核对和算术恒等式测试不等于复现独立的论文个人算例。

每份报告必须保留：

> 边界: 本报告仅计算记录与GBD 2021人群研究参考范围的算术差值；范围不是个人最优摄入量或安全区间，不预测疾病风险、寿命或改变饮食的收益，不构成营养处方，也不能据此开始、停止或调整药物及补充剂。
