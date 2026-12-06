# 论文、材料与代码核对

出处：Marella 等，*An epigenetic speedometer to measure Pace of Aging: FraminghamPACE*，medRxiv，2026，DOI [10.64898/2026.07.07.26357388](https://doi.org/10.64898/2026.07.07.26357388)，第二版（2026-07-16；第一版 2026-07-09）。[PubMed](https://pubmed.ncbi.nlm.nih.gov/42465893/)标为 Journal Article、Preprint；仍为预印本，未经同行评审。

## 研究设计、样本、物种与利益冲突

这是原创方法开发研究，使用纵向人群队列训练，并做外部观察性验证和 CALERIE 随机试验样本的二次分析。清单 `evidence = method`；CALERIE 分析不是本次试验预设的主要结局。

正文 Results、Methods / Framingham Heart Study Offspring Cohort 和 Validation Cohorts 给出的样本组如下，各阶段不能混为同一个训练集：

| 队列/样本组 | 本文人数与用途 |
|---|---|
| FHS Offspring 初始队列 | 5,124；从首访至第八次检查的纵向资料 |
| FHS 层级模型 | 4,988；至少有一项相关测量 |
| FHS 原始衰老速度表型 | 2,705；至少 13 项指标各有两次测量 |
| FHS 甲基化模型训练 | 2,069；同时有原始表型和第八次访视的全血甲基化 |
| LOLIPOP 技术重复 | 正文记作 n=36 replicates；检测重复性，未据此推定额外的配对样本总数 |
| CARDIA 技术重复 | 正文记作 n=38 replicates；检测重复性，未据此推定额外的配对样本总数 |
| CARDIA 纵向验证 | 2,023 人，最多四次、合计 6,214 次甲基化观测，跨度 15 年 |
| HRS | 3,483 人；健康结局与死亡随访最长 6 年 |
| WHI | 1,835 人；健康结局与死亡随访最长 25 年 |
| CALERIE | 原试验随机分配 220 人；本次分析包括 128 人干预组和 69 人对照组，合计 197 人，均有基线及至少一次随访甲基化 |

物种：人（human，*Homo sapiens*）。本文的模型训练和验证没有动物实验；引言引用的实验模型不计入本文物种。

利益冲突（正文 Footnotes）：WTM、CPR、DWB、TEM、AC、KS 和 DC 为 FraminghamPACE 发明人，Columbia University 与 Duke University 已向 TruDiagnostic 许可，专利申请中。DWB、TEM、AC、KS 和 DC 为 DunedinPACE 发明人，相关大学向 TruDiagnostic 许可。DWB 任 X-Prize Healthspan、Hooke Clinic、Hundred Health 和 WNDR HLTH 科学顾问；其他作者声明无利益冲突。模型仓库另有非商业研究许可，全文为 CC BY-NC-ND；本文文件没有因此被重新授予 MIT 许可。

## 四列核对

| 论文声称什么 | 补充材料实际取得什么 | 作者代码实际算什么 | 同名或相近方法的区别 |
|---|---|---|---|
| 从多器官纵向变化建立 FHS Pace of Aging 表型，再用甲基化预测 | Supplementary Methods、Tables 1–5 未取得；第二版说明未随预印本提供 | 发布仓库提供预测器和两份成品模型，不提供用于重训全部分析的个体队列 | 原始 FraminghamPoA 需要纵向器官功能数据；本技能只计算 DNAm FraminghamPACE |
| ElasticNet 使用 1,123 个位点，Ridge 使用 14,465 个位点 | Table 4 未取得，不能描述其列名 | 已从两个模型对象直接核对上述位点数、完整权重、截距、背景参照 | DunedinPACE 是另一训练队列与参数，不能互换 |
| 最终模型不依赖个人年龄与性别 | 未取得相关补充说明 | 代码固定年龄项为 0、性别项为 0.5 倍发布权重；仍须保留该常量 | GrimAge 等模型可能显式使用个人年龄/性别；不能套用其输入合同 |
| 有技术重复性、纵向及结局验证 | Tables 6–11、Supplemental Figure 1 未取得 | README 解释覆盖率与重复探针；当前技能只实现完整背景、单人路径 | 不能把组内相关、风险比或技术重复性当作个人风险概率或误差区间 |
| CALERIE 分析中指标随干预变化 | Tables 12–13 未取得 | 发布评分器计算指标，不计算个人热量限制效果 | 组平均的随机试验二次分析不支持个人治疗决策或剂量 |

正文和作者代码已足够定义当前个人评分路径；补充材料缺口与无完整个人示例仍保留在 `validation.gap_zh`。本技能未运行训练、队列验证或 CALERIE 分析，未从图形估读个人预测值，也未另拟临床切点。
