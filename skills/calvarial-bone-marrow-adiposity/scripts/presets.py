"""Published constants: Methods, ANN QC; upstream v1.2 inference/R scripts."""
N_LAYERS = 50
STEP_MM = 0.5
MAX_INTENSITY = 255
VERTEX_SUM_CUTOFF = 1000  # computeAuxiliaryFiles.r: strictly greater
MIN_VERTICES = 5000
MAX_OB_SD = 30
MD_CUTOFF = 25
MAX_OUTLIER_PERCENT = 0.5
COMMIT = "d33e4009afb47dedba73de94fb34d55b4fdb770c"
BOUNDARY = "这是颅骨骨髓 T1 信号的半定量脂肪代理值，不是脂肪百分比、骨龄、骨密度或疾病风险；不能据此诊断，也不能据此开始或停止任何药物。"
