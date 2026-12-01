"""Two-profile omics: real labels, layouts, bin order, partial gene sets, the protein scale gate and output wording.
Self-made fixtures only (values built from the shipped reference tables, no benchmark text)."""

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess, compare, dnam_age, mcp, omics_labels, panel, proteome, transcriptome  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)
TISSUE = "whole_blood"
BANNED = re.compile(r"(?i)longevity\s*bench|benchmark|基准|\btie\b|区分不开|说不准")


def _tx_pair(n=300):
    """Two expression profiles over strong blood age genes: B has the age-rising genes higher (B looks older)."""
    ref = compare._load(LIB, "transcriptomics")["blood"]
    genes = sorted(ref, key=lambda g: -abs(ref[g][0]))[:n]
    rnd = random.Random(3)
    a = {g: round(5.0 - 0.5 * (ref[g][0] > 0) + rnd.gauss(0, 0.1), 3) for g in genes}
    b = {g: round(5.0 + 0.5 * (ref[g][0] > 0) + rnd.gauss(0, 0.1), 3) for g in genes}
    return a, b


def _prot_pair(n=40):
    ref = compare._load(LIB, "proteomics")
    feats = sorted(ref, key=lambda k: -abs(ref[k][0]))[:n]
    young = {k: (-0.5 if ref[k][0] > 0 else 0.5) for k in feats}
    old = {k: -v for k, v in young.items()}
    return young, old


def _cpg_pair(n=200):
    """Two blood methylation profiles (beta) drawn from the shipped reference curves at 25 and 70 years, on CpGs that
    are also in the direction table: realistic values, so the scale gate and the misfit check accept them."""
    import gzip
    tab = compare._load(LIB, "methylation")
    meta = dnam_age.load_meta(LIB)
    k = len(meta["knots"]) + 2
    rows = []
    with gzip.open(ROOT / meta["parameters"]["file"], "rt") as fh:
        next(fh)
        for line in fh:
            c, _, rest = line.partition(",")
            if c in tab:
                v = [float(x) for x in rest.split(",")]
                rows.append((v[-1], c, v[:k], v[k]))
    rows.sort(reverse=True)
    rnd = random.Random(1)

    def prof(age):
        out = {}
        for _i, c, b, sd in rows[:n]:
            m = sum(x * y for x, y in zip(b, dnam_age.basis(age, meta["knots"]))) + rnd.gauss(0, 0.3 * sd)
            out[c] = round(2 ** m / (1 + 2 ** m), 3)
        return out
    return prof(25), prof(70)


def _block(vals, sep=": "):
    return "\n".join(f"{k}{sep}{v}" for k, v in vals.items())


# ------------------------------------------------------------------ E-P0-1: labels, not order of appearance

def test_people_headers_follow_the_common_ways_of_writing_them():
    cases = {
        "Participant B: x\n1\nParticipant A: y\n2": ["A", "B"],
        "**Sample A:** x\n1\n**Sample B:** y\n2": ["A", "B"],
        "Sample A：x\n1\nSample B：y\n2": ["A", "B"],
        "乙：男\n1\n甲：女\n2": ["甲", "乙"],
        "我：45岁\n1\n我老公：50岁\n2": ["我", "我老公"],
        "## Donor 2\nx\n## Donor 1\ny": ["1", "2"],
        "患者乙：x\n患者甲：y": ["甲", "乙"],
        "B: male\n1\nA: female\n2": ["A", "B"],
        "Person 2 (female): x\nPerson 1 (male): y": ["1", "2"],
    }
    for text, labels in cases.items():
        got = omics_labels.two_people(text)
        assert got and got["labels"] == labels, (text, got)
    swapped = omics_labels.two_people("Participant B: older\nParticipant A: younger")
    assert swapped["texts"][0].strip() == "younger" and "section 2" in swapped["where"]["A"]
    assert omics_labels.split_people("Sample A\nfoo\nSample A\nbar") == [], "a repeated label is not guessed"
    given = omics_labels.two_people("ignored", [{"label": "妈妈", "text": "x"}, {"label": "爸爸", "text": "y"}])
    assert given["labels"] == ["妈妈", "爸爸"] and "caller" in given["where"]["A"]


def test_b_first_blocks_keep_their_labels_for_every_modality():
    a, b = _tx_pair()
    for text in (f"Sample B:\n{_block(b)}\nSample A:\n{_block(a)}", f"Sample A:\n{_block(a)}\nSample B:\n{_block(b)}"):
        out = assess.assess(LIB, {"panel_text": text, "tissue": TISSUE})
        pair = next(o for o in out["omics"] if o["kind"] == "transcriptome_pair")
        lean = pair["outputs"]["looks_older"]
        lean = pair["outputs"].get("vote_lean_withheld") if lean == "no_lean" else lean  # vote below the no-skill bar names no side
        assert lean == "B" and pair["labels"]["A"] == "A", pair["outputs"]
        assert [o["label"] for o in out["omics"] if o["kind"] == "transcriptome"] == ["A", "B"]
    young, old = _prot_pair()
    text = f"Participant B:\n{_block(old)}\nParticipant A:\n{_block(young)}"
    out = compare.compare_from_payload(LIB, {"panel_text": text})
    assert (out["outputs"].get("vote_lean_withheld") or out["outputs"]["looks_older"]) == "B" and out["modality"] == "proteomics"
    assert "section 1" in out["labels"]["where"]["B"]
    cy, co = _cpg_pair()
    text = f"Participant B:\n{_block(co)}\nParticipant A:\n{_block(cy)}"
    assert compare.compare_from_payload(LIB, {"panel_text": text})["outputs"]["looks_older"] == "B"


def test_inline_labels_out_of_order_and_real_label_keys():
    young, old = _prot_pair()
    text = "; ".join(f"{k} (B: {old[k]}, A: {young[k]})" for k in young)
    out = compare.compare_from_payload(LIB, {"panel_text": text})
    assert (out["outputs"].get("vote_lean_withheld") or out["outputs"]["looks_older"]) == "B"
    text = "\n".join(f"{k} (甲: {old[k]}, 乙: {young[k]})" for k in young)
    out = compare.compare_from_payload(LIB, {"panel_text": text})
    assert out["labels"]["A"] == "甲" and out["outputs"]["looks_older_label"] == "甲"
    cy, co = _cpg_pair()
    out = compare.compare_from_payload(LIB, {"panel_text": "\n".join(f"{c} beta A: {cy[c]}, B: {co[c]}" for c in cy)})
    assert set(out["outputs"]["p_older_by_label"]) == {"A", "B"} and out["outputs"]["p_older_by_label"]["B"] > 0.5


# ------------------------------------------------------------------ E-P0-6: expression written as two columns

def test_inline_expression_pairs_go_to_the_transcriptome_with_the_tissue():
    a, b = _tx_pair()
    text = "Whole blood RNA-seq, log2 TPM.\n" + "\n".join(f"{g} (A: {a[g]}, B: {b[g]})" for g in a)
    out = assess.assess(LIB, {"panel_text": text, "tissue": TISSUE})
    assert out["pair"] is None
    pair = next(o for o in out["omics"] if o["kind"] == "transcriptome_pair")
    assert pair["modality"] == "transcriptomics" and pair["reference_table"] == "blood" and (pair["outputs"].get("vote_lean_withheld") or pair["outputs"]["looks_older"]) == "B"
    direct = compare.compare_from_payload(LIB, {"panel_text": text, "tissue": TISSUE})
    assert direct["modality"] == "transcriptomics" and (direct["outputs"].get("vote_lean_withheld") or direct["outputs"]["looks_older"]) == "B"
    via_tx = transcriptome.from_payload(LIB, {"panel_text": text, "tissue": TISSUE})
    assert via_tx["A"]["input"]["kind"] == "values" and via_tx["labels"]["A"] == "A"


# ------------------------------------------------------------------ E-P1-9: gene<TAB>A<TAB>B tables

def test_two_column_tables_read_both_columns():
    a, b = _tx_pair()
    rnd = random.Random(0)
    rows = "\n".join(f"ENSG{rnd.randint(10**10, 10**11)}.1\t{g}\t{a[g]}\t{b[g]}" for g in a)
    out = compare.compare_from_payload(LIB, {"panel_text": "gene_id\tgene\tA\tB\n" + rows, "tissue": TISSUE})
    assert out["layout"] == "columns" and (out["outputs"].get("vote_lean_withheld") or out["outputs"]["looks_older"]) == "B" and out["input"]["genes_compared"] == len(a)
    rows = "\n".join(f"{g}\t{b[g]}\t{a[g]}" for g in a)  # header names the columns in the other order
    out = compare.compare_from_payload(LIB, {"panel_text": "gene\tSample_B\tSample_A\n" + rows, "tissue": TISSUE})
    assert out["labels"]["A"] == "A" and (out["outputs"].get("vote_lean_withheld") or out["outputs"]["looks_older"]) == "B" and "Sample_A" in out["labels"]["where"]["A"]
    three = "\n".join(f"{g}\t{a[g]}\t{b[g]}\t{a[g]}" for g in a)
    assert compare.compare_from_payload(LIB, {"panel_text": three, "tissue": TISSUE})["status"] == "input_problem"


# ------------------------------------------------------------------ E-P1-10: name: value blocks, CpG case

def test_name_value_blocks_and_cpg_ids_in_any_case():
    young, old = _prot_pair()
    text = f"Participant A:\n{_block(young, ' = ')}\nParticipant B:\n{_block(old, chr(9))}"
    assert compare.compare_from_payload(LIB, {"panel_text": text})["outputs"]["looks_older"] == "B"
    cy, co = _cpg_pair()
    upper = f"Participant A:\n{_block({c.upper(): v for c, v in cy.items()})}\nParticipant B:\n{_block(co)}"
    pairs = compare.parse_pairs(upper)
    assert all(k.startswith("cg") for k in pairs) and len(pairs) == len(cy)
    assert compare.compare_from_payload(LIB, {"panel_text": upper})["outputs"]["looks_older"] == "B"
    paren = f"Participant A:\n" + "; ".join(f"{c} ({v})" for c, v in cy.items()) + "\nParticipant B:\n" + "; ".join(f"{c} ({v})" for c, v in co.items())
    assert compare.compare_from_payload(LIB, {"panel_text": paren})["outputs"]["looks_older"] == "B"
    assert compare.feature_key("CG00000029_TC21") == "cg00000029" and compare.feature_key("eln") == "ELN"
    assert dnam_age.parse_values("CG00000029 0.4\ncg00000165 0.5") == {"cg00000029": 0.4, "cg00000165": 0.5}


# ------------------------------------------------------------------ E-P1-12: methylation in assess

def test_single_and_two_section_methylation_give_results_in_assess():
    cy, co = _cpg_pair()
    single = assess.assess(LIB, {"panel_text": _block(co, " ")})
    assert single["status"] == "ok" and single["methylation"][0]["status"] == "ok" and "age posterior" in single["brief"]
    for text in (f"Sample B:\n{_block(co)}\nSample A:\n{_block(cy)}", f"甲：\n{_block(co)}\n乙：\n{_block(cy)}"):
        out = assess.assess(LIB, {"panel_text": text})
        assert out["status"] == "ok" and out["pair"]["modality"] == "methylation", text[:20]
        older = "B" if text.startswith("Sample") else "甲"
        assert out["pair"]["readouts"]["looks_older_label"] == older
        assert out["pair"]["age_posterior"]["status"] == "ok" and "Leans to" in out["brief"]
    per = dnam_age.estimate_from_payload(LIB, {"panel_text": f"Sample B:\n{_block(co)}\nSample A:\n{_block(cy)}"})
    assert per["status"] == "per_person" and [p["label"] for p in per["people"]] == ["A", "B"]
    assert per["people"][1]["outputs"]["age_estimate"] > per["people"][0]["outputs"]["age_estimate"]


# ------------------------------------------------------------------ E-P0-7: bin order

def test_bin_order_follows_the_words_and_is_left_open_otherwise():
    order = transcriptome.order_bins
    hi_first = lambda labels: [x for _, x in sorted(zip(order(labels), labels), key=lambda t: -t[0])]  # noqa: E731
    assert hi_first(["Bin 1 (highest)", "Bin 2", "Bin 3", "Bin 4", "Bin 5 (lowest)"])[0] == "Bin 1 (highest)"
    assert hi_first(["Bin 5 (lowest)", "Bin 4", "Bin 3", "Bin 2", "Bin 1 (highest)"])[0] == "Bin 1 (highest)"
    assert hi_first(["Bin 3 (highest)", "Bin 2", "Bin 1 (lowest)"])[0] == "Bin 3 (highest)"
    assert hi_first(["Q1 (top)", "Q2", "Q3", "Q4", "Q5 (bottom)"])[0] == "Q1 (top)"
    assert hi_first(["Low", "High", "Medium"]) == ["High", "Medium", "Low"]
    assert hi_first(["低表达", "最高表达", "中等"]) == ["最高表达", "中等", "低表达"]
    assert hi_first(["TPM 0-1", "TPM 10-100", "TPM 1-10"])[0] == "TPM 10-100"
    assert order(["Rank 1-100", "Rank 101-200", "Rank 201-300"]) is None, "rank numbers alone could run either way"
    assert order(["Group 1", "Group 2"]) is None
    genes = transcriptome.models(LIB)["models"][TISSUE]["universe"][:60]
    text = "Rank 1-20: " + ", ".join(genes[:20]) + "\nRank 21-40: " + ", ".join(genes[20:40]) + "\nRank 41-60: " + ", ".join(genes[40:])
    prof = transcriptome.parse_profile(LIB, text)
    assert prof["kind"] == "bins_unordered" and transcriptome.estimate(LIB, prof, TISSUE)["status"] == "input_problem"


# ------------------------------------------------------------------ E-P1-8: partial gene sets

def _full_profile(direction, step=0.01):
    m = transcriptome.models(LIB)["models"][TISSUE]
    w = dict(zip(m["full"]["genes"], m["full"]["w"]))
    mu = dict(zip(m["full"]["genes"], m["full"]["mean"]))
    rnd = random.Random(5)
    return {g: min(0.999, max(0.001, mu.get(g, rnd.random()) + direction * step * ((w.get(g, 0) > 0) - (w.get(g, 0) < 0))))
            for g in m["universe"]}


def _old_reading(vals):
    """Rank among the given genes taken as the whole-sample percentile (the behaviour before partial ranks)."""
    m = transcriptome.models(LIB)["models"][TISSUE]
    feats = transcriptome._ranks({g: v for g, v in vals.items() if g in set(m["universe"])})
    return m["full"]["calibration"]["a"] + m["full"]["calibration"]["b"] * transcriptome._apply(m["full"], feats)[0]


def _partial_reading(levels):
    """The model reading (latent age) the partial-rank mapping gives, before the engine's coverage gate."""
    m = transcriptome.models(LIB)["models"][TISSUE]
    uni = set(m["universe"])
    feats = transcriptome.partial_features({g: v for g, v in levels.items() if g in uni}, m["full"], complete=False)
    return m["full"]["calibration"]["a"] + m["full"]["calibration"]["b"] * transcriptome._apply(m["full"], feats)[0]


def _whole_reading(vals):
    m = transcriptome.models(LIB)["models"][TISSUE]
    feats = transcriptome._ranks({g: v for g, v in vals.items() if g in set(m["universe"])})
    return m["full"]["calibration"]["a"] + m["full"]["calibration"]["b"] * transcriptome._apply(m["full"], feats)[0]


def test_partial_values_and_bins_use_partial_ranks():
    # The partial-rank mapping itself (checked on the model reading): a random subset keeps its direction, a top list
    # is not read as the whole sample. Since the third round the engine gives no age when fewer than half of the model
    # genes are present (no validated accuracy at that coverage), so these inputs end in a method-level abstention.
    middle = _whole_reading(_full_profile(0))
    for direction in (+1, -1):
        full = _full_profile(direction)
        whole = _whole_reading(full)
        sub = dict(random.Random(3).sample(sorted(full.items()), 3000))
        got = transcriptome.estimate(LIB, {"kind": "values", "values": sub}, TISSUE)
        assert got["input"]["feature"].startswith("partial rank")
        # since v1.2 a partial set is read by the factor model (missing genes predicted from the given ones) and carries
        # the check of the nearest share of genes given
        assert got["status"] in ("ok", "abstain") and got.get("validation_entry", "kept").startswith("kept")
        part = _partial_reading(sub)
        assert abs(part - _old_reading(sub)) < 4
        assert (part - middle) * (whole - middle) > 0, "missing genes pull toward the middle, not past it"
        top = dict(sorted(full.items(), key=lambda kv: -kv[1])[:1500])
        part = _partial_reading(top)
        assert (part - middle) * (whole - middle) > 0, (whole, part)
        assert abs(_old_reading(top) - whole) > abs(part - whole)  # margin was 15 y with the v1.1 ridge weights
    young = _full_profile(-1)
    genes = sorted(young, key=lambda g: -young[g])[:1200]
    text = "Highest: " + ", ".join(genes[:400]) + "\nMedium: " + ", ".join(genes[400:800]) + "\nLowest: " + ", ".join(genes[800:])
    got = transcriptome.estimate(LIB, transcriptome.parse_profile(LIB, text), TISSUE)
    # bins holding the most expressed genes are the head of the sample's order (v1.2: the per-gene likelihood reader)
    assert got["input"]["feature"].startswith("head of the sample's order") and got["validation_entry"].startswith("ranked_top")
    assert got["status"] == "ok" or got["reason"] == "no_skill_for_this_input"
    prof = transcriptome.parse_profile(LIB, text)
    levels = {g: float(len(prof["bins"]) - i) for i, b in enumerate(prof["bins"]) for g in b}
    assert _partial_reading(levels) < middle + 2, "the top 1,200 genes in three bins do not read as an old profile"


def test_far_outside_the_training_range_has_its_own_status():
    got = transcriptome.estimate(LIB, {"kind": "values", "values": _full_profile(+1, step=0.15)}, TISSUE)
    assert got["status"] == "outside_training_range" and got["input"]["far_outside_training_range"]
    out = assess.assess(LIB, {"panel_text": "\n".join(f"{g}\t{v}" for g, v in _full_profile(+1, step=0.15).items()), "tissue": TISSUE})
    assert "outside the training range" in out["brief"]


# ------------------------------------------------------------------ E-P0-8 / L-P1-4: the protein scale gate

def _npx(seed, age=57, std=False, mult=1.0, offset_sd=0.0, keys=None):
    d = proteome._data(LIB)
    rnd = random.Random(seed)
    out = {}
    for k in keys or [k for k in d["coef"] if k in d["sd"]]:
        v = d["slope"].get(k, 0.0) * (age - 57) + d["sd"][k] * 0.9 * rnd.gauss(0, 1)
        out[k] = (v / d["sd"][k] if std else v) * mult + rnd.gauss(0, offset_sd)
    return out


def test_scale_gate_stops_flat_multiplied_and_offset_profiles():
    for age in (30, 80):
        assert proteome.gate(LIB, _npx(1, age))["scale"] == "npx_centred"
        assert proteome.gate(LIB, _npx(2, age, std=True))["scale"] == "standardised"
        assert abs(proteome.protein_age(LIB, _npx(3, age))["outputs"]["age_estimate"] - age) < 10
    bad = {"all zero": {k: 0.0 for k in _npx(1)}, "times 3": _npx(4, 70, mult=3.0), "z times 3": _npx(5, 70, std=True, mult=3.0),
           "offsets 2": _npx(8, 80, offset_sd=2.0), "offsets 2 young": _npx(9, 30, offset_sd=2.0),
           "offsets 1": _npx(7, 30, offset_sd=1.0), "offsets 1 old": _npx(17, 80, offset_sd=1.0)}
    for name, vals in bad.items():
        got = proteome.protein_age(LIB, vals)
        assert got["status"] != "ok" and got["scale_gate"]["scale"] == "inconsistent", (name, got["scale_gate"])
    # offsets of SD 0.5 NPX look like real data from another cohort: the age is given, from both readings of the scale,
    # with the interval widened by the estimated offsets, and marked low confidence
    for sd_off, age, seed in ((0.5, 30, 6), (0.5, 80, 16)):
        clean = proteome.protein_age(LIB, _npx(seed, age))
        got = proteome.protein_age(LIB, _npx(seed, age, offset_sd=sd_off))
        lo, hi = got["outputs"]["interval_90"]
        assert got["status"] == "ok" and got["outputs"]["scale_confidence"] == "low", (sd_off, age, got["scale_gate"])
        assert got["scale_gate"]["offset_variance_npx2"] > proteome.OFFSET_WIDEN
        assert lo <= age <= hi and hi - lo > clean["outputs"]["interval_90"][1] - clean["outputs"]["interval_90"][0]
    assert proteome.protein_age(LIB, bad["all zero"], scale="npx")["status"] != "ok", "no stated scale makes equal values a measurement"
    # two multiplied profiles: the vote still runs, the OrganAge difference in years is withheld
    assert proteome.relative_pair(LIB, _npx(9, 30, mult=3.0), _npx(9, 80, mult=3.0)) is None
    same_batch = {k: random.Random(11).gauss(0, 1.0) for k in _npx(1)}
    a = {k: v + same_batch[k] for k, v in _npx(12, 75).items()}
    b = {k: v + same_batch[k] for k, v in _npx(13, 35).items()}
    rel = proteome.relative_pair(LIB, a, b)
    assert rel and rel["years_a_minus_b"] > 15, "per-protein offsets shared by one batch cancel in the difference"


def test_protein_results_carry_licence_and_tier():
    full = proteome.protein_age(LIB, _npx(3, 60))
    assert full["licence_class"] == "non_commercial" and full["tier"] == "published"
    d = proteome._data(LIB)
    part = proteome.protein_age(LIB, _npx(3, 60, keys=sorted(d["coef"], key=lambda k: -abs(d["coef"][k]))[:600]))
    assert part["status"] == "ok" and part["tier"] == "published_with_library_correction" and part["licence_class"] == "non_commercial"
    young, old = _prot_pair(40)
    text = f"Participant A:\n{_block(_npx(14, 35))}\nParticipant B:\n{_block(_npx(15, 75))}"
    out = assess.assess(LIB, {"panel_text": text})
    assert out["pair"]["organage_difference"]["licence_class"] == "non_commercial"
    assert all(o["licence_class"] == "non_commercial" for o in out["omics"] if o["kind"] == "proteome")
    assert "non-commercial licence" in out["brief"]


# ------------------------------------------------------------------ E-P1-11 / L-P1-6 and E-P2: wording

def test_no_tie_and_no_evaluation_names_in_runtime_output():
    young, old = _prot_pair(12)
    even = compare.compare_age(LIB, {k: (1.0, 1.0) for k in young} | {k: (young[k], young[k]) for k in young}, "proteomics")
    assert even["outputs"]["looks_older"] in ("A", "B", "either") and even["outputs"]["confidence"] == "low"
    a, b = _tx_pair()
    cy, co = _cpg_pair()
    texts = [{"panel_text": f"Sample A:\n{_block(a)}\nSample B:\n{_block(b)}", "tissue": TISSUE},
             {"panel_text": "\n".join(f"{g} (A: {a[g]}, B: {b[g]})" for g in a)},
             {"panel_text": f"Sample A:\n{_block(cy)}\nSample B:\n{_block(co)}"},
             {"panel_text": _block(co, " ")},
             {"panel_text": f"Participant A:\n{_block(_npx(14, 35))}\nParticipant B:\n{_block(_npx(15, 75))}"}]
    for payload in texts:
        out = assess.assess(LIB, payload)
        dump = json.dumps(out, ensure_ascii=False)
        assert not BANNED.search(dump), BANNED.search(dump).group(0)
    for ref in compare.REFS.values():
        assert not BANNED.search(json.dumps(ref))
    for tool in mcp.TOOLS:
        if tool["name"] in ("compare_age", "expression_age", "protein_age"):
            assert not BANNED.search(json.dumps(tool, ensure_ascii=False)), tool["name"]
    ctx = panel.hook_context({"people": [], "pairwise_omics": True})
    assert ctx and not re.search(r"(?i)benchmark|\d+%\s*correct", ctx)


def test_lab_tables_with_several_number_columns_are_not_taken_for_omics():
    labs = ("Glucose\t5.2\t3.9\t6.1\nAlbumin\t45\t40\t55\nCreatinine\t80\t57\t111\nCRP\t1.2\t0\t5\nWBC\t6.1\t3.5\t9.5\n"
            "Hb\t145\t130\t175\nALT\t30\t9\t50\n")
    out = assess.assess(LIB, {"panel_text": "Male, 50 years.\n" + labs})
    assert out["omics"] == [] and out["pair"] is None
    two = ("项目 结果 上次结果\n葡萄糖 5.2 5.0\n白蛋白 45 44\n肌酐 80 78\nCRP 1.2 0.8\n白细胞 6.1 6.0\n血红蛋白 145 140\n")
    out = assess.assess(LIB, {"panel_text": "男，50岁\n" + two})
    assert out["omics"] == [] and out["pair"] is None
