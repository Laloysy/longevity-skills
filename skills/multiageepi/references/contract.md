# 产品合同

1. 用户提供本人的血液EPIC v1/v2甲基化数据，已完成实验室质量控制和标准化，并覆盖补充表30全部309个CpG的β值。
2. 技能自带从Vetter等2026年medRxiv预印本补充表30转录的309项权重和截距，用户不需要获取公共文件或参考队列。
3. 报告只计算原始MultiAgeEpi无单位评分，不计算表型MultiAge、十个DomainAge、年龄岁数、年龄加速、百分位、临床分档或个人患病/死亡风险。

本次流水线已授权实现，合同按这一范围执行。模型名MultiAgeEpi与表型MultiAge分开，目录名为 `multiageepi`。

## 可行性与公式

正文Methods / Development of MultiAgeEpi、Supplementary Material第9–10页
（Training and internal validation of MultiAgeEpi）说明：对处理后的甲基化数据训练弹性网回归，
以MultiAge为响应变量；补充表30 `Feature` / `Weight` 列提供线性模型的全部参数。

```text
MultiAgeEpi = 0.869177211137316 + Σ(Weight_CpG × beta_CpG)
```

309个权重按表中小数精度逐项保存于 `data/table30_weights.csv`，没有反推、拟合或补猜系数。
例如 `cg00031779` 的权重为 `-0.0126046771704686`，最后一行 `cg27658967` 为 `0.150451869970875`。
计算使用β值比例，%按精确因子0.01转换；β值范围为闭区间[0,1]。
不做logit/M值转换，不将β值做个体内z标准化，不另行校正年龄或性别。
正文Results / Study population and construction of MultiAge提到的标准化，以及补充方法
Statistical Analyses中的 `umx_scale`，用于队列关联分析，不能作为个人线性评分的额外一步。
原始评分是线性预测，可能超出表型分数0–1范围；不裁剪或强制归一化。

补充方法描述BASE-II训练预处理：探针检测p值、bead count、亚硫酸氢盐转化质控、
dasen标准化及归一化偏移筛查，最后限制到EPIC v1/v2共同位点。这个技能从该流程之后的β值开始；
不能从单人表格补建完整芯片预处理。范围检查不能区分处于[0,1]内的M值与真正β值，
使用前需确认实验室数据定义。不能因数值通过检查就宣称平台或归一化一致。

年龄与性别仅是可选背景；年龄18–120岁为输入合理性检查，不是论文验证年龄边界。
不要求LOINC：本模型按芯片CpG标识匹配，未确认这些位点对应的LOINC编码。
不实现targets/levers：论文没有验证对特定CpG设置个人目标的干预路径，相关系数不是因果杠杆。

## 不实现的量

- 表型MultiAge：需要89项表型输入、年龄/性别残差化及参考队列四分位阈值；这里不尝试重建这条独立流程。
- DomainAge：表30只提供一个MultiAgeEpi模型，不提供十个领域的独立甲基化系数。
- 年龄（岁）、年龄差或加速：MultiAge训练目标是健康负担评分，文中没有把本模型输出换成年龄的公式。
- 个体风险、正常范围或百分位：队列OR/HR及均值不是个人绝对风险或临床切点。

## 验证

`validation.status=draft`，`inputs_status=draft`。预印本，未经同行评审。
已查看全文、Supplementary Material、Supplementary Figures 1–7、Supplementary Tables 1–30
和Data/Code信息。表格主要包含队列描述、关联统计量及模型系数，没有同一个人的309个β值
和对应MultiAgeEpi预测值。公开资料未列出独立作者代码仓库；原始队列数据需申请。

先建立 `tests/test_manifest.py`，再实现模型。常数测试核对论文印出的309个CpG数、截距和抽查权重；
全零合成输入检查结果等于论文印出的截距，单个位点逐个变化核对全部权重，
非均匀合成输入使用独立Decimal运算核对点积。这些不是论文患者示例，不写进validation.examples。
测试另覆盖正常CLI输出、单位换算、缺项、错单位、超范围、非有限值、冲突重复值、文件读取失败及旧结果清理。
浮点求和允许1e-13量级数值误差，不据此宣称临床验证。

## 固定边界

边界: 预印本，未经同行评审。MultiAgeEpi是研究性甲基化评分，不是年龄（岁）、诊断或个人患病与死亡概率；不能据此开始、停止或调整药物，也不能据此判断干预效果。
