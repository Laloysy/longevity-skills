# 工程验证记录

2026-12-03，在隔离 Python 3.12 环境中核查，安装 NumPy、SciPy、PyTorch CPU 和 pytest。
这些结果不构成论文数字示例复现或临床有效性验证，`validation.status` 保持 `draft`。

- 真实权重已从 GitHub LFS 下载：123116567 字节，SHA-256 与公开 LFS 指针一致。
- 使用公开 Net1D 架构和本技能配置执行 `load_state_dict(strict=True)` 成功，无缺失或
  多余参数；网络参数总数为 30,666,289。未因上游 `strict=False` 而容忍随机初始化参数。
- 合成的完整十二导联信号使用固定随机种子，只用于工程一致性测试，不是患者 ECG。
  从固定提交的 ECGFounder `util.py` 解析并执行原始 `filter_bandpass` 函数，再调用
  固定提交 ECG-age `inference.py::preprocess_ecg`，与本技能的预处理数组逐点完全相等。
- 独立调用作者 `build_model` 与 `predict` 得到对照预测；本技能完整模型及 CLI 写出的
  `result.json` 均在 1e-5 年工程容差内一致。没有把本脚本预测数值写成论文期望值。
- 测试覆盖原文 Figure 2 的 ±6 年端点、缺项、错单位、采样不兼容、超范围与非数字年龄、
  不完整波形、NaN、平直导联、导联顺序、未知电压单位、已滤波状态、对象数组、损坏 NPZ、
  缓存篡改拦截、论文卡片和边界、失败重跑清空旧结果。

完整权重测试为 `tests/test_runtime.py::test_full_checkpoint_matches_published_upstream_and_cli`。
普通离线测试不下载 123 MB 权重；未设置以下本地路径时只跳过这项集成测试。
本次流水线验证已设置三个路径并实际执行，未跳过：

| 环境变量 | 需要的本地内容 |
|---|---|
| `ECG_AGE_TEST_CACHE` | 已核验的 `net1d.py` 与 `ecg_age_model.pth` |
| `ECG_AGE_REFERENCE_ROOT` | 合同中固定提交的 ECG-age 克隆 |
| `ECG_FOUNDER_REFERENCE_ROOT` | 合同中固定提交的 ECGFounder 克隆 |

临床复现仍缺少论文公开的完整个人数字波形与对应预测年龄；随机 demo、
Table 1 人群年龄均值、Figure S1 汇总指标都不能代替这一项。
