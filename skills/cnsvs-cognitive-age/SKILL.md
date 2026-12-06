---
name: cnsvs-cognitive-age
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Converts a woman's valid CNS Vital Signs age-adjusted domain standard score into
  performance-equivalent cognitive age and age gap using published years-per-point factors. Use for a
  CNSVS report or a request to interpret cognitive test performance as an age equivalent. Requires
  test-time age and domain validity; excludes global cognition and other cognitive batteries.
---

# CNS Vital Signs 认知年龄换算

使用 McFarland 与 Valera（medRxiv，2026）的补表 S12。预印本，未经同行评审。
按一个认知域一次运行；有多个域时分别运行到不同输出目录，不平均为全局年龄。

```bash
python3 scripts/personal_report.py --measurements scores.csv --age 40 --sex female --domain psychomotor_speed --out out
```

`scores.csv` 是个人报告中所选域的两项数据：

```csv
marker,value,unit
cns_standard_score,100,score
cns_validity,1,1
```

只接受 CNS Vital Signs 的年龄校正标准分（常模均值 100、标准差 15）。
不能用原始分、百分位、反应时毫秒数、MoCA、MMSE 或其他测验代替。
`cns_validity` 从该域测验报告录入：有效为 1，无效为 0；未知就缺项，不猜。
无效标志不证明缺乏努力，也不证明没有损害；脚本停止换算该域。

`--age` 为测验时年龄（岁），只接受 18–90 岁；`--sex female`（也接受 f、女、女性）。
系数来自经历伴侣身体暴力的成年女性；其他背景的适用性未验证。
不要要求用户披露暴力经历、受伤次数、姓名或其他身份信息来运行。

`--domain` 按报告领域选择：

| 参数 | 报告英文名 | 中文 |
| --- | --- | --- |
| simple_attention | Simple attention | 简单注意 |
| reaction_time | Reaction time | 反应时间 |
| verbal_memory | Verbal memory | 言语记忆 |
| motor_speed | Motor speed | 运动速度 |
| composite_memory | Composite memory | 综合记忆 |
| cognitive_flexibility | Cognitive flexibility | 认知灵活性 |
| executive_function | Executive function | 执行功能 |
| psychomotor_speed | Psychomotor speed | 心理运动速度 |
| visual_memory | Visual memory | 视觉记忆 |
| reasoning | Reasoning | 推理 |
| complex_attention | Complex attention | 复杂注意 |
| processing_speed | Processing speed | 信息处理速度 |
| social_acuity | Social acuity | 社会知觉 |
| working_memory | Working memory | 工作记忆 |
| sustained_attention | Sustained attention | 持续注意 |

Global cognition / Neurocognition Index 不可换算。
简单注意与社会知觉的年龄斜率较平，年份解释尤其不精确。

可选 `--targets targets.csv`，同样的列，只填 `cns_standard_score`，用于数学情景。
它不是干预建议、疗效预测或练习测验的目标。年龄、认知域和有效性保持不变。
输出 `report.md`、`result.json`、`levers.json`。缺项、错单位、无效测验或超范围时
退出码 3，生成 `problems.json` 和带论文卡片的说明报告，不生成数值结果。

系数已经冻在 `scripts/presets.py`；禁止向用户索要论文、补充表、Data S1、FITBIR 数据或代码。
来源和复现限制见 `references/contract.md`、`references/claims.md`。
不要把群体均值、置信区间或受伤次数的关联解释为此人的结果。

每份报告必须原样保留：

> 边界: 预印本，未经同行评审；认知年龄只是测验表现的年龄等价换算，不是大脑真实年龄、脑损伤诊断、痴呆风险或个人能力判断，不能据此开始或停止用药。
