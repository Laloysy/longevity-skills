# 证据与来源审计

论文：Kaufmann 等，Estimating bone marrow adiposity from head MRI and identifying its genetic architecture，eLife，DOI 10.7554/elife.101499。正式发表版网页、Europe PMC XML、Crossref 日期为 **2026-11-04**；期刊 PDF 页脚保留 **2024;13:RP101499**（最早 reviewed preprint 的卷年），存在版本引用差异。技能依用户指定的正式版及当前网页引用统一登记 2026，不把 2024 预印本当作本次核查的最终论文。

研究设计：MRI 测量方法开发、模拟验证、人的横断面分析/重测与双生子分析、GWAS，并再分析既有小鼠单细胞数据。不是治疗随机试验，HRT 相关为观察性关联。

全部分析样本组：

- 模拟：336 种头型，每种 5000 个顶点（骨髓强度 7 档、骨厚度 6 档、皮下脂肪厚度 8 档）。这不是人体受试者数。
- HNU/CoRR：30 名 20–30 岁健康成人，女性占一半，每人 10 次扫描，共 300 次；Figure 1 称 13 次未通过 QC，其中 11 次因顶点不足。
- MICA-MICs：定量 T1/MP2RAGE 比较；Appendix 1 figure 10 报年龄 29.54±5.62 岁。本文 Methods 未明确写出该分析的样本数，不从外部数据集总人数推定实际纳入人数。
- HCP：430 名双生子；男性 174（114 名 MZ、60 名 DZ），女性 256（160 名 MZ、96 名 DZ）；男性 22–34 岁、女性 26–36 岁。这些数字是个体数，不是双生子对数。
- UK Biobank 影像：42,068 次进入流程，420 次无输出，2234 次少于 5000 顶点，余 39,414；后续 QC 后 39,207。GWAS 发现组 33,042 白人英国受试者（男 16,140，女 16,902），复制组 4958（男 2338，女 2620）。不能把影像 QC 总数等同最终 GWAS 总数。
- 头部 BMD 子样本：29,093（男 14,262，女 14,831）。骨质疏松比较：220 名 ICD-10 M80–82 病例，对照 30,127 名无 M 类诊断者。
- 既有小鼠数据：7585 个细胞，来自 1 与 1.5 月龄雄性 Col2:Td 小鼠的 endosteal Td+ 骨髓细胞；未新做小鼠给药试验。

物种：人（human，Homo sapiens）；小鼠（mouse，Mus musculus）。正文标签 Research organism 仅写 Human，但本文实际再分析了小鼠细胞，因此 manifest 列出两者。长颈鹿等为引用背景，不加入本研究实验物种。

利益冲突：正式版 XML author-notes 声明 “No competing interests declared.”；研究资助来源列在 Acknowledgements，包括 RCN、EU H2020、South-Eastern Norway Regional Health Authority 等。

| 论文声称什么 | 全文/附录实际有什么 | 公开代码实际算什么 | 同名或邻近方法 |
|---|---|---|---|
| T1 信号可作为颅骨骨髓脂肪的代理 | Methods 的预处理、ANN、QC；Figure 1 定位与验证；Appendix 1 图 1–12 | run_predBM.py 使用成品权重找六个边界；R 程序求每点及全局平均强度 | 不等于 Dixon 脂肪分数、MRS 脂肪定量或全身骨髓脂肪 |
| 性别和年龄轨迹不同 | Figure 2 群体 GAM 曲线，未公开个人年龄百分位校准 | 本技能仅报告测量，不将曲线拟合成骨龄 | 不是脑龄模型或全身器官时钟 |
| 骨髓信号与 BMD 相关 | Appendix 1 table 2 回归系数；figure 11 相关；figure 12 病例对照 | 没有将其用于个人 BMD 诊断 | 不是 DXA 或 FRAX |
| 41 个 GWAS 位点与多个性状遗传相关 | Table 1、Appendix 1 tables 3–6、9；GWAS 汇总文件 | 遗传分析是队列研究；推理网络不读 SNP | 不是个人遗传风险或帕金森病预测 |
| 基因与分化/脂质负荷有关 | Figure 4、小鼠表达表 7–8 | 已有单细胞数据的机制分析不参与个人信号计算 | 小鼠机制关联不构成人的治疗效应 |

## 打开过的材料（2026-11-30）

- eLife [文章页](https://elifesciences.org/articles/101499)：直接访问遇到 client challenge；[图表与附加文件页](https://elifesciences.org/articles/101499/figures)可读，列 19 figures、10 tables、1 additional file。
- [Europe PMC 正式版全文 XML](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC13734677/fullTextXML)：全文及内嵌 Appendix 1 已下载到临时目录读取。[期刊 PDF](https://cdn.elifesciences.org/articles/101499/elife-101499-v1.pdf)也已下载并抽取文字。未将全文/PDF 复制到技能。
- 唯一独立附件 [MDAR checklist DOCX](https://cdn.elifesciences.org/articles/101499/elife-101499-mdarchecklist1-v1.docx)：已打开所有 document.xml 文本；指向正文报告要求，无模型系数表。
- Appendix 1 的图 1–14 与表 1–9 在全文内，不另有未下载的 Supplementary Tables 文件。图表数据以全文/期刊图表页为准；未从热图反推强度数组。
- [作者代码](https://github.com/comgen/boneMarrowLocalisationT1wMRI)：完整克隆；检查 README.md、000_README.pdf/docx、R 模拟脚本、训练 notebook、三份强度提取脚本、Python 推理、R 汇总、三份 SavedModel 文件及许可证。固定 release **v1.2 / d33e4009afb47dedba73de94fb34d55b4fdb770c**；最新 HEAD 8446a33865e4937b202e6d73d7e630ab30ce86ac 增加 core metrics/性能修改，不用于新定义个人读数。
- [v1.2 GWAS 数据](https://github.com/comgen/boneMarrowLocalisationT1wMRI/releases/tag/v1.2)：下载 216,255,951 字节压缩文件并读取列名和数据行；只在临时目录。列为 SNP、CHR、BP、PVAL、A1、A2、N、BETA、SE、Z；不是 BMA 网络权重或个人影像验证集。
- 文中 Hughes 2024 [Software Heritage 存档](https://archive.softwareheritage.org/swh:1:dir:a38174759b63b2534a016337af119bde5bc1a607)：访问工具报不可达；原仓库完整历史可读，未将存档不可达写成“模型未公开”。
- FUMA [153909](https://fuma.ctglab.nl/browse/153909)、[153916](https://fuma.ctglab.nl/browse/153916)、[153914](https://fuma.ctglab.nl/browse/153914)：尝试全部入口；联合分析页静态层只显示加载框架，性别分组入口报不可达。不能声称读过这些动态页面的结果文件；论文表及公开联合 GWAS 压缩文件可读，个人 BMA 不依赖 FUMA。
- [HNU/CoRR](https://doi.org/10.15387/fcp_indi.corr.hnu1) 元数据可读，下载需 NITRC 账号与项目注册；[MICA-MICs](https://portal.conp.ca/dataset?id=projects/mica-mics) 数据集页可读；[HCP](https://db.humanconnectome.org) 与 [UK Biobank](https://www.ukbiobank.ac.uk) 访问入口已检查。没有下载/再发布这些参与者影像，也不声称复现队列统计量。
- [SCP1017](https://singlecell.broadinstitute.org/single_cell/study/SCP1017) 数据页可读，标明 7585 个细胞；个体 BMA 不需下载该鼠表达矩阵。辅助 GWAS 工具 LDSC、MiXeR、python_convert 的 GitHub 入口已检查；不是神经网络推理依赖。

## 内部不一致，不转写为个人结论

正文 BMD 段称加入 BMA 后 R² 增加 7 倍，附录表 2 则给出女性 0.071→0.303 并称约 4 倍；本文引言写 12 个关联性状而 Table 1 列 13 个。Appendix 1 table 3 的发现组平均年龄为 64.33，Methods 写 64.9。以上均不用于本技能数值计算，不补齐、不拟合。网络结构与阈值边界差异单独记于 contract.md。
