---
name: deephhf
description: >-
  Tier A draft: the paper's printed example is not reproduced yet, so treat the readout as
  provisional. DeepHHF computes the released model's uncalibrated score and heart-failure risk stratum
  from a person's day-long single-lead Holter ECG. Use when the person supplies raw ECG from the
  study's acquisition setup and asks about future heart failure risk. Requires a verified sampling
  interval, voltage unit, electrode placement, device, adult age and absence of prior heart failure.
---

# DeepHHF 动态心电图风险分层

用户命令：`用 DeepHHF 分析我的 Holter 原始心电图，计算研究模型分数和风险分层。`

使用 Zvuloni 等，npj Digital Medicine（2026）的作者公开版本。
先读 [方法合同](references/contract.md) 和 [证据核对](references/claims.md)。

## 输入

用户只提供自己的原始 ECG 和采集信息。接受 `.npy` 或含 `signal` 数组的 `.npz`，
形状为 `(采样点数, 1)`，电压 **mV**，128 Hz，至少 20 小时。
只接受 Lifecard CF 设备和论文的 modified Lead II 电极配置。
不能把普通十二导联截图、PDF 报告、手表短片段或其他导联当成输入。
不猜单位、不自动选导联、不补缺失测量；论文规定的末尾时长补零除外。

测量表 `item,value,unit` 必需项：

| item | 示例格式 | 含义 |
|---|---|---|
| age | `65,a` | 实足年龄；也可通过 `--age` 提供，至少 18 岁 |
| sample_interval_s | `0.0078125,s` | 精确对应 128 Hz |
| prior_hf | `0,1` | 确认记录前无心衰；未知不能填 0 |

以上年龄只是输入格式示例，不是论文病例或验证期望值。

## 执行

用 Python 3.11–3.12 环境安装 `scripts/requirements.txt`（PyTorch 2.2.2 的 CPU wheel 亦可）。
代理执行：

```bash
python3 scripts/personal_report.py --ecg /path/to/holter.npy --ecg-unit mV --lead modified-ii --device lifecard-cf --measurements /path/to/metadata.csv --out /path/to/out
```

脚本自动获取固定提交的公开模型并验证 SHA256。默认缓存于
`~/.cache/longevity-skills/deephhf/<commit>/`，可用 `DEEPHHF_CACHE` 指定可写目录。
原始 ECG 只在本地计算。不要向用户索要模型、论文 PDF、补充表、训练队列或 GitHub 文件。
若公共权重下载失败，由代理重试或修复缓存；不要让用户重新测量。

退出码 0 为完成，3 为输入缺失或不合规（查看 `out/problems.json`），2 为模型获取或运行失败。
每次运行清除旧结果，避免把上次分数当作本次结果。

## 结果与范围

读取 `out/report.md`、`out/result.json` 和 `out/run.json`。中文报告以论文卡片开头，
保留暂定状态与校准缺口。原始分数不可改写为五年风险百分比。
高分不等于确诊，低分不保证不会发生心衰。
不生成注意力解释图或治疗建议。原始 ECG 不能作为生活方式目标，故无 `--targets` 或 levers。

每份报告必须原样保留：

边界: 本报告仅复算研究模型的原始分数和风险分层，不是心衰诊断或个人五年绝对风险；不适用于已有心衰者，也未验证其他设备、导联或一般人群。不能据此开始、停止或调整药物。

测试先记录作者 README 的两例分类标签，再检查完整推理；这些标签不是论文的数值例题。
