# 验证记录（不是论文示例复现）

2026-11-30，本机构建环境 Python 3.12、NumPy 1.26.4、TensorFlow CPU 2.16.2。

模型来源固定于 v1.2 的 `NNmodels/2021-02-11`。已从 TensorFlow checkpoint 逐字节数值复制 4 组 kernel/bias（float32），网络形状在 provenance.json 中列明。原 SavedModel 在现代 `tf.saved_model.load` 路径因历史 optimizer slot 恢复机制报错；使用 TensorFlow 的 `compat.v1.saved_model.loader.load` 成功加载原始 serving 图。日常推理不依赖 TensorFlow，也不需要修改原始网络。

以 NumPy `default_rng(41)` 生成 5000×50 的 uniform(0,255) 合成输入，按照作者脚本除以 255、补 100 个零，将原始 serving 图与本技能推理逐项比较。连续边界最大绝对差为 **7.62939453125e-06 层**（验证容差 0.0001 层）；截断、舍入后的所有 **30,000 个边界完全一致**。这是针对独立原始执行图的工程移植核查，不是从本技能输出制造的期望结果，也不衡量 MRI 的定位精度。

可重做：安装 TensorFlow 后，运行 `python scripts/verify_export.py /path/to/upstream/000_simulateAndTrainNN/NNmodels/2021-02-11`；脚本首先检查原模型散列，然后现场调用原始图与移植实现比较，不下载任何患者数据。

`tests/test_manifest.py` 检查发布参数、错误输入退出码及报告、转置读取、确定性、等权均值与 result.json、奇异质控和不足顶点。合成均值测试的预期由逐行闭区间算术定义计算，不是论文里的个人读数，也不作为 `reproduced` 证据。

没有完成真实 MRI 的 FreeSurfer/FSL/MATLAB 端到端运行；没有获得论文图中各示例对应的原始强度矩阵。因此 validation 保持 draft。
