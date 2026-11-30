"""docs/known-issues.md and the evaluation boundary in docs/architecture.md."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KNOWN = (ROOT / "docs" / "known-issues.md").read_text(encoding="utf-8")
ARCH = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")


def test_known_issues_has_the_three_sections():
    headings = re.findall(r"^## (.+)$", KNOWN, flags=re.M)
    wanted = ["引擎主流程与组学", "干预建议", "守卫与登记"]
    assert [h for h in headings if h in wanted] == wanted, headings
    assert KNOWN.startswith("# 已知问题")


def test_architecture_states_that_evaluation_mode_does_not_stop_direct_reads():
    section = ARCH.split("## 评测", 1)[1].split("\n## ", 1)[0]
    assert "拦不住" in section and "1ecf1e1" in section and "无效" in section


def test_trigger_overlap_lists_a_member_scenario_for_every_trigger():
    section = KNOWN.split("## 守卫与登记", 1)[1]
    assert "触发描述与基准题型高度重合" in section
    rows = [r for r in section.splitlines() if r.startswith("| ") and not r.startswith("| ---") and not r.startswith("| 触发 ")]
    triggers = ["像多少岁", "年龄段", "谁更老", "能活多久", "甲基化", "NPX", "基因表达", "干预"]
    for t in triggers:
        row = next((r for r in rows if t in r.split("|")[1]), None)
        assert row is not None, t
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert len(cells) == 3 and cells[1] and cells[2], row


def test_known_issues_records_the_unchecked_supplement_and_guard_limits():
    section = KNOWN.split("## 守卫与登记", 1)[1]
    assert "附表 S1" in section and "guard.py" in section
