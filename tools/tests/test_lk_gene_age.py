"""Gene age-direction lookup (tools/lk/gene_age.py): tissue words, evidence, checks, held-out rows, CLI."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.lk import gene_age  # noqa: E402
from tools.lk.library import open_library  # noqa: E402


@pytest.fixture()
def lib(monkeypatch):
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    return open_library(str(ROOT))


def test_tissue_words_map_to_gtex_and_study_tables(lib):
    keys = gene_age._gtex_header(lib)
    assert gene_age.map_tissue("CD8+ T cells", keys)[:2] == (["whole_blood"], ["t_cell", "blood"])
    assert gene_age.map_tissue("skeletal muscle", keys)[:2] == (["muscle_skeletal"], ["muscle"])
    assert gene_age.map_tissue("superior frontal gyrus", keys)[0] == ["brain_frontal_cortex_ba9"]
    assert gene_age.map_tissue("entorhinal cortex", keys)[0] == ["brain_cortex"]
    assert gene_age.map_tissue("Brain_Hippocampus", keys)[0] == ["brain_hippocampus"]   # a GTEx key as given
    assert gene_age.map_tissue("tears", keys)[:2] == ([], [])


def test_lookup_reports_direction_evidence_and_check(lib):
    out = gene_age.lookup(lib, ["CDKN2A", "cd248"], "whole blood")
    by = {g["symbol"]: g for g in out["genes"]}
    assert out["status"] == "ok" and out["measure"] == "mRNA"
    for g in by.values():
        assert g["direction"] in ("up", "down") and g["evidence"]
        assert 0.0 <= g["check"]["agreed_with_left_out_study"] <= 1.0
    assert by["CD248"]["direction"] == "down"      # naive T-cell marker: falls with age in blood in every large cohort


def test_unknown_gene_and_unknown_tissue(lib):
    out = gene_age.lookup(lib, ["NOTAGENE1"], "muscle")
    assert out["status"] == "not_found" and out["genes"][0]["status"] == "not_found"
    out = gene_age.lookup(lib, ["CDKN2A"], "tears")
    assert out["genes"][0]["basis"] == "across_tissues_fallback" and out["tissue_note_zh"]


def test_plasma_protein_reads_the_olink_table(lib):
    out = gene_age.lookup(lib, ["GDF15"], "serum")
    g = out["genes"][0]
    assert out["measure"] == "protein" and g["basis"] == "plasma_protein" and g["direction"] == "up"


def test_held_out_rows_are_dropped_in_evaluation_mode(monkeypatch):
    doc = json.loads((ROOT / "data" / "benchmarks.json").read_text())
    bench = next(b for b in doc["benchmarks"] if gene_age.STUDY_DATASET in (b.get("held_out_rows") or {}))
    held = bench["held_out_rows"][gene_age.STUDY_DATASET]["sources"]
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    gene = "COL1A1"
    normal = gene_age.lookup(open_library(str(ROOT)), [gene], "skin")["genes"][0]
    assert any(gene_age._held(e["source"], held) for e in normal["evidence"])
    monkeypatch.setenv("LONGEVITY_EVAL", bench["id"])
    held_lib = open_library(str(ROOT))
    assert held_lib.held_out_rows(gene_age.STUDY_DATASET) == held
    ev = gene_age.lookup(held_lib, [gene], "skin")["genes"][0]["evidence"]
    assert not any(gene_age._held(e["source"], held) for e in ev)


def test_cli_gene_age():
    env = {k: v for k, v in os.environ.items() if k != "LONGEVITY_EVAL"}
    p = subprocess.run([sys.executable, str(ROOT / "longevity"), "gene-age", "CD248", "--tissue", "CD8 T cells"],
                       capture_output=True, text=True, env=env, timeout=120)
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    assert out["schema"] == "longevity-gene-age/1" and out["genes"][0]["status"] == "ok"
