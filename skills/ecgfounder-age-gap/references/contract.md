# 产品合同与计算来源

1. 用户提供自己的原始十二导联数字 ECG（500 Hz、10 秒）、真实导联及电压单位元数据、采样信息表和检查当时年龄。
2. 技能自动取得固定版本公开网络架构与年龄回归权重，核验后保存在用户缓存中；无需用户取得训练队列或补充材料。
3. 报告只给模型 ECG 年龄、原始年龄差与英国队列 ±6 年分档；不计算中国外部队列校准分数、个人事件概率、寿命或干预收益。

用户已授权流水线创建技能；以上是该范围内的具体实现合同。

## 可行性核查（实现之前完成）

核对的是 Huang 等 medRxiv 2026 的 v3（2026-07-08），DOI
10.64898/2026.03.24.26349186。机器没有用户指定的图书馆缓存。
直接访问 medRxiv 受到 403 拦截，已通过 Jina 取得同一 v3 全文 HTML 和源 XML，
并从 medRxiv 原图经 images.weserv.nl 取得 Tables 1–4、Figures 1、2、5 和附录
Figure S1，逐图阅读。文章和 supplementary-material 入口未列出另行下载的
Supplementary Tables、eMethods、ZIP、Zenodo 或 OSF 文件；正文附录只有 Figure S1。
没有将访问失败的 PDF 或缺失的表格转换当作空内容。原文、图片和权重均不随仓库分发。

| 计算项 | 精确来源 | 实现 |
|---|---|---|
| 12 导联顺序、500 Hz、5000 点 | ECG-age README 的 Input Format；正文 Model Architecture | `presets.LEADS`、`SAMPLE_RATE_HZ`、`SAMPLES` |
| 50 Hz 陷波，Q=30 | ECGFounder `util.py::filter_bandpass`；正文列出 50 Hz | SciPy `iirnotch`、逐导联 `filtfilt` |
| 0.67–40 Hz，4 阶 Butterworth | 同上；正文 ECG Signal Preprocessing | `butter`、`filtfilt` |
| 基线中值窗口 int(0.4×fs)+1，偶数再加 1 | 同上 | 500 Hz 时 201 点，逐导联减中值滤波基线 |
| float32、逐导联均值及总体标准差标准化 | ECG-age `inference.py::preprocess_ecg` | 严格固定长度后按上游顺序标准化；不保留其自动截断补零行为 |
| Net1D 架构所有参数，BN 与 dropout 均关闭 | ECG-age `inference.py::build_model`、`model/net1d.py` | `presets.MODEL_CONFIG`；使用公开架构文件 |
| 年龄回归权重 | ECG-age `checkpoints/ecg_age_model.pth` | 完整 Git LFS 对象，123116567 字节，`weights_only=True`、`strict=True` 加载 |
| Gap = Age AI − Age Calendar | 正文 Definition of AI-ECG Age Gap | 检查时实足年龄相减 |
| <−6、[−6,6]、>6 年 | 同上、Figure 2、Table 3 注释 | 严格不等号，端点属于预测相近组 |

ECG-age 固定提交：`284ed662fc760847055b328a7b23b941872f999a`。
ECGFounder 预处理固定提交：`04edac702b61c91face519774ddcc0cd712fef23`。

| 资源 | SHA-256 |
|---|---|
| ECG-age model/net1d.py | be35cc6df524a3982ad26899e81cee46f43bc120bac5d0dbd58575977feb42a3 |
| ECG-age checkpoints/ecg_age_model.pth | e71753f629ad1d292b238282de67578131cb83e08e91343b93038c477f8cb10f |
| ECG-age inference.py（核查参照） | adc3891c5bdc61e251c27eab5ba71cdb4e51e6f572be19077f45c507757da939 |
| ECGFounder util.py（核查参照） | 79972b6c8e769f75e1fa766879ce7de50125e621fb0b0dcce1af45e3bfac4184 |

资源 URL 在 `presets.ASSETS` 中完整锁定。ECG-age 未提供独立许可文件；不把其代码
或权重复制入技能，仅使用上游公开下载。所有个人波形留在本地。

## 输入约定

采样信息经 `skillkit.collect_file` 读取、匹配别名及换算；2 ms × 0.001 = 0.002 s。
清单中 0.0001–0.1 s 是元数据的宽泛合理性检查，随后单独严格核验 0.002 s；
该宽范围不是允许模型使用其他采样率。
500 Hz 是适配要求，不是正常生理范围。18–110 年是输入错误检查范围，
不是论文完整训练年龄范围；论文只描述年龄主要集中在 50–69 岁，Figure S1
不能据此推断精确入选上下限。外部队列 18–80 岁也不能作为本技能的验证范围。

导联顺序、缺失、非有限值、平直导联、形状、单位及预处理状态均显式检查。
这些检查不能判定所有伪差；不引入论文未发表的信号质量评分或振幅正常范围。
V、mV、uV 是同一波形的正比例尺度，线性滤波后逐导联 z 标准化消除尺度；
脚本不读取绝对振幅作为模型特征，不猜数字 ADC 计数的增益。
已经滤波或滤波历史未知的波形不能标记 raw 后重复处理。

缺项、错误格式、单位、年龄或采样条件退出 3，输出 `problems.json`、带论文卡片
和边界的失败报告、全空 `result.json`。依赖、下载、校验或模型运行失败退出 4。
成功或失败重跑会清除旧输出，避免误用上次结果。

## 未实现的参数与验证缺口

外部队列先按年龄回归模型预测年龄，取残差，再在各自队列内标准化；
正文公式只给定义，Table 4 只有 OR/HR、CI 和 P 值，未给年龄回归截距、斜率、
残差均值及标准差。公开 ECG-age 代码也没有校准函数。这些常数不影响原始年龄差
的计算，但不能将原始年龄差当作中国队列校准指标。不拟合第三方输出来补齐。
研究没有发表可计算个人绝对事件风险的完整 Cox 系数和基线生存率。

Figure 5 是十二导联显著性图，正文只描述女性处于 50 多岁、预测 60 多岁、差约
11 年；没有精确年龄对和原始数字波形。Figure S1 只有相关性和 MAE 汇总，
不能逐例复算。Tables 1–4 分别为基线和关联统计，不是给定波形的预测值表。
ECG-age 的 demo 使用未固定的随机输入，没有印出可引用的预测值，也无真实样本。
因此 `validation.status=draft`，不把阈值检查或合成信号的工程测试称为论文示例复现。

阈值测试先于实现编写，明确核对 Figure 2 的 −6 和 6 年端点。
报告序列化测试用 Table 1 的 63.94 作为纯测试标记，不把它说成预测年龄。
完整权重与作者推理实现的一致性核查另记于 `validation-log.md`；其期望值来自
独立调用作者代码，不冻结本脚本输出冒充原文数字。

波形并非可以直接设定的生活方式目标，论文也没有干预模型，因此不提供
`--targets` 或 `levers.json`。
