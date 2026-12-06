---
name: food-choice-random-forest
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Classifies twelve binary food-choice answers into three dietary patterns using the
  published pretrained random forest from Chinese adults. Use when a person asks which study-defined
  dietary pattern their answers resemble or how changed answers affect that classification. Reports
  tree votes, without predicting arterial stiffness, cardiovascular risk, or dietary treatment
  effects.
---

# 食物选择随机森林分类

用户命令：**“按我的12项食物选择回答，看看属于哪种膳食模式。”**

先解释每项问题，收齐本人回答后运行。缺项不能填零；不从菜名、食谱、克数
或“健康饮食”印象猜答案。不要求用户提供论文、补充材料、训练队列或模型文件。

## 回答格式

CSV 表头 `marker,value,unit`；每项一行。单位 `1` 表示无量纲类别，
`value` 只能是 `1`（是）或 `0`（否），不是频率、克数、份数或评分。
可用下表英文名或中文名；完整键名见 `skill.json`。

| 项目 | 中文 | “是”的定义 |
|---|---|---|
| WholeGrains | 全谷物 | 每天至少两次 |
| Tubers | 薯类 | 每天至少两次 |
| ProcessedCarbs | 加工碳水化合物 | 每天至少两次 |
| RefinedGrains | 精制谷物 | 每天至少两次 |
| Soy | 豆制品 | 每周至少四天 |
| Dairy | 乳制品 | 每周至少四天 |
| Seafood | 海鲜 | 每周至少四天 |
| SaltyFoods | 咸味食物 | 经常食用 |
| SmokedFoods | 烟熏食物 | 经常食用 |
| OilyFoods | 油腻食物 | 经常食用 |
| SpicyFoods | 辛辣食物 | 经常食用 |
| BitterFoods | 苦味食物 | 经常食用 |

原文未定义“经常”的具体次数或加工碳水化合物的完整食物清单，不自行补阈值。
`data/example_answers.csv` 是全否的合成格式样本，不代表健康饮食或论文病例。
作者仓库的宽表 `mock.csv` 不能直接作为此处的长表输入；适配说明见合同。

```bash
python3 scripts/personal_report.py --measurements my_answers.csv --out out
```

可选 `--targets target_answers.csv` 使用同一表头，只填写要改变的项目。
始终输出 `levers.json`：逐项翻转回答的分类/投票变化，有目标时还输出逐项
目标和共同目标结果。不得把这些变化解释成降低 baPWV、降低风险或处方。
可选 `--age`、`--sex` 只接收背景，不参与分类；无需提供年龄、性别即可运行。
运行仅需 Python 标准库，无下载、无 R 运行时依赖。

成功时读取 `out/report.md` 和 `out/result.json`。输入问题退出码为 3，
读取 `out/problems.json` 告诉本人需要补答或改正哪项；这时不产生分类结果。

## 解释结果

- DP1：中国适应型地中海膳食模式；DP2：常规中国城市膳食模式；DP3：中国适应型西式膳食模式。
- 投票比例不是患病概率，也不是已校准的可信度。最高投票并列时保留全部并列类别。
- 这是研究中形成的膳食标签，不是标准地中海饮食依从性评分或饮食质量排名。
- 研究以年轻中国成人为主，且排除已知严重心脑血管疾病；不保证适用于老年人、患者或其他人群。
- 全文及补充材料没有个人输入—输出示例。原始模型一致性核对不能替代这一缺口。

每份报告从论文卡片开始，并原样保留：

> 边界: 这是横断面研究的膳食模式分类，不是动脉硬度、心血管风险或寿命预测；改变回答后的分类差异不代表改变饮食的疗效，不能据此开始或停用药物。

模型来源与完整性校验见 `references/model_provenance.json`；
可复核合同见 `references/contract.md`，证据核查见 `references/claims.md`。
