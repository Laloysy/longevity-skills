"""Omics input forms the hook and readers must not miss or misroute (self-made fixtures only)."""

import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess, compare, dnam_age, proteome, transcriptome  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)


def _olink_list(n=400, seed=3):
    """'Protein NPX: NAME (value); NAME (value) ...' on the UK Biobank NPX scale (per-protein SD), centred at 0."""
    d = proteome._data(LIB)
    coef = d["coef"] if isinstance(d["coef"], dict) else {}
    names = sorted((p for p in d["sd"] if p in coef), key=lambda p: -abs(coef[p] * d["sd"][p]))[:n]
    rnd = random.Random(seed)
    return "Values are NPX.\n\nProtein NPX: " + "; ".join(f"{p} ({rnd.gauss(0, d['sd'][p]):.2f})" for p in names)


def _binned_expression(tissue="lung", per_bin=60, top=60):
    """Bins labelled '<count> genes (lo-hi)' in increasing level, a few genes listed per bin, then a top bin with values."""
    genes = transcriptome.models(LIB)["models"][tissue]["universe"]
    rnd = random.Random(7)
    pick = rnd.sample(genes, 10 * per_bin + top)
    edges = [round(0.7 + i * 1.3, 2) for i in range(11)]
    parts = [f"{1000 + i} genes ({edges[i]:.2f}-{edges[i + 1]:.2f}): " + ", ".join(pick[i * per_bin:(i + 1) * per_bin])
             for i in range(10)]
    tops = pick[10 * per_bin:]
    parts.append(f"Top-{top} expressed: " + ", ".join(f"{g} ({15 - k * 0.01:.2f})" for k, g in enumerate(tops)))
    return "Tissue expression (RNA-seq, log1p TPM).\n\n500 genes: not detected | " + " | ".join(parts)


def test_hook_gate_sees_an_olink_name_value_list():
    text = _olink_list()
    assert len(proteome.parse_npx(LIB, text)) >= proteome.MIN_PROTEINS
    assert not assess.has_personal_measurements(text)            # the lab-panel reader alone misses it
    assert assess.has_personal_measurements(text, LIB)
    p = subprocess.run([sys.executable, str(ROOT / "longevity"), "assess", "--hook"], input=json.dumps({"prompt": text}),
                       capture_output=True, text=True, timeout=120)
    ctx = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "Olink" in ctx and "checked on a public Olink cohort" in ctx


def test_bins_with_value_ranges_are_ordered_by_range_not_by_count():
    labels = ["1046 genes (5.70-6.49)", "1045 genes (6.49-7.28)", "1047 genes (0.69-4.69)"]
    lv = transcriptome.order_bins(labels)
    assert lv is not None and lv[1] > lv[0] > lv[2]
    assert transcriptome.order_bins(["Rank 1-100", "Rank 101-200"]) is None   # whole-number ranges could run either way


def test_binned_expression_is_not_routed_to_olink():
    text = _binned_expression()
    prof = transcriptome.parse_profile(LIB, text)
    assert prof["kind"] == "bins"
    out = assess.assess(LIB, {"panel_text": text})
    kinds = {o.get("kind") for o in out["omics"]}
    assert "proteome" not in kinds and "transcriptome" in kinds


def test_no_tissue_needed_when_no_tissue_model_would_run():
    text = _binned_expression()   # ~660 genes of ~18,000: since v1.2 the factor model reads such a share in some tissue
    r = transcriptome.estimate(LIB, transcriptome.parse_profile(LIB, text), None)
    assert r["status"] in ("tissue_needed", "abstain")
    tiny = {"kind": "values", "values": {g: 1.0 + i for i, g in enumerate(transcriptome.models(LIB)["models"]["lung"]["universe"][:60])}}
    r0 = transcriptome.estimate(LIB, tiny, None)  # 60 genes: too few model genes whatever the tissue
    assert r0["status"] == "abstain" and r0["reason"] == "no_tissue_model_applies"
    r2 = transcriptome.estimate(LIB, transcriptome.parse_profile(LIB, text), "lung")
    assert r2["status"] != "input_problem"   # ordered bins are read once a tissue is given


def test_two_sections_after_a_list_of_choices_naming_them():
    genes = transcriptome.models(LIB)["models"]["lung"]["universe"]
    a, b = genes[:60], genes[30:90]
    text = ("Which sample is older?\nChoose one letter from:\nA. Sample A  B. Sample B\n\n"
            "Sample A:\nDemographics: male\nTop expressed genes: " + "; ".join(a) + "\n"
            "Sample B:\nDemographics: female\nSample B expression profile below:\nTop expressed genes: " + "; ".join(b) + "\n")
    two = compare.read_two(text)
    assert two and two["layout"] == "blocks" and two["labels"] == ["A", "B"]
    out = assess.assess(LIB, {"panel_text": text})
    assert any(o.get("kind") == "transcriptome_pair" for o in out["omics"])
    assert "coin" in out["brief"]                      # the vote's own check is shown
    assert "Person A" not in out["brief"]              # no lab reading of the omics text


def test_methylation_value_after_an_annotation_split_by_semicolons():
    rec = ("cg00000001 (chr1:100, +, Island). In GENE1 body, 80bp downstream of TSS; GENE2 (subunit beta 2) body. "
           "Function: binding. Beta: 0.41. | cg00000002 (chr2:5, -). In GENE3 promoter. Beta: 0.07.")
    vals = dnam_age.parse_values(rec)
    assert vals == {"cg00000001": 0.41, "cg00000002": 0.07}


def test_end_sites_only_profile_says_the_form_and_its_check():
    vals = {f"cg{10000000 + i}": (0.01 if i % 2 else 0.98) for i in range(60)}
    assert dnam_age.extremes_only(vals)
    assert not dnam_age.extremes_only({**vals, "cg09999999": 0.5})
    r = dnam_age.estimate(LIB, vals)
    assert r["status"] != "ok" and "两端" in r["message_zh"]


def test_nothing_computed_brief_says_answer_anyway():
    vals = " | ".join(f"cg{10000000 + i} Beta: {0.01 if i % 2 else 0.98}" for i in range(60))
    out = assess.assess(LIB, {"panel_text": "Methylation profile: " + vals})
    assert out["status"] == "nothing_computed"
    assert "answer it anyway" in out["brief"]


def test_end_sites_form_cites_the_complete_array_check_and_points_to_the_rest_of_the_question():
    meta = dnam_age.load_meta(LIB)
    chk = meta["model_card"].get("end_sites_check") or {}
    assert chk.get("passes") is False and set(chk["series"]) >= {"GSE40279"}
    msg = dnam_age.external_check(meta, extremes=True)
    assert "完整芯片" in msg and "2 岁" in msg and "不出数" in msg
    vals = " | ".join(f"cg{10000000 + i} Beta: {0.01 if i % 2 else 0.98}" for i in range(60))
    brief = assess.assess(LIB, {"panel_text": "Methylation profile: " + vals})["brief"]
    assert "donor's description" in brief and "tightness of the ends" in brief
    assert "Do not read an age from these sites" not in brief   # the null check is of the library's model, not a ban on the host's own reading
    assert "Always give one best answer" in brief      # never invites an abstention


def test_a_short_list_of_named_genes_is_not_an_expression_profile():
    """2026-12-02: a question about one gene that lists ~26 partner genes was read as a ranked expression profile and
    the hook asked for a tissue. A ranked profile needs 50 or more genes, as a values profile does."""
    partners = ("TP53, BRCA1, BRCA2, ATM, ATR, CHEK1, CHEK2, MDM2, CDKN1A, RB1, E2F1, MYC, MAX, EGFR, ERBB2, KRAS, BRAF, "
                "PIK3CA, PTEN, AKT1, MTOR, RPTOR, TSC1, TSC2, STK11, PRKAA1")
    text = f"A gene is described. Known interaction partners: {partners}. Does its expression rise or fall with age?"
    assert not transcriptome.looks_like_expression(LIB, text)
