# Reference data fitted or assembled by this library

These are not published methods. Each file says where its numbers come from; the engine labels every result that
uses them as this library's own method.

| File | Used by | Source | Licence |
| --- | --- | --- | --- |
| `nhanes_age_reference.json` | `estimate-age` | Fitted by `tools/reference/fit_nhanes_age.py` on NHANES 2011-2012, 2013-2014, 2015-2016 (adults, not pregnant); held out 2017-2018 | NHANES: US public domain |
| `lab_age_v2.json.gz` | `estimate-age` (`v2`), `assess` (age unknown) | Fitted by `tools/reference/fit_lab_age_v2.py` on NHANES 2003-2004 to 2015-2016 (adults, not pregnant); held out 2017-2018; LightGBM trees exported as JSON | NHANES: US public domain |
| `survival_v2.json.gz` | `assess` (age known) | Fitted by `tools/reference/fit_survival_v2.py` on NHANES 2003-2004 and 2007-2018 with the NCHS 2019 public-use linked mortality files; held out 2005-2006 | NHANES and LMF: US public domain |
| `drug_classes.json.gz` | `assess` / survival v2 (medicines named in text or background) | Built by `tools/reference/build_drug_classes.py` from the NHANES prescription-medicine drug file `RXQ_DRUG.XPT` (Multum categories), with the same class assignment used to fit survival v2 | NHANES: US public domain |
| `olink_age_direction_ckb.csv.gz` | `compare-age` (proteomics) | Iona et al., Eur J Epidemiol 2025, doi 10.1007/s10654-025-01311-z, eTable 5 (sex All, main model, exposure Age); values copied, rounded to 5 significant digits | CC BY 4.0 |
| `dnam_age_direction.csv.gz` | `compare-age` (methylation) | Built by `tools/reference/build_dnam_direction.py --with-gs23`: McCartney et al., Genome Med 2020 (doi 10.1186/s13073-019-0693-z; data doi 10.7488/ds/2709, Supplementary Table 1, autosomes, waves agreeing in sign; z = (t1 + t2) / sqrt(2)), Johansson et al., PLoS One 2013 (doi 10.1371/journal.pone.0067378, Table S1; z from P and slope sign) and Bernabeu et al., Genome Med 2023 (doi 10.7488/ds/3792, ewas_age_linear; t = beta / se, a partial effect) combined by inverse variance on the correlation scale; kept pooled P < 1e-5 with no source significant in the other direction; 265,395 CpGs, 1.9 MB | CC BY 4.0 (all three) |
| `dnam_partial_age_blood.csv.gz`, `dnam_partial_age_blood.json` | `estimate-age`, `compare-age`, `assess` (methylation age posterior) | Fitted by `tools/reference/fit_dnam_partial_age.py` on public whole-blood GEO series GSE40279, GSE87571 (first 200 MB of the deposited matrix), GSE36054, GSE83334, GSE62924; temperature and fusion chosen on whole series left out in turn; externally validated on GSE246337. 120,000 CpGs: spline coefficients, residual SD, 12 factor loadings; 7.7 MB. Details in `docs/dnam-partial-age.md` | GEO public data; derived coefficients |

| `tx_age_effects_nongtex.csv.gz` | `compare-age` (transcriptomics) | Per gene x tissue x study age effects from ten non-GTEx studies (Peters 2015, Glass 2013, Li 2026, Xu 2024, Su 2015, Zahn 2006, Tumasian 2021, Rodwell 2004, Reynolds 2015, An 2025); built by `tools/reference/build_tx_direction.py` | CC BY / CC0 |
| `tx_age_direction_nongtex.csv.gz` | `compare-age` (transcriptomics) | Stouffer merge of the above per gene x tissue; `any` = across tissues | CC BY / CC0 |
| `gtex_tx_age_models.json.gz`, `gtex_tx_age_validation.json` | `expression-age`, `assess`, `compare-age` | Fitted by `tools/reference/fit_gtex_age.py` on GTEx v10 public TPM; all samples of the LongevityBench GTEx test donors removed (same source, different individuals) | GTEx open access |
| `gtex_tx_age_assoc.csv.gz`, `gtex_tx_age_assoc.json` | `gene-age` | Built by `tools/reference/build_gtex_age_assoc.py`: per GTEx v10 tissue and gene, z of the age slope of log1p TPM (centred on each sample's median expressed gene) with sex and Hardy scale as covariates; same held-out donors removed as for the age models | GTEx open access |
| `celltype_age_assoc.csv.gz`, `celltype_age_assoc.json` | `gene-age` (fibroblasts; blood groups for its validation) | Built by `tools/reference/build_celltype_age_assoc.py`: OneK1K (Yazar 2022 Science, CELLxGENE Census 2025-11-08) PBMC of 981 donors summed per donor and lineage group, log2 CPM on age with sex; Fleischer 2018 Genome Biol cultured dermal fibroblasts (GEO GSE113957, 141 donors, progeria lines dropped), log2 FPKM on age with sex; z of the age slope | CC BY 4.0 / GEO public |
| `gene_age_validation.json` | `gene-age` | `tools/reference/validate_gene_age.py`: leave-one-study-out direction agreement of the lookup against each non-GTEx study's genes with abs z >= 3, by basis and abs z; cell-type answers checked on cell-type data (whole-blood stand-in and across-tissue merge against OneK1K and Reynolds 2015 cell types; the two fibroblast datasets against each other); plasma proteins: UKB-PPP sign against CKB-significant proteins | derived |
| `gene_aliases.json.gz` | transcriptome parsing | HGNC previous/alias symbols and MT- spellings for the genes above | CC0 |
| `olink_age_effects_merged.csv.gz` | `compare-age` (proteomics), `protein-age` | Inverse-variance merge of CKB (Iona 2025) and UKB-PPP (Sun 2023 ST5; Eldjarn 2023 ST14 where Sun has no row) per-protein age effects; built by `tools/reference/build_olink_refs.py` | CC BY 4.0 |
| `olink_organage_goeminne2025.json.gz` | `protein-age`, `assess` | Published coefficients: Goeminne et al., Cell Metab 2025, OrganAge conventional and organismal 1st-generation models (fold 1) and UKB NPX SDs (Table S3) | academic / non-commercial |

`olink_organage_goeminne2025.json.gz` holds a published method (tier `published`), not a fit of this library; its licence
does not allow commercial use without the authors' licence. Details, validation and open questions: `docs/omics-v1.md`.

How each file relates to the LongevityBench test data (checked against the benchmark paper's Methods and its own
source labels; the exclusion list `longevitybench_test_individuals.json` stays outside the repository):

- NHANES (`nhanes_age_reference.json`, `lab_age_v2.json.gz`, `survival_v2.json.gz`): **same source, different
  people**. The benchmark's clinical items are NHANES 1999-2000 participants (and per the paper 2001-2002); these files
  are fitted on other NHANES cycles (2003-2018, or 2011-2016 for the first); every training SEQN of the two v2 models
  is checked against the exclusion list.
- GTEx (`gtex_tx_age_models.json.gz`, `gtex_tx_age_validation.json`): **same source, different people**: GTEx v10 is
  the benchmark's GTEx source; every sample of its 146 test donors was removed before fitting.
- Methylation (`dnam_partial_age_blood.*`): GEO, the same repository as the benchmark's 16 methylation series, but
  different series and samples (checked by series and sample id and for re-submissions; see below).
- Proteins (`olink_age_direction_ckb.csv.gz`, `olink_age_effects_merged.csv.gz`, `olink_organage_goeminne2025.json.gz`):
  different cohorts. The benchmark's proteomic items come from one Olink Explore 3072 plasma dataset on PRIDE
  (PAD000022; 78 people aged 18-22 or 55-65, per the paper's Methods); these files come from China Kadoorie Biobank and
  UK Biobank, whose individual data are not on PRIDE or GEO.
- `dnam_age_direction.csv.gz` (Generation Scotland, NSPHS): summary statistics of cohorts that are not on GEO.
- `tx_age_*_nongtex.csv.gz`: ten non-GTEx expression studies; the benchmark's transcriptomic items are GTEx only. Its gene
  age-direction items come from OpenGenes, which cites Glass 2013 for human expression changes; Su 2015 pools public
  muscle arrays that may include the muscle studies OpenGenes cites. Both are held out of `gene-age` in evaluation mode
  (`held_out_rows` in `data/benchmarks.json`).
  `celltype_age_assoc.csv.gz`: OneK1K (doi 10.1126/science.abf3041) and Fleischer
  2018 (doi 10.1186/s13059-018-1599-6) are cited by no OpenGenes record (all 2,048 record DOIs of 2,402 of its 2,405 genes,
  checked 2026-12-06 without reading item text). `gtex_tx_age_assoc.csv.gz`: no OpenGenes human record cites GTEx or a
  GTEx-based paper (checked by DOI, 2026-12-02).

The v2 models do not use NHANES 1999-2000 or 2001-2002 for fitting, tuning or choosing features (the data loader never
loads 1999-2000 and refuses 2001-2002 to the training scripts, which also check every training SEQN against the
benchmark's exclusion list). 2001-2002 is read only by `tools/reference/compare_mortality_2001.py`, the final
evaluation, which scores the finished survival model. Method, data, results and limits: `docs/clinical-v2.md`.

The methylation age posterior is fitted on GEO series: its training and validation series are checked against the
benchmark's 16 series and 869 samples by id, and by sample title, description, contributor and super-series for
re-submissions (none found). Method, data and results: `docs/dnam-partial-age.md`.
