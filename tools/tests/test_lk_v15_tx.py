"""v1.5 expression age: whether an ordered gene list is the head of the sample's own order is decided over every listed
gene (its share in the tissue's GTEx top-N list vocabulary), not only over the few model genes it holds, so two lists
of the same form are read the same way. Fixtures are built here from the library's own reference tables."""

from pathlib import Path

from tools.lk import transcriptome
from tools.lk.library import Library

ROOT = Path(__file__).resolve().parents[2]
LIB = Library(ROOT)
TISSUE = "muscle_skeletal"


def _m():
    return transcriptome.models(LIB)["models"][TISSUE]


def _typical_head(m, n=400, low_model_genes=0):
    """A top-n list: the tissue's list vocabulary by how often GTEx samples carry each gene in their top n, with
    `low_model_genes` model genes that usually sit low in the tissue's order put near its end."""
    lm = m["lists"][str(n)]
    voc = [g for _f, g in sorted(zip(lm["freq"], lm["genes"]), reverse=True)]
    sub = m["full"]
    model = set(sub["genes"])
    head = [g for g in voc if g not in model][: n - low_model_genes]
    low = [g for g, mu in sorted(zip(sub["genes"], sub["mean"]), key=lambda t: t[1]) if g in set(m["universe"])][:low_model_genes]
    return head[: n - low_model_genes - 10] + low + head[n - low_model_genes - 10:], low


def test_head_list_with_few_low_model_genes_is_still_a_head():
    m = _m()
    ranked, low = _typical_head(m, low_model_genes=15)
    levels = {g: float(len(ranked) - i) for i, g in enumerate(ranked)}
    uni = set(m["universe"])
    vocab = transcriptome.list_vocab(m["lists"], len(ranked))
    # the model genes alone would call it a partial order of chosen genes (their median sits low in the tissue)...
    assert not transcriptome._is_head(levels, m["full"], uni, None)
    # ...but nearly every entry is a gene GTEx samples of this tissue carry in their own top lists
    assert sum(1 for g in ranked if g in vocab) > 0.9 * len(ranked)
    assert transcriptome._is_head(levels, m["full"], uni, vocab)
    _iv, absent = transcriptome.partial_intervals(levels, m["full"], complete=False, universe=uni, vocab=vocab)
    assert absent is not None
    got = transcriptome.estimate(LIB, {"kind": "ranked", "ranked": ranked}, TISSUE)
    assert got["status"] == "ok" and got["validation_entry"] == "ranked_top400" and "linear reader" in got["reader"]


def test_chosen_gene_set_in_expression_order_is_not_a_head():
    m = _m()
    vocab = transcriptome.list_vocab(m["lists"], 400)
    sub = m["full"]
    mean = dict(zip(sub["genes"], sub["mean"]))
    chosen = [g for g in m["universe"] if g not in vocab and (g not in mean or mean[g] < 0.5)][:400]
    levels = {g: float(len(chosen) - i) for i, g in enumerate(chosen)}
    assert not transcriptome._is_head(levels, sub, set(m["universe"]), vocab)


def test_two_lists_of_one_form_are_both_read_by_the_list_reader():
    m = _m()
    a, _ = _typical_head(m, low_model_genes=0)
    b, _ = _typical_head(m, low_model_genes=15)
    got = transcriptome.compare_two(LIB, {"kind": "ranked", "ranked": a}, {"kind": "ranked", "ranked": b}, TISSUE)
    assert got["status"] == "ok"
    assert got["A"]["reader"] == got["B"]["reader"] == "linear reader of top-400 lists"
    assert 0.0 < got["p_a_older"] < 1.0
