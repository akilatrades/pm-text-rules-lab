"""H4-01: do makers earn more in small markets? See RESEARCH_LOG.md.

Simulated, in-sample (discovery), first in line.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from lab.manifest import MANIFEST, verified_path
from lab.timeutil import to_seconds

DATASET = "kalshi_ladders"
EXCLUDED = {"KXNBAPTS", "KXNBAREB", "KXNBAAST", "KXNBA3PT"}  # old NBA bot overlap
FEE = 0.01  # maker fee for one contract, dollars
OUT = Path(__file__).resolve().parents[1] / "outputs" / "h4_01"


def load():
    files = {f["path"] for f in json.loads(MANIFEST.read_text())["datasets"][DATASET]["files"]}
    series = sorted(
        p.split("trades_")[1][: -len(".parquet")]
        for p in files
        if p.rsplit("/", 1)[1].startswith("trades_")
    )
    funnel = {"series_with_trades": len(series)}
    series = [s for s in series if s not in EXCLUDED]
    funnel["series_after_exclusion"] = len(series)
    assert len(series) == 42, series
    prefix = "data/kalshi_history_ladders/"
    t_parts, m_parts = [], []
    for s in series:
        t = pd.read_parquet(verified_path(DATASET, f"{prefix}trades_{s}.parquet"))
        m = pd.read_parquet(verified_path(DATASET, f"{prefix}markets_{s}.parquet"))
        t["series"] = s
        t_parts.append(t)
        m_parts.append(m[["ticker", "event_ticker", "result", "close_time", "series"]])
    return pd.concat(t_parts, ignore_index=True), pd.concat(m_parts, ignore_index=True), funnel


def build(t: pd.DataFrame, m: pd.DataFrame, funnel: dict) -> pd.DataFrame:
    def step(name, df):
        funnel[name] = len(df)
        assert len(df) > 0, f"{name}: no rows left"
        return df

    step("prints_raw", t)
    m = m.drop_duplicates("ticker")
    m = m[m.result.isin(["yes", "no"])]
    t = step("prints_settled_market", t.merge(m, on=["ticker", "series"], how="inner"))
    t = step("prints_not_block", t[~t.is_block_trade.astype(bool)])
    t = step("prints_price_1_99", t[(t.yes_price >= 0.01) & (t.yes_price <= 0.99)])
    t = t[t.taker_outcome_side.isin(["yes", "no"])]
    t["ts"] = to_seconds(t.created_time)
    t["close_ts"] = to_seconds(t.close_time)
    t = step("prints_before_close", t[t.ts <= t.close_ts])

    maker_yes = t.taker_outcome_side == "no"  # taker bought NO, so the maker holds YES
    t["maker_side"] = np.where(maker_yes, "yes", "no")
    t["maker_price"] = np.where(maker_yes, t.yes_price, 1 - t.yes_price).round(4)
    t["payoff"] = (t.result == t.maker_side).astype(float)
    t["settle_net"] = t.payoff - t.maker_price - FEE

    t = t.sort_values(["ticker", "ts"], kind="stable")
    last_yes = t.groupby("ticker").yes_price.transform("last")
    t["is_last"] = t.groupby("ticker").cumcount(ascending=False) == 0
    last_maker_value = np.where(maker_yes.loc[t.index], last_yes, 1 - last_yes)
    t["markout"] = np.where(t.is_last, np.nan, last_maker_value - t.maker_price)

    ev = t.groupby("event_ticker").agg(contracts=("count", "sum"), first_ts=("ts", "min"))
    ev["tier"] = pd.qcut(ev.contracts.rank(method="first"), 3, labels=["small", "medium", "large"])
    ev["half"] = np.where(ev.first_ts <= ev.first_ts.median(), "first", "second")
    t = t.merge(ev[["tier", "half", "contracts"]], left_on="event_ticker", right_index=True)
    funnel["events"] = int(ev.shape[0])
    funnel["tier_cut_contracts"] = [
        float(ev.contracts[ev.tier == k].max()) for k in ["small", "medium"]
    ]
    return t


def clustered(df: pd.DataFrame, col: str) -> dict:
    d = df[["event_ticker", col]].dropna()
    n = len(d)
    if n == 0:
        return {"fills": 0}
    mean = d[col].mean()
    r = (d[col] - mean).groupby(d.event_ticker, observed=True).sum()
    g = len(r)
    se = np.sqrt((r**2).sum() * g / max(g - 1, 1)) / n
    tval = mean / se if se > 0 else float("nan")
    return {
        "fills": int(n),
        "events": int(g),
        "mean_cents": round(100 * mean, 3),
        "se_cents": round(100 * se, 3),
        "t": round(float(tval), 2),
        "p_one_sided": float(stats.norm.sf(tval)),
    }


def main():
    t, m, funnel = load()
    t = build(t, m, funnel)
    res = {"funnel": funnel, "labels": "simulated, in-sample discovery, first in line", "m": 1}
    for tier in ["small", "medium", "large"]:
        x = t[t.tier == tier]
        res[tier] = {
            "settle_net": clustered(x, "settle_net"),
            "markout": clustered(x, "markout"),
            "halves_settle_net_cents": {
                h: round(100 * x[x.half == h].settle_net.mean(), 3) for h in ["first", "second"]
            },
        }
    s = t[t.tier == "small"]
    buckets = pd.cut(s.maker_price, [0, 0.15, 0.85, 1.0], labels=["<15c", "15-85c", ">85c"])
    res["small_by_maker_price"] = {
        str(b): {"settle_net": clustered(s[buckets == b], "settle_net"),
                 "markout": clustered(s[buckets == b], "markout")}
        for b in ["<15c", "15-85c", ">85c"]
    }
    res["small_by_series"] = (
        s.groupby("series")
        .agg(fills=("settle_net", "size"), events=("event_ticker", "nunique"),
             settle_net_cents=("settle_net", lambda v: round(100 * v.mean(), 2)))
        .sort_values("fills", ascending=False)
        .reset_index()
        .to_dict("records")
    )
    p = res["small"]["settle_net"]
    halves = res["small"]["halves_settle_net_cents"]
    res["verdict"] = {
        "mean_positive": p["mean_cents"] > 0,
        "t_ge_2": p["t"] >= 2,
        "both_halves_positive": all(v > 0 for v in halves.values()),
        "min_events_100": p["events"] >= 100,
        "min_fills_2000": p["fills"] >= 2000,
    }
    res["verdict"]["pass"] = all(res["verdict"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ["funnel", "small", "medium", "large", "verdict"]}, indent=1, default=str))


if __name__ == "__main__":
    main()
