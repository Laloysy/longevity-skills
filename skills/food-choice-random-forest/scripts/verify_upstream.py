"""Maintainer engineering check against R, not a printed-paper validation.

python verify_upstream.py --model /path/to/Prediction_Model [--r /path/to/R]
Requires R with randomForest, only for this verification utility.
"""
import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import tempfile

from personal_report import classify, load_forest
from presets import FEATURES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--r", default="R")
    args = parser.parse_args()
    forest = load_forest()
    if hashlib.sha256(args.model.read_bytes()).hexdigest() != forest["source_sha256"]:
        raise ValueError("Original model SHA-256 does not match the pinned artifact")
    combinations = list(itertools.product((0, 1), repeat=len(FEATURES)))
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        inputs, votes, script = root / "inputs.csv", root / "votes.csv", root / "check.R"
        with inputs.open("w") as f:
            writer = csv.writer(f)
            writer.writerow([x[1] for x in FEATURES])
            writer.writerows(combinations)
        script.write_text('''library(randomForest)
a <- commandArgs(trailingOnly=TRUE)
m <- readRDS(a[1])
x <- read.csv(a[2])
for (k in attr(m$terms, "term.labels")) {
  x[[k]] <- factor(ifelse(x[[k]] == 1, "y", "n"), levels=m$forest$xlevels[[k]])
}
write.csv(predict(m, x, type="vote", norm.votes=FALSE), a[3], row.names=FALSE)
print(sessionInfo())
''')
        subprocess.run([args.r, "--vanilla", "--slave", f"--file={script}", "--args",
                        str(args.model.resolve()), str(inputs), str(votes)], check=True)
        with votes.open() as f:
            oracle = list(csv.DictReader(f))
        assert len(oracle) == len(combinations)
        ties = 0
        for bits, row in zip(combinations, oracle):
            result = classify(dict(zip([x[0] for x in FEATURES], bits)))
            actual = [round(result[f"dp{i}_vote_fraction"] * len(forest["trees"])) for i in (1, 2, 3)]
            expected = [int(row[f"DP{i}"]) for i in (1, 2, 3)]
            assert actual == expected, (bits, actual, expected)
            winners = [f"DP{i + 1}" for i, count in enumerate(expected) if count == max(expected)]
            assert result["dietary_pattern"].split("|") == winners
            ties += len(winners) > 1
        print(json.dumps({"input_combinations": len(combinations), "vote_count_mismatches": 0,
                          "tied_combinations": ties}))


if __name__ == "__main__":
    main()
