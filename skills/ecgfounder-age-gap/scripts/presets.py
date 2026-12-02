"""Published model settings; provenance and scope in references/contract.md."""

LEADS = ("I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6")
SAMPLE_RATE_HZ = 500
SAMPLE_INTERVAL_S = 1 / SAMPLE_RATE_HZ
SAMPLE_INTERVAL_SANITY_RANGE = (0.0001, 0.1)
SAMPLES = 5000
GAP_THRESHOLD_YEARS = 6
# Broad input sanity limits, not an assertion of the training age range.
ACCEPTED_AGE_RANGE = (18, 110)
NOTCH_HZ, NOTCH_Q = 50, 30
BANDPASS_HZ, BANDPASS_ORDER = (0.67, 40), 4
MEDIAN_WINDOW_SECONDS = 0.4
MODEL_CONFIG = dict(
    in_channels=12, base_filters=64, ratio=1,
    filter_list=[64, 160, 160, 400, 400, 1024, 1024],
    m_blocks_list=[2, 2, 2, 3, 3, 4, 4], kernel_size=16, stride=2,
    groups_width=16, verbose=False, use_bn=False, use_do=False, n_classes=1,
)
COMMIT = "284ed662fc760847055b328a7b23b941872f999a"
FOUNDER_COMMIT = "04edac702b61c91face519774ddcc0cd712fef23"
ASSETS = {
    "net1d.py": (
        f"https://raw.githubusercontent.com/PKUDigitalHealth/ECG-age/{COMMIT}/model/net1d.py",
        "be35cc6df524a3982ad26899e81cee46f43bc120bac5d0dbd58575977feb42a3",
    ),
    "ecg_age_model.pth": (
        f"https://media.githubusercontent.com/media/PKUDigitalHealth/ECG-age/{COMMIT}/checkpoints/ecg_age_model.pth",
        "e71753f629ad1d292b238282de67578131cb83e08e91343b93038c477f8cb10f",
    ),
}
CATEGORY_ZH = {
    "underestimation": "低估组（年龄差小于 −6 年）",
    "correct_prediction": "预测相近组（年龄差在 −6 至 6 年，含端点）",
    "overestimation": "高估组（年龄差大于 6 年）",
}
TITLE = "十二导联 ECG 年龄差"
BOUNDARY = (
    "预印本，未经同行评审；这是研究模型对心电图的年龄估计和原文分档，"
    "不是真实心脏年龄、诊断、个人发病概率或寿命预测。±6 年切点来自英国队列，"
    "不等于中国外部队列的校准分档；低估组也不能排除心血管疾病。"
    "不能据此开始、停止或调整药物。"
)
