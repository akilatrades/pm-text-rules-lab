"""H4-04: H4-B under the earlier projects' fill standard. See RESEARCH_LOG.md.

Simulated, in-sample discovery, 5-contract trade-through queue.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab import h4b
from lab.manifest import verified_path
from lab.timeutil import to_seconds
from research.h4_01_niche import FEE, clustered
from research.h4_02_ex_ante import holm

DATASET, PREFIX = "kalshi_ladders", "data/kalshi_history_ladders/"
QUEUE = 5.0
HAIRCUT = 0.02
OUT = Path(__file__).resolve().parents[1] / "outputs" / "h4_04"
PRIOR_P = {"H4-01": 0.00031773620324766734, "H4-02A": 0.4769768034212834, "H4-02B": 2.0332560758400534e-05}
# H4-03 has no result yet; it is counted but holds no p-value. Holm over five
# tests: H4-04 is compared against the thresholds of a family of five.


def read(kind: str, s: str) -> pd.DataFrame:
    return pd.read_parquet(verified_path(DATASET, f"{PREFIX}{kind}_{s}.parquet"))


def anchors(m: pd.DataFrame) -> np.ndarray:
    def sec(col):
        v = m[col].where(m[col].astype(str).str.len() > 0)
        return to_seconds(v)

    a = sec("occurrence_datetime")
    for col in ("expected_expiration_time", "close_time"):
        b = sec(col)
        a = np.where(np.isnan(a), b, a)
    return a


def series_orders(s: str, funnel: dict) -> pd.DataFrame:
    t, m, c = read("trades", s), read("markets", s), read("candles", s)
    m = m.drop_duplicates("ticker")
    m = m[m.result.isin(["yes", "no"])].copy()
    m["anchor"] = anchors(m)
    m["close_ts"] = to_seconds(m.close_time)
    # prints exactly as H4-01/H4-02
    t = t.merge(m[["ticker", "event_ticker", "result", "close_ts", "anchor"]], on="ticker")
    t = t[~t.is_block_trade.astype(bool) & t.yes_price.between(0.01, 0.99) & t.taker_outcome_side.isin(["yes", "no"])]
    t["ts"] = to_seconds(t.created_time)
    t = t[t.ts <= t.close_ts]
    if t.empty:
        return pd.DataFrame()
    # H4-B qualification, as H4-02 measured it
    ev = t.groupby("event_ticker").agg(contracts=("count", "sum"), first_ts=("ts", "min"), close_ts=("close_ts", "max"))
    ev["qualifies"] = [h4b.qualify(s, ev, ft).qualifies for ft in ev.first_ts]
    # order hours: candle ending exactly at the hour start
    c = c.merge(m[["ticker", "event_ticker", "result", "anchor"]], on="ticker")
    c["h"] = c.end_ts.astype(float)
    c_all = c[(c.yes_bid > 0) & (c.yes_ask < 1)].copy()
    in_win = (c.h >= c.anchor - h4b.WINDOW_START_S) & (c.h <= c.anchor - h4b.WINDOW_END_S - 3600)
    c = c[in_win]
    funnel["order_hours_with_candle"] = funnel.get("order_hours_with_candle", 0) + len(c)
    ok = (c.yes_bid > 0) & (c.yes_ask < 1) & ((c.yes_ask - c.yes_bid).round(4) >= 0.02) & ((c.yes_ask - c.yes_bid).round(4) <= 0.15)
    funnel["order_hours_skipped_quote"] = funnel.get("order_hours_skipped_quote", 0) + int((~ok).sum())
    c = c[ok]
    yes = c.assign(side="yes", price=(c.yes_bid + 0.01).round(4))
    no = c.assign(side="no", price=(1 - c.yes_ask + 0.01).round(4))
    o = pd.concat([yes, no], ignore_index=True)[["ticker", "event_ticker", "result", "h", "side", "price"]]
    # trades selling the order's side strictly through its price, within (h, h + 1 h]
    t["h"] = np.ceil(t.ts / 3600) * 3600 - 3600
    j = o.merge(t[["ticker", "h", "yes_price", "count", "taker_outcome_side"]], on=["ticker", "h"], how="left")
    through = ((j.side == "yes") & (j.taker_outcome_side == "no") & (j.yes_price < j.price - 1e-9)) | (
        (j.side == "no") & (j.taker_outcome_side == "yes") & (j.yes_price > 1 - j.price + 1e-9))
    j["through"] = np.where(through, j["count"], 0.0)
    vol = j.groupby(["ticker", "h", "side"], as_index=False).through.sum()
    o = o.merge(vol, on=["ticker", "h", "side"])
    o["filled"] = o.through >= QUEUE
    o["settle_net"] = np.where(o.filled, (o.result == o.side).astype(float) - o.price - FEE, np.nan)
    # markout: held side's midpoint from the candle ending 2 h after the order hour starts
    later = c_all[["ticker", "h", "yes_bid", "yes_ask"]].assign(h=lambda d: d.h - 7200)
    later["mid_yes"] = (later.yes_bid + later.yes_ask) / 2
    o = o.merge(later[["ticker", "h", "mid_yes"]], on=["ticker", "h"], how="left")
    held_mid = np.where(o.side == "yes", o.mid_yes, 1 - o.mid_yes)
    o["markout"] = np.where(o.filled, held_mid - o.price, np.nan)
    o = o.merge(ev[["qualifies", "first_ts"]], left_on="event_ticker", right_index=True)
    o["series"] = s
    return o


def main():
    funnel = {}
    parts = [series_orders(s, funnel) for s in h4b.SERIES]
    o = pd.concat([p for p in parts if len(p)], ignore_index=True)
    funnel["orders"] = len(o)
    funnel["filled"] = int(o.filled.sum())
    assert funnel["orders"] > 0 and funnel["filled"] > 0
    f = o[o.filled].copy()
    f["after_haircut"] = f.settle_net - HAIRCUT
    res = {"funnel": funnel, "labels": "simulated, in-sample discovery, 5-contract trade-through", "m": 5}
    q = f[f.qualifies]
    cut = q.groupby("event_ticker").first_ts.min().median()
    q_half = np.where(q.first_ts <= cut, "first", "second")
    groups = {"qualifying": o.qualifies, "not_qualifying": ~o.qualifies, "all": o.qualifies | ~o.qualifies}
    for name, sel in groups.items():
        x = f[f.index.isin(o.index[sel])]
        res[name] = {"settle_net": clustered(x, "settle_net"), "after_haircut": clustered(x, "after_haircut"),
                     "markout": clustered(x, "markout"), "orders": int(sel.sum()),
                     "fill_rate": round(float(len(x) / max(1, sel.sum())), 4)}
    res["qualifying"]["halves_after_haircut_cents"] = {
        h: round(100 * q[q_half == h].after_haircut.mean(), 3) for h in ("first", "second")}
    res["qualifying"]["by_series"] = (
        q.groupby("series").agg(fills=("settle_net", "size"), events=("event_ticker", "nunique"),
                                net_cents=("settle_net", lambda v: round(100 * v.mean(), 2)))
        .sort_values("fills", ascending=False).reset_index().to_dict("records"))
    p = res["qualifying"]["after_haircut"].get("p_one_sided", 1.0)
    # family of five; H4-03 has no p yet, so it is entered as 1.0 (never rejected)
    passes = holm({**PRIOR_P, "H4-03": 1.0, "H4-04": p})
    r = res["qualifying"]
    res["verdict"] = {
        "after_haircut_positive_holm": r["after_haircut"].get("mean_cents", -1) > 0 and passes["H4-04"],
        "both_halves_positive_after_haircut": all(v > 0 for v in r["halves_after_haircut_cents"].values()),
        "min_fills_1000": r["settle_net"].get("fills", 0) >= 1000,
        "min_events_100": r["settle_net"].get("events", 0) >= 100,
    }
    res["verdict"]["pass"] = all(res["verdict"].values())
    res["half_split_date"] = pd.to_datetime(cut, unit="s").strftime("%Y-%m-%d")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "qualifying"} | {"qualifying": {k: v for k, v in r.items() if k != "by_series"}}, indent=1, default=str))


if __name__ == "__main__":
    main()
