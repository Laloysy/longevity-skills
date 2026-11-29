---
name: calvarial-bone-marrow-adiposity
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Estimates a person's calvarial bone marrow T1 signal proxy from a 3T head MRI or the
  published pipeline's layer intensity matrix. Uses the released localization network and applies scan
  quality control. Use for 颅骨骨髓脂肪、头颅 MRI 骨髓信号 or calvarial BMA; reports a signal proxy, not a fat
  percentage or bone age.
---

# 颅骨骨髓脂肪信号代理值

用户命令：**“用我的头颅 T1 MRI 估计颅骨骨髓脂肪信号，并告诉我定位质控是否通过。”**

用户提供本人的 3T T1 NIfTI/MGZ，或已经用作者流程从本人 MRI 提取的 `*_layers.csv`。不要从报告截图估计强度，不要把 DICOM 强度直接当作归一化强度。公开模型和参数已经随技能提供，不向用户索要权重、论文、补充表、GWAS 或参考队列。

1. 确认来源为常规 3T T1 加权头颅影像，未去掉颅骨，并按论文 FreeSurfer 5.3.0 的 `recon-all` 产生 `nu.mgz`。处理其他场强、去颅骨影像、T2 或定量 T1 图不在合同内。
2. 安装 `scripts/requirements.txt`。若已有作者强度提取流程输出，运行 `python scripts/personal_report.py --layers /path/to/my_layers.csv --out out`。矩阵无表头、分号分隔，每行一个顶点、50 列；作者的 50 行转置格式也可读。0.5 mm 向内步进，深度 25 mm；非目标区域按作者流程屏蔽。50×50 时按每行一个顶点读。
3. 若只有原始影像，具备 FreeSurfer 5.3.0、FSL 6.0.1、MATLAB R2018a 环境时，运行 `python scripts/personal_report.py --t1 /path/to/my_T1.nii.gz --out out`。程序在输出目录下另建处理目录，不修改原始影像。缺少软件时明确告知依赖缺口，不要求用户重新做检查来解决软件问题。此分支保留作者步骤，但未在本次构建环境完成真实 MRI 全程验证。
4. `--age` 和 `--sex` 可选，仅记录上下文；不改变读数。不提供目标值试算，MRI 信号没有可直接设定的健康目标。
5. 读取 `out/report.md` 和 `out/result.json`。缺失、格式错误、单位错误、越界时退出 3 并写 `out/problems.json`；不要补零或继续报告旧结果。合法影像的数值质控失败时输出 `qc_status=fail`，BMA 为 null。
6. `out/vertices.csv` 保留六个组织边界、三个组织平均信号、平方马氏距离，供影像人员检查定位；数值质控通过不取代视觉复核。`run.json` 记录来源散列；原始影像分支另有 `preprocess.log`。

报告从论文卡片开始，使用中文，必须保留：

> 边界: 这是颅骨骨髓 T1 信号的半定量脂肪代理值，不是脂肪百分比、骨龄、骨密度或疾病风险；不能据此诊断，也不能据此开始或停止任何药物。

方法合同、原文与代码差异见 [references/contract.md](references/contract.md)；材料清单与证据范围见 [references/claims.md](references/claims.md)。不得将性别差异、激素治疗观察性关联或帕金森病遗传相关转写成个人治疗建议。
