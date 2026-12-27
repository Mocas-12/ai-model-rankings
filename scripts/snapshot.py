r"""每日快照（CI schedule job 调用），存 data/snapshots/YYYY-MM-DD.json：
  - price：官方标价（/api/v1/models，美元/百万 Token，[输入, 输出]）——「降价榜」数据源
  - cost ：benchmarks 的 costPerRequest（按用量加权的单次成本，随用法天天浮动，不能当标价比）
随后扫描全部快照，把标价变动写进 data/price-changes.json，前端只读这一个文件
——纯静态站用 git 当历史数据库。

零第三方依赖：python3 scripts/snapshot.py
"""
import json
import re
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parents[1]
DIR = ROOT / "data" / "snapshots"
CHANGES = ROOT / "data" / "price-changes.json"
KEEP = 90  # 滚动保留 90 天
API = "https://openrouter.ai/api/"


def base_slug(s):
    s = str(s or "").split(":")[0]
    return re.sub(r"-(19|20)\d{6}.*$", "", s)


def fetch(path, pick):
    """抓取并用 pick 取出非空数据；边缘节点偶发 200 空响应，重试 3 次。"""
    for attempt in range(3):
        try:
            req = urllib.request.Request(API + path, headers={"User-Agent": "mubang-snapshot/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                out = pick(json.load(r))
            if not out:
                raise ValueError(f"empty payload: {path}")
            return out
        except Exception:
            if attempt == 2:
                raise


def pick_cost(j):
    d = j.get("data", j)
    if isinstance(d, dict) and "costPerRequest" not in d and "data" in d:
        d = d["data"]
    clean = {}
    for k, v in d["costPerRequest"].items():
        b = base_slug(k)
        if v:
            clean[b] = min(v, clean[b]) if b in clean else v  # 同 base 取最低价
    return clean


def pick_price(j):
    """{slug: [输入价, 输出价]}。跳过 ~latest 别名（换模型会伪装成变价）、
    :free/:batch 等变体（与本体重复），以及价格为负的路由器（表示不定价）。"""
    out = {}
    for m in j["data"]:
        p = m.get("pricing") or {}
        if m["id"].startswith("~") or ":" in m["id"] or "prompt" not in p or "completion" not in p:
            continue
        pair = [round(float(p[k]) * 1e6, 6) for k in ("prompt", "completion")]
        if min(pair) >= 0:
            out[m["id"]] = pair
    return out


def price_changes(snaps):
    """按日期升序的快照 → 标价变动列表。与该模型上次出现时比，中途缺席一天不会漏掉变动。"""
    seen, changes, since = {}, [], None
    for s in snaps:
        price = s.get("price")
        if not price:  # 2026-12 之前的旧快照只有 cost
            continue
        since = since or s["date"]
        for slug, now in sorted(price.items()):
            if slug in seen and seen[slug] != now:
                changes.append({"date": s["date"], "slug": slug, "from": seen[slug], "to": now})
            seen[slug] = now
    return {"since": since, "changes": changes}


def dump(path, obj, **kw):
    path.write_text(json.dumps(obj, ensure_ascii=False, **kw), encoding="utf-8")


def main():
    cost = fetch("frontend/v1/rankings/benchmarks", pick_cost)
    price = fetch("v1/models", pick_price)
    today = str(date.today())
    DIR.mkdir(parents=True, exist_ok=True)
    dump(DIR / f"{today}.json", {"date": today, "cost": cost, "price": price}, sort_keys=True)
    files = sorted(p.name for p in DIR.glob("*.json") if p.name != "index.json")
    for old in files[:-KEEP]:  # 滚动清理
        (DIR / old).unlink()
    files = files[-KEEP:]
    dump(DIR / "index.json", {"files": files})
    result = price_changes([json.loads((DIR / f).read_text(encoding="utf-8")) for f in files])
    dump(CHANGES, result)
    print(f"snapshot {today}: {len(cost)} costs, {len(price)} prices, "
          f"{len(result['changes'])} price changes, {len(files)} files on disk")


if __name__ == "__main__":
    main()
