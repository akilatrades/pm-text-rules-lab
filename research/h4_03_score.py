"""H4-03 scorer: pessimistic queue model on recorded books and trades.
See RESEARCH_LOG.md (H4-03 plan and recording detail).

    python -m research.h4_03_score --events DIR/events --results DIR/results.csv \
        --qualification DIR/qualification.jsonl --out outputs/h4_03

Paper (simulated fills on recorded books), out of sample.
"""

from __future__ import annotations

import argparse
import gzip
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from lab import gates, h4b
from lab.timeutil import to_seconds
from research.h4_01_niche import clustered
from research.h4_02_ex_ante import holm

MARK_HORIZON_S = 3600
MARK_MAX_STALE_S = 120
PRIOR_P = {"H4-01": 0.00031773620324766734, "H4-02A": 0.4769768034212834, "H4-02B": 2.0332560758400534e-05}


@dataclass
class Book:
    ts: float
    yes: list  # ascending [[price, size]]
    no: list

    def best(self, side: str):
        lv = self.yes if side == "yes" else self.no
        return (lv[-1][0], lv[-1][1]) if lv else (None, None)

    def yes_mid(self):
        yb, _ = self.best("yes")
        nb, _ = self.best("no")
        if yb is None or nb is None or yb + nb >= 1:
            return None
        return (yb + (1 - nb)) / 2

    def spread(self):
        yb, _ = self.best("yes")
        nb, _ = self.best("no")
        return None if yb is None or nb is None else 1 - yb - nb


def mid_at(books: list[Book], times: np.ndarray, t: float, side: str):
    i = np.searchsorted(times, t, side="right") - 1
    if i < 0 or t - books[i].ts > MARK_MAX_STALE_S:
        return None
    m = books[i].yes_mid()
    if m is None:
        return None
    return m if side == "yes" else 1 - m


def sells_into(side: str, price: float, trade) -> str | None:
    """'at' if the trade sold `side` at exactly our bid, 'through' if below it."""
    p = round(trade.yes_price, 4)
    if side == "yes" and trade.taker_outcome_side == "no":  # taker sold YES at p
        return "at" if abs(p - price) < 1e-9 else ("through" if p < price - 1e-9 else None)
    if side == "no" and trade.taker_outcome_side == "yes":  # taker sold NO at 1 - p
        q = round(1 - p, 4)
        return "at" if abs(q - price) < 1e-9 else ("through" if q < price - 1e-9 else None)
    return None


def simulate_market(books: list[Book], trades: pd.DataFrame, anchor: float, improve: int = 0,
                    max_quote_age: float = 90.0) -> list[dict]:
    """Hourly 1-contract orders on each side, H4-03 rules. `improve` = cents
    better than the best bid (0 = join, the counted variant)."""
    if not books:
        return []
    times = np.array([b.ts for b in books])
    lo, hi = anchor - h4b.WINDOW_START_S, anchor - h4b.WINDOW_END_S
    tr = trades.sort_values("ts")
    out = []
    for side in ("yes", "no"):
        busy_until = -np.inf
        hour = np.floor(lo / 3600) * 3600
        while hour < hi:
            start = max(hour, lo)
            hour += 3600
            if start < busy_until:
                continue
            i = np.searchsorted(times, start, side="left")
            if i >= len(books) or books[i].ts >= min(hour, hi):
                continue
            b = books[i]
            best, size = b.best(side)
            spread = b.spread()
            # The order is placed when the book arrives. G3's quote age is the gap
            # since the previous book: how stale the recorded view could be.
            # G1 (costs) and G2 (late execution) are judged on results, by the
            # pass bar, not per order. G4 holds by construction (1 contract at
            # a displayed level); G5 and G6 do not apply to single-market orders.
            age = b.ts - books[i - 1].ts if i > 0 else float("inf")
            order = gates.Order(side=side, price=best or 0.0, size=1, quote_age_s=age, best_bid=best,
                                best_ask=(None if spread is None or best is None else best + spread),
                                size_at_limit=size)
            failed = [n for n, g in (("G3 fresh quote", lambda o: gates.g3_fresh_quote(o, max_quote_age)), ("G4 depth", gates.g4_depth),
                                     ("G5 rules match", gates.g5_rules_match), ("G6 not yet priced", gates.g6_not_yet_priced))
                      if not g(order)]
            if best is None or failed:
                out.append({"side": side, "placed": b.ts, "status": "gated", "reasons": failed or ["no bid"]})
                continue
            price = round(best + improve / 100, 4)
            if spread is not None and improve and price >= best + spread - 1e-9:
                continue  # improving would cross the book
            queue = size if improve == 0 else 0.0
            after = tr[(tr.ts > b.ts) & (tr.ts <= hi)]
            filled_at = None
            for t in after.itertuples():
                kind = sells_into(side, price, t)
                if kind == "through":
                    filled_at = t.ts
                    break
                if kind == "at":
                    queue -= t.count
                    if queue < 0:
                        filled_at = t.ts
                        break
            rec = {"side": side, "placed": b.ts, "price": price, "queue_ahead": size if improve == 0 else 0.0,
                   "mid_at_place": mid_at(books, times, b.ts, side)}
            if filled_at is None:
                rec.update(status="unfilled", end=hi,
                           markout_unfilled=_diff(mid_at(books, times, b.ts + MARK_HORIZON_S, side), rec["mid_at_place"]))
                busy_until = hi
            else:
                rec.update(status="filled", fill_ts=filled_at,
                           markout=_diff(mid_at(books, times, filled_at + MARK_HORIZON_S, side), price))
                busy_until = filled_at
            out.append(rec)
    return out


def _diff(a, b):
    return None if a is None or b is None else a - b


def read_events(paths: list[Path]):
    books, trades, markets = {}, [], {}
    for p in paths:
        opener = gzip.open if p.suffix == ".gz" else open
        with opener(p, "rt") as f:
            for line in f:
                r = json.loads(line)
                k = r.get("event_type")
                if k == "book_snapshot":
                    books.setdefault(r["market_id"], []).append(
                        (r["received_at"], r.get("yes_bid_levels") or [], r.get("no_bid_levels") or []))
                elif k == "public_trade":
                    trades.append({"market_id": r["market_id"], "event_id": r.get("event_id"),
                                   "trade_id": r.get("trade_id"),
                                   "created_time": r.get("created_time") or r.get("source_timestamp"),
                                   "yes_price": float(r.get("yes_price") if r.get("yes_price") is not None else r.get("yes_price_dollars")),
                                   "count": float(r.get("count") if r.get("count") is not None else r.get("count_fp")),
                                   "taker_outcome_side": r.get("taker_outcome_side")})
                elif k == "market_snapshot":
                    markets[r["market_id"]] = r
    return books, pd.DataFrame(trades), markets


def to_books(rows) -> list[Book]:
    ts = to_seconds([r[0] for r in rows])
    out = [Book(float(t), sorted([[float(p), float(s)] for p, s in y]), sorted([[float(p), float(s)] for p, s in n]))
           for t, (_, y, n) in zip(ts, rows, strict=True)]
    return sorted(out, key=lambda b: b.ts)


def score(events_dir: Path, results: Path | None, qual: Path | None, ignore_qualification=False,
          max_quote_age: float = 90.0, improve: int = 0) -> tuple[pd.DataFrame, dict]:
    paths = sorted(events_dir.glob("*.jsonl")) + sorted(events_dir.glob("*.jsonl.gz"))
    assert paths, f"no event files in {events_dir}"
    books, trades, markets = read_events(paths)
    funnel = {"files": len(paths), "markets_with_books": len(books), "trades": len(trades)}
    assert books and len(trades), "no books or no trades"
    trades = trades.drop_duplicates(subset=["market_id", "trade_id"]) if trades.trade_id.notna().all() else trades.drop_duplicates()
    trades["ts"] = to_seconds(trades.created_time)
    qualifies = None
    if qual is not None and qual.exists():
        q = [json.loads(x) for x in open(qual)]
        qualifies = {r["event_ticker"]: r["qualifies"] for r in q}
    rows = []
    for t, rws in books.items():
        m = markets.get(t, {})
        anchor = m.get("anchor_ts") or h4b.anchor_seconds(m)
        ev = m.get("event_id") or t.rsplit("-", 1)[0]
        if not anchor or np.isnan(anchor):
            funnel["markets_no_anchor"] = funnel.get("markets_no_anchor", 0) + 1
            continue
        if not ignore_qualification and (qualifies is None or not qualifies.get(ev, False)):
            funnel["markets_not_qualified"] = funnel.get("markets_not_qualified", 0) + 1
            continue
        for r in simulate_market(to_books(rws), trades[trades.market_id == t], anchor, improve=improve,
                                 max_quote_age=max_quote_age):
            rows.append({"market_id": t, "event_id": ev, "anchor": anchor, **r})
    df = pd.DataFrame(rows)
    funnel["orders"] = len(df)
    if df.empty:
        return df, funnel
    funnel.update(df.status.value_counts().to_dict())
    if results is not None and results.exists():
        res = pd.read_csv(results).drop_duplicates("ticker").set_index("ticker").result
        df["result"] = df.market_id.map(res)
        filled = df.status == "filled"
        df.loc[filled, "settle_net"] = np.where(
            df.loc[filled, "result"].isna(), np.nan,
            (df.loc[filled, "result"] == df.loc[filled, "side"]).astype(float) - df.loc[filled, "price"] - h4b.MAKER_FEE)
    return df, funnel


def summarize(df: pd.DataFrame, funnel: dict) -> dict:
    f = df[df.status == "filled"].rename(columns={"event_id": "event_ticker"})
    out = {"funnel": funnel, "labels": "paper, out of sample, pessimistic queue", "m": 4}
    out["markout"] = clustered(f, "markout")
    out["markout_missing"] = int(f.markout.isna().sum())
    out["settle_net"] = clustered(f, "settle_net") if "settle_net" in f else {"fills": 0}
    u = df[df.status == "unfilled"].rename(columns={"event_id": "event_ticker"})
    out["unfilled_markout"] = clustered(u, "markout_unfilled") if len(u) else {"fills": 0}
    if len(f):
        ev_first = f.groupby("event_ticker").anchor.min()
        cut = ev_first.median()
        half = f.event_ticker.map(lambda e: "first" if ev_first[e] <= cut else "second")
        out["halves_markout_cents"] = {h: round(100 * f[half == h].markout.mean(), 3) for h in ["first", "second"]}
        p = out["markout"].get("p_one_sided", 1.0)
        passes = holm({**PRIOR_P, "H4-03": p})
        out["verdict"] = {
            "markout_positive_holm": out["markout"].get("mean_cents", 0) > 0 and passes["H4-03"],
            "settlement_nonnegative": out["settle_net"].get("mean_cents", -1) >= 0,
            "halves_positive": all(v > 0 for v in out["halves_markout_cents"].values()),
            "min_fills_1000": out["markout"].get("fills", 0) >= 1000,
            "min_events_100": out["markout"].get("events", 0) >= 100,
        }
        out["verdict"]["pass"] = all(out["verdict"].values())
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", type=Path, required=True)
    ap.add_argument("--results", type=Path)
    ap.add_argument("--qualification", type=Path)
    ap.add_argument("--out", type=Path, default=Path("outputs/h4_03"))
    ap.add_argument("--ignore-qualification", action="store_true", help="dry runs only")
    ap.add_argument("--max-quote-age", type=float, default=90.0, help="dry runs only")
    ap.add_argument("--improve", type=int, default=0, help="cents inside the best bid (descriptive)")
    a = ap.parse_args(argv)
    df, funnel = score(a.events, a.results, a.qualification, a.ignore_qualification, a.max_quote_age, a.improve)
    s = summarize(df, funnel)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "summary.json").write_text(json.dumps(s, indent=1, default=str) + "\n")
    print(json.dumps(s, indent=1, default=str))


if __name__ == "__main__":
    main()
