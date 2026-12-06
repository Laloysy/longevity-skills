"""Author architecture and weights, CPU inference in bounded encoder batches.

No normalization, calibration, retraining, or resampling is introduced.
"""
import numpy as np
import torch
from torch import nn
from assets import get_asset, COMMIT
from model_components import DeepHHFModel
from presets import (FS, WINDOW_SAMPLES, WINDOWS, SEGMENT_SAMPLES, DAY_SAMPLES,
                     SAMPLING_SEED, MODEL_PARAMETERS)


def prepare_windows(signal):
    # Exact sampling rule from SegmentSample: shared random offset, upper bound
    # exclusive. Seed 0 is the documented local reproducibility convention.
    offset = int(np.random.RandomState(SAMPLING_SEED).randint(0, SEGMENT_SAMPLES-WINDOW_SAMPLES-1))
    samples = np.zeros((WINDOWS, 1, WINDOW_SAMPLES), dtype=np.float64)
    end = min(signal.shape[0], DAY_SAMPLES)
    for i in range(WINDOWS):
        start = i*SEGMENT_SAMPLES+offset
        count = min(WINDOW_SAMPLES, max(0, end-start))
        if count:
            samples[i, 0, :count] = signal[start:start+count, 0]
    # Author CPU path first rounds to bfloat16, then converts to float32.
    return torch.tensor(samples, dtype=torch.bfloat16).float(), offset


def load_model():
    torch.set_num_threads(2)
    # One window suffices to infer the SAME parameter shapes while avoiding a
    # 720-window dummy convolution. Replace only the parameter-free pooling size.
    model = DeepHHFModel(input_shape=(1,1,WINDOW_SAMPLES), init_device='cpu', **MODEL_PARAMETERS)
    model.gru_pooling = nn.AvgPool1d(WINDOWS)
    state = torch.load(get_asset('model_state.pth'), map_location='cpu', weights_only=True)
    model.load_state_dict(state, strict=True)
    return model.float().eval()


def predict(signal):
    windows, offset = prepare_windows(signal)
    model = load_model()
    with torch.inference_mode():
        # Frozen BatchNorm in eval mode makes encoder windows independent.
        encoded = torch.cat([model.encoder(chunk) for chunk in windows.split(32)], dim=0)
        sequence = model.encoder2gru(encoded, 1)
        temporal, _ = model.gru_layer(sequence)
        pooled = model.gru_pooling(temporal.transpose(1,2))
        logit = model.classifier(model.gru2pool(pooled, 1))
        score = torch.sigmoid(logit).item()
    return score, {'commit':COMMIT, 'sampling_seed':SAMPLING_SEED,
                   'offset_samples':offset, 'window_count':WINDOWS,
                   'precision':'input bfloat16 -> CPU float32',
                   'torch_version':torch.__version__, 'numpy_version':np.__version__}
