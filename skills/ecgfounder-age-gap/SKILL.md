---
name: ecgfounder-age-gap
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. Estimates ECG age from a person's digital 12-lead ECG using the published ECGFounder
  age model, subtracts age at recording, and applies the paper's original UK Biobank age-gap
  categories. Use for ECG age, cardiac electrical aging, or 十二导联心电图年龄差 when a complete digital
  waveform is available. This preprint method requires waveform samples and acquisition metadata; a
  photograph, PDF, heart-rate reading, or smartwatch single lead is insufficient.
---

# ECGFounder 心电图年龄差

计算公开 ECG-age 模型的原始年龄、年龄差和英国队列分档。论文是
Huang 等，medRxiv 2026，v3，未经同行评审。

## 用户命令

```bash
python3 scripts/personal_report.py --ecg my_ecg.npz --measurements sampling.csv --age 63.94 --out out
```

`--age` 是心电图检查当时的实足年龄，单位为年。可选 `--sex` 只兼容背景参数，
不进入模型。请使用用户实际年龄；命令中的数字只是参数格式示范。

## 输入

用户提供自己的数字波形及设备导出的采样资料。只支持完整原始十二导联、
原生 500 Hz、10 秒记录；不猜采样率，不补零、截断、转置、重排导联或重采样。

`my_ecg.npz` 使用 NumPy 的非对象数组保存以下字段：

| 字段 | 内容 |
|---|---|
| `signal` | 形状为 `[12, 5000]` 的有限实数波形，每行一个导联 |
| `leads` | 字符串数组：I, II, III, aVR, aVL, aVF, V1, V2, V3, V4, V5, V6 |
| `unit` | 标量字符串 V、mV 或 uV；全部导联使用同一单位 |
| `preprocessing` | 标量字符串 `raw`；若滤波历史未知或已预处理，先说明不兼容 |

`sampling.csv` 的表头是 `marker,value,unit`。设备确认 500 Hz 时，填写
`采样间隔,2,ms`，也可用 `sampling_interval_s,0.002,s`。
这里的 2 ms 是每点间隔，不能把 500 Hz 填成 500 ms。

可以帮助用户将已有数字导出文件整理为上述格式，但必须保留真实导联名称、
采样信息和预处理状态。不能从 PDF、照片或图表猜波形，也不能用其他 ECG 年龄模型
的输出代替本模型。所有个人数据均留在本地；网络只用于下载公开模型。

## 运行

先在运行环境安装 `scripts/requirements.txt`。脚本首次运行自动下载固定提交的
模型架构和约 123 MB 权重，核对 SHA-256 后缓存；后续可离线使用。
可用 `--cache-dir` 指定可写缓存位置。不得让用户去寻找 UK Biobank 队列、
补充材料、GitHub 权重或训练数据。资源失败退出 4；个人输入缺失或错误退出 3，
读取 `out/problems.json` 说明具体缺项，不能用零值或随机数代替。

输出是中文 `out/report.md` 和 `out/result.json`。报告先放论文卡片，
再放个人结果。报告中的分档按未四舍五入的年龄差计算。
高估与低估是原文组名，不等同于诊断或临床风险级别。

## 必须保留的范围与边界

外部中国队列用了队列内回归残差及标准化，不能把英国队列的 ±6 年阈值当作
外部队列分档。没有公开校准截距、斜率、残差标准差或绝对风险模型，因此不输出
校准 z 分数、个人事件概率或寿命。人群 HR/OR 和 MAE 不能写成这个人的结果。

本模型输入为波形，论文没有建立可干预指标到波形的映射，因此没有 `--targets`
或 `levers.json`；不得通过改波形点、年龄或模型年龄来模拟治疗或生活方式收益。

每份报告（包括失败报告）必须原样保留：

> 边界: 预印本，未经同行评审；这是研究模型对心电图的年龄估计和原文分档，不是真实心脏年龄、诊断、个人发病概率或寿命预测。±6 年切点来自英国队列，不等于中国外部队列的校准分档；低估组也不能排除心血管疾病。不能据此开始、停止或调整药物。

方法、缺失参数和测试范围见 `references/contract.md`；证据核查见
`references/claims.md`。尚未复现完整数字波形对应的论文预测示例。
