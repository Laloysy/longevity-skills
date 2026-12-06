# 原文、补充材料与代码核查

研究设计：人体观察研究；英国队列用于模型开发和后续事件分析，天津住院队列
为现患疾病横断面外部验证，开滦为社区前瞻性事件验证。Europe PMC
PPR1265493 标为 preprint；不是随机试验，未经同行评审。

全部样本组：英国最初 63,512 人、67,824 份 ECG；开发集 26,871 人及同数 ECG，
训练 18,809、调参 2,687、测试 5,375；临床评价集为 36,641 人、40,953 份 ECG。
天津初筛 102,337 名住院者，有可用记录 62,085 人，最终 18–80 岁 55,860 人。
开滦有 ECG 的匹配人群 27,353 人，最终 18–80 岁且随访完整者 27,065 人。
没有独立干预组或对照试验；开发集的健康筛选也不能视为无任何疾病。
Table 1 仍记录开发集有慢性肾病及一名卒中/MACCE，按表保留，不推测清洗规则。

物种：人（human / participants）；本文没有动物或体外实验。

利益冲突：v3 Competing Interests 声明无。作者列有 Heart Voice Medical
Technology 机构，资助包括北京市科技计划、国家自然科学基金、CCF–Tencent、
CCF–Zhipu、PKU–OPPO 等；不据此另行推断未声明的利益冲突。

| 论文声称什么 | 补充表里实际有什么 | 代码仓库实际算什么 | 同名的另一个项目是什么 |
|---|---|---|---|
| ECGFounder 全网络微调得到 ECG 年龄 | 附录 Figure S1 为两个内部队列散点图，r=0.55/0.56、MAE=5.12/5.44 年；未列单独补充表文件 | ECG-age 发布 Net1D、单输出回归权重和推理入口 | ECGFounder 是预训练基础模型，不能把其 150 类诊断输出当成年龄 |
| 原始年龄差 = 预测年龄减检查时年龄，±6 年分三组 | 正文 Figure 2 和 Table 3 注释有严格端点定义 | ECG-age 输出预测年龄，没有个人报告或分档包装 | 其他 AI-ECG 年龄模型及其阈值不能混用 |
| UKB 年龄差与后续 MACCE 等事件有关 | Table 2 为连续年龄差 HR、95% CI、P 值；Table 3 为高估/低估组同类统计 | 未发布完整个人绝对风险方程、Cox 基线生存率 | 人群关联 HR 不等于个人发病概率 |
| 外部医院和社区验证可推广性 | Table 4 是校准年龄差每 SD 及 z>1 分组的 OR/HR、95% CI、P 值 | 无校准模型、校准参数或残差标准化常数 | UKB 原始差值 ±6 年与外部队列 z>1 不是同一个指标 |
| ECG 年龄捕捉心脏老化 | Figure 5 只有显著性图，正文约 11 年差值，没有可输入的数字波形 | demo 为随机输入，仅检验模型可运行 | 不能据此视为真实心脏年龄、诊断或治疗反应指标 |

## 已打开的材料与列

- [v3 全文](https://www.medrxiv.org/content/10.64898/2026.03.24.26349186v3.full)及源 XML；Methods、Results、Discussion、Data and Code Availability、Competing Interests 和附录均核对。
- Table 1（两张图）：Characteristics、Development cohort、Evaluation cohort；年龄、性别、人种、BMI、疾病、吸烟和随访时间。不是个人预测示例。
- Table 2：Outcomes；Model 1/2 的 HR (95% CI)、p-value。Model 2 的高血压和糖尿病为空，因其作为协变量，不能补成估计值。
- Table 3：Outcomes；Overestimation/Underestimation 的 HR (95% CI)、p-value，分别列 Model 1/2。Model 2 MACCE 为 4.515 与 0.465；摘要的 4.51/0.46 是粗略表述，个人输出不引用这些 HR。
- Table 4：Outcomes、Measure、Continuous Variable 的 Estimate (95% CI)/P-value、High ECG-Age Gap Group 的对应列。天津用 OR、开滦用 HR，均调年龄和性别；没有校准回归参数列。
- Figures 1、2、5；附录 Figure S1 原图已查看。Figure 5 没有精确年龄数字标注；不能从波形图片逆造示例输入。
- [补充材料入口](https://www.medrxiv.org/content/10.64898/2026.03.24.26349186v3.supplementary-material)：没有另列独立补充下载项；实际附录 Figure S1 在全文末尾。
- [ECG-age](https://github.com/PKUDigitalHealth/ECG-age)：完整克隆，README、inference.py、model/net1d.py、requirements.txt、Git LFS 权重下载并核对 SHA-256。
- [ECGFounder](https://github.com/PKUDigitalHealth/ECGFounder)：完整克隆，README、dataset.py、util.py 中预处理核对；只取论文明确引用的同源预处理步骤。
- UK Biobank 须按 Application 90018 所述批准程序申请，两个中国队列因隐私及伦理不公开；没有要求用户取得队列，也没有尝试受限个人记录访问。

摘要把临床评价 n=40,953 容易读成人数，正文和 Figure 1 明确这是 ECG 数，
实际为 36,641 人。技能采用正文口径。论文标题与用户给定的 v3 一致，
不以仅有一个外部队列的 v2 代替。
