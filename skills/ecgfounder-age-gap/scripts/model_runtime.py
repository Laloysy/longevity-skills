"""Pinned upstream architecture and checkpoint, cached outside the skill."""
import hashlib
import importlib.util
import os
from pathlib import Path
import tempfile
import urllib.request

import numpy as np
from scipy.signal import butter, filtfilt, iirnotch, medfilt

import presets as p


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def ensure_asset(cache, name):
    """Verify both existing and downloaded bytes before importing/loading."""
    cache = Path(cache)
    url, expected = p.ASSETS[name]
    cache.mkdir(parents=True, exist_ok=True)
    destination = cache / name
    if destination.exists():
        if sha256(destination) != expected:
            raise RuntimeError(f"缓存校验失败：{name}；请移走该文件后重试。")
        return destination
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as stream:
            temporary = Path(stream.name)
            with urllib.request.urlopen(url, timeout=60) as response:
                for block in iter(lambda: response.read(1024 * 1024), b""):
                    stream.write(block)
        if sha256(temporary) != expected:
            raise RuntimeError(f"下载校验失败：{name}。")
        os.replace(temporary, destination)
        return destination
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def preprocess(signal):
    """ECGFounder util.filter_bandpass, then ECG-age per-lead z scores.

    Fixed 10-second inputs avoid the upstream's silent truncation/padding.
    Parameters and operation order are identical to the referenced code.
    """
    filtered = np.asarray(signal, dtype=np.float64).copy()
    b, a = iirnotch(p.NOTCH_HZ, p.NOTCH_Q, p.SAMPLE_RATE_HZ)
    filtered = filtfilt(b, a, filtered, axis=-1)
    b, a = butter(N=p.BANDPASS_ORDER, Wn=p.BANDPASS_HZ,
                  btype="bandpass", fs=p.SAMPLE_RATE_HZ)
    filtered = filtfilt(b, a, filtered, axis=-1)
    window = int(p.MEDIAN_WINDOW_SECONDS * p.SAMPLE_RATE_HZ) + 1
    if window % 2 == 0:
        window += 1
    for lead in range(len(p.LEADS)):
        filtered[lead] -= medfilt(filtered[lead], kernel_size=window)
    filtered = filtered.astype(np.float32)
    for lead in range(len(p.LEADS)):
        mean, std = filtered[lead].mean(), filtered[lead].std()
        if not np.isfinite(std) or std <= 0:
            raise ValueError(f"滤波后 {p.LEADS[lead]} 导联没有有效变化。")
        filtered[lead] = (filtered[lead] - mean) / std
    if not np.isfinite(filtered).all():
        raise ValueError("滤波后存在非有限数值。")
    return filtered[np.newaxis, :, :]


def load_model(cache):
    import torch
    architecture = ensure_asset(cache, "net1d.py")
    checkpoint = ensure_asset(cache, "ecg_age_model.pth")
    spec = importlib.util.spec_from_file_location("ecg_age_pinned_net1d", architecture)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    model = module.Net1D(**p.MODEL_CONFIG)
    weights = torch.load(checkpoint, map_location="cpu", weights_only=True)
    # Unlike upstream strict=False, never allow uninitialized missing weights.
    model.load_state_dict(weights, strict=True)
    model.eval()
    return model


def predict_age(signal, cache):
    import torch
    torch.set_num_threads(min(4, torch.get_num_threads()))
    processed = preprocess(signal)
    model = load_model(cache)
    with torch.inference_mode():
        value = model(torch.from_numpy(processed)).item()
    if not np.isfinite(value):
        raise RuntimeError("模型返回非有限数值，未生成结果。")
    return float(value)
