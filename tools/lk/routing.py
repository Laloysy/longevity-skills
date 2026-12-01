"""Which `longevity` command a prompt without personal measurements is asking for, as a short hint for the host.

The prompt hook computes results when a prompt holds a person's measurements. Other requests the library answers
better than the host's own memory or ad hoc code arrive as plain questions: comparing an ageing clock between two
groups of samples in a study, what human studies show for an intervention, whether an intervention suits a described
person. For these the hook only names the command; the host decides whether to use it. Each rule needs two cues of
different kinds (a topic and a task), so a passing mention of a word is not enough. Standard library only.
"""

from __future__ import annotations

import re
from typing import List, Optional

_CLOCK = re.compile(
    r"\b(?:epigenetic|methylation|dnam)\s+(?:age|ages|clock|clocks|ageing|aging)\b|\bage?ing\s+clocks?\b|\baging\s+clocks?\b"
    r"|\bclock\s+(?:readout|output|value|estimate)s?\b|\bhorvath|\bhannum\b|\bphenoage\b|\bgrimage|\bdunedinpace\b"
    r"|\bage\s+acceleration\b|\b(?:ieaa|eeaa)\b|甲基化年龄|表观(?:遗传)?(?:年龄|时钟)|衰老时钟|年龄加速", re.I)
_GROUPS = re.compile(
    r"\bcases?\b[^.\n]{0,80}\bcontrols?\b|\bcontrols?\b[^.\n]{0,80}\bcases?\b|\bGS[EM]\d{3,}\b|\btwo\s+groups\b"
    r"|\bgroups?\b[^.\n]{0,60}\b(?:versus|vs\.?|compared?|comparison|differ\w*)\b|\bcohort\b"
    r"|\b(?:higher|lower|greater|smaller|faster|slower)\b[^.\n]{0,40}\bin\b[^.\n]{0,80}\bthan\b|\bGEO\b|\bpublic\s+data\s*sets?\b"
    r"|病例组|对照组|两组|组间|队列|实验组|公开数据", re.I)
_INTERVENTION = re.compile(
    r"\b(?:alternate[- ]day|intermittent|periodic|prolonged|water|\d+[- ]hours?)\s+fasts?\b|\b(?:fasting|caloric\s+restriction|calorie\s+restriction|time[- ]restricted\s+eating|rapamycin|metformin|nmn|"
    r"nicotinamide\s+(?:riboside|mononucleotide)|resveratrol|fisetin|quercetin|dasatinib|senolytics?|spermidine|"
    r"taurine|acarbose|supplements?|alpha[- ]ketoglutarate|urolithin)\b|断食|禁食|轻断食|热量限制|限食|雷帕霉素|二甲双胍|"
    r"白藜芦醇|非瑟酮|槲皮素|亚精胺|牛磺酸|补剂|保健品|抗衰老药", re.I)
_EVIDENCE = re.compile(
    r"\b(?:evidence|trials?|randomi[sz]ed|rct|studies|study|shown|proven|meta-analysis)\b|证据|试验|研究|有没有用|有用吗|"
    r"有效吗|管用吗|靠谱吗", re.I)
_PERSON = re.compile(
    r"\b\d{1,3}[- ]?(?:year|yr)s?[- ]old\b|\baged\s+\d{1,3}\b|\b(?:man|woman|patient|he|she|my\s+(?:father|mother|dad|mom|"
    r"husband|wife))\b|\d{1,3}\s*岁|患者|老人|我爸|我妈|父亲|母亲|老公|老婆", re.I)
_SUITS = re.compile(
    r"\b(?:suitable|suit|appropriate|safe|safely|should\s+(?:he|she|i|they)|ok\s+for|good\s+idea|recommended?)\b|"
    r"适合|适不适合|能不能|可不可以|可以.{0,12}吗|安全吗|该不该", re.I)


def prompt_hint(text: str) -> Optional[str]:
    """A hint naming the command for the request in `text`, or None. Never computes anything."""
    if not isinstance(text, str) or not text.strip():
        return None
    head = text[:20000]
    lines: List[str] = []
    if _CLOCK.search(head) and _GROUPS.search(head):
        lines.append(
            "This looks like a comparison of an ageing-clock readout between two groups of samples in a study (research "
            "use). The longevity library does this locally, without network access: `longevity annotations <annotations "
            "file>` lists every sample field with its values and counts and guesses the chronological-age and "
            "individual fields; `longevity contrast --input spec.json` then runs the test that fits the design (paired "
            "when the same individuals are in both groups, readouts averaged per individual, age-adjusted regression "
            "for a raw clock output, residual on age for acceleration) and returns call, direction, P value, effect and "
            "method. spec.json: values_file + value_column (or values), case and control sample lists - or, when the "
            "lists are missing, case_where / control_where {field: value or [values]} with annotations_file, and "
            "exclude_where for samples the study left out - measure (age, acceleration_residual, "
            "acceleration_difference, rate, other), age_field / subject_field you checked, threshold_text or alpha. "
            "MCP: list_annotations, contrast_groups. Use the result's P value; say which fields you chose.")
    if _INTERVENTION.search(head):
        if _PERSON.search(head) and _SUITS.search(head):
            lines.append(
                "This asks whether an intervention suits a described person. `longevity advise <intervention> --age N "
                "--sex male|female --condition ... --medication ...` (MCP advise_intervention) checks it against the "
                "library's rule table and lists the facts still missing; fill in what the message says about the person.")
        if _EVIDENCE.search(head):
            lines.append(
                "This asks what studies show for an intervention. `longevity evidence <name>` (MCP query_evidence) returns "
                "the library's sourced evidence rows (human trials, observational studies, animal work, each with its "
                "paper); base the answer on them and say which are human randomised trials.")
    if not lines:
        return None
    return "longevity plugin: " + " ".join(lines)
