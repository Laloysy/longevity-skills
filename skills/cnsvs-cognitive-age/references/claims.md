# 论文核对记录

研究设计：2020–2026 年招募的社区女性横断面观察研究；没有损伤前认知基线，不是随机试验或纵向认知衰老研究。medRxiv 2026 预印本，未经同行评审。

全部样本组：210 名同时有脑损伤与认知数据的合格女性，排除 3 名后 207 名；均有伴侣身体暴力经历。139 名报告至少一次伴侣所致脑损伤，68 名报告没有此类损伤；其中 ≥10 次组 34 名。认知域有效样本各异，心理运动速度为 197 名，其中无此类损伤 63 名、≥10 次 32 名；全局认知 169 名。没有独立外部验证组；一般人群常模是测验的参考值，不是本研究另招募的对照队列。两组比较不能解释为排除了所有其他机制脑损伤。

物种：人（human，Homo sapiens）；仅成年女性，无动物或细胞实验。

利益冲突：CWM 声明无利益冲突；EMV 受雇于 Massachusetts General Hospital，并获 NIH R01NS112694 资助。Funding 另列 Harvard Catalyst / NCATS UM1TR004408 及 Harvard University 支持。

| 论文声称什么 | 补充表实际有什么 | 代码仓库实际算什么 | 同名的另一个项目是什么 |
| --- | --- | --- | --- |
| 将年龄校正测验表现解释为等价年龄 | S12 列 Domain、Years per point、n、Gap vs population (95% CI)、P、Gap within cohort (95% CI)、P；15 个正换算系数 | 未列公开分析仓库；本技能按印出系数换算，不重建训练 | CNS Vital Signs 是测验平台；本技能不重制测验、不生成标准分 |
| 全局认知没有原始分，不可换算 | S12 明确排除 Global cognition；只有其他 15 域 | 无可核对的公开代码 | 与影像脑龄、甲基化年龄、MoCA/MMSE 不同 |
| ≥10 次损伤组心理运动速度年龄差大于无损伤组 | S3 的均分 95.8/86.2；S12 的有界差 20.8 年，组间 11.3 年 | 未取得个体数据，不能复算截断组均值 | 不是给个人按损伤次数分配年龄的模型 |
| 测验有效性剔除可能低估严重损害 | S2 给有效 n 与均分、t、PBonferroni；S9 列 Cognitive test、Derived CNSVS domain、CNSVS test description | 本技能要求该域有效标志，不由分数推断努力程度 | 有效性标志不是脑损伤阴性检查 |

## 已读取的其他表和图

S1：Characteristic，All / No injury / 10 or more，P；样本特征、测验均分与 SD。
S3：Domain，n (no /10+)，No injury，Ten or more，d，95% CI，P。
S4：Threshold defining high exposure，n exposed，d，95% CI，P。
S5：Handling of extreme counts，n，Gap (years)，d，95% CI。
S6：Covariate set，n，Partial r，P。
S7：Injury definition，n (0 / 10+)，Absolute gap，vs uninjured，d。
S8：Measure，n，r with cognition，P，r with injury count，P。
S10：Domain type，Domain，n，|r| with injury count，P。
S11：Injury mechanism，n，Partial r，P。
Fig S1 比较损伤次数编码的 AIC；Fig S2 比较各认知域效应大小。
这些关联与组均值不写成个人结果，不据其推算伤害次数、因果概率或未来痴呆。

## 内部不一致与边界

- 摘要使用 reaction time d=1.08 等年龄差指标；正文标准分比较为 d=1.36，属于不同量纲的分析，不混用。
- Methods 对极低/极高分落到上下年龄边界的文字方向颠倒。采用 S12 的 deficit 定义并与印出的未截断组均值核对，详见 contract.md。
- 文本称“11 domains significantly older”，而 S12 complex attention 的 P=0.1033；本技能不重述该显著域计数。
- 图 2 正文将白色斜线描述为全队列，图注明确为无伴侣所致脑损伤组；不把不同组别标签混入个人计算。
- PDF 声称提供 Data S1，但实际取得的 PDF 无数据页或嵌入附件，补充包未含该数据文件。数据声明为合理申请获取、未来上传 FITBIR。此处只记录访问缺口，不断言作者未公开。
- 各域系数精确到两位小数。无个人预测误差或置信区间可供本技能使用；不把队列 CI 当个人 CI。
