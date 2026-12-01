"""Evaluation mode: evidence rows from the benchmark's own paper or a held-out skill are not shown."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _ev(env_eval):
    env = {**os.environ}
    env.pop("LONGEVITY_EVAL", None)
    if env_eval:
        env["LONGEVITY_EVAL"] = env_eval
    out = subprocess.run([sys.executable, str(ROOT / "longevity"), "evidence", "rapamycin"], env=env, capture_output=True, text=True)
    return out.stdout


def test_benchmark_paper_rows_hidden_in_evaluation_mode():
    bench = json.loads((ROOT / "data" / "benchmarks.json").read_text())["benchmarks"]
    for b in bench:
        import re
        for doi in re.findall(r"10\.\d{4,9}/[^\s,;)]+", b.get("citation", "")):
            assert doi.lower() not in _ev(b["id"]).lower()
