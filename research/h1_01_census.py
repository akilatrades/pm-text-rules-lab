"""H1-01: rules census across Kalshi and Polymarket US. Descriptive; see RESEARCH_LOG.md."""

from __future__ import annotations

import argparse
import collections
import gzip
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "outputs" / "h1_01"


def rows(path: Path, key: str):
    for line in gzip.open(path, "rt"):
        yield json.loads(line)[key]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalshi", type=Path, required=True)
    ap.add_argument("--pmus", type=Path, required=True)
    a = ap.parse_args(argv)
    k_ev = collections.Counter()
    k_mk = collections.Counter()
    k_rules = 0
    for e in rows(a.kalshi / "kalshi_open_events.jsonl.gz", "event"):
        cat = (e.get("category") or "unknown").lower()
        k_ev[cat] += 1
        ms = e.get("markets") or []
        k_mk[cat] += len(ms)
        k_rules += sum(1 for m in ms if m.get("rules_primary"))
    p_ev = collections.Counter()
    p_mk = collections.Counter()
    p_desc = 0
    for e in rows(a.pmus / "pmus_events.jsonl.gz", "event"):
        p_ev[(e.get("category") or "unknown").lower()] += 1
    sub = collections.Counter()
    for m in rows(a.pmus / "pmus_markets.jsonl.gz", "market"):
        cat = (m.get("category") or "unknown").lower()
        p_mk[cat] += 1
        p_desc += bool(m.get("description"))
        if cat == "sports":
            sub[m.get("sportsMarketTypeV2") or m.get("sportsMarketType") or "unknown"] += 1
    cats = sorted(set(k_ev) | set(p_ev))
    table = [{"category": c, "kalshi_events": k_ev[c], "kalshi_markets": k_mk[c],
              "pmus_events": p_ev[c], "pmus_markets": p_mk[c]} for c in cats]
    res = {"labels": "descriptive; open/active catalog on 10 Dec 2026",
           "kalshi_events": sum(k_ev.values()), "kalshi_markets": sum(k_mk.values()),
           "kalshi_markets_with_rules_text": k_rules,
           "pmus_events": sum(p_ev.values()), "pmus_markets": sum(p_mk.values()),
           "pmus_markets_with_description": p_desc,
           "by_category": table, "pmus_sports_market_types": dict(sub.most_common(12))}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v for k, v in res.items()}, indent=1))


if __name__ == "__main__":
    main()
