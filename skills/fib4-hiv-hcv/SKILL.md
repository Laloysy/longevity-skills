---
name: fib4-hiv-hcv
description: >-
  Tier A personal readout: computes one person's value with the paper's printed method and reproduces
  a printed example. 根据年龄、AST、ALT 和血小板计算 FIB-4 指数，按 Sterling 等 HIV/HCV 合并感染原研究的两套切点分档。 用于询问 HIV/HCV
  合并感染的肝纤维化指数、原始 FIB-4 方法或提供相关化验时；可比较指定化验值的数学情景。
---

# FIB-4：HIV/HCV 合并感染原研究

用户命令：`用我的年龄、AST、ALT 和血小板算 HIV/HCV 原研究的 FIB-4，解释分档。`

取得采样时年龄及同次检查的 AST、ALT、血小板。适用背景为 HIV/HCV 合并感染、代偿期肝病的成人，原研究要求年龄大于 18 岁及既往 ALT 升高。不要把此研究的切点用于一般体检或脂肪肝人群；仓库的 `fib4-index` 是另一项脂肪肝研究，不可混用切点。

只需用户自己的测量；不要索要论文、补充表、研究数据或代码。公开来源已核查并在 references 中记录，运行不需要联网。

将化验整理为 `marker,value,unit` CSV 后运行：

```bash
python3 scripts/personal_report.py --measurements labs.csv --age 45 --out out
```

年龄仅为命令格式示意，实际换成用户采样时年龄。AST、ALT 的规范单位为 U/L，支持 IU/L 和 ukat/L；血小板为 10^9/L，支持 10^3/uL 和 /uL。别名行必须写单位；带单位的规范键可省略单位值。缺项、不可解析值、单位错误或超范围均退出 3，并在 `out/problems.json` 说明需补充或核对什么。

输出 `report.md`、`result.json`、`levers.json`。报告以论文卡片开头，显示原始精度分数及表 5A 和表 5B 两个不同终点的分档；分档使用未舍入值。等号按表格，和摘要及部分正文严格不等号的差别必须说明。血小板低于原研究入组下限时，报告另行说明适用性限制；软件范围不是健康参考范围。

用户明确指定假设化验时，可加 `--targets targets.csv`，格式同上，可只给部分化验。年龄固定；错误值、未知项、空情景表退出 3。`levers.json` 包含各输入敏感度、单项替换和合并替换的公式结果。不得自行设治疗目标，不把 ALT 上升引起的指数下降描述为健康改善。

不从图形拟合个人患病概率，不输出真实 Ishak 分期，不把队列预测值变成个人概率，不据此决定是否肝活检，不提供剂量或启停药建议。报告保留：

> 边界: 本结果仅为 HIV/HCV 合并感染原研究的 FIB-4 指数及分档，不是个人患病概率、确诊或实际纤维化分期，不能替代医生评估或据此决定是否肝活检，不能据此开始或停止用药。

来源与复现合同见 `references/claims.md`、`references/contract.md`。
