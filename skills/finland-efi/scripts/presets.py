"""Published eFI constants; Appendix pp 1, 3–4 and Results/Sample characteristics."""
import json
from pathlib import Path
ITEMS = json.loads((Path(__file__).resolve().parents[1] / "references/items.json").read_text())
ITEM_BY_KEY = {item["key"]: item for item in ITEMS}
REQUIRED_ITEMS = tuple(item["key"] for item in ITEMS if item["number"] <= 44)
TEXT_ITEMS = frozenset(item["key"] for item in ITEMS if item["source"] == "text")
RESETTABLE_ITEMS = frozenset(item["key"] for item in ITEMS if item["resettable"])
CUTPOINTS = (8, 15, 21)
SCALE = 100
AGE_RANGE = (35, 103)
CATEGORY_NAMES = {"non_frail": "未衰弱", "mild": "轻度衰弱", "moderate": "中度衰弱", "severe": "重度衰弱"}
