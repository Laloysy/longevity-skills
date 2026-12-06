---
name: gait-speed-survival-lookup
description: >-
  Tier A personal readout: computes one person's value with the paper's printed method and reproduces
  a printed example. Matches age, sex and usual-paced four-metre walk time to the printed gait-speed
  groups in Studenski et al., JAMA 2011, and reports five- and ten-year cohort survival percentages
  and confidence intervals. Use for older adults asking about walking speed, physical function or
  survival estimates; preserves missing cells and distinguishes group estimates from individual
  lifespan.
---

# 常速步行与生存率分组查表

用户命令：用我的年龄、性别和4米常速步行时间，查步速对应的5年、10年生存率。

按 Studenski 等，JAMA 2011，表2查表。先阅读 `references/contract.md`；来源和补充材料审计见 `references/claims.md`。

## 输入和测量

年龄以岁输入，须至少65岁；性别按论文分组填 `male` 或 `female`，未知不推断。
测量需从站立静止起步，以平常步速走过4米直线路程；使用秒表，不额外鼓励加速。
不能用快走、跑步、6分钟步行、其他距离用时或手环全天平均速度替代。无法完成测量不能填0。

CSV 表头为 `item,value,unit`，也支持 `项目,结果,单位`。
唯一测量项是 `walk_4m_time_s`（4米常速步行时间），单位 `s`，也接受 `min`，精确乘60。
脚本按4米除以用时得到m/s；不要求用户提供论文、补充文件、队列或代码。

```bash
python3 scripts/personal_report.py --measurements measurements.csv --age 75 --sex male --out out
```

只有用户提出自己想比较的用时才添加 `--targets targets.csv`，格式与测量文件相同。
年龄和性别固定。目标是分组情景，不是运动处方、推荐步速或延寿承诺。

## 输出

- `out/report.md`：中文报告，论文卡片在前，列出年龄与步速分组、5年和10年生存率及95%置信区间。
- `out/result.json`：结构化输出；NE保持null，不用0替代。
- `out/levers.json`：当前值及指定目标的分组差；不估计连续敏感度，不对NE相减。
- 缺失、单位错误、不合范围或无法识别的输入：退出码3，生成 `out/problems.json`，不产生数值结果。

不插值、不拟合、不平滑原表的非单调单元。不是连续年龄的逻辑回归模型，也不计算Figure 2的剩余寿命。
表2来自历史社区老年队列，未经现代中国人群校准；置信区间描述组估计，不是个人预测区间。

每份报告原样保留：

边界: 这是历史社区老年队列的分组生存率及其置信区间，不是你的确定寿命或个人预测区间；步速组间差异不能证明加快走路会延寿，不能据此开始或停止任何药物。
