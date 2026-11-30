import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import merge_jsonl  # noqa: E402


def write(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def test_labels_on_one_side_and_new_rows_on_the_other(tmp_path):
    base = [{"id": "a", "claim_zh": "甲"}, {"id": "b", "claim_zh": "乙"}]
    ours = [{"id": "a", "claim_zh": "甲", "topic": ["genetics"]}, {"id": "b", "claim_zh": "乙", "topic": ["sleep_circadian"]}]
    theirs = base + [{"id": "c", "claim_zh": "丙", "topic": ["diet_nutrition"]}]
    paths = [tmp_path / name for name in ("base", "ours", "theirs")]
    for path, rows in zip(paths, (base, ours, theirs)):
        write(path, rows)
    assert merge_jsonl.main(["x", *map(str, paths)]) == 0
    out = [json.loads(line) for line in paths[1].read_text(encoding="utf-8").splitlines()]
    assert [row["id"] for row in out] == ["a", "b", "c"], "no row twice, new rows appended"
    assert out[0]["topic"] == ["genetics"] and out[2]["topic"] == ["diet_nutrition"]


def test_both_sides_change_one_row():
    base = {"x": {"id": "x", "claim_zh": "旧", "species": ["human"]}}
    ours = {"x": {"id": "x", "claim_zh": "旧", "species": ["human"], "topic": ["genetics"]}}
    theirs = {"x": {"id": "x", "claim_zh": "新", "species": ["human"], "topic": ["aging_biology"]}}
    row = merge_jsonl.merge(base, ours, theirs)["x"]
    assert row["claim_zh"] == "新", "a field only theirs changed comes from theirs"
    assert row["topic"] == ["genetics"], "a field both changed keeps ours"


def test_deletions_and_git_driver(tmp_path):
    assert merge_jsonl.merge({"a": {"id": "a"}}, {}, {"a": {"id": "a"}}) == {}
    assert merge_jsonl.merge({"a": {"id": "a"}}, {}, {"a": {"id": "a", "v": 1}}) == {"a": {"id": "a", "v": 1}}
    repo = tmp_path / "repo"
    repo.mkdir()
    git = lambda *args: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    (repo / ".gitattributes").write_text("claims.jsonl merge=jsonlid\n", encoding="utf-8")
    git("config", "merge.jsonlid.driver", f"{sys.executable} {ROOT / 'tools' / 'merge_jsonl.py'} %O %A %B")
    write(repo / "claims.jsonl", [{"id": f"r{n}"} for n in range(3)])
    git("add", "-A"); git("commit", "-qm", "base")
    git("checkout", "-q", "-b", "side")
    write(repo / "claims.jsonl", [{"id": f"r{n}"} for n in range(3)] + [{"id": "new"}])
    git("commit", "-qam", "append")
    git("checkout", "-q", "main")
    write(repo / "claims.jsonl", [{"id": f"r{n}", "topic": ["genetics"]} for n in range(3)])
    git("commit", "-qam", "label")
    git("merge", "-q", "--no-edit", "side")
    out = [json.loads(line) for line in (repo / "claims.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row["id"] for row in out] == ["r0", "r1", "r2", "new"] and all("topic" in row for row in out[:3])
