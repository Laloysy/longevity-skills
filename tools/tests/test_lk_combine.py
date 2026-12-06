"""`longevity combine`: independent-action estimate of two interventions' joint lifespan effect, parsing, validation record."""

import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tools.lk import combine, mcp
from tools.lk.library import LKError, open_library

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def lib():
    return open_library(str(ROOT))


def test_multiplicative_rule():
    assert combine.multiplicative([20.0, 10.0]) == pytest.approx(32.0)
    assert combine.multiplicative([-50.0, -50.0]) == pytest.approx(-75.0)
    assert combine.multiplicative([0.0, -30.0]) == pytest.approx(-30.0)


@pytest.mark.parametrize("text,expected", [
    ("+12.5", 12.5), ("-7%", -7.0), ("−7", -7.0), ("-10, -20", -15.0), ("300/250", 20.0), ("30 vs 40", -25.0),
    ("+15.0% lifespan (46 days vs 40 days control)", 15.0), ("-10.0%, -30.0%. Mean: -20.0% (32 days vs 40 days)", -20.0),
])
def test_parse_effect(text, expected):
    assert combine.parse_effect(text)["percent"] == pytest.approx(expected)


@pytest.mark.parametrize("bad", ["", "long-lived", True, [1, "x"], {"treated": 10}, "5/0"])
def test_parse_effect_refuses_unreadable(bad):
    with pytest.raises(LKError):
        combine.parse_effect(bad)


def test_estimate_and_direction(lib):
    out = combine.estimate(lib, [{"label": "gene-x", "effect": "+20"}, {"label": "gene-y", "effect": "-40"}])
    assert out["status"] == "ok" and out["combined_percent"] == pytest.approx(-28.0)
    lo, hi = out["band_percent"]["80%"]
    assert lo < hi and lo > -100
    vs = {v["single"]: v for v in out["versus_each_single"]}
    # independent action: the combination outlives X exactly when the other one extends lifespan on its own
    assert vs["gene-x"]["combination_lives_longer"] == "no" and vs["gene-x"]["p_combination_longer"] < 0.5
    assert vs["gene-y"]["combination_lives_longer"] == "yes" and vs["gene-y"]["p_combination_longer"] > 0.5
    assert out["validation"]["chosen_rule"] == "mult" and out["validation"]["records"] >= 100


def test_tiny_gap_is_not_a_confident_direction(lib):
    out = combine.estimate(lib, [{"label": "a", "effect": 30}, {"label": "b", "effect": 1}])
    a = next(v for v in out["versus_each_single"] if v["single"] == "a")
    assert a["predicted_gap_pp"] == pytest.approx(1.3, abs=0.05)
    assert a["p_combination_longer"] == 0.5


def test_refuses_one_effect_and_total_loss(lib):
    with pytest.raises(LKError):
        combine.estimate(lib, [{"label": "a", "effect": 10}])
    with pytest.raises(LKError):
        combine.estimate(lib, [{"label": "a", "effect": 10}, {"label": "b", "effect": -100}])


def test_payload_forms(lib):
    a = combine.from_payload(lib, {"effects": ["p=+10", "q=-10"]})
    b = combine.from_payload(lib, {"effects": [{"label": "p", "percent": 10}, {"label": "q", "values": [-5, -15]}]})
    c = combine.from_payload(lib, {"effects": {"p": "110/100", "q": "90/100"}})
    assert a["combined_percent"] == b["combined_percent"] == c["combined_percent"] == pytest.approx(-1.0)


def test_three_effects_flagged(lib):
    out = combine.from_payload(lib, {"effects": ["a=10", "b=10", "c=10"]})
    assert out["combined_percent"] == pytest.approx(33.1) and "note_zh" in out


def test_validation_file_matches_its_registration(lib):
    doc = json.loads((ROOT / combine.VALIDATION_FILE).read_text(encoding="utf-8"))
    assert set(doc["results"]) == {"mult", "add", "strong", "min", "half", "ref_zero", "ref_mean"}
    assert doc["chosen"] in {"mult", "add", "strong", "min", "half"}
    if doc["chosen"] != "mult":
        lo, hi = doc["lowest_minus_mult_mae_ci95"]
        assert hi < 0
    assert "6239" in doc["preregistration"] or "Fly and mouse" in doc["preregistration"]
    q = doc["log_residual_quantiles"]
    assert q["0.05"] <= q["0.25"] <= q["0.5"] <= q["0.75"] <= q["0.95"]
    assert all(math.isfinite(v) for v in q.values())


def test_mcp_tool_listed_and_callable(lib):
    names = [t["name"] for t in mcp.TOOLS]
    assert "combine_effects" in names
    out = mcp.call(lib, "combine_effects", {"effects": ["a=+20", "b=+10"]})
    assert out["combined_percent"] == pytest.approx(32.0)


def test_cli():
    env = {k: v for k, v in os.environ.items() if k != "LONGEVITY_EVAL"}
    r = subprocess.run([sys.executable, str(ROOT / "longevity"), "combine", "a=+20", "b=-40"], capture_output=True, text=True,
                       env=env, cwd=str(ROOT))
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["combined_percent"] == pytest.approx(-28.0)
