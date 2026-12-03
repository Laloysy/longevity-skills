# 来源与逐文件核查

核查日期：2026-12-04。无用户指定的本地文献缓存。

文章页、全文、补充材料页及Data/Code页：

- [文章页](https://www.medrxiv.org/content/10.64898/2026.06.01.26354629v1)
- [全文](https://www.medrxiv.org/content/10.64898/2026.06.01.26354629v1.full)
- [补充材料清单](https://www.medrxiv.org/content/10.64898/2026.06.01.26354629v1.supplementary-material)
- [Data/Code](https://www.medrxiv.org/node/1231261.external-links.html)
- [Europe PMC出版类型记录](https://europepmc.org/article/PPR/PPR1246897)

获取说明：medRxiv直接HTML/PDF/补充下载返回Cloudflare验证页或HTTP 403；浏览器也停留在验证页。通过Jina Reader对以上公开全文、补充材料页和其列出的全部9个补充文件进行文本转换并成功读取，包括Excel的30张工作表。未获得原始二进制工作簿；系数按转换后表30保留的完整小数转录。这里不声称已对二进制单元格或全部图像像素独立核对。Jina是获取中介，科学内容来源仍是表中所链接的medRxiv原文件。

原始文章、补充文件全文及转换缓存均未复制进仓库，只存必要的模型数值、来源说明和表结构。表30提取出的所有310行（截距+309个唯一CpG）均能按Feature/Weight解析，没有丢弃未识别行。数值未重新估计。

## 逐文件记录

| 文件 | 公开地址 | 已读内容与计算用途 |
|---|---|---|
| Supplementary Material（补充方法） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC1/embed/media-1.pdf?download=true) | 已读补充方法；第9–10页给出甲基化质控、dasen标准化、共同CpG筛选及弹性网训练。 |
| Supplementary Figure 1（MultiAge直方图） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC2/embed/media-2.jpg?download=true) | 转换结果识别为直方图；正文图注明确为BASE-II表型MultiAge分布，无配对个人预测输入。未对图像像素复核。 |
| Supplementary Figure 2（基线关联森林图） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC3/embed/media-3.pdf?download=true) | 已读转换文本；无完整个人β值及预测配对示例。 |
| Supplementary Figure 3（留出集模型比较） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC4/embed/media-4.pdf?download=true) | 已读转换文本；无完整个人β值及预测配对示例。 |
| Supplementary Figure 4（样本流程图） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC5/embed/media-5.pptx?download=true) | 已读转换文本；无完整个人β值及预测配对示例。 |
| Supplementary Figure 5（聚合方法比较） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC6/embed/media-6.pdf?download=true) | 已读转换文本；无完整个人β值及预测配对示例。 |
| Supplementary Figure 6（纵向关联） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC7/embed/media-7.pdf?download=true) | 已读转换文本；无完整个人β值及预测配对示例。 |
| Supplementary Figure 7（新发结局及死亡） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC8/embed/media-8.pdf?download=true) | 已读转换文本；无完整个人β值及预测配对示例。 |
| Supplementary Tables 1–30（表30为模型参数） | [原文件](https://www.medrxiv.org/content/medrxiv/early/2026/06/05/2026.06.01.26354629/DC9/embed/media-9.xlsx?download=true) | 已读全部30张表的结构与内容；表30列名Feature、Weight，1个截距+309项权重。 |

## 工作表列名与用途

表标题与列名取自工作簿的文本转换；重复表头中相邻单元格可能连写。

| 表号 | 原表列名（提取） |
|---|---|
| 1 | Variable Level n (men)Mean / n (%) (men)SD (men)Min (men)Max (men)n (women)Mean / n (%) (women)SD (women)Min (women)Max (women) |
| 2 | Variable Level n Mean / n (%)SD Min Max n (men)Mean / n (%) (men)SD (men)Min (men)Max (men)n (women)Mean / n (%) (women)SD (women)Min (women)Max (women) |
| 3 | Biomarker Coefficient lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars adj. R2 Model sex |
| 4 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars AUC Model sex |
| 5 | Outcome Biomarker Coefficient lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars adj. R2 Model sex |
| 6 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars AUC Model sex |
| 7 | Outcome Biomarker OR lower 95%CI upper 95%CI AUC p-value FDR-adjusted p-value FDR-adjusted pstars Model n sex |
| 8 | Biomarker HR lower 95%CI upper 95%CI C-Index p-value FDR-adjusted p-value FDR-adjusted pstars Model sex |
| 9 | Variable Level n Mean / n (%)SD Min Max n (men)Mean / n (%) (men)SD (men)Min (men)Max (men)n (women)Mean / n (%) (women)SD (women)Min (women)Max (women) |
| 10 | Outcome Biomarker Coefficient lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars adj. R2 Model |
| 11 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars AUC Model |
| 12 | Variable Level n Mean / n (%)SD Min Max n (women)Mean / n (%) (women)SD (women)Min (women)Max (women)n (men)Mean / n (%) (men)SD (men)Min (men)Max (men) |
| 13 | Variable Level n Mean / n (%)SD Min Max n (women)Mean / n (%) (women)SD (women)Min (women)Max (women)n (men)Mean / n (%) (men)SD (men)Min (men)Max (men) |
| 14 | Variable Level n Mean / n (%)SD Min Max n (women)Mean / n (%) (women)SD (women)Min (women)Max (women)n (men)Mean / n (%) (men)SD (men)Min (men)Max (men) |
| 15 | Variable Level n Mean / n (%)SD Min Max n (women)Mean / n (%) (women)SD (women)Min (women)Max (women)n (men)Mean / n (%) (men)SD (men)Min (men)Max (men) |
| 16 | Variable Level n Mean / n (%)SD Min Max n (women)Mean / n (%) (women)SD (women)Min (women)Max (women)n (men)Mean / n (%) (men)SD (men)Min (men)Max (men) |
| 17 | Outcome Biomarker Coefficient lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 18 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 19 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 20 | Outcome Biomarker Coefficient lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 21 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 22 | Outcome Biomarker Coefficient lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 23 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 24 | Outcome Biomarker Coefficient lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 25 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 26 | Outcome Biomarker Coefficient lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n Model sex |
| 27 | Biomarker HR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars n (deaths)Model sex Study |
| 28 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars AUC Model sex |
| 29 | Outcome Biomarker OR lower 95%CI upper 95%CI p-value FDR-adjusted p-value FDR-adjusted pstars AUC Model sex |
| 30 | Feature Weight |

表1–2、9、12–16是描述统计；表3–8、10–11、17–29是队列关联或敏感性分析；表30是独立线性模型系数，没有β值输入列、个人ID或个人预测输出列。补充方法的BASE-II baseline variables表为Variables / Description，提供变量测量说明，未提供个人完整甲基化示例。

## 数据与代码核查

全文和Data/Code页将模型系数指向补充表30；未列出MultiAgeEpi的GitHub、Zenodo或OSF代码/示例。正文提到methylCIPHER、Biolearn和Horvath网站是用于比较时钟，不是MultiAgeEpi系数的替代来源，没有把其他时钟当本模型实现。

BASE-II、KORA FF4/KORA Age、SHIP-TREND及BiDirect个体级数据均为需申请或受限访问。数据可用性说明指向BASE-II data-documentation、KORA项目协议门户、SHIP数据申请门户及BiDirect项目页；本次没有申请或下载受限个人数据，也没有声称对这些原始数据复现。

## 冻结与许可

`data/table30_weights.csv`为表30数值转录，保留Feature、Weight列名及所有显示的小数。来源：Vetter等，medRxiv，2026，DOI 10.64898/2026.06.01.26354629。原预印本及补充材料声明CC BY-NC 4.0，需署名且仅限非商业复用；此转录不改变原许可。SHA-256写入skill.json的data_files并由测试核对。

转换文本的表30来源指纹（不是原始xlsx文件的哈希）：

```text
b269981769bd925dc3f23f4cb6d79149253d223ddecb39cbdab40c23692cda71
```
