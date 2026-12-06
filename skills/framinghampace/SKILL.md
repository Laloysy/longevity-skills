---
name: framinghampace
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Calculates FraminghamPACE ElasticNet and Ridge pace-of-aging readouts from one person's
  complete, quality-controlled whole-blood DNA methylation beta values. Use when a person provides
  methylation measurements and asks for FraminghamPACE or a methylation-based pace of aging. Uses the
  authors' frozen normalization reference and model coefficients for non-commercial research.
---

# FraminghamPACE

用户提供一人的全血甲基化表；技能自带作者发布的位点、权重、截距和归一化参照，计算 ElasticNet 主模型与 Ridge 敏感性分析模型。论文为 Marella 等，medRxiv，2026，DOI `10.64898/2026.07.07.26357388`，采用第二版。

## 运行

```bash
python3 scripts/personal_report.py --measurements my_betas.csv --out out
```

输入为 CSV 或 TSV，表头 `marker,value,unit`，每行一个 CpG，只有一个人的测量。`marker` 可用基础 ID（例如 `cg13938959`，须写单位）或带单位语义的键 `cg13938959_beta`；单位 `1` 为 β 比例，`%` 按精确系数 0.01 换算，换算后范围为 0–1。完整位点名单在 `data/model.csv` 和 `skill.json` 中。

- 必须是已质控的全血 β 值，保留数值精度；M 值、IDAT、报告截图或已经算好的其他时钟读数不能作为输入。
- 作者支持 450K、EPIC、EPIC v2 和 MSA。这里采用全部背景位点齐全的子集流程：必须含全部 14,465 个背景位点，即使其中只有 1,123 个进入 ElasticNet 点积。
- 带后缀的重复探针应由上游甲基化处理流程合并为基础 CpG ID；本入口不处理多样本矩阵或重复探针的自动合并。其他位点会被忽略并计数。
- 缺项、非数值、错误单位或超范围值都停算，退出码 3，生成 `out/problems.json` 和带论文卡片的中文说明；不填零、不填队列均值，也不遗留旧的得分文件。
- 不需要年龄和性别：照作者评分代码，年龄项固定为零，性别项固定为 0.5 倍发布系数。不能改用个人年龄或性别。
- 不提供 `--targets`：CpG 值不是个人可直接设定的行为目标，模型权重不代表干预因果效应。

成功输出 `out/report.md` 与 `out/result.json`；两种速度分别报告，并附单人数据集预测覆盖率。运行只用 Python 标准库，不下载数据，不上传个人测量。

## 材料与验证

参数冻结于作者仓库提交 `2946bcd6a3599ee07dd08814a55ad55d0dbb7a4c`。补充材料入口的第二版修订说明明确说当前预印本没有包含补充材料；补充方法、表 1–13 和补充图 1 未取得。已经读取 PMC 全文、Europe PMC 全文 XML 和附件包、仓库代码及两个模型文件，个人评分的全部计算参数在模型文件中。

可获得材料没有完整个人输入及对应印出得分；测试不冒充论文示例复现。参数转录、位点数、归一化参照、单位转换和拒绝无效输入均有测试。详见 [合同](references/contract.md)、[证据核查](references/claims.md) 和 [参数来源](references/sources.json)。

不要向用户索要论文、补充表、作者参数、GEO 队列或受控访问数据库；只需要用户自己的测量表。补充材料未来公开后由维护者补核，不让用户去找。

## 使用范围与报告

上游参数及参考数据保留 [FraminghamPACE Non-Commercial Research Use License](data/LICENSE.framinghampace)，不是 MIT 授权数据，仅限非商业研究。许可未授权商业、临床或第三方评分服务；相应许可事项见该文件。

验证人群：美国弗雷明汉心脏研究子代队列（n=2,069，几乎全为欧洲裔白人）开发；CARDIA、HRS、WHI、LOLIPOP 和 CALERIE 外部评估；论文未报告东亚人群验证。报告须写明这一点。

报告先显示论文卡片，再显示个人结果；不得把队列风险比、重复性或 CALERIE 的组平均效应写成个人效果。不得输出剂量、开始或停用药物的指令。每份报告都必须保留：

> 边界: 预印本，未经同行评审；这是全血甲基化的研究性衰老速度读数，不是临床诊断、个人寿命预测或治疗效果证明，不能据此开始、停止或调整药物。
