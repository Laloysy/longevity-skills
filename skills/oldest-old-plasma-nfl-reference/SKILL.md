---
name: oldest-old-plasma-nfl-reference
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional.
  按血浆神经丝轻链（NfL）检测值定位荷兰与丹麦超高龄队列的三分位分档，并查阅同浓度或相邻印出浓度的生存参考。适用于询问九旬、百岁者NfL结果在研究人群中的位置时；需要核实血浆标本、Simoa试剂、参考队列和时间窗。保留预印本状态，不生成个人寿命预测。
---

# 超高龄血浆 NfL 队列参照

使用 Lorenz 等 2026 年 medRxiv v1 的扩展表1、表8。输入是自己的血浆检测结果；参考数据已冻结在技能目录，运行无需联网。

## 一条命令

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 101 --sex female --out out
```

测量文件为 `item,value,unit` 三列，例如：

```csv
item,value,unit
plasma_nfl_pg_ml,100,pg/mL
cohort_code,1,1
assay_code,1,1
horizon_years,3,a
```

先核实标本和试剂。血清、其他检测平台或方法不明时不能编码为相同方法；让用户补充本人检测方法信息，不替用户猜。支持 pg/mL、ng/L（相同数值）及 ng/mL（乘1000），单位必填。

| 参考队列编码 | 对象及检测方法编码 | 可选时间窗（年） |
|---|---|---|
| 1 | 荷兰入组时自报认知健康、知情人确认的百岁者；assay_code=1，血浆 Simoa N4PE，HD-X | 1、2、3 |
| 2 | 丹麦1915 West人群百岁队列；assay_code=2，血浆 Simoa NF-Light Advantage，HD-1/HD-X | 1、2、3 |
| 3 | 丹麦1905人群九旬队列；assay_code=2，同上 | 2、4、6 |

`--age` 是采血时年龄（92–107岁），`--sex` 为male或female。百岁者选队列1或2，九旬者选3。选择的是参照资料，不代表本人属于原研究队列。荷兰入组条件不能由某一个MMSE分数代替；不能确认其条件时不要自动选择队列1。年龄仅限制适用范围，性别仅记录，不用于重新计算生存率。

## 读出与缺项

- `out/report.md`：中文论文卡片、个人检测值对应的队列三分位档、表8参考及边界。
- `out/result.json`：分档、查表状态及所选时间窗的两条参考行的标量字段。`lower`和`upper`表示较低与较高**参考浓度**，不是个人风险上下限；精确匹配时两组字段相同。
- `out/problems.json`：缺项、未知项目、错误单位、非数值、越界、队列/检测方法/时间窗不相符时说明原因，退出码3，并清除旧结果。

在队列观察浓度范围以外，仍可记录一个有效测量，但分档和生存字段为null，状态为`outside_observed_range`。区间内非印出浓度只展示相邻两行，不插值。原表的置信区间和月差照录，不从已舍入值重算。

不要向用户索要论文、补充材料、原始队列、模型权重或作者代码。缺少的是个人检测信息时，按问题文件说明要补什么。该技能不接受`--targets`：论文未给降低NfL会延寿的干预模型，查表也不是行动目标。

## 必须保留

每份报告（包括输入失败报告）开头放论文卡片，并保留：

> 边界: 预印本，未经同行评审；本报告仅把血浆 NfL 放入超高龄研究队列参照，不是你的个人死亡概率或剩余寿命，也不能诊断阿尔茨海默病。队列关联不等于降低 NfL 可以延寿，不能据此开始或停止任何药物。

扩展表8的年龄、性别和日常生活能力固定为队列均值；RMST只是固定时间窗内的平均生存时间。不得把两条参考行说成个人风险区间，不得给药物剂量或开始/停止用药指示。

方法约定见 `references/contract.md`；来源、各补充表列名、样本及差异见 `references/claims.md`。预印本即使通过印刷示例测试，`validation.status`仍为`draft`。
