# 方法合同与可行性核查

1. 用户提供自己的原始单导联 ECG 文件、明确的电压单位和采样间隔、设备和电极位置、记录时年龄及既往心衰状态；文件必须来自研究采集配置，连续至少 20 小时。
2. 技能自动获取作者公开模型权重，固定提交和 SHA256；自带两份公开示例用于测试。用户不需要找论文、训练队列或模型参数。
3. 报告只允许说原始 DeepHHF 分数及作者阈值定义的分层，不输出个人五年绝对概率、诊断、治疗效果、注意力解释、用药或生活方式目标。

用户的流水线任务已授权创建技能；本合同是该范围内的实施记录。
论文：Zvuloni 等，npj Digital Medicine 9:486（2026），DOI 10.1038/s41746-026-02835-8。

## 已打开的材料（2026-12-04）

- Nature 文章 HTML 全文及正式 PDF，正文 Table 1、Fig. 1–6。
- 唯一附件 `41746_2026_2835_MOESM1_ESM.pdf`（17 页，印刷页 17–33）：A.1、A.2，Supplementary Fig. 1–11，Table A1–A4。架构图和作为图片嵌入的 Table A3 另行渲染查看。
- 作者仓库 https://github.com/EranZvuloni/DeepHHF ，提交 `01faeadf72329057caa9bc749529449820e689c0`：README、main.py、preprocess_components.py、model_components.py、explainability.py、environment.yml、GPL-3.0 LICENSE、architecture.png、model/model_state.pth、全部四个 Holter NPZ 和 daytime_starts.npy。
- README 链接的 Zenodo DOI `10.5281/zenodo.15864755`：页面与 API 均访问失败（403），未取得独立归档，不能声称其没有额外文件；本技能固定可读取的 GitHub 版本。
- 期刊 Code availability 仍写 URL upon publication；通过 GitHub 仓库搜索定位到第一作者仓库。作者 AIMLab 论文介绍页也已打开。
- Data availability 说完整 TLHE 原始数据须经 Leumit 数据转移协议申请，并说 Source Data 随文提供；实际文章页面未列出独立 Source Data 下载链接。没有用未取得的全队列声称复现 AUROC。
- 本机没有用户指定的图书馆缓存；下载的论文和附件只保留在工作区外，不收入技能目录。

## 计算常数出处

| 计算环节 | 数值或规则 | 一手出处 |
|---|---|---|
| 采样 | 128 Hz；间隔 1/128=0.0078125 s | Methods，Technion-Leumit Holter ECG dataset elaboration；Preprocessor |
| 电压 | ±5 mV；已标定的 mV 输入，不归一化 | Methods；explainability.py 的 ECG (mV) 轴，绘制传入 signal 无额外缩放 |
| 导联 | 胸骨右缘第二肋负极、左腋前线第六肋正极 | Methods，设备段及 preprocessing 段 |
| 时长 | 少于 20 小时排除；末尾截断或补零至 24 小时 | Methods，排除与预处理；ApplyConstantLength |
| 窗口 | 30 秒=3840 点；每 2 分钟取一窗；720 窗 | Methods；Supplementary A.2；SegmentSample |
| 偏移 | 每个两分钟段共享同一随机偏移；randint 上界为 segment-window-1（不含上界） | preprocess_components.py，SegmentSample |
| 网络 | strides [2,4,6,8]、filters 32、首层 kernel 3、d_model 512、nhead 16、layers 4、feedforward 2048、dropout 0.15000000000000002 | main.py，model_parameters；model_components.py |
| 权重 | 151 个 state_dict 项（含缓冲区）；13,072,193 个可训练参数 | model_state.pth，严格加载与参数计数；此为检查所得，不是论文复现数值 |
| 分层 | LOW ≤0.50390625；MODERATE >0.50390625 且 ≤0.8046875；HIGH >0.8046875 | main.py，moderate_th、high_th 及严格 > 分支 |
| 输出 | 最终 logit 取 sigmoid | main.py，Predict |
| 精度 | 输入先转 bfloat16；CPU 再转 float32，模型 eval | BasicHolterTransform；main.py CPU 分支 |

权重 SHA256：`faa8ae3f3416d270f09513add85018f5bfbeb84dd9d1744af011b51eb26bc152`。
下载 URL：`https://raw.githubusercontent.com/EranZvuloni/DeepHHF/01faeadf72329057caa9bc749529449820e689c0/model/model_state.pth`。
权重与架构严格匹配后才实现个人报告；不需要缺失的校准回归来计算本合同限定的原始分数。

## 本地实现选择及与原文差异

- 作者推理每次随机抽取窗口，未固定种子。为让同一输入可重跑，使用 RandomState(0)，保留作者完全相同的偏移分布；0 是本地运行约定，不是论文常数或拟合值。实际偏移记录在 run.json。分层接近阈值时可能受窗口抽样影响，不能解释成临床确定性。
- 使用 CPU float32（保留作者先 bfloat16 量化输入的步骤）。卷积在 eval 模式分批处理 32 个窗口，避免一次展开全天窗口的高内存峰值；再一次处理完整 720 窗 Transformer。32 是执行批大小，不改变权重、窗口或数学运算。用公开样本对照作者完整 forward 验证等价性。
- 模型初始化用一个窗口推导参数形状，再把无参数平均池化宽度改回 720；不改变模型参数。严格加载禁止缺失或新增权重。
- Supplementary Fig. 9 首层画 kernel 7，caption 写三个 Transformer encoder，但图中实际画四个；代码与权重是 kernel 3、四层。按公开权重匹配版本实现，不能声称逐项复现该示意图。
- 正文 Post-hoc calibration 提到逻辑回归校准；没有给出系数、截距或可加载校准器。正文 Discussion 还称模型用于排序而非校准绝对风险。约 7% 和 18% 只是校准后操作点，不能用于反推整条映射；本技能完全不实现此映射。
- 电压是非标量二进制波形的元数据，`schema/units.json` 没有电压单位：文件键 ecg_mv 的 note_zh 和必填 ecg_unit 明确 mV；不把 mV 错写成其他已有单位。文件幅度范围在 manifest 中机器声明并校验，仅接受 mV、换算因子 1；其他单位退出 3。标量采样间隔用已有 s 单位，年龄用 a。
- 年龄 18 为论文纳入界限，120 为本地输入合理性上限，不声称是研究最大年龄。既往心衰必须明确为 0。设备和导联限制来自外推边界；不是模型额外特征。
- 没有可设生活方式目标的模型输入；编辑心电波形不等于健康干预，故不实现 --targets/levers。

## 先写测试与验证状态

先写 `tests/test_manifest.py`，记录作者 README 明示的标签：33217、24625 是 HF 且 HIGH；4623、15740 是 non-HF 且 LOW。冻结 4623 和 33217 的原始 NPZ，哈希见 skill.json；测试检查其输出分层，不把本次得到的数值记为期望值。
正文 Fig. 5 是单例解释图，没有明确原始文件对应关系和个人预测值；正文与全部补充表未给 ECG→预测数值对。README 也只给类别。因此 `validation.status=draft`，不以常数相等、窗口数、参数计数或公开类别测试冒充论文数值复现。

无常数拟合、无第三方输出拟合、无校准系数反推。

## 本次工程核验

在 CPU PyTorch 2.2.2、NumPy 1.26.4 环境完成 16 项测试；四个公开样本在固定种子下均匹配 README 高/低标签。另以样本 4623 对照未经修改的作者完整 forward 与本实现分批推理，两者输出差为 0；这只是实现一致性核验，不是论文数值例题。测试报告的年龄 65 是运行适用范围门控的示例元数据，不是公开样本患者的真实年龄，也不进入模型。

固定 GitHub URL 的首次下载也已实际完成，文件为 31,328,197 字节，SHA256 与冻结值一致。
