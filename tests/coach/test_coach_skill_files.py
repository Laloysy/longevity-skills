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


if __name__ == "__main__":
    unittest.main()
