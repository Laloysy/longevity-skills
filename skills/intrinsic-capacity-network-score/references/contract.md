# 产品合同与来源核查

1. 用户提供自己的SPPB、CPS、MDS-DRS、MNA-SF总分及MDS-HC D1视力、C1听力等级；可选年龄、性别和同量表目标分数。
2. 技能已经读取出版社全文和唯一补充文件，从表S1、S2冻结标准化规则及印出的权重；离线计算，不要求用户提供公共文件或个体队列数据。
3. 输出领域分数、五领域未加权IC、按六个印出权重计算的近似加权IC，以及目标情景下的分数差；不输出个人死亡风险、寿命、诊断或治疗效益。

依据：Cacciatore 等，GeroScience **48:7489–7503（2026）**。论文已同行评审。

## 已打开的材料

- [出版社完整文章](https://link.springer.com/article/10.1007/s11357-026-02370-0)：Methods全部评分和统计方法、Results、Discussion、Data availability、利益冲突与版权声明。
- [表1](https://link.springer.com/article/10.1007/s11357-026-02370-0/tables/1)、[表2](https://link.springer.com/article/10.1007/s11357-026-02370-0/tables/2)、[表3](https://link.springer.com/article/10.1007/s11357-026-02370-0/tables/3)，以及图1（样本流程）、图2（网络图，已查看图片）。
- [Supplementary file1, 11357_2026_2370_MOESM1_ESM.docx](https://static-content.springer.com/esm/art%3A10.1007%2Fs11357-026-02370-0/MediaObjects/11357_2026_2370_MOESM1_ESM.docx)：逐行读取表S1–S4和图S1说明，另提取并查看内嵌TIFF路径图。
- 出版社页仅列上述一个补充文件，无独立Appendix/eMethods或GitHub、Zenodo、OSF代码/数据发布链接。Data availability说明个体数据因隐私不公开，只能向通讯作者申请。无可克隆的作者代码仓库；未代用户联系作者。
- 未提供本地订阅缓存路径，使用开放获取全文；下载文件只在临时目录，未将原始全文或DOCX复制进仓库。

## 计算定义及冻结常数

表S1列名：`Domain | Assessment tool | Variables/items | Score range (original) | Directionality | Rescaling (POMP method)`。

| 测量 | 原量表范围 | 能力方向 | 本技能落实的POMP公式 |
|---|---|---|---|
| SPPB | 0–12 | 越高越好 | 100 × SPPB / 12 |
| CPS | 0–6 | 越高越差 | 100 × (6 − CPS) / 6 |
| MDS-DRS | 0–14 | 越高越差 | 100 × (14 − DRS) / 14 |
| MNA-SF | 0–14 | 越高越好 | 100 × MNA-SF / 14 |
| Vision, MDS-HC d1 | 0–4 | 越高越差 | 100 × (4 − vision) / 4 |
| Hearing, MDS-HC c1 | 0–3 | 越高越差 | 100 × (3 − hearing) / 3 |

上述公式是把S1印出的原始范围、方向与POMP 0–100线性映射写成算术式，不需要队列均值或标准差。S1明确 `Sensory domain: mean of the two rescaled components`；正文Assessment of intrinsic capacity明确总体为五个标准化领域均值。因此未加权总分中听力和视力各占感官领域的一半，而非六项直接等权平均。

表S2列名：`Domain | Strength centrality | Normalized weight`。

| Domain | Strength centrality | Normalized weight |
|---|---:|---:|
| Vitality | 1.220 | 0.261 |
| Cognition | 0.994 | 0.212 |
| Psychological | 0.961 | 0.206 |
| Locomotion | 0.726 | 0.155 |
| Vision | 0.402 | 0.086 |
| Hearing | 0.371 | 0.079 |

加权总分直接对六个标准化分数和右列印出值作点积。S2文字说权重归一到1，但右列显示值相加为**0.999**，导致直接点积上限为**99.9**（两者为对印出常数的算术检查，并非论文印出的个人示例）。本技能不除以0.999、不改任一权重、不从中列重建更精确权重：中列也已舍入，且其归一化结果不全部舍入为右列显示值。没有独立个人示例支持反推。因此将输出命名为 `ic_weighted_rounded_score`，报告明确“印出权重近似值”。这不阻止实现印出公式，但限制精度及复现声明。

SPPB/CPS/MDS-DRS/MNA-SF在这里均为已完成评估的总分。S1给出MDS条目名称，却没有完整的原始问卷答案到这些总分的全部转换算法；本合同不提供该转换，也不要求该层原始条目作为输入。

## 验证缺口

全文、表1–3、图1–2、表S1–S4、图S1均未印出完整六项个人输入对应的未加权或加权IC总分。表1的IC均值80.5不是给定完整个人输入的例子；表内听力、视力是合并类别计数，没有各原始等级完整分布，不能据此恢复总体IC。表2、表3、S4是回归/生存统计，不能拿它们当个人IC计算期望值。图S1是人群中介模型，与个人IC总分验证不同。

先写的 `tests/test_manifest.py` 只核对S1印出的端点和S2六个印出权重，之后增加输入错误处理、报告和目标比较的一致性检查。测试没有把自造个人例子的脚本输出当成论文期望值；代数不变量检查也不充当论文示例。`validation.status=draft`，`inputs_status=draft`，不声称完整复现。

## 目标与输入约束

目标文件可以仅含部分项目；所有现值必须齐全，目标中未知项目、错单位、超范围、非整数、冲突值都会阻止全部输出。所有量表单位为无量纲 `1`，没有可替代的物理单位。年龄只接受合理成人范围18–120岁（软件防误填范围，非研究证据范围）；论文纳入下限80岁，未给个体最大年龄，因此不虚构population年龄上限。年龄和性别不参与公式。

`levers.json`采用 `longevity-levers/1`，包含当前结果、六个输入的每原始分敏感度、每项目单独改变的结果与差值、目标同时达成的结果与差值。敏感度是上述线性公式的导数，不是治疗效果系数；差值只针对未加权和近似加权总分，不使用死亡危险比外推。

## 不计算的量

未发表个人绝对风险所需的基线生存函数和完整可部署风险预测规格，故不计算4/7年个人死亡概率；论文没有个人风险分层切点、治疗效应或寿命换算表。报告保留边界，不提供剂量或开始、停用药物指令。
