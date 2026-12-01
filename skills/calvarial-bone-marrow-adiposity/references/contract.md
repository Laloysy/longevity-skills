# 产品合同与可复现性

1. 用户提供本人的常规 3T T1 头颅影像（含颅骨的 NIfTI/MGZ），或按作者 FreeSurfer 5.3.0、watershed、个体掩膜与逐层采样流程产生的 50 层强度矩阵；不接受截图、去颅骨影像或任意归一化矩阵。原始 MRI 分支由技能调用本地 FreeSurfer、FSL、MATLAB；矩阵分支仅需 NumPy。
2. 技能自带作者 v1.2 模型的原始 float32 权重张量、提取脚本和许可证，不向用户索要论文、补充表、权重或队列。原始模型下载来源与 SHA-256 在 `data/provenance.json`；患者影像始终在本地处理。
3. 报告提供数值质控通过后的颅骨骨髓平均 T1 信号代理值、有效顶点数及两项质控量。不给脂肪百分比、骨密度、骨龄、疾病风险、年龄百分位或药物建议；论文没有提供这些个人换算所需的校准或参考分布。

流水线已授权实现此范围，无额外发布或联系作者操作。`--targets` 不适用：输入是影像信号，不是可据以设定健康目标的风险方程。

## 参数来源

| 步骤 | 参数/行为 | 已打开的一手来源 |
|---|---|---|
| 归一化 | FreeSurfer 5.3.0 recon-all 的 nu.mgz；归一化尺度 0–255 | Methods: FreeSurfer preprocessing；Appendix 1 figure 9；run_predBM.py |
| 采样 | 皮肤向内 0.5–25 mm，每 0.5 mm，共 50 层 | Methods、Appendix 1 Tool workflow；mainscript.sh |
| 目标区域 | aseg 的第 120 个切片，标签 47（右小脑皮质）与 58（右伏隔核），作者平面计算 | makeIndividualMask.m；逐字保存，未重新设计几何算法 |
| 模型输入 | 强度除以 255 后，拼接 100 个零，形成 150 维 float32 输入 | run_predBM.py；成品 SavedModel 输入签名 |
| 网络 | 150→300→100→100→6，前三层 ReLU，末层线性；推理不启用 dropout | 发布权重/图；与正文简写的 50→100→100→100→6 不同 |
| 边界 | 输出乘以 50，截断至 [1,50]，按作者格式化规则舍入到整数 | run_predBM.py 的 np.clip 与 np.savetxt(fmt="%1.0f") |
| 顶点 | 50 层强度总和严格大于 1000 才纳入 | computeAuxiliaryFiles.r vertexIntSumCutoff |
| 局部均值 | 六个边界分别定义外板、骨髓、内板；一基索引，首尾均包含 | computeAuxiliaryFiles.r |
| 全局均值 | 先对每个顶点的骨髓层求均值，再对有效顶点等权平均 | Results: Locating calvarial BM；computeAuxiliaryFiles.r |
| 数量质控 | 少于 5000 个顶点失败 | Methods: ANN quality control measures；Appendix 1 figure 5 |
| 外板质控 | 外板平均强度的顶点间样本 SD >30 失败，分母 n−1 | Methods；R sd() |
| 定位异常 | 对 bmFirst 与 bmIntMean 计算平方马氏距离（样本协方差），>25 的顶点超过 0.5% 则失败 | Methods；R mahalanobis() |

所有模型张量直接从公开 checkpoint 提取，没有拟合、重训、从图像反推或凭记忆补系数。`scripts/export_weights.py` 提供再导出方法；TensorFlow 仅用于维护核查，日常运行仅用 NumPy。许可证为 upstream MIT，附于 `references/upstream/license.txt`。

## 必须公开的差异与边界

- 原文模型结构是简述；成品模型的输入/层尺寸与 notebook 一致，不能用原文层尺寸重造网络。沿用发布权重与作者补零输入法。正文学习率为 0.1、300 epochs，而 notebook 留有 0.01、100 epochs 的开发设置；本技能完全不训练模型。
- 原 R 脚本对反向边界 `a:b` 仍会取闭区间。Python 使用 min/max 取相同层集合，不删点、不修改模型边界；原始预测值保留在 vertices.csv。这是忠实执行作者代码，不代表边界生物学上一定正确。
- 本文“less than 5000”“upper limit of 30”“more than 0.5%”按字面取边界可通过。README 用过“more than 5000”“below 30”，与正文边界不完全一致；本技能采用正文。测试明确覆盖等号。
- R 输出先把平方马氏距离保留 1 位小数，没有提供扫描级 QC 判定脚本。这里按正文用**未四舍五入**的距离判断 >25，避免临界距离被舍入掩盖；两种距离均保留供复核。`md_outlier_percent` 是百分数，不是 0–1 比率。
- R 同时输出全顶点均值和剔除 MD 异常点后的均值。本文个人读数沿用正文及 README 指定的全有效顶点均值；不会悄悄剔点来让扫描通过。
- 奇异协方差、有效点不足使质控不可计算时，本实现失败关闭，BMA 为 null。不会用伪逆或人为补零让它通过。
- 模型没有合法的跨扫描仪单位换算；manifest 单位 `1` 只表示此归一化尺度无物理量纲，不代表所有无量纲输入均兼容。没有单位换算因子或 LOINC 可填写。数值范围 [0,255] 为算法域，不是正常参考区间。
- NumPy 实现按块计算；其 float32 浮点结果会有机器精度误差。移植核查应同时比较连续输出与舍入后的边界。
- 原始 MRI 路径保留作者依赖及 MATLAB 几何算法，用独立临时 subject 目录处理，不覆盖用户文件。由于本机没有 FreeSurfer、FSL、MATLAB 及真实测试 MRI，没有宣称完成端到端影像验证。该限制不能用模拟矩阵测试消除。

## 论文示例审计

全文 Results/Methods、Figure 1–4、Appendix 1 图 1–14、表 1–9、MDAR、代码 README、模型目录和训练 notebook 均已检查。Figure 1 与 Appendix 1 图 4 展示定位示例，但没有相应的逐点 50 层输入数组；模拟头部均值参数不是随机生成后的实际数组。GWAS 发布文件记录 SNP、CHR、BP、PVAL、A1、A2、N、BETA、SE、Z，不包含 MRI 输入和 BMA 配对结果。

因此没有可先写的个人读数复现测试，`validation.status=draft`，`inputs_status=draft`。先写的 `tests/test_manifest.py` 检查论文阈值、错误单位/范围、缺项、数学汇总、质控边界与输出格式。测试的合成数据只用于工程正确性：均值预期由独立算术定义计算，未把它冒充成论文印出的结果；不宣称复现模型的临床性能。没有用遗传率、样本计数或阈值断言替代个人示例验证。

原 SavedModel 与 NumPy 移植的核对记录见 `validation.md`，这种实现间一致性不能升级为 reproduced。

边界: 这是颅骨骨髓 T1 信号的半定量脂肪代理值，不是脂肪百分比、骨龄、骨密度或疾病风险；不能据此诊断，也不能据此开始或停止任何药物。
