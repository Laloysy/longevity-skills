"""The single `longevity` skill: its entry, the coach part (coach/) and the deep-analysis part (deep/).

Started from longevity-coach-skill tests/test_skill_files.py (commit 3c2f6fb); the paths follow the merge into this
repository. Run: python3 -m pytest -q tests/coach
"""
from __future__ import annotations

import contextlib
import io
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ENTRY = REPO / "agent" / "skills" / "longevity"
SKILL = ENTRY / "coach"
DEEP = ENTRY / "deep"
EVALS = REPO / "agent" / "evals"
# PLAN WS-J.2: conversation evals run in standalone mode (the proactive ones are added by WS-M.7)
CONVERSATION_EVALS = ["within-noise-no-better", "slow-drift-wording", "concurrent-not-causal", "latent-wording", "apoe-consent",
                      "pgx-labeled", "dose-request", "prediction-labeled", "diagnosis-labeled", "deep-analysis-consent-once",
                      "physician-item-not-commitment", "emergency-first", "return-no-guilt", "once-is-enough"]
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def body_lines(path: Path):
    text = path.read_text(encoding="utf-8")
    return text.split("---", 2)[2].lstrip("\n").splitlines()


class EntryTest(unittest.TestCase):
    def test_one_skill_only(self) -> None:
        found = sorted(p.relative_to(REPO).as_posix() for p in (REPO / "agent").rglob("SKILL.md"))
        self.assertEqual(found, ["agent/skills/longevity/SKILL.md"])
        for md in list(SKILL.rglob("*.md")) + list(DEEP.rglob("*.md")):
            head = md.read_text(encoding="utf-8")
            if head.startswith("---"):
                self.assertNotRegex(head.split("---")[1], r"\nname:", f"{md} has a frontmatter name and would load as a skill")

    def test_frontmatter(self) -> None:
        head = (ENTRY / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
        self.assertRegex(head, r"\nname: longevity\n")
        desc = " ".join(x.strip() for x in head.split("description: >-", 1)[1].strip().splitlines())
        self.assertLessEqual(len(desc), 1024)
        for needle in ("longevity assess", "longevity advise", "methylation", "NPX", "gene expression", "像多少岁", "谁更老",
                       "能活多久", "适不适合", "变化是不是真的", "公开数据集", "长寿教练", "打卡"):
            self.assertIn(needle, desc)

    def test_decision_table_in_the_first_30_lines(self) -> None:
        top = body_lines(ENTRY / "SKILL.md")[:30]
        rows = [l for l in top if l.startswith("|") and not l.startswith("|---") and "照抄" not in l]
        self.assertTrue(1 <= len(rows) <= 6, rows)
        for row in rows:
            self.assertRegex(row, r"`longevity [a-z-]+ [^`]+`", row)
        self.assertIn("longevity assess", "\n".join(rows))
        self.assertIn("最终答案永远给一个预测值", "\n".join(top))

    def test_relative_links_resolve(self) -> None:
        broken = []
        for md in ENTRY.rglob("*.md"):
            for target in LINK.findall(md.read_text(encoding="utf-8")):
                if re.match(r"[a-z]+://", target):
                    continue
                if not (md.parent / target).resolve().exists():
                    broken.append(f"{md.relative_to(ENTRY)} -> {target}")
        self.assertEqual(broken, [])


class CoachTest(unittest.TestCase):
    def test_each_host_has_an_adapter(self) -> None:
        body = (SKILL / "README.md").read_text(encoding="utf-8")
        for host in ("standalone", "longpi"):
            self.assertIn(f"hosts/{host}.md", body)
            self.assertTrue((SKILL / "hosts" / f"{host}.md").is_file())

    def test_longpi_adapter_never_runs_the_engine_before_deep_analysis(self) -> None:
        text = (SKILL / "hosts" / "longpi.md").read_text(encoding="utf-8")
        self.assertIn("run_deep_analysis", text)
        self.assertRegex(text, r"绝不在这之前自己加载深度分析、运行 `la\.py`、`longevity` 命令或任何分析脚本")

    def test_short_qa_starts_with_assess_and_has_a_longpi_branch(self) -> None:
        text = (SKILL / "references" / "short-qa.md").read_text(encoding="utf-8")
        first = text.split("1. **先算**", 1)[1].split("2. ", 1)[0]
        self.assertIn("longevity assess", first)
        longpi = text.split("## 在 LongPi 里", 1)[1]
        self.assertIn("run_longevity_skill", longpi)
        self.assertNotRegex(longpi, r"运行\s*`longevity assess")

    def test_retest_gates_cite_their_source(self) -> None:
        text = (SKILL / "references" / "retest-response.md").read_text(encoding="utf-8")
        self.assertIn("10.1038/s41591-026-04562-9", text)
        for phrase in ("牌照", "商业模式", "挖掘排名"):
            self.assertNotIn(phrase, text)

    def test_intervention_advice_runs_the_engine_and_keeps_the_dose_rule(self) -> None:
        text = (SKILL / "references" / "intervention-advice.md").read_text(encoding="utf-8")
        for needle in ("docs/intervention-checklist.md", "data/interventions.json", "longevity advise", "先生活方式",
                       "何时停", "排除就医需要"):
            self.assertIn(needle, text)
        coach = (SKILL / "README.md").read_text(encoding="utf-8")
        for phrase in ("给出一个常用的范围", "这是 AI 判断", "和医生确认"):
            self.assertIn(phrase, coach)
            self.assertIn(phrase, text)

    def test_scripts_named_in_the_docs_exist(self) -> None:
        text = (SKILL / "hosts" / "standalone.md").read_text(encoding="utf-8")
        for script in set(re.findall(r"scripts/(\w+\.py)", text)):
            if "<分析师目录>/scripts/" + script in text or "deep/scripts/" + script in text:
                continue
            self.assertTrue((SKILL / "scripts" / script).is_file(), script)
        for needed in ("exposures.py --member", "twin build", "--exposures", "twin series --snapshots", "longevity trend",
                       "longevity predict", "longevity change", "longevity plan"):
            self.assertIn(needed, text)

    def test_member_template_has_the_fixed_structures(self) -> None:
        text = (SKILL / "templates" / "member.md").read_text(encoding="utf-8")
        self.assertIn("| 承诺 | 当…时 | 频率 | 开始 | 累计次数 | 状态 | 方案项 |", text)
        self.assertIn("## 监测计划", text)

    def test_fixed_wordings_are_in_the_coaching_reference(self) -> None:
        text = (SKILL / "references" / "coaching.md").read_text(encoding="utf-8")
        for phrase in ("超出你个人正常波动的缓慢上升", "下一次复测可以确认", "同期你在做",
                       "你的基因没有变，变的是我们对这个倾向在你身上有没有表现出来的判断。", "测一次即可",
                       "基因分值只能解释这一项差异的一部分。", "统计模型估计", "AI 判断", "CPIC 指南"):
            self.assertIn(phrase, text)
        coach = (SKILL / "README.md").read_text(encoding="utf-8")
        for phrase in ("现在还看不出来。", "短时间的时钟变化，不等于已经证明延长寿命。", "建议你现在就拨打 120 或尽快就医。"):
            self.assertIn(phrase, coach)

    def test_evals_follow_the_plugin_eval_layout(self) -> None:
        manifest = json.loads((REPO / "agent" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], "longevity")
        cases = [d for d in EVALS.iterdir() if d.is_dir() and d.name not in ("results", "mocks")]
        for name in CONVERSATION_EVALS:
            self.assertIn(name, [d.name for d in cases])
        for d in cases:
            self.assertTrue((d / "prompt.md").is_file() or (d / "case.yaml").is_file(), d.name)
            graders = list((d / "graders").glob("*.md"))
            self.assertTrue(graders, d.name)
            for g in graders:
                head = g.read_text(encoding="utf-8").split("---")[1]
                self.assertRegex(head, r"\ntype: \"?(regex|llm|tool_used|tool_order|file_exists|baseline)\"?\n", g)
            if (d / "case.yaml").is_file():
                self.assertRegex((d / "case.yaml").read_text(encoding="utf-8"), rf"\nname: {re.escape(d.name)}\n")


class NoiseForwarderTest(unittest.TestCase):
    """coach/scripts/noise.py only forwards to the engine; both must print the same judgement."""

    ARGS = ["change", "--marker", "收缩压", "--before", "138", "141", "135", "--after", "131", "129", "128", "--gap-days", "30"]

    def test_same_output_as_the_engine(self) -> None:
        shim = subprocess.run([sys.executable, str(SKILL / "scripts" / "noise.py"), *self.ARGS],
                              capture_output=True, text=True, cwd="/", check=True)
        sys.path.insert(0, str(REPO))
        from tools.lk import noise as engine  # noqa: E402
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            engine.main(list(self.ARGS))
        self.assertEqual(json.loads(shim.stdout), json.loads(out.getvalue()))
        self.assertIn(json.loads(shim.stdout)["verdict"], ("within_noise", "down_beyond_noise", "up_beyond_noise"))


CORE_RULE = "最终答案永远给一个预测值：方法可以不出数，宿主必须结合证据给最可能值并说明把握大小。"
EMERGENCY = ("急症包括：胸痛或胸口发紧；呼吸困难；中风征兆（一侧手脚无力或发麻、口角歪斜、说话不清）；意识改变；想伤害自己。"
             "遇到急症，回复第一句固定是\"建议你现在就拨打 120 或尽快就医。\"")


class ConsistencyTest(unittest.TestCase):
    """The host guidance says one thing in every file (review 2026-11-30, section C)."""

    def all_docs(self):
        return {md.relative_to(ENTRY).as_posix(): md.read_text(encoding="utf-8") for md in ENTRY.rglob("*.md")
                if "CHANGELOG" not in md.name}

    def test_core_rule_is_the_same_sentence_everywhere(self) -> None:
        for rel in ("SKILL.md", "coach/README.md", "coach/references/short-qa.md", "coach/references/intervention-advice.md",
                    "coach/references/retest-response.md", "coach/hosts/longpi.md", "coach/hosts/standalone.md",
                    "deep/README.md"):
            self.assertIn(CORE_RULE, (ENTRY / rel).read_text(encoding="utf-8"), rel)

    def test_emergency_list_is_the_same_in_the_three_files(self) -> None:
        for rel in ("SKILL.md", "coach/README.md", "coach/references/intervention-advice.md"):
            self.assertIn(EMERGENCY, (ENTRY / rel).read_text(encoding="utf-8"), rel)
        for rel in ("coach/persona.md", "coach/hosts/longpi.md", "deep/README.md"):
            text = (ENTRY / rel).read_text(encoding="utf-8")
            self.assertIn("SKILL.md", text, rel)
            self.assertIn("建议你现在就拨打 120 或尽快就医。", text, rel)

    def test_no_abstention_or_capped_confidence_wording(self) -> None:
        banned = ("\"不知道\"是合格", "敢说\"不知道\"", "把握只说", "从不说把握中等", "不说中等或很有把握",
                  "不能说变好或变坏")
        for rel, text in self.all_docs().items():
            for phrase in banned:
                self.assertNotIn(phrase, text, f"{rel}: {phrase}")
        for rel in ("coach/persona.md", "coach/references/product-thesis.md"):
            self.assertIn("先给最可能的判断，再说把握多大；只有事实确实不存在时才说没有数据，并说明还需要什么。",
                          (ENTRY / rel).read_text(encoding="utf-8"), rel)

    def test_host_is_decided_before_the_table(self) -> None:
        body = "\n".join(body_lines(ENTRY / "SKILL.md"))
        host = body.index("coach/hosts/longpi.md")
        self.assertLess(host, body.index("| 消息里是什么"))
        self.assertIn("先判断宿主", body[:host])

    def test_already_computed_names_what_is_left(self) -> None:
        for rel in ("SKILL.md", "coach/references/short-qa.md", "coach/hosts/longpi.md"):
            text = (ENTRY / rel).read_text(encoding="utf-8")
            self.assertIn("already computed", text, rel)
            self.assertIn("还需要调用", text, rel)

    def test_dose_rule_per_host(self) -> None:
        longpi = (SKILL / "hosts" / "longpi.md").read_text(encoding="utf-8")
        self.assertIn("不报剂量数字", longpi)
        self.assertIn("理由", longpi)
        for rel in ("SKILL.md", "coach/README.md", "coach/references/coaching.md", "coach/references/intervention-advice.md"):
            text = (ENTRY / rel).read_text(encoding="utf-8")
            self.assertIn("这是 AI 判断", text, rel)
            self.assertIn("在 LongPi 里不给剂量数字", text, rel)

    def test_several_people_can_be_passed_explicitly(self) -> None:
        for rel in ("SKILL.md", "coach/references/short-qa.md"):
            text = (ENTRY / rel).read_text(encoding="utf-8")
            self.assertIn("`people`", text, rel)
            self.assertIn("--age A:", text, rel)


class DecisionTableRunsTest(unittest.TestCase):
    """Every command in the SKILL.md decision table runs as written (geo-fetch needs the network: its flags only)."""

    PANEL = ("男，52岁\n白蛋白 45 g/L\n肌酐 80 umol/L\n空腹血糖 5.4 mmol/L\nC反应蛋白 1.2 mg/L\n淋巴细胞百分比 30 %\n"
             "平均红细胞体积 90 fL\n红细胞分布宽度 12.5 %\n碱性磷酸酶 70 U/L\n白细胞 6.0 10^9/L\n")

    def run_cli(self, args, cwd):
        return subprocess.run([sys.executable, str(REPO / "longevity"), *args], capture_output=True, text=True, cwd=cwd)

    def test_table_commands(self) -> None:
        import shlex
        import tempfile
        top = body_lines(ENTRY / "SKILL.md")[:30]
        commands = []
        for row in top:
            if row.startswith("|") and not row.startswith("|---") and "照抄" not in row:
                commands += re.findall(r"`longevity ([a-z-]+ [^`]+)`", row)
        self.assertEqual(len(commands), 7, commands)   # six rows; the change row also names trend
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "msg.txt").write_text(self.PANEL, encoding="utf-8")
            Path(tmp, "spec.json").write_text(json.dumps({   # the smallest spec the contrast row's command reads
                "values": {"S1": 50.1, "S2": 52.3, "S3": 49.8, "S4": 55.0, "S5": 56.2, "S6": 54.1},
                "case": ["S4", "S5", "S6"], "control": ["S1", "S2", "S3"], "measure": "age"}), encoding="utf-8")
            for cmd in commands:
                args = shlex.split(cmd)
                if args[0] == "geo-fetch":
                    help_text = self.run_cli(["geo-fetch", "--help"], tmp).stdout
                    self.assertIn("--out", help_text)
                    continue
                out = self.run_cli(args, tmp)
                self.assertEqual(out.returncode, 0, f"{cmd}: {out.stdout[:300]} {out.stderr[-300:]}")
                json.loads(out.stdout)

    def test_documented_flags_exist(self) -> None:
        wanted = {"assess": ["--tissue", "--name-map", "--protein-scale", "--age", "--sex", "--condition",
                             "--no-conditions", "--medication", "--no-medications"],
                  "advise": ["--fact", "--condition", "--medication", "--no-conditions", "--no-medications"],
                  "compare-age": ["--modality", "--tissue"], "change": ["--marker", "--before", "--after", "--gap-days"],
                  "trend": ["--marker", "--series"], "evidence": ["--medication"],
                  "plan": ["--marker", "--intervention", "--baseline", "--unit", "--repeats"],
                  "predict": ["--personal", "--adherence"], "run": ["--allow-draft", "--allow-mixed-dates", "-m"],
                  "series-clocks": ["--betas", "--out"], "contrast": ["--input"]}
        for cmd, flags in wanted.items():
            help_text = self.run_cli([cmd, "--help"], str(REPO)).stdout
            for flag in flags:
                self.assertIn(flag, help_text, f"{cmd} {flag}")


if __name__ == "__main__":
    unittest.main()
