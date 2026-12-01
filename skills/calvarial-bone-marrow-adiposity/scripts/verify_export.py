"""Optional engineering cross-check, NOT a printed-paper validation example.
Requires TensorFlow; provide an upstream model directory. No network access.
"""
import argparse
import hashlib
import json
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
from pathlib import Path
import numpy as np
import tensorflow as tf
from personal_report import ROOT, predict_continuous, predict_bounds


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    provenance = json.loads((ROOT / "data/provenance.json").read_text())
    for rel, digest in provenance["source_sha256"].items():
        if hashlib.sha256((args.model / rel).read_bytes()).hexdigest() != digest:
            raise ValueError(f"source checkpoint mismatch: {rel}")
    # This synthetic set only checks that a numerical port preserves inference.
    x = np.random.default_rng(41).uniform(0, 255, (5000, 50))
    padded = np.hstack((x / 255, np.zeros((len(x), 100)))).astype(np.float32)
    with tf.compat.v1.Session(graph=tf.Graph()) as session:
        meta = tf.compat.v1.saved_model.loader.load(session, ["serve"], str(args.model))
        signature = meta.signature_def["serving_default"]
        original = session.run(signature.outputs["dense_3"].name,
                               {signature.inputs["dense_input"].name: padded}) * 50
    port = predict_continuous(x)
    np.testing.assert_allclose(port, original, rtol=0, atol=0.0001)
    np.testing.assert_array_equal(predict_bounds(x), np.rint(np.clip(original, 1, 50)))
    print(json.dumps({"synthetic_vertices": len(x), "tensorflow_version": tf.__version__,
                      "max_absolute_layer_error": float(np.max(np.abs(port-original))),
                      "rounded_boundaries": "all identical", "paper_example": False}, indent=2))


if __name__ == "__main__":
    main()
