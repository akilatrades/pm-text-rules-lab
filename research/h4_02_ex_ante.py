"""H4-02: small markets with a size known in advance. See RESEARCH_LOG.md.

Simulated, in-sample discovery, first in line.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.h4_01_niche import build, clustered, load

OUT = Path(__file__).resolve().parents[1] / "outputs" / "h4_02"
ALPHA = 0.0228
H4_01_P = None  # read from outputs/h4_01/result.json
LOOKBACK_S = 28 * 86400
MIN_PRIOR_EVENTS = 5


def holm(pvals: dict[str, float], alpha: float = ALPHA) -> dict[str, bool]:
    order = sorted(pvals, key=pvals.get)
    out, still = {}, True
    for i, k in enumerate(order):
        still = still and pvals[k] <= alpha / (len(order) - i)
        out[k] = still
    return out


def add_measures(t: pd.DataFrame, funnel: dict) -> pd.DataFrame:
    # A: contracts traded in the event strictly before this print.
    t = t.sort_values(["event_ticker", "ts"], kind="stable")
    cum = t.groupby("event_ticker", observed=True)["count"].cumsum() - t["count"]
    # prints sharing the same timestamp are not "before" each other
    same = t.groupby(["event_ticker", "ts"], observed=True)["count"].transform("cumsum") - t["count"]
    t["vol_before"] = cum - same
    assert (t.vol_before >= -1e-6).all()
    t["tier_a"] = pd.qcut(t.vol_before.rank(method="first"), 3, labels=["small", "medium", "large"])

    # B: median total of the same series' events closing in the prior 28 days.
    ev = t.groupby("event_ticker", observed=True).agg(
        series=("series", "first"), contracts=("count", "sum"),
        first_ts=("ts", "min"), close_ts=("close_ts", "max"),
    )
    hist = []
    for s, g in ev.groupby("series", observed=True):
        closes = g.close_ts.to_numpy()
        vols = g.contracts.to_numpy()
        for ticker, start in zip(g.index, g.first_ts, strict=True):
            prior = vols[(closes < start) & (closes >= start - LOOKBACK_S)]
            hist.append((ticker, np.median(prior) if len(prior) >= MIN_PRIOR_EVENTS else np.nan,
                         len(prior)))
    h = pd.DataFrame(hist, columns=["event_ticker", "series_median", "prior_events"]).set_index("event_ticker")
    funnel["b_events_total"] = int(len(h))
    funnel["b_events_dropped_too_few_prior"] = int(h.series_median.isna().sum())
    h = h.dropna()
    assert len(h) > 0
    h["tier_b"] = pd.qcut(h.series_median.rank(method="first"), 3, labels=["small", "medium", "large"])
    funnel["b_tier_cuts_contracts"] = [float(h.series_median[h.tier_b == k].max()) for k in ["small", "medium"]]
    funnel["a_tier_cuts_contracts"] = [float(t.vol_before[t.tier_a == k].max()) for k in ["small", "medium"]]
    return t.merge(h[["tier_b", "series_median"]], left_on="event_ticker", right_index=True, how="left")


def summarize(t: pd.DataFrame, col: str) -> dict:
    out = {}
    for tier in ["small", "medium", "large"]:
        x = t[t[col] == tier]
        out[tier] = {
            "settle_net": clustered(x, "settle_net"),
            "markout": clustered(x, "markout"),
            "halves_settle_net_cents": {
                h: round(100 * x[x.half == h].settle_net.mean(), 3) for h in ["first", "second"]
            },
        }
    return out


def main():
    t, m, funnel = load()
    t = build(t, m, funnel)
    del m
    keep = ["event_ticker", "series", "ts", "close_ts", "count", "settle_net", "markout", "half"]
    t = t[keep].copy()
    for c in ["event_ticker", "series", "half"]:
        t[c] = t[c].astype(str).astype("category")
    t = add_measures(t, funnel)
    h401 = json.loads((OUT.parent / "h4_01" / "result.json").read_text())
    res = {"funnel": funnel, "labels": "simulated, in-sample discovery, first in line", "m": 3}
    res["A_event_volume_so_far"] = summarize(t, "tier_a")
    res["B_series_history"] = summarize(t[t.tier_b.notna()], "tier_b")
    pvals = {
        "H4-01": h401["small"]["settle_net"]["p_one_sided"],
        "H4-02A": res["A_event_volume_so_far"]["small"]["settle_net"]["p_one_sided"],
        "H4-02B": res["B_series_history"]["small"]["settle_net"]["p_one_sided"],
    }
    passed_holm = holm(pvals)
    res["holm"] = {"p": pvals, "passes": passed_holm}
    for key, name in [("A_event_volume_so_far", "H4-02A"), ("B_series_history", "H4-02B")]:
        s = res[key]["small"]
        v = {
            "mean_positive": s["settle_net"]["mean_cents"] > 0,
            "holm": passed_holm[name],
            "both_halves_positive": all(x > 0 for x in s["halves_settle_net_cents"].values()),
            "markout_positive": s["markout"]["mean_cents"] > 0,
            "min_events_100": s["settle_net"]["events"] >= 100,
            "min_fills_2000": s["settle_net"]["fills"] >= 2000,
        }
        v["pass"] = all(v.values())
        res[key]["verdict"] = v
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
