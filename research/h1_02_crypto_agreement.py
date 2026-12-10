"""H1-02: do matching crypto 15-minute windows settle the same on Kalshi and
Polymarket US? Descriptive; see RESEARCH_LOG.md.

    python -m research.h1_02_crypto_agreement --kalshi FETCHED/kalshi_crypto15m_settled.jsonl.gz \
        --pmus DIR_WITH_results_v2_csv_gz
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab.timeutil import to_seconds

ASSET = {"KXBTC15M": "btc", "KXETH15M": "eth", "KXSOL15M": "sol", "KXXRP15M": "xrp"}
OUT = Path(__file__).resolve().parents[1] / "outputs" / "h1_02"


def load_kalshi(path: Path) -> pd.DataFrame:
    rows = []
    for line in gzip.open(path, "rt"):
        r = json.loads(line)
        m = r["market"]
        rows.append({"ticker": m["ticker"], "asset": ASSET[r["series"]], "k_close": m.get("close_time"),
                     "k_result": m.get("result"), "k_strike": m.get("floor_strike"),
                     "k_value": float(str(m["expiration_value"]).replace(",", "")) if m.get("expiration_value") not in (None, "") else np.nan,
                     "k_strike_type": m.get("strike_type"), "k_rules": m.get("rules_primary")})
    k = pd.DataFrame(rows).drop_duplicates("ticker")
    k["end_ts"] = to_seconds(k.k_close)
    return k


def load_pmus(d: Path) -> pd.DataFrame:
    p = pd.concat([pd.read_csv(f) for f in sorted(d.glob("*.csv.gz"))], ignore_index=True)
    p = p[p.horizon == "15m"].drop_duplicates("slug")
    p["end_ts"] = to_seconds(p.window_end_utc)
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--kalshi", type=Path, required=True)
    ap.add_argument("--pmus", type=Path, required=True)
    a = ap.parse_args(argv)
    k, p = load_kalshi(a.kalshi), load_pmus(a.pmus)
    funnel = {"kalshi_markets_fetched": len(k), "pmus_15m_windows": len(p)}
    lo, hi = p.end_ts.min(), p.end_ts.max()
    k = k[(k.end_ts >= lo) & (k.end_ts <= hi)]
    funnel["kalshi_in_pmus_date_range"] = len(k)
    dup = k.duplicated(["asset", "end_ts"], keep=False)
    funnel["kalshi_duplicate_windows"] = int(dup.sum())
    k = k[~dup]
    m = p.merge(k, on=["asset", "end_ts"], how="inner")
    funnel["pairs"] = len(m)
    funnel["pmus_unmatched"] = len(p) - len(m)
    funnel["kalshi_unmatched"] = len(k) - len(m)
    m = m[m.settlement.isin([0, 1]) & m.k_result.isin(["yes", "no"])].copy()
    funnel["pairs_both_settled"] = len(m)
    assert len(m) > 0
    m["k_up"] = (m.k_result == "yes").astype(int)
    m["agree"] = m.k_up == m.settlement
    m["pm_move_rel"] = (m.settlement_price - m.price_to_beat).abs() / m.price_to_beat
    m["bucket"] = pd.cut(m.pm_move_rel, [-1, 0.0001, 0.0005, np.inf], labels=["<0.01%", "0.01-0.05%", ">0.05%"])
    m["ref_diff_rel"] = (m.k_strike - m.price_to_beat) / m.price_to_beat
    m["end_diff_rel"] = (m.k_value - m.settlement_price) / m.settlement_price
    res = {"funnel": funnel, "labels": "descriptive; settled outcomes, not trades"}
    res["disagree"] = {"count": int((~m.agree).sum()), "share": round(float((~m.agree).mean()), 5)}
    res["by_asset"] = m.groupby("asset").agg(pairs=("agree", "size"), disagree=("agree", lambda v: int((~v).sum()))).to_dict("index")
    res["by_move"] = m.groupby("bucket", observed=True).agg(pairs=("agree", "size"), disagree=("agree", lambda v: int((~v).sum()))).to_dict("index")
    res["pm_ties"] = int((m.settlement_price == m.price_to_beat).sum())
    res["pm_tie_outcomes"] = m[m.settlement_price == m.price_to_beat].settlement.value_counts().to_dict()
    q = lambda s: {k: round(float(v), 7) for k, v in s.quantile([0.05, 0.5, 0.95]).items()}
    res["reference_price_diff_rel_quantiles"] = q(m.ref_diff_rel.dropna())
    res["settlement_value_diff_rel_quantiles"] = q(m.end_diff_rel.dropna())
    res["base_rates"] = {"kalshi_yes": round(float(m.k_up.mean()), 4), "pmus_up": round(float(m.settlement.mean()), 4)}
    res["kalshi_rules_example"] = m.k_rules.iloc[0]
    ex = m[~m.agree].head(8)
    res["disagree_examples"] = ex[["slug", "ticker", "price_to_beat", "k_strike", "settlement_price", "k_value", "settlement", "k_result"]].to_dict("records")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
