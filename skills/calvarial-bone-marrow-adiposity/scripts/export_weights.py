"""Maintainer tool: exact tensor export, requires TensorFlow (not runtime).
Usage: python export_weights.py /path/to/upstream/NNmodels/2021-02-11
No training, coefficient fitting, or numerical reconstruction is performed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import tensorflow as tf
from presets import COMMIT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    reader = tf.train.load_checkpoint(str(args.model / "variables/variables"))
    weights = {f"{kind}_{i}": reader.get_tensor(f"layer_with_weights-{i}/{kind}/.ATTRIBUTES/VARIABLE_VALUE")
               for i in range(4) for kind in ("kernel", "bias")}
    out = Path(__file__).resolve().parents[1] / "data"
    out.mkdir(exist_ok=True)
    path = out / "weights.npz"
    np.savez_compressed(path, **weights)
    provenance = {"commit": COMMIT, "release": "v1.2", "license": "MIT",
        "source_url": f"https://github.com/comgen/boneMarrowLocalisationT1wMRI/tree/{COMMIT}/000_simulateAndTrainNN/NNmodels/2021-02-11",
        "weights_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "source_sha256": {str(p.relative_to(args.model)): hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in sorted(args.model.rglob("*")) if p.is_file()},
        "tensors": {k: {"shape": list(v.shape), "dtype": str(v.dtype)} for k, v in weights.items()},
        "transformation": "Exact float32 checkpoint tensor copy to NPZ; no fitting or retraining."}
    (out / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")


if __name__ == "__main__":
    main()
