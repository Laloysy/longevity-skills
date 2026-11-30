# Reference data fitted or assembled by this library

These are not published methods. Each file says where its numbers come from; the engine labels every result that
uses them as this library's own method.

| File | Used by | Source | Licence |
| --- | --- | --- | --- |
| `nhanes_age_reference.json` | `estimate-age` | Fitted by `tools/reference/fit_nhanes_age.py` on NHANES 2011-2012, 2013-2014, 2015-2016 (adults, not pregnant); held out 2017-2018 | NHANES: US public domain |
| `lab_age_v2.json.gz` | `estimate-age` (`v2`), `assess` (age unknown) | Fitted by `tools/reference/fit_lab_age_v2.py` on NHANES 2003-2004 to 2015-2016 (adults, not pregnant); held out 2017-2018; LightGBM trees exported as JSON | NHANES: US public domain |
| `survival_v2.json.gz` | `assess` (age known) | Fitted by `tools/reference/fit_survival_v2.py` on NHANES 2003-2004 and 2007-2018 with the NCHS 2019 public-use linked mortality files; held out 2005-2006 | NHANES and LMF: US public domain |
| `olink_age_direction_ckb.csv.gz` | `compare-age` (proteomics) | Iona et al., Eur J Epidemiol 2025, doi 10.1007/s10654-025-01311-z, eTable 5 (sex All, main model, exposure Age); values copied, rounded to 5 significant digits | CC BY 4.0 |
| `dnam_age_direction.csv.gz` | `compare-age` (methylation) | Built by `tools/reference/build_dnam_direction.py --with-gs23`: McCartney et al., Genome Med 2020 (doi 10.1186/s13073-019-0693-z; data doi 10.7488/ds/2709, Supplementary Table 1, autosomes, waves agreeing in sign; z = (t1 + t2) / sqrt(2)), Johansson et al., PLoS One 2013 (doi 10.1371/journal.pone.0067378, Table S1; z from P and slope sign) and Bernabeu et al., Genome Med 2023 (doi 10.7488/ds/3792, ewas_age_linear; t = beta / se, a partial effect) combined by inverse variance on the correlation scale; kept pooled P < 1e-5 with no source significant in the other direction; 265,395 CpGs, 1.9 MB | CC BY 4.0 (all three) |
| `dnam_partial_age_blood.csv.gz`, `dnam_partial_age_blood.json` | `estimate-age`, `compare-age`, `assess` (methylation age posterior) | Fitted by `tools/reference/fit_dnam_partial_age.py` on public whole-blood GEO series GSE40279, GSE87571 (first 200 MB of the deposited matrix), GSE36054, GSE83334, GSE62924; temperature and fusion chosen on whole series left out in turn; externally validated on GSE246337. 120,000 CpGs: spline coefficients, residual SD, 12 factor loadings; 7.7 MB. Details in `docs/dnam-partial-age.md` | GEO public data; derived coefficients |

| `tx_age_effects_nongtex.csv.gz` | `compare-age` (transcriptomics) | Per gene x tissue x study age effects from ten non-GTEx studies (Peters 2015, Glass 2013, Li 2026, Xu 2024, Su 2015, Zahn 2006, Tumasian 2021, Rodwell 2004, Reynolds 2015, An 2025); built by `tools/reference/build_tx_direction.py` | CC BY / CC0 |
| `tx_age_direction_nongtex.csv.gz` | `compare-age` (transcriptomics) | Stouffer merge of the above per gene x tissue; `any` = across tissues | CC BY / CC0 |
| `gtex_tx_age_models.json.gz`, `gtex_tx_age_validation.json` | `expression-age`, `assess`, `compare-age` | Fitted by `tools/reference/fit_gtex_age.py` on GTEx v10 public TPM; all samples of the LongevityBench GTEx test donors removed (same source, different individuals) | GTEx open access |
| `gene_aliases.json.gz` | transcriptome parsing | HGNC previous/alias symbols and MT- spellings for the genes above | CC0 |
| `olink_age_effects_merged.csv.gz` | `compare-age` (proteomics), `protein-age` | Inverse-variance merge of CKB (Iona 2025) and UKB-PPP (Sun 2023 ST5; Eldjarn 2023 ST14 where Sun has no row) per-protein age effects; built by `tools/reference/build_olink_refs.py` | CC BY 4.0 |
| `olink_organage_goeminne2025.json.gz` | `protein-age`, `assess` | Published coefficients: Goeminne et al., Cell Metab 2025, OrganAge conventional and organismal 1st-generation models (fold 1) and UKB NPX SDs (Table S3) | academic / non-commercial |

`olink_organage_goeminne2025.json.gz` holds a published method (tier `published`), not a fit of this library; its licence
does not allow commercial use without the authors' licence. Details, validation and open questions: `docs/omics-v1.md`.

None of the first three sources is a LongevityBench source. Checked against the benchmark's own source labels on
2026-11-16: its clinical items are NHANES 1999-2000 participants; its methylation items come from 16 named GEO
series; its proteomic items come from small public Olink Explore cohorts (not UK Biobank). Generation Scotland and
China Kadoorie Biobank individual data are not on GEO and are not among those cohorts.

The v2 models never read NHANES 1999-2000 or 2001-2002 for fitting, tuning or choosing features (the training scripts
refuse to load them, and check every training SEQN against the benchmark's exclusion list). 2001-2002 is read only by
`tools/reference/compare_mortality_2001.py`, which scores the finished survival model. Method, data, results and
limits: `docs/clinical-v2.md`.

The methylation age posterior is fitted on GEO series: its training and validation series are checked against the
benchmark's 16 series and 869 samples by id, and by sample title, description, contributor and super-series for
re-submissions (none found). Method, data and results: `docs/dnam-partial-age.md`.
