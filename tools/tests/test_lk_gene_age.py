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
    assert gene_age.map_tissue("CD8+ T cells", keys)[:2] == (["whole_blood"], ["t_cell", "blood"])   # stand-in when no cell table
    assert gene_age.map_tissue("skeletal muscle", keys)[:2] == (["muscle_skeletal"], ["muscle"])
    assert gene_age.map_tissue("superior frontal gyrus", keys)[0] == ["brain_frontal_cortex_ba9"]
    assert gene_age.map_tissue("entorhinal cortex", keys)[0] == ["brain_cortex"]
    assert gene_age.map_tissue("Brain_Hippocampus", keys)[0] == ["brain_hippocampus"]   # a GTEx key as given
    assert gene_age.map_tissue("tears", keys)[:2] == ([], [])


def test_cell_words_map_to_their_own_tables():
    assert gene_age.map_cell("CD8+ T cells") == ("cd8_t_cell", ["t_cell"])
    assert gene_age.map_cell("naive CD8 T cells")[0] == "cd8_naive_t_cell"
    assert gene_age.map_cell("CD4+ memory T cells")[0] == "cd4_memory_t_cell"
    assert gene_age.map_cell("classical monocytes")[0] == "cd14_monocyte"
    assert gene_age.map_cell("peripheral blood mononuclear cells")[0] == "pbmc"
    assert gene_age.map_cell("skin fibroblasts")[0] == "fibroblast"
    assert gene_age.map_cell("EBV lymphoblastoid cells") == (None, [])
    assert gene_age.map_cell("Schwann cells") == (None, [])
    assert gene_age.is_cell_type("Schwann cells") and not gene_age.is_cell_type("frontal cortex")


def test_blood_cell_type_is_a_labelled_stand_in_with_a_cell_type_check(lib):
    out = gene_age.lookup(lib, ["CD248", "LEF1"], "CD8+ T cells")
    assert out["tissue_used"]["gtex"] == ["whole_blood"] and out["tissue_note_zh"]
    for g in out["genes"]:
        assert g["basis"] == "bulk_tissue_for_cell_type" and g["stand_in"]
        assert "blood cell type" in g["check"]["what"]
    # the single-cell table answers only when named for validation
    g = gene_age.lookup(lib, ["CD248"], "CD8+ T cells", cell_tables={"cd8_t_cell"})["genes"][0]
    assert g["basis"].startswith("cell_type_own_data") and any(e["source"].startswith("OneK1K") for e in g["evidence"])


def test_fibroblasts_read_fibroblast_data(lib):
    g = gene_age.lookup(lib, ["MKI67"], "skin fibroblasts")["genes"][0]
    assert g["basis"].startswith("cell_type_own_data")
    assert {e["source"].split()[0] for e in g["evidence"]} >= {"Fleischer", "GTEx"}


def test_stand_in_answers_carry_their_cell_type_check_and_weak_label(lib):
    out = gene_age.lookup(lib, ["CDKN2A", "COL1A1", "B2M"], "Schwann cells")
    for g in out["genes"]:
        assert g["basis"] == "across_tissues_fallback_for_cell_type" and g["stand_in"]
        chk = g.get("check")
        weak = chk is None or chk["agreed_with_left_out_study"] < gene_age.WEAK_BELOW
        assert (g["strength"] == "weak_hint") == weak
        if weak:
            assert "弱提示" in g["message_zh"] and "不应压过" in g["message_zh"]
        assert g["direction"] in ("up", "down")          # a direction is always given
    g = gene_age.lookup(lib, ["MKI67"], "skin fibroblasts")["genes"][0]   # two fibroblast datasets that often disagree
    assert g["strength"] == "weak_hint" and not g["stand_in"] and "两套独立数据" in g["message_zh"]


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
