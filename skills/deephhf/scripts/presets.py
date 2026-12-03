"""Constants from Methods and author main.py at commit 01faeadf72329057caa9bc749529449820e689c0."""
FS = 128
WINDOW_SAMPLES = 3840
WINDOWS = 720
SEGMENT_SAMPLES = FS * 120
DAY_SAMPLES = FS * 60 * 60 * 24
MIN_SAMPLES = FS * 60 * 60 * 20
MAX_ABS_MV = 5
MODERATE_THRESHOLD = 0.50390625
HIGH_THRESHOLD = 0.8046875
# Local reproducibility choice, not a learned or paper-derived constant.
SAMPLING_SEED = 0
MODEL_PARAMETERS = dict(encoder_only=False, compact_strides=[2,4,6,8],
    compact_filters=32, compact_kernel=3, d_model=512, nhead=16, num_layers=4,
    dim_feedforward=2048, dropout_p=0.15000000000000002)
TITLE = 'DeepHHF 动态心电图风险分层'
BOUNDARY = ('本报告仅复算研究模型的原始分数和风险分层，不是心衰诊断或个人五年绝对风险；'
            '不适用于已有心衰者，也未验证其他设备、导联或一般人群。不能据此开始、停止或调整药物。')


def risk_group(score):
    if score > HIGH_THRESHOLD:
        return 'HIGH'
    if score > MODERATE_THRESHOLD:
        return 'MODERATE'
    return 'LOW'
