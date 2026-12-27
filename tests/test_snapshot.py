"""校验标价快照与变动检测（CI 零依赖：python3 tests/test_snapshot.py）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from snapshot import pick_price, price_changes


def model(slug, prompt, completion):
    return {"id": slug, "pricing": {"prompt": prompt, "completion": completion}}


assert pick_price({"data": [
    model("a/x", "0.0000003", "0.0000012"),
    model("a/x:free", "0", "0"),
    model("~a/x-latest", "0.0000003", "0.0000012"),
    model("openrouter/auto", "-1", "-1"),
    {"id": "a/no-price", "pricing": {}},
]}) == {"a/x": [0.3, 1.2]}

got = price_changes([
    {"date": "2026-12-01", "cost": {"a/x": 9}},                              # 旧快照：无标价
    {"date": "2026-12-02", "cost": {"a/x": 1}, "price": {"a/x": [1, 4], "a/y": [2, 8]}},
    {"date": "2026-12-03", "cost": {"a/x": 5}, "price": {"a/x": [1, 4]}},    # 成本变了但标价没变；a/y 缺席
    {"date": "2026-12-04", "cost": {"a/x": 5}, "price": {"a/x": [1, 4], "a/y": [1, 8], "a/z": [3, 3]}},
])
assert got == {"since": "2026-12-02", "changes": [
    {"date": "2026-12-04", "slug": "a/y", "from": [2, 8], "to": [1, 8]}]}, got
assert price_changes([]) == {"since": None, "changes": []}

print("snapshot price tracking ok")
