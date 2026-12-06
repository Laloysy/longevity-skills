# 研究与公开材料核对

论文：Zvuloni 等，npj Digital Medicine 9:486（2026），DOI 10.1038/s41746-026-02835-8。
研究设计：人体回顾性预测队列，时间留出测试及独立外部验证；不是随机试验或综述。Nature 标为 Article；Europe PMC 核对 PMID 42321372，出版类型为 Journal Article；用户已确认同行评议。
物种：人（human / Homo sapiens），没有动物或细胞实验。
利益冲突：正文声明作者无利益冲突。

全部样本组（不用于个人输出）：TLHE 原始 69,663 次记录、47,729 人；排除后 57,575 次、40,174 人。
正文 Methods 分别报训练 48,013 次/35,884 人、验证 5,101 次/2,626 人、测试 4,461 次/2,105 人。
Fig. 2 的 non-HF/HF 记录数分别为训练 45,221/2,792、验证 4,777/324、测试 4,135/326。
Fig. 2 训练人数分项 33,784/2,099 与正文训练人数不完全一致；各分组人数相加也与正文总体人数有差异，不自行修正或据此制造输入输出测试。
Table 1 的 Train set 实际合并训练与验证记录：non-HF 49,998、HF 3,116；Test set 为 4,135、326。
PCP-HF 比较只用完整变量的 1,917 次测试记录。
独立 Rambam 队列 150 人/150 次，三年 HF 29、非 HF 121，见补充 Table A4；正文误指为 A3。

| 论文声称什么 | 补充材料实际有什么 | 代码仓库实际算什么 | 同名／相近项目 |
|---|---|---|---|
| 全天 ECG 预测五年心衰，内部 AUROC 0.80 | Fig. 9 架构，A.2 窗口；A1–A4 不含网络权重 | model_state.pth 提供完整训练状态；main.py sigmoid 分数和分层 | DeepHHF 是本文方法；PCP-HF 是独立的临床比较评分，本技能不实现 |
| 70%/90% 特异度定义两个操作点 | Fig. 10 给约 7%/18% 校准后风险及 ECE 0.0166 | main.py 原始阈值 0.50390625/0.8046875；未找到 logistic calibrator | 不能将 PCP-HF 公式或其他 ECG 模型的校准套用 |
| 架构 caption 称三个 Transformer encoders | Fig. 9 画四层，首层 kernel 7 | main.py 四层、kernel 3，权重匹配；model_components.py 已冻结 | EnCodec 仅作为构件设计来源，不能下载 EnCodec 权重替代 |
| 提供单例注意力分析 | 主 Fig. 5 无单例模型分数；补充 Fig. 5 是结局核实病例，不是计算示例 | explainability.py 绘制注意力；本技能不实现该部分 | 不把注意力峰解释成因果机制或可干预靶点 |
| 高风险组死亡、住院等结局较差 | Fig. 1–8、10–11 大多是人群分析或标签核实 | README 四个示例的高/低标签；无印出的个人精确概率 | 人群 AUROC、比值比不等于个人风险 |

## 补充表清单与列

- A1（印刷页 30）：`#`、`Diagnosis`、`ICD-9 codes`，包括 End point 与 Comorbidities；用于标签定义，不是网络参数表。
- A2（页 31）：`#`、`Heart failure guideline-directed medical therapies groups`、`Included ATC codes`；用于 HF 标签核实，不是用药建议。
- A3（页 32，嵌入图片，已渲染）：First HF diagnosis after 2018 / before 2018，每组有 1/2/3 次诊断列；行包括 Diagnosis-age、Sex、BMI、Smoking、Comorbidities。没有个体输入或校准系数。
- A4（页 33）：`Characteristic`、`HF+ (n=29)`、`HF- (n=121)`、`Total (n=150)`，含 Demographics、Comorbidities、Rhythm Profile。没有预测值表。
- 主 Table 1：Train set 与 Test set，各含 non-HF / HF；行是年龄、性别、记录年份、BMI、吸烟、并存病。

## 访问及数值复现边界

期刊 HTML、PDF 与唯一补充 PDF 均已完整取得；正文单独表页也已打开。
GitHub 完整仓库及四份公开原始示例已取得。Zenodo 页面和 API 被 403 拦截，未取得归档；不说其内容为空。
研究原始全队列按数据协议申请，未公开下载；文章声称附 Source Data，但页面没有独立下载链接。
未在已读材料找到可重算的个人数值示例，故保留 draft；不能用作者 README 类别或本次输出分数替代论文期望数值。
