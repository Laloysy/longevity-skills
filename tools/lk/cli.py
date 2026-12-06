"""Command line: `longevity <command>`. Every command prints one JSON object on stdout (`--help` prints text)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from . import advise, assess, combine, gene_age, clinical_v2, cohort, compare, evidence, geo, methods, noise, panel, proteome, reference, series, store, transcriptome
from .library import Library, LKError, open_library
from . import mcp as _mcp
from .run import parse_measurement
from .run import run as run_method

NOISE_COMMANDS = {"change", "trend", "plan", "predict", "markers"}
EXIT = {"ok": 0, "input_problem": 3, "not_computed": 3, "refused": 4, "missing_dependency": 5, "error": 1}
# a command's own result status -> exit code (see "Exit codes" in USAGE): an input the engine could not use, or an
# intervention not in the table, is exit 3 for every command; any other status (ok, abstained, per_person, ...) is 0
STATUS_EXIT = {"input_problem": 3, "not_in_table": 3, "not_computed": 3, "tissue_needed": 3, "too_many_columns": 3,
               "refused": 4, "missing_dependency": 5}


def status_exit(out: Any) -> int:
    return STATUS_EXIT.get(out.get("status"), 0) if isinstance(out, dict) and isinstance(out.get("status"), str) else 0
ERROR_EXIT = {"bad_input": 3, "usage": 2, "unknown_method": 2, "unknown_intent": 2, "library_not_found": 2}

USAGE = """\
longevity: methods, evidence and within-person variation from the longevity-skills library. Output is JSON.

  longevity find 我的生物年龄是多少                     match the person's words to intents and methods
  longevity methods [--intent ID] [--have 肌酐,白蛋白] [--all]   tier-A methods; with --have, what is still missing
  longevity describe ckd-epi-2021-egfr                 inputs, units, ranges, outputs, validation, paper
  longevity run ckd-epi-2021-egfr --age 62 --sex female -m '肌酐=78 umol/L'
  longevity run china-par-ascvd-risk --input person.json   (or --input - for stdin)
  longevity run accelerated-biological-aging-risk --panel-file labs.txt   a pasted panel, any language
  longevity assess labs.txt                            run everything a pasted panel allows, per person, in one call
  longevity detect labs.txt                            which methods a pasted panel completes, per person
  longevity estimate-age --panel-file labs.txt         what age the labs look like (reference model, not a paper)
  longevity estimate-age --panel-file cpgs.txt         what age any set of blood CpG values looks like
  longevity compare-age --panel-file two.txt           which of two protein/methylation/expression profiles looks older
  longevity expression-age --tissue whole_blood x.txt  age band of an RNA-seq profile (GTEx-trained reference model)
  longevity protein-age olink.txt                      age from an Olink profile (published OrganAge model, scale gate)
  longevity gene-age CDKN2A --tissue muscle            does a gene's expression rise or fall with age in a human tissue
  longevity combine "X=+8.6" "Y=-39.2"                 two interventions' known lifespan effects -> effect of both together
  longevity contrast --input spec.json                 case vs control for a clock readout in a public dataset (research)
  longevity annotations GSE_series_matrix_header.txt   sample annotations of a GEO series, to pick age and individual fields
  longevity geo-fetch GSE25395 --out dir               fetch a GEO series' annotations and the CpG rows the clocks need (research)
  longevity series-clocks --betas m.csv --out v.csv    clock readouts for every sample of a methylation matrix (research)
  longevity evidence NMN [雷帕霉素 ...]                 what the collected papers state, grouped human/animal/cell
  longevity advise 热量限制 --age 52 --fact bmi=27.5 --condition gout   is an intervention suitable for this person: evidence, checks, monitoring
  longevity change --marker 收缩压 --before 138 --after 131       is a change beyond normal variation
  longevity trend --marker 空腹血糖 --series 2024-09-03:5.0 2025-09-02:5.3 2026-09-01:5.6
  longevity plan --marker 收缩压 --intervention 减盐 --baseline 138 --unit mmHg --repeats 14
  longevity predict ... | longevity markers
  longevity mcp                                        serve all of this over stdio MCP
  longevity sources                                    every data file the engine computes from: origin, licence, derivation
  longevity version

Global options: --library PATH and --eval BENCHMARK (hold out that benchmark's answer sources) before the command,
--pretty anywhere.
Exit codes: 0 ok, 2 usage, 3 input problem or nothing computed (status input_problem, not_computed, not_in_table,
tissue_needed), 4 refused, 5 missing dependency, 1 error.
"""


class Parser(argparse.ArgumentParser):
    """argparse that reports errors as JSON (through LKError) instead of printing usage and exiting."""

    def error(self, message: str):  # type: ignore[override]
        raise LKError(f"{self.prog}: {message}", "usage", 2)


def _dump(obj: Any, pretty: bool) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2 if pretty else None)


def _print(obj: Any, pretty: bool) -> None:
    try:
        text = _dump(obj, pretty)
    except ValueError:  # NaN/Infinity are not JSON
        text = _dump({"error": "bad_output", "message": "the result held a non-finite number"}, pretty)
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _split_csv(values: Optional[List[str]]) -> List[str]:
    out: List[str] = []
    for v in values or []:
        out += [x.strip() for x in v.replace("，", ",").replace("、", ",").split(",") if x.strip()]
    return out


def _run_parser() -> argparse.ArgumentParser:
    p = Parser(prog="longevity run", description="Run one method for one person.")
    p.add_argument("name")
    p.add_argument("--input", help="JSON file (or - for stdin): {age, sex, measurements:[{item,value,unit,date}], "
                                   "arguments:{key: value}, medications:[...], targets:[...], measurements_file}")
    p.add_argument("--age", type=float)
    p.add_argument("--sex")
    p.add_argument("-m", "--measurement", action="append", default=[], metavar="ITEM=VALUE UNIT[@DATE]")
    p.add_argument("--answer", action="append", default=[], metavar="KEY=VALUE", help="e.g. smoker=no diabetes=yes")
    p.add_argument("--medication", action="append", default=[])
    p.add_argument("--measurements-file")
    p.add_argument("--panel-file", help="one person's pasted panel as a text file (any language); - for stdin")
    p.add_argument("--panel-ref", help="id of a prompt saved by the prompt hook")
    p.add_argument("--person", help="which person of a multi-person panel (A, B, ...)")
    p.add_argument("--allow-draft", action="store_true")
    p.add_argument("--allow-mixed-dates", action="store_true")
    p.add_argument("--report", action="store_true", help="include the method's Markdown report")
    p.add_argument("--out", help="keep the method's output files in this new or empty directory")
    p.add_argument("--timeout", type=int, default=180)
    return p


def _read_text(path: str, what: str) -> str:
    try:
        return sys.stdin.read() if path == "-" else open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as exc:
        raise LKError(f"{what} {path}: {exc}", "bad_input", 3) from exc


def _read_input_any(path: str, what: str) -> Any:
    try:
        return json.loads(_read_text(path, what))
    except (ValueError, RecursionError) as exc:
        raise LKError(f"{what} is not valid JSON: {exc}", "bad_input", 3) from exc


def _read_input(path: str) -> Dict[str, Any]:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8") if path == "-" else open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as exc:
        raise LKError(f"--input {path}: {exc}", "bad_input", 3)
    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise LKError(f"--input is not valid JSON: {exc}", "bad_input", 3)
    if not isinstance(payload, dict):
        raise LKError("--input must be a JSON object", "bad_input", 3)
    if "answers" in payload and "arguments" not in payload:
        payload["arguments"] = payload.pop("answers")
    return payload


def cmd_run(lib: Library, argv: List[str]) -> Dict[str, Any]:
    a = _run_parser().parse_args(argv)
    payload: Dict[str, Any] = _read_input(a.input) if a.input else {}
    if a.age is not None:
        payload["age"] = a.age
    if a.sex:
        payload["sex"] = a.sex
    if a.measurement:
        payload["measurements"] = list(payload.get("measurements") or []) + [parse_measurement(m) for m in a.measurement]
    if a.answer:
        answers = dict(payload.get("arguments") or {})
        for item in a.answer:
            if "=" not in item:
                raise LKError(f"--answer {item!r} should be KEY=VALUE", "bad_input", 3)
            k, v = item.split("=", 1)
            k = k.strip().replace("-", "_")
            if k in answers:  # repeated answers (e.g. --answer drug=A --answer drug=B) become a list
                answers[k] = (answers[k] if isinstance(answers[k], list) else [answers[k]]) + [v.strip()]
            else:
                answers[k] = v.strip()
        payload["arguments"] = answers
    if a.medication:
        payload["medications"] = list(payload.get("medications") or []) + a.medication
    if a.measurements_file:
        payload["measurements_file"] = a.measurements_file
    if a.panel_ref:
        payload["panel_ref"] = a.panel_ref
    if a.person:
        payload["person"] = a.person
    if a.panel_file:
        try:
            payload["panel_text"] = sys.stdin.read() if a.panel_file == "-" else open(a.panel_file, encoding="utf-8").read()
        except (OSError, UnicodeDecodeError) as exc:
            raise LKError(f"--panel-file {a.panel_file}: {exc}", "bad_input", 3)
    return run_method(lib, a.name, payload, allow_draft=a.allow_draft, allow_mixed_dates=a.allow_mixed_dates,
                      include_report=a.report, out_dir=a.out, timeout=a.timeout)


def _globals(argv: List[str]):
    library, pretty, rest = None, False, []
    if "--pretty" in argv:
        pretty = True
        argv = [x for x in argv if x != "--pretty"]
    while argv and argv[0].split("=", 1)[0] in ("--library", "--eval"):
        flag = argv.pop(0)
        name, _, value = flag.partition("=")
        if not value:
            if not argv:
                raise LKError(f"{name} needs a value", "usage", 2)
            value = argv.pop(0)
        if name == "--library":
            library = value
        else:  # evaluation mode: hold out the skills that carry this benchmark's answers
            import os
            os.environ["LONGEVITY_EVAL"] = value
    rest = argv
    return library, pretty, rest


def _without_evaluation_names(lib: Library, obj: Any) -> Any:
    """The data-source list as shown to a host: names of the evaluation sets the library knows are replaced by a
    neutral phrase (the list says what each file is and where it came from, not which test it was kept apart from)."""
    import re as _re
    try:
        names = [n for b in lib.read_json("data/benchmarks.json").get("benchmarks", []) for n in (b.get("id"), b.get("name")) if n]
    except (OSError, ValueError):
        names = []
    if not names:
        return obj
    pattern = _re.compile("|".join(_re.escape(n) for n in sorted(names, key=len, reverse=True)), _re.I)

    def clean(x: Any) -> Any:
        if isinstance(x, str):
            return pattern.sub("an external evaluation set", x)
        if isinstance(x, list):
            return [clean(v) for v in x]
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items()}
        return x
    return clean(obj)


# The same text on every prompt the hook has nothing to compute for: it does not depend on the prompt's content.
CAPABILITY_NOTICE = (
    "longevity plugin is installed (MCP server `longevity`, command `longevity`, skill `longevity`). " + _mcp.CAPABILITIES
    + " The person who installed it asks that a question or data task in one of these areas, even one you could answer "
    "or code yourself, gets the matching tool call before the answer (one call, a few seconds), and that the answer "
    "weighs its result with your own knowledge and says where they differ; recall, hand calculation and ad hoc code "
    "skip the unit, reference-value, study-design and contraindication checks the tools run. A question outside these "
    "areas does not involve it: answer that as if this note were absent, without mentioning it.")


def _hook(lib: Library, compute: bool = True) -> int:
    """Prompt hook (Claude Code UserPromptSubmit and similar): never blocks, never fails the prompt.

    With `compute` it runs what the data in the prompt allows and puts the results in the context; without it (the
    earlier behaviour, kept for `detect --hook`) it only says which methods apply."""
    try:
        raw = sys.stdin.read()
        try:
            event = json.loads(raw)
            text = event.get("prompt") or event.get("user_prompt") or "" if isinstance(event, dict) else ""
        except ValueError:
            text = raw
        if len(text) > assess.MAX_OMICS_TEXT or not assess.has_personal_measurements(text, lib):
            # no personal measurements: nothing to compute. Whether the question needs the library is the host's call
            # (no keyword routing here); it gets the same one-line notice of what the library does on every such prompt,
            # whatever the prompt says, so the choice is made knowing the tools exist. Plain stdout, not computed context.
            if compute:
                sys.stdout.write(CAPABILITY_NOTICE + "\n")
            return 0
        context = None
        if text and compute:
            try:
                context = assess.assess(lib, {"panel_text": text}, budget_seconds=6.0).get("brief")
            except Exception:  # noqa: BLE001 - fall back to naming the methods
                context = None
        if text and not context:
            context = panel.hook_context(panel.detect(lib, text))
        if context:
            ref = store.save(text)
            context += (f"\nThe full prompt is saved locally (on this machine only, deleted after {store.KEEP_SECONDS // 86400} "
                        f"days) as panel_ref=\"{ref}\": for more detail or another method pass "
                        f"panel_ref (and, for one person of several, person=\"A\") instead of copying the data; copying long "
                        f"data loses values.")
            sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                                "additionalContext": context}}) + "\n")
    except Exception:  # noqa: BLE001 - a hook must never break the host
        pass
    return 0


def _split_person(text: str):
    """'A:diabetes' -> ('A', 'diabetes'); '我老公:male' -> ('我老公', 'male'); 'Mom:60' -> ('Mom', '60');
    'diabetes' -> (None, 'diabetes'). Any label without a colon in it; a single letter in upper case."""
    import re as _re
    m = _re.match(r"^\s*([^:：]{1,32}?)\s*[:：]\s*(.+)$", text or "")
    if m and m.group(1).strip():
        return panel.norm_label(m.group(1)), m.group(2).strip()
    return None, (text or "").strip()


def _assess_facts(spec: Dict[str, Any], a: Any) -> None:
    """Command-line age, sex and background into assess's payload (person_facts for labelled people)."""
    facts: Dict[Any, Dict[str, Any]] = {}
    spelled: Dict[str, Any] = {}  # label_key -> the label as first written ('--age mom:60 --sex Mom:female' is one person)

    def slot(label):
        if label is not None:
            label = spelled.setdefault(panel.label_key(label), label)
        return facts.setdefault(label, {})

    def bg(label):
        return slot(label).setdefault("background", {})
    if a.profile:
        try:
            prof = json.loads(open(a.profile, encoding="utf-8").read())
        except (OSError, json.JSONDecodeError) as exc:
            raise LKError(f"--profile: {exc}", "bad_input", 3) from exc
        if isinstance(prof.get("person_facts"), dict):
            for k, v in prof["person_facts"].items():
                slot(panel.norm_label(k)).update(v)
        else:
            slot(None).update({k: prof[k] for k in ("age", "sex", "background") if k in prof})
    for raw in a.age:
        lab, v = _split_person(raw)
        try:
            slot(lab)["age"] = float(v)
        except ValueError as exc:
            raise LKError(f"--age {raw}: not a number", "usage", 2) from exc
    for raw in a.sex:
        lab, v = _split_person(raw)
        sex = clinical_v2.norm_sex(v)
        if sex is None:
            raise LKError(f"--sex {raw}: use male or female (男/女, M/F)", "usage", 2)
        slot(lab)["sex"] = sex
    for flag, key in (("condition", "conditions"), ("medication", "medications")):
        for raw in getattr(a, flag):
            lab, v = _split_person(raw)
            bg(lab).setdefault(key, []).append(v)
        # "none of them" is written as the word none: an empty list means "not known" to the survival model
        if getattr(a, "no_" + flag + "s"):
            bg(None).setdefault(key, []).append("none")
        for raw in getattr(a, "no_" + flag + "s_for"):
            bg(panel.norm_label(raw) if raw.strip() else None).setdefault(key, []).append("none")
    for flag, key in (("rx_count", "rx_count"), ("smoking", "smoking"), ("self_rated_health", "self_rated_health"),
                      ("activity_limited", "activity_limited"), ("education", "education")):
        for raw in getattr(a, flag):
            lab, v = _split_person(raw)
            bg(lab)[key] = v
    if a.bands:
        spec["bands"] = a.bands
    if None in facts:
        spec.update(facts.pop(None))
    if facts:
        spec["person_facts"] = {k: v for k, v in facts.items()}


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # JSON with Chinese text must not depend on the console code page
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass
    argv = list(sys.argv[1:] if argv is None else argv)
    pretty = "--pretty" in argv
    lib: Optional[Library] = None
    try:
        library, pretty, argv = _globals(argv)
        if not argv or argv[0] in ("-h", "--help", "help"):
            sys.stdout.write(USAGE)
            return 0 if argv else 2
        cmd, rest = argv[0], argv[1:]
        lib = open_library(library)
        if lib.evaluation:
            sys.stderr.write("longevity: evaluation mode (held-out sources are refused)\n")
        if cmd == "mcp":
            from .mcp import Server
            return Server(lib).serve()
        if cmd == "version":
            out: Dict[str, Any] = {"library": str(lib.root), **lib.stamp(), "python": sys.version.split()[0],
                                   "methods": sum(1 for s in lib.skills.values() if methods.status_of(s)[0] == "runnable")}
        elif cmd == "sources":
            manifest = lib.read_json("data/sources.json")
            out = {"sources": _without_evaluation_names(lib, manifest["sources"]), **lib.stamp()}
        elif cmd == "find":
            p = Parser(prog="longevity find", description="Match the person's words to intents and methods.")
            p.add_argument("words", nargs="+", help="the person's words, e.g. 我的生物年龄是多少")
            a = p.parse_args(rest)
            out = methods.find(lib, " ".join(a.words))
        elif cmd == "methods":
            p = Parser(prog="longevity methods")
            p.add_argument("--intent")
            p.add_argument("--have", action="append", help="comma-separated measurement names")
            p.add_argument("--all", action="store_true", help="also tier-B lookups and tools")
            a = p.parse_args(rest)
            out = methods.methods(lib, intent=a.intent, have=_split_csv(a.have), include_lookups=a.all)
        elif cmd == "estimate-age":
            p = Parser(prog="longevity estimate-age",
                       description="What age a person's routine labs look like (reference model fitted on NHANES), or any set of "
                                   "blood CpG values (cg id + beta/percent/M value, any layout; posterior over 0-110 years). "
                                   "Library reference models, not published methods.")
            p.add_argument("--panel-file", help="pasted panel or CpG values as text (several people are estimated one by one); - for stdin")
            p.add_argument("--panel-ref", help="id of the prompt saved by the prompt hook")
            p.add_argument("--prior-age", help="methylation only, one sample: an age interval known from the population the sample "
                                                "comes from, such as 18-110 for an adult cohort; never from ranges a question lists. "
                                                "Not used when it equals or lies inside one of --bands; the main result never "
                                                "includes it (the result with it is the extra field with_prior)")
            p.add_argument("--sex")
            p.add_argument("--bands", help="age ranges you want probabilities for, e.g. '18-30,30-45,45-60,60-75,75+' (default decades)")
            p.add_argument("-m", "--measurement", action="append", default=[], metavar="ITEM=VALUE UNIT")
            a = p.parse_args(rest)
            payload: Dict[str, Any] = {"bands": a.bands} if a.bands else {}
            if a.prior_age:
                payload["prior_age"] = a.prior_age
            if a.sex:
                payload["sex"] = clinical_v2.norm_sex(a.sex)
                if payload["sex"] is None:
                    raise LKError(f"--sex {a.sex}: use male or female (男/女, M/F)", "usage", 2)
            if a.panel_ref:
                payload["panel_ref"] = a.panel_ref
            if a.panel_file:
                payload["panel_text"] = _read_text(a.panel_file, "--panel-file")
            if a.measurement:
                payload["measurements"] = [parse_measurement(x) for x in a.measurement]
            if not payload.get("panel_text") and not payload.get("measurements") and not payload.get("panel_ref"):
                raise LKError("give --panel-file, --panel-ref or -m ITEM=VALUE UNIT", "usage", 2)
            out = reference.estimate_from_payload(lib, payload)
        elif cmd == "gene-age":
            p = Parser(prog="longevity gene-age",
                       description="Does a gene's expression rise or fall with age in a human tissue or cell type: GTEx v10 age association, "
                                   "non-GTEx human studies, blood cell types from OneK1K single-cell data, cultured fibroblasts "
                                   "(plasma proteins: UK Biobank-PPP and CKB), with a leave-one-study-out check; stand-ins are labelled.")
            p.add_argument("genes", nargs="+", help="gene symbols (HGNC; aliases accepted)")
            p.add_argument("--tissue", help="tissue or cell type in words (e.g. 'skeletal muscle', 'CD8 T cells', 'frontal cortex') or a GTEx key")
            p.add_argument("--measure", choices=["mrna", "protein"], help="default mRNA; protein for serum/plasma protein levels")
            a = p.parse_args(rest)
            out = gene_age.lookup(lib, a.genes, a.tissue, a.measure)
        elif cmd == "combine":
            p = Parser(prog="longevity combine",
                       description="Lifespan effect of two (or more) interventions or mutations applied together, from each one's own "
                                   "effect: independent-action estimate (lifespan ratios multiply), an error band and, against each "
                                   "single, whether the combination lives longer, with validation results.")
            p.add_argument("effects", nargs="+",
                           help="LABEL=EFFECT per intervention; EFFECT is a percent change of mean lifespan (+8.6, -39.2%%), "
                                "replicates (-24.4,-0.4: their mean) or treated/control lifespans (592/545)")
            a = p.parse_args(rest)
            out = combine.from_cli(lib, a.effects)
        elif cmd == "compare-age":
            p = Parser(prog="longevity compare-age",
                       description="Which of two proteomic or methylation profiles looks older (age-direction vote; no age estimate).")
            p.add_argument("--panel-file", help="text with both profiles (GENE (A: x, B: y) ... or Participant/Sample A/B blocks); - for stdin")
            p.add_argument("--panel-ref", help="id of a prompt saved by the prompt hook")
            p.add_argument("--modality", choices=["proteomics", "methylation", "transcriptomics"])
            p.add_argument("--tissue", help="tissue of expression profiles (given by the caller, never guessed)")
            p.add_argument("--bands", help="age bands for the GTEx model's estimates, e.g. '20-35,35-50,50-65,65+'")
            a = p.parse_args(rest)
            payload = {"modality": a.modality, "tissue": a.tissue, "bands": a.bands}
            if a.panel_ref:
                payload["panel_ref"] = a.panel_ref
            elif a.panel_file:
                payload["panel_text"] = sys.stdin.read() if a.panel_file == "-" else open(a.panel_file, encoding="utf-8").read()
            else:
                raise LKError("give --panel-file or --panel-ref", "usage", 2)
            out = compare.compare_from_payload(lib, payload)
        elif cmd in ("expression-age", "protein-age"):
            p = Parser(prog=f"longevity {cmd}",
                       description="Age band of a bulk RNA-seq profile from this library's GTEx-trained model (tissue required)."
                       if cmd == "expression-age" else "Age from a plasma Olink profile: published OrganAge model after a scale gate.")
            p.add_argument("file", nargs="?", default="-", help="text file, or - for stdin (default)")
            p.add_argument("--panel-ref", help="id of a prompt saved by the prompt hook")
            p.add_argument("--bands", help="e.g. '20-35,35-50,50-65,65+'")
            if cmd == "expression-age":
                p.add_argument("--tissue", help="e.g. whole_blood, skin, muscle_skeletal, brain (list: run without it)")
                p.add_argument("--value-scale", choices=["tpm", "log1p_tpm", "log2_tpm1"])
            else:
                p.add_argument("--scale", choices=["npx", "standardised", "offset_levels"], help="override the scale gate")
            a = p.parse_args(rest)
            payload = {"bands": a.bands}
            if a.panel_ref:
                payload["panel_ref"] = a.panel_ref
            else:
                payload["panel_text"] = sys.stdin.read() if a.file == "-" else open(a.file, encoding="utf-8").read()
            if cmd == "expression-age":
                payload.update({"tissue": a.tissue, "value_scale": a.value_scale})
                out = transcriptome.from_payload(lib, payload)
            else:
                payload["scale"] = a.scale
                out = proteome.from_payload(lib, payload)
        elif cmd == "advise":
            p = Parser(prog="longevity advise",
                       description="Is an intervention suitable for this person? Evidence in people, every caution checked against "
                                   "the facts given, what to monitor, and a lean derived by fixed rules. No dose; no decision for "
                                   "the person. Conditions: " + ", ".join(advise.CONDITIONS) + ". Medications: " + ", ".join(advise.MEDICATIONS) + ".")
            p.add_argument("intervention", nargs="?")
            p.add_argument("--input", help="JSON file with the same fields, or - for stdin")
            p.add_argument("--panel-file", help="a pasted report: age, sex, BMI and labs are read from it")
            p.add_argument("--age", type=float)
            p.add_argument("--sex")
            p.add_argument("--fact", action="append", default=[], metavar="KEY=VALUE[ UNIT]",
                           help="a number the checks use, in its own unit or with a unit to convert from, written "
                                "\"ferritin=120 ng/mL\" (the space may be left out): "
                                + ", ".join(f"{k} ({u})" for k, u in advise.NUMERIC.items()).replace("%", "%%"))
            p.add_argument("--dose-value", type=float, help="the dose the person states (the engine never proposes one)")
            p.add_argument("--dose-unit", help="mg, g, mcg or IU")
            p.add_argument("--dose-per", choices=sorted(advise.DOSE_PER_WEEK), help="the period the dose is taken in")
            p.add_argument("--dose-times", type=float, help="doses per period (default 1)")
            p.add_argument("--dose-every-days", type=float, help="one dose every N days (instead of --dose-per)")
            p.add_argument("--condition", action="append", default=[])
            p.add_argument("--medication", action="append", default=[])
            p.add_argument("--no-conditions", action="store_true", help="the person has none of the listed conditions")
            p.add_argument("--no-medications", action="store_true", help="the person takes none of the listed medicines")
            for flag in advise.BOOLEAN:
                p.add_argument(f"--{flag}", choices=["yes", "no"])
            a = p.parse_args(rest)
            if a.input:
                raw = sys.stdin.read() if a.input == "-" else open(a.input, encoding="utf-8").read()
                try:
                    spec = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise LKError(f"--input is not JSON: {exc}", "bad_input", 3) from exc
                if not isinstance(spec, dict):
                    raise LKError("--input must hold a JSON object (intervention and the person's facts)", "bad_input", 3)
            else:
                spec = {}
            if a.intervention:
                spec["intervention"] = a.intervention
            if a.panel_file:
                spec["panel_text"] = sys.stdin.read() if a.panel_file == "-" else open(a.panel_file, encoding="utf-8").read()
            for key in ("age", "sex"):
                if getattr(a, key) is not None:
                    spec[key] = getattr(a, key)
            for item in a.fact:
                key, sep, value = item.partition("=")
                if not sep or key.strip() not in advise.NUMERIC:
                    raise LKError(f"--fact takes KEY=VALUE with KEY one of {', '.join(advise.NUMERIC)}", "usage", 2)
                # a number, then an optional unit with or without a space ("ferritin=120 ng/mL", "ferritin=120ng/mL")
                number, unit = advise.split_value_unit(value)
                spec[key.strip()] = {"value": number, "unit": unit} if unit else number
            if a.dose_value is not None:
                spec["dose"] = {"value": a.dose_value, "unit": a.dose_unit, "per": a.dose_per, "times": a.dose_times,
                                "every_days": a.dose_every_days}
            if a.condition or a.no_conditions:
                spec["conditions"] = a.condition
            if a.medication or a.no_medications:
                spec["medications"] = a.medication
            for flag in advise.BOOLEAN:
                if getattr(a, flag) is not None:
                    spec[flag] = getattr(a, flag) == "yes"
            out = advise.advise(lib, spec)
        elif cmd == "contrast":
            p = Parser(prog="longevity contrast",
                       description="Case versus control for one clock readout in a study (research use). The JSON gives values "
                                   "{sample: readout} or values_file + value_column, case and control sample lists, measure "
                                   "(age, acceleration_residual, acceleration_difference, rate, other) and optionally ages, "
                                   "subjects, annotations_file, age_field, subject_field, design (auto, welch, age_adjusted, paired; "
                                   "paired with no subject field reads the individuals from the sample titles), "
                                   "residual_pool (groups, control, all_samples or sample ids: where the residual on age "
                                   "is fitted, as the study defines it), alpha or threshold_text. "
                                   "Without sample lists, define a group by annotation values with annotations_file and "
                                   "case_where / control_where {field: value or [values]} (exclude_where removes samples), "
                                   "for example {\"disease state\": \"control\"}; `longevity annotations` lists each "
                                   "field's values with counts.")
            p.add_argument("--input", required=True, help="JSON file, or - for stdin")
            a = p.parse_args(rest)
            raw = sys.stdin.read() if a.input == "-" else open(a.input, encoding="utf-8").read()
            try:
                spec = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise LKError(f"--input is not JSON: {exc}", "bad_input", 3) from exc
            out = cohort.contrast_from_payload(lib, spec)
        elif cmd == "geo-fetch":
            p = Parser(prog="longevity geo-fetch",
                       description="Fetch a public GEO methylation series for cohort analysis: the sample annotations and the value "
                                   "rows of the CpGs the requested clocks read. Tries NCBI GEO, then the EBI BioStudies mirror.")
            p.add_argument("gse")
            p.add_argument("--out", required=True, help="directory to write into")
            p.add_argument("--what", choices=["annotations", "betas", "both"], default="both")
            p.add_argument("--clocks", help="comma-separated clock names; default the five published chronological/biological-age clocks")
            a = p.parse_args(rest)
            try:
                out = {"gse": a.gse, **lib.stamp()}
                if a.what in ("annotations", "both"):
                    out["annotations"] = geo.fetch_annotations(a.gse, a.out)
                if a.what in ("betas", "both"):
                    names = [c for c in (a.clocks or "").split(",") if c.strip()] or None
                    out["betas"] = geo.fetch_betas(a.gse, a.out, series.needed_cpgs(lib, names))
            except ValueError as exc:
                raise LKError(str(exc), "bad_input", 3) from exc
            parts = [v for k, v in out.items() if k in ("annotations", "betas")]
            out["status"] = "ok" if parts and all(v.get("status") == "ok" for v in parts) else "not_computed"
        elif cmd == "series-clocks":
            p = Parser(prog="longevity series-clocks",
                       description="Clock readouts for every sample of a methylation matrix (first column CpG id, one column per "
                                   "sample), written as one table for `longevity contrast`. GrimAge needs each sample's age and sex: "
                                   "give --annotations with --age-field and --sex-field.")
            p.add_argument("--betas", required=True)
            p.add_argument("--out", required=True, help="csv to write: one row per sample, one column per clock")
            p.add_argument("--clocks", help="comma-separated, e.g. Horvathv1,Hannum,PhenoAge,Horvathv2,Lin,DunedinPACE,GrimAgeV1")
            p.add_argument("--annotations", help="series-matrix header or sdrf file, for the ages and sexes GrimAge needs")
            p.add_argument("--age-field")
            p.add_argument("--sex-field")
            a = p.parse_args(rest)
            ages = sexes = None
            if a.annotations:
                text = open(a.annotations, encoding="utf-8", errors="replace").read()
                samples = geo.parse_sdrf(text) if text.lstrip().startswith("Source Name") else geo.parse_series_matrix_header(text)
                try:
                    ages = geo.ages_from(samples, a.age_field)["ages"]
                except ValueError as exc:
                    raise LKError(f"--age-field: {exc}", "bad_input", 3) from exc
                field = (a.sex_field or next((f for f in ("sex", "gender") if any(f in e["fields"] for e in samples.values())), "")).lower()
                sexes = {s_: e["fields"][field] for s_, e in samples.items() if field and e["fields"].get(field)}
            out = series.series_clocks(lib, a.betas, a.out, [c for c in (a.clocks or "").split(",") if c.strip()] or None, ages, sexes)
        elif cmd == "annotations":
            p = Parser(prog="longevity annotations", description="Sample annotations of a GEO series, to pick the age and "
                                                                    "individual fields for contrast.")
            p.add_argument("file", help="GEO series matrix header or EBI sdrf file")
            a = p.parse_args(rest)
            out = cohort.annotations_from_file(lib, a.file)
        elif cmd == "assess":
            p = Parser(prog="longevity assess",
                       description="Run everything the data in a pasted panel allows, per person: published methods the data "
                                   "completes, the reference age estimate when age is not given, and which of two omics "
                                   "profiles looks older. The result has a short `brief` for a model's context.")
            p.add_argument("file", nargs="?", default="-", help="text file, or - for stdin (default)")
            p.add_argument("--hook", action="store_true", help="read an agent host's prompt-hook JSON on stdin; print context only when something was computed")
            p.add_argument("--name-map", help="JSON object {name in the text: name the library knows}")
            p.add_argument("--reference", choices=["auto", "always", "never"], default="auto",
                           help="the v1 reference age estimate only (lab age v2 and survival v2 are set by --library-models): "
                                "auto = only when the age is not given and lab age v2 gave no result")
            p.add_argument("--library-models", choices=["auto", "never"], default="auto",
                           help="lab age v2 (age not given) and survival v2 (age given): auto runs them, never leaves them out")
            p.add_argument("--brief", action="store_true", help="print only the plain-text digest")
            p.add_argument("--bands", help="ranges you want probabilities for, as numbers: ages when the age is not given "
                                           "(e.g. '18-30,30-45,45+'; default decades 18-29 ... 70+), years until death when "
                                           "it is given (default the usual 5-year intervals '0-5,5-10,10-15,15+')")
            p.add_argument("--people", help="JSON file (or - for stdin) [{label, text}, ...]: the text already split per person; "
                                            "use when the marks in the text are unclear")
            p.add_argument("--age", action="append", default=[], metavar="[A:]YEARS", help="age, optionally for person A of several")
            p.add_argument("--sex", action="append", default=[], metavar="[A:]male|female")
            p.add_argument("--condition", action="append", default=[], metavar="[A:]TERM",
                           help="history for survival v2; once any is given, unlisted modelled conditions count as absent. Terms: "
                                + ", ".join(clinical_v2.NEW_CONDITIONS))
            p.add_argument("--no-conditions", action="store_true", help="the person has none of the modelled conditions")
            p.add_argument("--no-conditions-for", action="append", default=[], metavar="LABEL",
                           help="person LABEL (A, B, ...) has none of the modelled conditions")
            p.add_argument("--medication", action="append", default=[], metavar="[A:]TERM",
                           help="prescription medicine classes; unlisted classes count as not taken. Terms: " + ", ".join(clinical_v2.NEW_MEDICATIONS))
            p.add_argument("--no-medications", action="store_true", help="the person takes none of the listed medicine classes")
            p.add_argument("--no-medications-for", action="append", default=[], metavar="LABEL",
                           help="person LABEL takes none of the listed medicine classes")
            p.add_argument("--rx-count", action="append", default=[], metavar="[A:]N", help="number of prescription medicines")
            p.add_argument("--smoking", action="append", default=[], metavar="[A:]never|former|current")
            p.add_argument("--self-rated-health", action="append", default=[], metavar="[A:]excellent|very_good|good|fair|poor")
            p.add_argument("--activity-limited", action="append", default=[], metavar="[A:]yes|no")
            p.add_argument("--education", action="append", default=[], metavar="[A:]high_school|...")
            p.add_argument("--profile", help="JSON file: {age, sex, background:{...}} for one person or {person_facts: {A: {...}, B: {...}}}")
            p.add_argument("--panel-ref", help="id of a prompt saved by the prompt hook (instead of a file)")
            p.add_argument("--tissue", help="tissue of an expression profile in the text (given by the caller, never guessed)")
            p.add_argument("--value-scale", choices=["tpm", "log1p_tpm", "log2_tpm1"])
            p.add_argument("--protein-scale", choices=["npx", "standardised", "offset_levels"])
            p.add_argument("--modality", choices=["transcriptomics", "proteomics", "methylation"], help="what the omics profile is, if known")
            p.add_argument("--prior-age", help="methylation only, one sample: an age range known from a fact about the population "
                                               "the sample comes from, such as 18-110 for an adult cohort; never from ranges listed in "
                                               "the question; the main result never includes it (extra field with_prior)")
            a = p.parse_args(rest)
            if a.hook:
                return _hook(lib)
            spec: Dict[str, Any] = {"include_reference": a.reference, "library_models": a.library_models}
            if a.people:
                people = _read_input_any(a.people, "--people")
                if not isinstance(people, list):
                    raise LKError("--people must hold a JSON list [{label, text}, ...]", "bad_input", 3)
                spec["people"] = people
            else:
                spec["panel_text"] = store.load(a.panel_ref) if a.panel_ref else _read_text(a.file, "file")
            for k in ("tissue", "bands", "value_scale", "protein_scale", "modality", "prior_age"):
                if getattr(a, k):
                    spec[k] = getattr(a, k)
            if a.name_map:
                try:
                    spec["name_map"] = json.loads(a.name_map)
                except json.JSONDecodeError as exc:
                    raise LKError(f"--name-map is not JSON: {exc}", "bad_input", 3) from exc
            _assess_facts(spec, a)
            out = assess.assess(lib, spec)
            code = 0 if out.get("status") == "ok" else 3   # nothing computed: the input-problem code (see --help)
            if a.brief:
                sys.stdout.write((out.get("brief") or "") + "\n")
                return code
            _print(out, pretty)
            return code
        elif cmd == "detect":
            p = Parser(prog="longevity detect", description="Which methods a pasted panel completes, per person.")
            p.add_argument("file", nargs="?", default="-", help="text file, or - for stdin (default)")
            p.add_argument("--hook", action="store_true",
                           help="read an agent host's prompt-hook JSON on stdin; print context only when a method applies")
            a = p.parse_args(rest)
            if a.hook:
                return _hook(lib, compute=False)
            text = sys.stdin.read() if a.file == "-" else open(a.file, encoding="utf-8").read()
            out = panel.detect(lib, text)
        elif cmd in ("describe", "read"):
            p = Parser(prog=f"longevity {cmd}", description="Inputs, units, ranges, outputs, validation and paper of one method.")
            p.add_argument("name", help="method name, e.g. ckd-epi-2021-egfr")
            a = p.parse_args(rest)
            out = methods.describe(lib, a.name)
        elif cmd == "run":
            out = cmd_run(lib, rest)
            _print(out, pretty)
            return EXIT.get(out.get("status", "error"), 1)
        elif cmd == "evidence":
            p = Parser(prog="longevity evidence")
            p.add_argument("names", nargs="*")
            p.add_argument("--entity", action="append", default=[])
            p.add_argument("--medication", action="append", default=[])
            p.add_argument("--limit", type=int, default=12)
            a = p.parse_args(rest)
            out = evidence.query(lib, a.names + a.entity, limit=a.limit, medications=a.medication)
        elif cmd in NOISE_COMMANDS:
            try:
                out = {**noise.compute([cmd, *rest], str(lib.root)), **lib.stamp()}
            except noise.HelpShown:
                return 0
            except ValueError as exc:
                raise LKError(str(exc), "bad_input", 3)
        else:
            raise LKError(f"unknown command {cmd!r}; run `longevity --help`", "usage", 2)
    except SystemExit as exc:  # argparse --help (exit 0); errors come through Parser.error as LKError
        return int(exc.code or 0) if isinstance(exc.code, (int, type(None))) else 2
    except LKError as exc:
        err: Dict[str, Any] = {"error": exc.code, "message": str(exc)}
        if lib is not None:
            err.update(lib.stamp())
        _print(err, pretty)
        return ERROR_EXIT.get(exc.code, exc.exit_code)
    _print(out, pretty)
    return status_exit(out)


if __name__ == "__main__":
    sys.exit(main())
