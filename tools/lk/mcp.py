"""A stdio MCP server over the same functions the command line uses.

Newline-delimited JSON-RPC 2.0 on stdin/stdout; logs go to stderr. Standard library only.
Tool names follow LongPi's native tools (find_methods, read_method, run_method,
query_evidence, review_change, review_trend) so a host can switch between them.
"""

from __future__ import annotations

import json
import math
import sys
import traceback
from typing import Any, Callable, Dict, List, Optional

from . import advise, assess, clinical_v2, combine, gene_age, cohort, geo, series, compare, evidence, methods, noise, panel, proteome, reference, transcriptome
from .library import Library, LKError
from .run import run as run_method

SUPPORTED = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
FALLBACK = "2025-06-18"  # answered when the client asks for a version not listed above

# What the library does, in one paragraph: the MCP server's instructions and the prompt hook's notice both use it, so a
# host that sees only one of them (no hooks, or MCP tools deferred behind a search) still learns what it is for.
CAPABILITIES = (
    "It computes, rather than recalls: published age, survival, kidney-function, body-fat and cardiovascular-risk "
    "equations and ageing clocks from a person's measurements (assess, run_method, estimate_age, compare_age); whether a "
    "named intervention suits a described person, from a rule table of contraindications and required facts "
    "(advise_intervention); what human studies show for a drug, supplement or diet (query_evidence); whether a change "
    "between tests exceeds within-person variation, from published biological-variation data (review_change, "
    "review_trend); case-control tests on per-sample ageing-clock values with the design chosen for pairing and age "
    "(list_annotations, contrast_groups); whether a gene's expression changes with age in a tissue (gene_age). Results "
    "state their source and, where it was measured, their held-out accuracy. It runs on this machine and needs no "
    "internet.")
INSTRUCTIONS = (
    "Longevity and ageing methods from published papers, with an evidence store and within-person variation data. "
    + CAPABILITIES + " For a question or data task in these areas, call the matching tool before answering, then weigh "
    "its result with your own knowledge. Every result names its source; animal or cell results are not human effects, "
    "and nothing here is a dose or a reason to start or stop a medicine."
)

_MEAS = {"type": "array", "description": "Lab or body measurements from ONE sampling occasion.",
         "items": {"type": "object", "properties": {
             "item": {"type": "string", "description": "name as on the report, e.g. 肌酐, creatinine, 收缩压"},
             "value": {"type": "number"},
             "unit": {"type": "string", "description": "unit as on the report, e.g. mg/dL, umol/L, mmHg"},
             "date": {"type": "string", "description": "sampling date YYYY-MM-DD (optional; mixed dates are refused)"}},
             "required": ["item", "value"]}}

_BACKGROUND = {"type": "object", "description": "history for survival v2. A term that is not recognised makes that whole list "
                                                "unknown (imputed), never 'absent'; common Chinese and English names are mapped",
               "properties": {
                   "conditions": {"type": "array", "items": {"type": "string", "enum": ["none"] + list(clinical_v2.NEW_CONDITIONS)},
                                  "description": "listed conditions; ['none'] = has none of them. An empty list or 'N/A' means "
                                                 "not known (imputed). When at least one modelled condition is listed, the "
                                                 "unlisted ones count as absent and the result says so (background_assumptions_zh)"},
                   "medications": {"type": "array", "items": {"type": "string", "enum": ["none"] + list(clinical_v2.NEW_MEDICATIONS)},
                                   "description": "prescription medicine classes; ['none'] = takes none. An empty list means not "
                                                  "known; when some are listed, unlisted classes count as not taken and the result says so"},
                   "rx_count": {"type": "number"},
                   "smoking": {"type": "string", "enum": ["never", "former", "current"]},
                   "self_rated_health": {"type": "string", "enum": ["excellent", "very_good", "good", "fair", "poor"]},
                   "activity_limited": {"type": ["boolean", "string"]},
                   "education": {"type": "string", "enum": ["less_than_9th_grade", "9_11th_grade", "high_school", "some_college",
                                                            "college_graduate"]}}}

TOOLS: List[Dict[str, Any]] = [
    {"name": "assess",
     "description": "Run everything the library can compute from a person's data in one call. Give panel_text (a pasted lab "
                    "report or panel in any language, or text with two omics profiles) or panel_ref, or measurements with "
                    "age and sex. For each person it runs every published method the data completes (phenotypic age and "
                    "mortality, eGFR, cardiovascular risk and others); when age is not given it adds lab age v2 (the age the "
                    "values look like, as a distribution); when age is given it adds survival v2 (5-20 year survival, "
                    "years-until-death band probabilities and likelihood ratios against people of the same age and sex); for "
                    "two people it adds P(A older) or P(A outlives B); both are this library's models, not published methods. "
                    "Give history as background {conditions, medications, rx_count, smoking, self_rated_health, "
                    "activity_limited, education} (or person_facts {A: {age, sex, background}} for several people); "
                    "when it is unclear where one person's data ends, pass people [{label, text}] instead of panel_text; "
                    "for two omics profiles it says which looks older. Each result names its tier and source. Names no method uses come back as "
                    "`unmatched`: if one is only spelled differently, call again with name_map. Use this first; use "
                    "run_method for one method's full detail.",
     "inputSchema": {"type": "object", "properties": {
         "panel_text": {"type": "string"},
         "panel_ref": {"type": "string", "description": "id of the prompt saved by the prompt hook; use instead of copying long data"},
         "people": {"type": "array", "description": "the text already split per person, when the marks in the text are unclear "
                                                    "(instead of panel_text)",
                    "items": {"type": "object", "properties": {"label": {"type": "string"}, "text": {"type": "string"}},
                              "required": ["text"]}},
         "measurements": {"type": "array", "items": {"type": "object", "properties": {
             "item": {"type": "string"}, "value": {"type": ["number", "string"]}, "unit": {"type": "string"}}, "required": ["item", "value"]}},
         "age": {"type": "number"}, "sex": {"type": "string", "enum": ["male", "female"]},
         "name_map": {"type": "object", "additionalProperties": {"type": "string"}},
         "include_reference": {"type": "string", "enum": ["auto", "always", "never"],
                               "description": "the v1 reference age estimate only; lab age v2 and survival v2 follow library_models"},
         "library_models": {"type": "string", "enum": ["auto", "never"], "description": "lab age v2 and survival v2 (default auto)"},
         "bands": {"type": "string", "description": "ranges you want probabilities for, as numbers: ages when the age is not given "
                                                    "('18-30, 30-45, 75+'; default decades), years until death when it is given "
                                                    "(default the usual 5-year intervals '0-5,5-10,10-15,15+')"},
         "background": _BACKGROUND,
         "person_facts": {"type": "object", "description": "{label: {age, sex, background}} for a panel with several people",
                          "additionalProperties": {"type": "object", "properties": {
                              "age": {"type": "number"}, "sex": {"type": "string", "enum": ["male", "female"]}, "background": _BACKGROUND}}},
         "tissue": {"type": "string", "description": "tissue of an expression profile in the text (e.g. whole_blood, skin, muscle_skeletal, "
                                                     "brain); the engine never guesses it"},
         "value_scale": {"type": "string", "enum": ["tpm", "log1p_tpm", "log2_tpm1"], "description": "scale of expression values, if known"},
         "protein_scale": {"type": "string", "enum": ["npx", "standardised", "offset_levels"],
                           "description": "Olink scale if known; otherwise the engine's scale gate decides"},
         "modality": {"type": "string", "enum": ["transcriptomics", "proteomics", "methylation"],
                      "description": "what an omics profile in the text is, when the host knows (otherwise: tissue given -> transcriptomics; "
                                     "names that are nearly all Olink assays -> proteomics)"},
         "prior_age": {"type": "string", "description": "methylation only, one sample: an age range known from a fact about the "
                                                        "population the sample comes from, such as '18-110' for an adult cohort; "
                                                        "never from ranges listed in the question. Not used when it equals or lies "
                                                        "inside one of the bands; the main result never includes it (extra field "
                                                        "with_prior). Not used for comparisons, protein or expression age"}}}},
    {"name": "find_methods",
     "description": "Find methods for a question or for the data a person has. Give `text` (the person's words) to match "
                    "intents, and/or `have` (measurement names they have) to see which tier-A methods are complete and what "
                    "is missing. Returns method names with status (runnable, draft, lookup).",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"},
         "have": {"type": "array", "items": {"type": "string"}},
         "panel_text": {"type": "string", "description": "a pasted lab panel or profile, any language, possibly several "
                                                         "people; returns which methods each person's data completes"},
         "intent": {"type": "string", "description": "an intent id from a previous result"},
         "include_lookups": {"type": "boolean", "description": "also list tier-B lookups and tools"}}}},
    {"name": "read_method",
     "description": "Inputs (units, accepted units, ranges), outputs, validation status and paper of one method.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "run_method",
     "description": "Run one method for one person (pass the panel as panel_text, or rows as measurements). Tier C and "
                    "undeclared methods are refused; draft methods need "
                    "allow_draft. Input problems (unit, range, missing value) come back as status input_problem with reasons.",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string"},
         "age": {"type": "number"},
         "sex": {"type": "string", "enum": ["male", "female"]},
         "measurements": _MEAS,
         "panel_ref": {"type": "string", "description": "id of the prompt saved by the prompt hook; use instead of copying long data"},
         "person": {"type": "string", "description": "which person (A, B, ...) when the panel describes several"},
         "panel_text": {"type": "string", "description": "instead of measurements: one person's pasted panel as text, any "
                                                         "language (e.g. 'Albumin (g/dL) 4.30; Creatinine (umol/L) 57.77; ...'); "
                                                         "age and sex are read from it when not given"},
         "answers": {"type": "object", "description": "yes/no answers the method asks for, keyed as read_method lists them "
                                                      "(e.g. smoker, diabetes, treated, north)",
                     "additionalProperties": {"type": ["boolean", "string", "number"]}},
         "medications": {"type": "array", "items": {"type": "string"}},
         "targets": {**_MEAS, "description": "target values for the levers output, where the method supports it"},
         "measurements_file": {"type": "string", "description": "path to a whole input file (e.g. methylation betas)"},
         "allow_draft": {"type": "boolean"},
         "allow_mixed_dates": {"type": "boolean"},
         "include_report": {"type": "boolean", "description": "also return the method's own report in Markdown"}},
         "required": ["name"]}},
    {"name": "estimate_age",
     "description": "What age a person's routine labs and body measurements look like, from a reference model this "
                    "library fitted on public US NHANES data (2011-2016; held-out 2017-2018 mean error about 10 years with all its items, "
                    "about 12 with the 9 PhenoAge items; lab age v2 under 'v2' gives its own error for the items used, about 13 "
                    "years with 9 items; the result's accuracy field is the one that applies). "
                    "Not a published method and not a biological age. Returns an estimate, a 90% interval and the "
                    "probability of each age band (18-29 ... 70+). Use when the age is unknown or to compare people. "
                    "Pass panel_text (any language; several people are estimated one by one) or measurements, and sex. "
                    "Also: blood DNA methylation. Text (or a file) with CpG ids and values (beta, percent or M, any layout; "
                    "any subset of CpGs) returns an age posterior over 0-110 years from a model this library fitted on public "
                    "whole-blood GEO series (estimate, 90% interval, band probabilities, CpGs used, informative or not, evidence "
                    "level). prior_age only from facts about the population the sample was taken from (for example 'an adult "
                    "cohort': 18-110), never from ranges listed in a question; the main result is always without the prior, "
                    "the result with it is an extra field (with_prior), and a conflict is flagged when most of the data-only "
                    "posterior lies outside the prior.",
     "inputSchema": {"type": "object", "properties": {
         "panel_text": {"type": "string"},
         "panel_ref": {"type": "string", "description": "id of the prompt saved by the prompt hook; use instead of copying long data"},
         "measurements": _MEAS,
         "sex": {"type": "string", "enum": ["male", "female"]},
         "file": {"type": "string", "description": "path to a text file of CpG values"},
         "values": {"type": "object", "additionalProperties": {"type": "number"}, "description": "{cg id: value}"},
         "people": {"type": "array", "description": "the text already split per person (lab panels or CpG values), instead of panel_text",
                    "items": {"type": "object", "properties": {"label": {"type": "string"}, "text": {"type": "string"}},
                              "required": ["text"]}},
         "prior_age": {"type": "string", "description": "methylation only: age interval known from the population the sample comes from "
                                                       "(not from ranges listed in a question), such as '18-110' for an adult cohort. "
                                                       "Not used when it equals or lies inside one of the bands; the main result never "
                                                       "includes it (extra field with_prior)"},
         "bands": {"type": "string", "description": "age ranges you want probabilities for, e.g. '18-30, 30-45, 45-60, 60-75, 75+' "
                                                    "(a shared edge belongs to the higher band); default decades"}}}},
    {"name": "compare_age",
     "description": "Which of two plasma proteomic (Olink NPX), blood methylation (CpG beta/M) or bulk RNA-seq profiles looks "
                    "older. Votes over every feature both profiles have, using its direction of change with age in published "
                    "cohorts (proteins: China Kadoorie Biobank + UK Biobank-PPP, inverse-variance merged; CpGs: Generation "
                    "Scotland (two EWAS) + NSPHS, inverse-variance merged, each sample first put on the M scale from its own "
                    "beta / percent / M reading, and fused with both samples' age posteriors; transcripts: non-GTEx studies per tissue, across-tissue fallback flagged low confidence), "
                    "weighted by association strength. Proteins also get the published OrganAge model applied to the "
                    "difference; transcripts with a tissue also get the GTEx-trained age-band model's P(A older). Both profiles "
                    "must come from the same platform. Pass panel_text (e.g. 'ELN (A: 0.31, B: -0.12); ...', a table with a name "
                    "column and two value columns, or two labelled sections such as Sample A / Sample B, 甲 / 乙), people "
                    "([{label, text}, {label, text}] when the labels are unclear), or profile_a and profile_b (transcripts: "
                    "{gene: value}, {ranked: [...]} or {bins: [[...]]}). A and B follow the real labels; the result says which "
                    "text each one is and the side it leans to, with a confidence; when the two are almost the same (score within 0.01 "
                    "of 0.5) looks_older is 'either' and no side is named (answer with the slightly more likely side and say the "
                    "confidence is very low; at exactly 0.5 pick either and say so). Methylation abstains when either sample "
                    "fails the single-sample checks (scale, degenerate values, misfit to blood).",
     "inputSchema": {"type": "object", "properties": {
         "panel_text": {"type": "string"},
         "panel_ref": {"type": "string", "description": "id of the prompt saved by the prompt hook; use instead of copying long data"},
         "profile_a": {"type": "object"},
         "profile_b": {"type": "object"},
         "modality": {"type": "string", "enum": ["proteomics", "methylation", "transcriptomics"]},
         "tissue": {"type": "string", "description": "tissue of transcriptome profiles (given by the host)"},
         "people": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "text": {"type": "string"}}},
                    "description": "the two profiles as [{label, text}, {label, text}] when the text's labels are unclear"},
         "bands": {"type": "string"}}}},
    {"name": "combine_effects",
     "description": "Two (or more) interventions or mutations each have a known effect on lifespan (percent change of mean "
                    "lifespan against control, in an animal model or any study): what is the effect of applying them together, and "
                    "does the combination outlive each single? Independent-action estimate (lifespan ratios multiply), chosen "
                    "beforehand among five zero-parameter rules on 1,031 double-intervention records of another organism; returns "
                    "the estimate, its validation error band, P(combination lives longer than each single) and the validation "
                    "results, so it can be weighed against specific knowledge of the two.",
     "inputSchema": {"type": "object", "properties": {
         "effects": {"type": "array", "description": "one entry per intervention: 'label=+8.6' text, or {label, effect} where effect is a "
                                                     "percent, a list of replicate percents, or text such as '592/545' (treated/control lifespans)",
                     "items": {"anyOf": [{"type": "string"}, {"type": "object"}]}}}, "required": ["effects"]}},
    {"name": "gene_age",
     "description": "Does a gene's expression rise or fall with age in a human tissue? GTEx v10 age association per tissue "
                    "(sex and death-circumstance adjusted) combined with human expression studies that did not use GTEx; blood cell "
                    "types from their own single-cell data (OneK1K, 981 donors) and fibroblasts from cultured-fibroblast data; serum or "
                    "plasma proteins from UK Biobank-PPP and China Kadoorie Biobank Olink age effects. Returns direction, z, the "
                    "evidence rows and how often that direction agreed with left-out independent data at that |z|; a cell type "
                    "read through another tissue is marked as a stand-in, and as a weak hint when that stand-in checks poorly.",
     "inputSchema": {"type": "object", "properties": {
         "genes": {"type": "array", "items": {"type": "string"}, "description": "gene symbols"},
         "tissue": {"type": "string", "description": "tissue or cell type in words, or a GTEx key"},
         "measure": {"type": "string", "enum": ["mrna", "protein"]}}, "required": ["genes"]}},
    {"name": "expression_age",
     "description": "Age band of one bulk RNA-seq profile (or P(A older) for two) from this library's GTEx-trained model "
                    "(GTEx v10 public TPM, every sample of a held-out donor list excluded; same source, different "
                    "individuals); one model per tissue on complete profiles. Takes gene -> expression, expression bins (highest "
                    "first) or an ordered gene list; partial inputs are mapped onto that model by a general partial-rank "
                    "method, and the cross-validation shown is for the input form given. "
                    "The tissue must be given. Returns band probabilities (GTEx decades or `bands`), an estimate, a 90% interval, "
                    "what was matched, and the model card with donor-grouped cross-validation results.",
     "inputSchema": {"type": "object", "properties": {
         "panel_text": {"type": "string"}, "panel_ref": {"type": "string"},
         "expression": {"type": "object", "description": "{gene: value}, {ranked: [genes, highest first]} or {bins: [[genes], ...] highest first}"},
         "profile_a": {"type": "object"}, "profile_b": {"type": "object"},
         "tissue": {"type": "string"}, "bands": {"type": "string"},
         "value_scale": {"type": "string", "enum": ["tpm", "log1p_tpm", "log2_tpm1"]},
         "people": {"type": "array", "description": "two profiles already split per person [{label, text}], instead of panel_text",
                    "items": {"type": "object", "properties": {"label": {"type": "string"}, "text": {"type": "string"}},
                              "required": ["text"]}}}}},
    {"name": "protein_age",
     "description": "Age from one plasma Olink profile with the published OrganAge conventional model (Goeminne 2025 Cell Metab, "
                    "UK Biobank Olink Explore 3072; licence academic/non-commercial). A scale gate first decides whether the "
                    "values are NPX on the UK Biobank scale, standardised, or on another level scale (then no absolute age). "
                    "Missing proteins widen the interval; the coverage correction is this library's.",
     "inputSchema": {"type": "object", "properties": {
         "panel_text": {"type": "string"}, "panel_ref": {"type": "string"},
         "proteins": {"type": "object", "additionalProperties": {"type": "number"}},
         "scale": {"type": "string", "enum": ["npx", "standardised", "offset_levels"]}, "bands": {"type": "string"}}}},
    {"name": "fetch_geo_series",
     "description": "Research use: fetch a public GEO methylation series for cohort analysis into a directory: the sample "
                    "annotations and the value rows of the CpGs the requested clocks read (NCBI GEO first, then the EBI "
                    "mirror). Follow with series_clocks, list_annotations and contrast_groups.",
     "inputSchema": {"type": "object", "required": ["gse", "out_dir"], "properties": {
         "gse": {"type": "string"}, "out_dir": {"type": "string"},
         "what": {"type": "string", "enum": ["annotations", "betas", "both"]},
         "clocks": {"type": "array", "items": {"type": "string"}}}}},
    {"name": "series_clocks",
     "description": "Research use: clock readouts for every sample of a methylation matrix (first column CpG id, one column "
                    "per sample), written as one table with a column per clock (Horvathv1, Horvathv2, Hannum, PhenoAge, Lin; "
                    "research-only: DunedinPACE, GrimAgeV1, GrimAgeV2, which need per-sample ages and sexes). Use the table "
                    "as values_file for contrast_groups.",
     "inputSchema": {"type": "object", "required": ["betas", "out"], "properties": {
         "betas": {"type": "string"}, "out": {"type": "string"}, "clocks": {"type": "array", "items": {"type": "string"}},
         "ages": {"type": "object", "additionalProperties": {"type": "number"}},
         "sexes": {"type": "object", "additionalProperties": {"type": "string"}}}}},
    {"name": "contrast_groups",
     "description": "Research use: is a clock readout higher, lower or not significantly different in the case group than in "
                    "the control group of a study (for example a public GEO methylation series)? Give per-sample readouts as "
                    "values {sample: number} or values_file + value_column, the two sample lists, and the measure the paper "
                    "used: age (raw clock output), acceleration_residual (clock regressed on chronological age), "
                    "acceleration_difference (clock minus age) or rate. The test follows the design: paired when the same "
                    "individuals are in both groups, age-adjusted regression for a raw clock output with known ages, Welch "
                    "otherwise. When the study says both groups are the same individuals (before/after, matched tissues) "
                    "and no annotation names them, pass design 'paired': the individuals are read from the sample titles. Ages and individuals come from ages/subjects, or from annotations_file with age_field and "
                    "subject_field (call list_annotations first and choose the fields yourself; unchosen fields are guessed "
                    "and flagged). Without sample lists, define a group by annotation values: annotations_file with "
                    "case_where / control_where {field: value or [values]} and optionally exclude_where (list_annotations "
                    "gives each field's values with counts). Returns call, direction, P value, effect and the method used.",
     "inputSchema": {"type": "object", "properties": {
         "values": {"type": "object", "additionalProperties": {"type": "number"}},
         "values_file": {"type": "string"}, "value_column": {"type": "string"}, "id_column": {"type": "string"},
         "case": {"type": "array", "items": {"type": "string"}}, "control": {"type": "array", "items": {"type": "string"}},
         "case_where": {"type": "object", "description": "annotation field -> value or list of values (used when case is empty)"},
         "control_where": {"type": "object", "description": "annotation field -> value or list of values (used when control is empty)"},
         "exclude_where": {"type": "object", "description": "annotation field -> values whose samples are left out of both groups"},
         "measure": {"type": "string", "enum": ["age", "acceleration_residual", "acceleration_difference", "rate", "other"]},
         "ages": {"type": "object", "additionalProperties": {"type": "number"}},
         "subjects": {"type": "object", "additionalProperties": {"type": "string"}},
         "annotations_file": {"type": "string"}, "age_field": {"type": "string"}, "subject_field": {"type": "string"},
         "design": {"type": "string", "enum": ["auto", "welch", "age_adjusted", "paired"]},
         "residual_pool": {"description": "where the clock-on-age line of acceleration_residual is fitted, as the study "
                                          "defines it: 'groups' (default, the two groups compared), 'control' (the control "
                                          "group only), 'all_samples' (every sample of the series with an age) or a list of "
                                          "sample ids"},
         "alpha": {"type": "number"}, "threshold_text": {"type": "string", "description": "the paper's criterion, e.g. 'P < 0.05'"}}}},
    {"name": "list_annotations",
     "description": "Sample annotations of a GEO series (from a series-matrix header or an EBI sdrf file): every field with "
                    "counts and examples, and this library's guess of the chronological-age and individual fields. Use it to "
                    "choose age_field and subject_field for contrast_groups.",
     "inputSchema": {"type": "object", "required": ["file"], "properties": {"file": {"type": "string"}}}},
    {"name": "advise_intervention",
     "description": "Is a longevity intervention (caloric restriction, intermittent fasting, exercise, rapamycin, metformin, "
                    "NMN/NR, spermidine, senolytics, resveratrol, omega-3, vitamin D, creatine, diets, training, sauna, "
                    "acarbose, SGLT2 inhibitors, hormones) suitable for this person? Returns "
                    "the human evidence with sources, every caution checked against the facts you give (a caution whose facts "
                    "are missing comes back as unknown, with the facts to ask for in missing_facts), what to monitor, and a "
                    "lean derived by fixed rules (not_advised, clinician_first, needs_facts, reasonable_to_consider, "
                    "insufficient_human_evidence), and evidence_gaps (people like this one were not included in the "
                    "evidence; not a caution). Read the person's conditions and medicines from their words and pass them "
                    "with the listed values; pass an empty list when they have none. A word the engine does not recognise "
                    "makes that whole list unknown. A number may be given in the listed unit or as {value, unit} "
                    "(e.g. {\"value\": 120, \"unit\": \"ng/mL\"}); a unit the engine does not list is not used. Without a "
                    "stated dose a lean is still given, on the premise that the dose stays within dose_limits. Benefit "
                    "counts only for people the trials covered (benefit_coverage). No dose is given and nothing is decided "
                    "for the person.",
     "inputSchema": {"type": "object", "required": ["intervention"], "properties": {
         "intervention": {"type": "string", "maxLength": advise.MAX_NAME},
         "panel_text": {"type": "string", "maxLength": advise.MAX_TEXT}, "panel_ref": {"type": "string", "maxLength": advise.MAX_NAME},
         "person": {"type": "string", "maxLength": advise.MAX_NAME,
                    "description": "which person of panel_text (its label); an error lists the people found when it does not match"},
         "age": {"type": "number"},
         "sex": {"type": "string", "maxLength": advise.MAX_NAME,
                 "description": "male or female; 男/女/男性/女性/男士/女士/先生/男的/女的, M/F are read the same way"},
         **{k: {"oneOf": [{"type": "number"},
                          {"type": "object", "required": ["value", "unit"],
                           "properties": {"value": {"type": "number"}, "unit": {"type": "string"}}}],
                "description": f"in {u}, or {{value, unit}} to convert from the report's unit"}
            for k, u in advise.NUMERIC.items() if k != "age"},
         **{k: {"type": "boolean"} for k in advise.BOOLEAN},
         "conditions": {"type": "array", "maxItems": advise.MAX_LIST, "items": {"type": "string", "enum": list(advise.CONDITIONS)}},
         "medications": {"type": "array", "maxItems": advise.MAX_LIST, "items": {"type": "string", "enum": list(advise.MEDICATIONS)}},
         "measurements": {"type": "array", "maxItems": advise.MAX_ROWS,
                          "description": "lab values with their units, converted by the library's shared unit table",
                          "items": {"type": "object", "properties": {"item": {"type": "string", "maxLength": advise.MAX_NAME},
                                                                     "value": {"type": "number"},
                                                                     "unit": {"type": "string", "maxLength": advise.MAX_NAME}},
                                    "required": ["item", "value"]}},
         # the same units and frequency rule as advise.weekly_dose: a dose needs per (day|week|month) or every_days
         "dose": {"type": "object", "description": "the dose the person states (never proposed by the engine); becomes mg per week; "
                                                   "give per (day, week or month) or every_days",
                  "properties": {"value": {"type": "number", "exclusiveMinimum": 0},
                                 "unit": {"type": "string", "enum": sorted(advise.DOSE_UNITS) + list(advise.DOSE_IU_UNITS)},
                                 "per": {"type": "string", "enum": sorted(advise.DOSE_PER_WEEK)},
                                 "times": {"type": "number", "exclusiveMinimum": 0},
                                 "every_days": {"type": "number", "exclusiveMinimum": 0}},
                  "required": ["value", "unit"],
                  "anyOf": [{"required": ["per"]}, {"required": ["every_days"]}]}}}},
    {"name": "query_evidence",
     "description": "What the papers collected in this library state about drugs, supplements, diets, genes or proteins: "
                    "grouped into human studies, animal and cell experiments, each row with DOI and location; plus "
                    "trial-average effects. An entity that is not collected is not evidence of safety or of no effect.",
     "inputSchema": {"type": "object", "properties": {
         "entities": {"type": "array", "items": {"type": "string"}, "minItems": 1},
         "limit": {"type": "integer", "minimum": 1, "maximum": 100, "description": "rows per group (default 12)"}},
         "required": ["entities"]}},
    {"name": "review_change",
     "description": "Is the change between earlier and later values of one marker beyond normal within-person variation? "
                    "Values must be in the same unit; several values per side are means of separate days.",
     "inputSchema": {"type": "object", "properties": {
         "marker": {"type": "string"},
         "before": {"type": "array", "items": {"type": "number"}, "minItems": 1},
         "after": {"type": "array", "items": {"type": "number"}, "minItems": 1},
         "gap_days": {"type": "integer"}},
         "required": ["marker", "before", "after"]}},
    {"name": "review_trend",
     "description": "Slow drift over several dated values of one marker (pairs, first vs latest, and a slope test).",
     "inputSchema": {"type": "object", "properties": {
         "marker": {"type": "string"},
         "series": {"type": "array", "items": {"type": "object", "properties": {
             "date": {"type": "string"}, "value": {"type": ["number", "string"]}, "unit": {"type": "string"}},
             "required": ["date", "value"]}, "minItems": 1}},
         "required": ["marker", "series"]}},
    {"name": "plan_experiment",
     "description": "Could one person see an intervention's effect on a marker? mode plan: trial-average effect against the "
                    "person's noise band and how many repeat measurements are needed; mode predict: probability of "
                    "detecting and of a truly favourable change (statistical model).",
     "inputSchema": {"type": "object", "properties": {
         "mode": {"type": "string", "enum": ["plan", "predict"]},
         "marker": {"type": "string"}, "intervention": {"type": "string"},
         "baseline": {"type": "number"}, "unit": {"type": "string"},
         "repeats": {"type": "integer", "minimum": 1}, "per_units": {"type": "number"},
         "adherence": {"type": "number"}},
         "required": ["mode", "marker"]}},
]


def _num_list(values: Any, what: str) -> List[str]:
    if isinstance(values, (int, float)) and not isinstance(values, bool):
        values = [values]
    if not isinstance(values, list) or not values:
        raise LKError(f"{what} must be a non-empty list of numbers", "bad_input", 3)
    out = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise LKError(f"{what}: {v!r} is not a finite number", "bad_input", 3)
        out.append(repr(float(v)))
    return out


def _str_list(values: Any, what: str) -> List[str]:
    """A list of non-empty strings; a single string counts as a list of one (never split into characters)."""
    if values is None:
        return []
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise LKError(f"{what} must be a list of strings", "bad_input", 3)
    return [v for v in values if v.strip()]


def _int(value: Any, what: str, minimum: int = 1) -> int:
    if isinstance(value, bool):
        raise LKError(f"{what} must be an integer", "bad_input", 3)
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise LKError(f"{what} must be an integer, got {value!r}", "bad_input", 3)
    if number < minimum or (isinstance(value, float) and value != number):
        raise LKError(f"{what} must be an integer >= {minimum}, got {value!r}", "bad_input", 3)
    return number


def _number(value: Any, what: str) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise LKError(f"{what} must be a finite number, got {value!r}", "bad_input", 3)
    return repr(float(value))


def _noise(lib: Library, argv: List[str]) -> Dict[str, Any]:
    try:
        return {**noise.compute(argv, str(lib.root)), **lib.stamp()}
    except ValueError as exc:
        raise LKError(str(exc), "bad_input", 3)


def _text(value: Any, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise LKError(f"{what} must be a non-empty string", "bad_input", 3)
    if value.lstrip().startswith("-"):  # would be read as an option by the variation parser
        raise LKError(f"{what} cannot start with '-': {value!r}", "bad_input", 3)
    return value


def _prior_not_used(result: Dict[str, Any], args: Dict[str, Any]) -> Dict[str, Any]:
    """prior_age is used only for one methylation sample's age; a comparison, protein or expression age says so."""
    if args.get("prior_age") not in (None, "", []) and isinstance(result, dict):
        result = {**result, "prior_not_used_zh": "prior_age 只用于单份甲基化样本的年龄后验；两人比较、蛋白年龄、表达谱年龄不使用先验，本结果没有采用。"}
    return result


def call(lib: Library, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "assess":
        return assess.assess(lib, {k: args.get(k) for k in ("panel_text", "panel_ref", "people", "measurements", "age", "sex", "name_map",
                                                         "include_reference", "library_models", "bands",
                                                         "background", "person_facts", "tissue", "value_scale", "protein_scale", "modality",
                                                         "prior_age")
                                   if args.get(k) is not None})
    if name == "find_methods":
        out: Dict[str, Any] = {}
        text = args.get("text")
        if text is not None and not isinstance(text, str):
            raise LKError("text must be a string", "bad_input", 3)
        have = _str_list(args.get("have"), "have")
        if args.get("panel_text") is not None:
            if not isinstance(args["panel_text"], str):
                raise LKError("panel_text must be a string", "bad_input", 3)
            out["panel"] = panel.detect(lib, args["panel_text"])
            if not text and not have:
                return out
        if text:
            out["find"] = methods.find(lib, text)
        if have or args.get("intent") or args.get("include_lookups") or not text:
            out["methods"] = methods.methods(lib, intent=args.get("intent") or None, have=have,
                                             include_lookups=bool(args.get("include_lookups")))
        return out
    if name == "read_method":
        return methods.describe(lib, str(args.get("name", "")))
    if name == "run_method":
        payload = {k: args.get(k) for k in ("age", "sex", "measurements", "targets", "measurements_file", "panel_text",
                                            "panel_ref", "person")}
        payload["medications"] = _str_list(args.get("medications"), "medications")
        answers = args.get("answers") or {}
        if not isinstance(answers, dict):
            raise LKError("answers must be an object {key: value}", "bad_input", 3)
        payload["arguments"] = answers
        return run_method(lib, str(args.get("name", "")), payload, allow_draft=args.get("allow_draft") is True,
                          allow_mixed_dates=args.get("allow_mixed_dates") is True,
                          include_report=args.get("include_report") is True)
    if name == "estimate_age":
        return reference.estimate_from_payload(lib, {k: args.get(k) for k in ("panel_text", "panel_ref", "measurements", "sex", "bands", "file",
                                                                               "values", "prior_age", "people") if args.get(k) is not None})
    if name == "compare_age":
        return _prior_not_used(compare.compare_from_payload(lib, {k: args.get(k) for k in ("panel_text", "panel_ref", "profile_a", "profile_b",
                                                                                          "modality", "tissue", "people", "bands")}), args)
    if name == "combine_effects":
        return combine.from_payload(lib, {"effects": args.get("effects")})
    if name == "gene_age":
        return gene_age.from_payload(lib, {k: args.get(k) for k in ("genes", "tissue", "measure")})
    if name == "expression_age":
        return _prior_not_used(transcriptome.from_payload(lib, {k: args.get(k) for k in ("panel_text", "panel_ref", "expression", "profile_a",
                                                                                         "profile_b", "tissue", "bands", "value_scale", "people")}), args)
    if name == "protein_age":
        return _prior_not_used(proteome.from_payload(lib, {k: args.get(k) for k in ("panel_text", "panel_ref", "proteins", "scale", "bands")}), args)
    if name == "fetch_geo_series":
        gse, out_dir, what = _text(args.get("gse"), "gse"), _text(args.get("out_dir"), "out_dir"), args.get("what") or "both"
        try:
            got = {"gse": gse, **lib.stamp()}
            if what in ("annotations", "both"):
                got["annotations"] = geo.fetch_annotations(gse, out_dir)
            if what in ("betas", "both"):
                got["betas"] = geo.fetch_betas(gse, out_dir, series.needed_cpgs(lib, args.get("clocks") or None))
        except ValueError as exc:
            raise LKError(str(exc), "bad_input", 3) from exc
        parts = [v for k, v in got.items() if k in ("annotations", "betas")]
        got["status"] = "ok" if parts and all(v.get("status") == "ok" for v in parts) else "not_computed"
        return got
    if name == "series_clocks":
        return series.series_clocks(lib, _text(args.get("betas"), "betas"), _text(args.get("out"), "out"), args.get("clocks") or None,
                                    args.get("ages"), args.get("sexes"))
    if name == "contrast_groups":
        return cohort.contrast_from_payload(lib, dict(args))
    if name == "list_annotations":
        return cohort.annotations_from_file(lib, _text(args.get("file"), "file"))
    if name == "advise_intervention":
        return advise.advise(lib, {k: v for k, v in args.items() if v is not None})
    if name == "query_evidence":
        limit = _int(args["limit"], "limit") if args.get("limit") is not None else 12
        return evidence.query(lib, _str_list(args.get("entities"), "entities"), limit=limit)
    if name == "review_change":
        argv = ["change", "--marker", _text(args.get("marker"), "marker"),
                "--before", *_num_list(args.get("before"), "before"), "--after", *_num_list(args.get("after"), "after")]
        if args.get("gap_days") is not None:
            argv += ["--gap-days", str(_int(args["gap_days"], "gap_days", minimum=0))]
        return _noise(lib, argv)
    if name == "review_trend":
        series = args.get("series")
        if not isinstance(series, list) or not series:
            raise LKError("series must be a non-empty list of {date, value, unit?}", "bad_input", 3)
        tokens = []
        for p in series:
            if not isinstance(p, dict) or not isinstance(p.get("date"), str) or p.get("value") is None:
                raise LKError(f"series point {p!r} needs a date string and a value", "bad_input", 3)
            value = p["value"]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                value = _number(value, "series value")
            elif not isinstance(value, str):  # strings carry censored values such as "<0.5"
                raise LKError(f"series value {value!r} must be a number or a string", "bad_input", 3)
            parts = [p["date"].strip(), str(value).strip()]
            if p.get("unit"):
                parts.append(str(p["unit"]).strip())
            if any(":" in x for x in parts[:2]) or any(x.startswith("-") and not x[1:2].isdigit() for x in parts):
                raise LKError(f"series point {p!r} has a ':' or a leading '-' it cannot carry", "bad_input", 3)
            tokens.append(":".join(parts))
        return _noise(lib, ["trend", "--marker", _text(args.get("marker"), "marker"), "--series", *tokens])
    if name == "plan_experiment":
        mode = args.get("mode")
        if mode not in ("plan", "predict"):
            raise LKError("mode must be plan or predict", "bad_input", 3)
        if mode == "predict" and not args.get("intervention"):
            raise LKError("predict needs an intervention", "bad_input", 3)
        argv = [mode, "--marker", _text(args.get("marker"), "marker")]
        if args.get("intervention") is not None:
            argv += ["--intervention", _text(args["intervention"], "intervention")]
        if args.get("unit") is not None:
            argv += ["--unit", _text(args["unit"], "unit")]
        if args.get("baseline") is not None:
            argv += ["--baseline", _number(args["baseline"], "baseline")]
        if args.get("per_units") is not None:
            argv += ["--per-units", _number(args["per_units"], "per_units")]
        if args.get("repeats") is not None:
            argv += ["--repeats", str(_int(args["repeats"], "repeats"))]
        if mode == "predict" and args.get("adherence") is not None:
            argv += ["--adherence", _number(args["adherence"], "adherence")]
        return _noise(lib, argv)
    raise RpcError(-32602, f"unknown tool: {name!r}")



# Entry tools a host needs for a first call; Claude Code otherwise defers every MCP tool behind a search step, so the host
# sees only bare names and tends to answer from recall or write its own code. The rest stay deferred to save context.
UPFRONT = ("assess", "run_method", "advise_intervention", "query_evidence", "review_change", "review_trend",
           "list_annotations", "contrast_groups", "gene_age")


def listed_tools() -> List[Dict[str, Any]]:
    return [{**t, "_meta": {"anthropic/alwaysLoad": True}} if t["name"] in UPFRONT else t for t in TOOLS]

class RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


TOOL_NAMES = {t["name"] for t in TOOLS}
# Results whose status means the tool did not produce what was asked; refusals and input problems are answers.
ERROR_STATUSES = {"error", "missing_dependency"}


class Server:
    """stdio MCP server. Protocol messages go to the real stdout; anything else printed while serving goes to stderr."""

    def __init__(self, lib: Library, out=None, log=None) -> None:
        self.lib = lib
        self.out = out
        self.log = log or sys.stderr

    def _write(self, payload: Any) -> None:
        # allow_nan=False: NaN/Infinity are not JSON; a result that has them is a bug, reported as an error instead.
        text = json.dumps(payload, ensure_ascii=False, allow_nan=False) + "\n"
        if hasattr(self.out, "buffer"):
            self.out.buffer.write(text.encode("utf-8"))
        else:
            self.out.write(text)
        self.out.flush()

    def send(self, message: Any) -> None:
        try:
            self._write(message)
        except ValueError:  # NaN in a result
            mid = message.get("id") if isinstance(message, dict) else None
            self._write({"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": "result held a non-finite number"}})

    @staticmethod
    def _error(mid: Any, code: int, message: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

    def handle(self, msg: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return self._error(None, -32600, "invalid request")
        if "method" not in msg and ("result" in msg or "error" in msg):
            return None  # a response to a request this server never sends; ignore
        method, mid = msg.get("method"), msg.get("id")
        is_request = "id" in msg
        if is_request and (isinstance(mid, bool) or not isinstance(mid, (str, int))):
            return self._error(None, -32600, "id must be a string or an integer")
        if not isinstance(method, str):
            return self._error(mid, -32600, "invalid request") if is_request else None
        handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {
            "initialize": self.initialize, "ping": lambda p: {},
            "tools/list": lambda p: {"tools": listed_tools()}, "tools/call": self.tools_call,
            "resources/list": lambda p: {"resources": []}, "prompts/list": lambda p: {"prompts": []},
        }
        if not is_request:  # notifications (initialized, cancelled, ...) need no answer
            return None
        fn = handlers.get(method)
        if fn is None:
            return self._error(mid, -32601, f"method not found: {method}")
        params = msg.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return self._error(mid, -32602, "params must be an object")
        try:
            return {"jsonrpc": "2.0", "id": mid, "result": fn(params)}
        except RpcError as exc:
            return self._error(mid, exc.code, str(exc))
        except Exception:  # never let one bad call end the session, never send a traceback to the client
            traceback.print_exc(file=self.log)
            return self._error(mid, -32603, "internal error")

    def initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        asked = params.get("protocolVersion")
        version = asked if asked in SUPPORTED else FALLBACK
        return {"protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "longevity-skills", "version": self.lib.release},
                "instructions": INSTRUCTIONS}

    def tools_call(self, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or name not in TOOL_NAMES:
            raise RpcError(-32602, f"unknown tool: {name!r}")
        args = params.get("arguments")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise RpcError(-32602, "arguments must be an object")
        try:
            result = call(self.lib, name, args)
            is_error = isinstance(result, dict) and result.get("status") in ERROR_STATUSES
        except LKError as exc:
            result, is_error = {"error": exc.code, "message": str(exc)}, True
        except (TypeError, ValueError, KeyError, AttributeError, ZeroDivisionError, OverflowError) as exc:
            traceback.print_exc(file=self.log)
            result, is_error = {"error": "bad_input", "message": f"{type(exc).__name__}: {exc}"}, True
        try:
            text = json.dumps(result, ensure_ascii=False, allow_nan=False)
        except ValueError:
            text, is_error = json.dumps({"error": "bad_input", "message": "the result held a non-finite number"}), True
        return {"content": [{"type": "text", "text": text}], "isError": is_error}

    def _line(self, raw: bytes) -> None:
        line = raw.decode("utf-8", errors="replace").strip()
        if not line:
            return
        try:
            msg = json.loads(line)
        except (ValueError, RecursionError):
            self.send(self._error(None, -32700, "parse error"))
            return
        if isinstance(msg, list):  # batches (2025-03-26) are answered together
            if not msg:
                self.send(self._error(None, -32600, "empty batch"))
                return
            replies = [r for r in (self.handle(m) for m in msg) if r is not None]
            if replies:
                self.send(replies)
            return
        reply = self.handle(msg)
        if reply is not None:
            self.send(reply)

    def serve(self, stream=None) -> int:
        """Read newline-delimited JSON-RPC as bytes (UTF-8, bad bytes replaced) until EOF."""
        real_stdout = sys.stdout
        if self.out is None:
            self.out = real_stdout
        if stream is None:
            stream = sys.stdin.buffer
        sys.stdout = sys.stderr  # stray prints from anything we call cannot corrupt the protocol stream
        try:
            for raw in stream:
                if isinstance(raw, str):
                    raw = raw.encode("utf-8", errors="replace")
                try:
                    self._line(raw)
                except Exception:  # keep serving whatever one line did
                    traceback.print_exc(file=self.log)
                    try:
                        self.send(self._error(None, -32603, "internal error"))
                    except Exception:
                        pass
        finally:
            sys.stdout = real_stdout
        return 0
