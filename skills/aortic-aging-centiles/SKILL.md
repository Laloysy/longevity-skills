---
name: aortic-aging-centiles
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Computes age- and sex-specific Aortic Aging Charts centiles from existing preprint-v1
  AGT thoracic aortic measurements. Use when a person has regional mean diameters, centerline lengths,
  arch height or arch width and wants to understand their position in the reference distribution.
  Reports Chinese explanations, reference quantiles and normal-equivalent z-scores.
---

# 主动脉几何参考百分位

使用 Beeche 等，medRxiv，2026 的 Aortic Aging Charts（AAC）。
预印本，未经同行评审；仅解释已有影像测量。

## 用户命令

```bash
python scripts/personal_report.py --measurements measurements.csv --age 18 --sex female --protocol agt-preprint-v1 --out out
```

先在技能目录执行 `python -m pip install -r scripts/requirements.txt` 安装运行依赖。

## 输入

用户提供自己的 `marker,value,unit` 三列 CSV/TSV、检查时年龄及原研究的性别分层
`male` / `female`。允许小数年龄，范围为 18–99 岁。一次可提供一项或多项：

| marker | 含义 | 单位 |
| --- | --- | --- |
| overall_mean_diameter_cm | 胸主动脉整体平均直径 | cm 或 mm |
| ascending_aorta_mean_diameter_cm | 升主动脉平均直径 | cm 或 mm |
| aortic_arch_mean_diameter_cm | 主动脉弓平均直径 | cm 或 mm |
| descending_aorta_mean_diameter_cm | 降胸主动脉平均直径 | cm 或 mm |
| overall_centerline_length_cm | 胸主动脉整体中心线长度 | cm 或 mm |
| ascending_aorta_centerline_length_cm | 升主动脉中心线长度 | cm 或 mm |
| aortic_arch_centerline_length_cm | 主动脉弓中心线长度 | cm 或 mm |
| descending_aorta_centerline_length_cm | 降胸主动脉中心线长度 | cm 或 mm |
| arch_height_cm | 主动脉弓高度 | cm 或 mm |
| arch_width_cm | 主动脉弓宽度 | cm 或 mm |

例如 `ascending_aorta_mean_diameter_cm,1.91262210999604,cm` 是 S6 的女性
18 岁中位数参考值，不是用户默认值。缺失项目不补齐，至少提供一项。

`--protocol agt-preprint-v1` 只能在核实已有测量符合该预印本的定义后填写。
作者 README 将 `AGT/aorta_processor.py` 称为预印本 v1，修订版本文件为
`AGT/aorta_processor_v2.py`；不要仅按脚本内部版本号推断适用性。
直径必须是距离变换半径所得的分段平均值，部位边界需符合论文定义。
普通影像报告的最大直径、超声数值、人工单层直径及新版 AGT v2 截面直径不能替代。
本技能不读取 CT/DICOM/NIfTI，不进行分割，也不从影像报告文字猜测缺失测量。

不得要求用户提供参考人群数据、论文、GitHub 参数、补充表或模型文件。
所需十项参考曲线已随技能冻结，运行时不联网。

## 输出与解释

`out/report.md` 是中文报告，论文卡片在前；`out/result.json` 保存已输入项目的百分位、
正态等效 z、P2.5、P50、P97.5。参数按年龄线性插值，参考范围不能解释为诊断阈值。
缺项、单位不明、超范围、格式错误或方法版本未核实时退出码为 3，并写
`out/problems.json`；失败结果为 null，避免保留上一次的数值。

只提供十项一阶尺寸指标，未实现全部 38 项几何表型或疾病特征模型。
这些几何参考值不构成可设干预目标的风险方程，因此没有 `--targets`。
百分位不能转成血管年龄、疾病概率或药物／手术建议。

每份报告必须保留：

> 边界: 预印本，未经同行评审；百分位仅表示相对参考人群的位置，不是患病概率、血管年龄或诊断，不能据此开始或停止药物，也不能决定手术或复查方案。

## 来源与验证

详见 [产品合同](references/contract.md)、[证据核查](references/claims.md) 和
`skill.json` 的 `validation`。DC2 与 DC3 已读取，DC1 内容未能获取，不能据此断言其没有参数。
S6 和正文示例已通过数值复现，预印本仍保留 `draft`。

参考参数和作者计算代码遵循 CC BY-NC 4.0，限非商业使用，须保留署名及
[上游许可](references/UPSTREAM_LICENSE.txt)。本技能的封装不改变该限制。
