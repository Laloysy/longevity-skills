# 产品合同与可行性

1. 用户提供自己的同次跑台 CPX 实测相对最大摄氧量、峰值 RER、测试时整数周岁、论文性别分层，并核实最大努力、终止情况及无已知 CVD/COPD。
2. 技能内置从原文 Table 3 抄录的 FRIEND 男女各六年龄组、七百分位参考值；运行时不联网，不向用户索要研究数据。
3. 报告只给实测值对应的表列参考位置和该组中位数；不估计连续百分位、适能年龄、个人风险、寿命或训练效果。

本任务已获用户的流水线实现授权，按上述范围实现。

## 已打开的来源

- [DOI](https://doi.org/10.1016/j.mayocp.2015.07.026) 和 [期刊全文页](https://www.mayoclinicproceedings.org/article/S0025-6196(15)00642-4/fulltext)：访问受 403/人机验证限制；ScienceDirect 同文页面亦返回 403。浏览器连接检查超时，未能独立核查出版社当前附件列表。
- [PMC 作者接受稿全文](https://pmc.ncbi.nlm.nih.gov/articles/PMC4919021/)：已读取 Methods、Results、Discussion、Conclusion、Acknowledgments、参考文献及全部内嵌表格和链接。是该同行评议论文的接受稿，不是替代预印本。
- [PubMed 26455884](https://pubmed.ncbi.nlm.nih.gov/26455884/)：核对作者、卷期年与原创研究记录；2015 年 90(11):1515–1523。
- 本机没有用户所述订阅缓存。联网取回的全文仅放在临时目录，没有复制进仓库。
- PMC 全文未列出 Supplementary Tables、Appendix、eMethods 或作者 GitHub、Zenodo、OSF 发布链接。Methods 提到给参与实验室的指导文件与标准化电子表格，但没有提供下载链接；它们是采集流程材料，不是本技能所需参考表。未将这些未取得的文件描述成空文件。

## 表格核查

| 正文位置 | 已读列 | 本技能用途 |
| --- | --- | --- |
| Table 1 | Characteristic；Age group (y)；男女的年龄、身高、体重及各组 n | 核对参考人群 |
| Table 2 | Variable；Age group (y)；VO2max、HRmax、RER，男女和合计 | 核对测试条件和队列描述，不把均值当分位数 |
| Table 3 | Age group (y)；Percentile：5th、10th、25th、50th、75th、90th、95th；FRIEND 与 Cooper Clinic 男女四分区 | 只冻结 FRIEND 的 84 个摄氧量值；Cooper Clinic 为估计值，不使用 |
| Table 4 | Sex；Age group (y)；FRIEND、Loe et al、Evardsen et al 的均值±SD与 n | 比较背景，不合并参考分布 |

计算所需全部常数均在 Table 3；年龄覆盖见 Results，RER≥1.00 及排除条件见 Methods/Cohort。无需回归系数或个体原始数据，故可做 Tier A。

## 操作定义与单位

- 原表十岁分组按测试时已满周岁选择，不进行年龄插值，不把当下年龄套到旧测试。只接受整数 20–79。
- 两印出分位参考值之间给开放区间；等于印出的一位小数值标记为“等于表列 Pxx 参考值”，不声称真实精确排名。尾部用 null 表示没有更外侧的表列界值，不假造 P0/P100 或摄氧量端点。
- 摄氧量标准单位 mL/kg/min，只接受同一单位（因子 1）；RER 为无量纲比值，ratio 因子 1；年龄 years/岁 到 a 因子 1。绝对摄氧量或 MET 不转换，避免混入工作量估计值。没有凭不确定信息添加 LOINC。
- 摄氧量 5–120、RER 0.5–2.5 是实现层的宽范围录入检查，不来自论文、不用于临床判断；RER≥1.00 才是论文纳入门槛。
- `treadmill-cpx-maximal` 与 `no-cvd-copd` 是用户核实事实后的输入声明，不是技能自行作出的医学判断。其他或未知条件输出问题并退出 3。
- 这是规范值查表，不是风险方程或可改变输入的时钟；不提供 `--targets`、levers 或干预敏感度。

## 复现

实现前先写 `tests/test_manifest.py`，按 Table 3 原列顺序独立记录所有 12 行。测试取年龄组及性别后输出整行参考值，再把每个印出摄氧量作为输入，复现其对应表列百分位和阈值。共覆盖 84 个印出单元格，不对原始队列重新计算分位数。

`validation` 引用男女 20–29 岁两行；其他十行同样测试。期望值均来自论文，精确比对印出小数，没有拟合或反推。RER 和人口条件是运行入口的适用性检查，不是 Table 3 中虚构的个人病例；CLI 测试的 RER 1.20 为满足条件的工程输入。
区间、尾部、缺项、错单位、异常值和重跑覆盖属于工程测试，不称作论文病例。
