"""Maintainer-only lossless export of the author's RDS forest (requires rdata).

Usage: python export_model.py /path/to/Prediction_Model /path/to/forest.json.gz
No training data, OOB responses, fitting, or estimated constants are exported.
"""
import gzip
import hashlib
import json
from pathlib import Path
import sys


def export(source, destination):
    import rdata
    model = rdata.read_rds(source)
    forest = model["forest"]
    features = [str(x) for x in model["terms"].attributes["term.labels"]]
    assert model["type"][0] == "classification"
    assert all(int(x) == 2 for x in forest["ncat"].values)
    trees = []
    for t, size in enumerate(forest["ndbigtree"]):
        nodes = []
        for n in range(int(size)):
            if forest["nodestatus"][n, t] == -1:
                nodes.append([0, int(forest["nodepred"][n, t])])
            else:
                assert forest["nodestatus"][n, t] == 1
                split = forest["xbestsplit"][n, t]
                assert int(split) == split
                nodes.append([int(forest["bestvar"][n, t]), int(split),
                              int(forest["treemap"][n, 0, t]),
                              int(forest["treemap"][n, 1, t])])
        trees.append(nodes)
    payload = {
        "source_commit": "cd93d959bd3be225b612e6bed1bbb02402288934",
        "source_sha256": hashlib.sha256(Path(source).read_bytes()).hexdigest(),
        "features": features, "classes": model["classes"].tolist(),
        "levels": {k: forest["xlevels"][k].tolist() for k in features},
        "cutoff": forest["cutoff"].tolist(), "trees": trees,
    }
    Path(destination).write_bytes(gzip.compress(json.dumps(payload, separators=(",", ":")).encode(), mtime=0))


if __name__ == "__main__":
    export(*sys.argv[1:])
