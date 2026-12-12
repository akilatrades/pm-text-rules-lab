"""Forward recorder for H4-03 (RESEARCH_LOG.md). Public data only.

    python -m research.h4b_recorder qualify   # refresh window volumes, print qualifying series
    python -m research.h4b_recorder record    # run the recording loop (Ctrl+C stops)
    python -m research.h4b_recorder results   # settled results for recorded markets
    python -m research.h4b_recorder status    # coverage and heartbeat, no outcomes

Writes under recordings/h4b/ (set H4B_DIR to change):
    events/YYYY-MM-DD.jsonl   book_snapshot, public_trade, market_snapshot lines
    event_volumes.csv         settled events: series, event, close_ts, contracts
    qualification.jsonl       every qualification decision
    results.csv               market results after settlement
    heartbeat.json            last cycle time, counts and cadence
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
import urllib.error
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from lab import h4b
from lab.kalshi_public import Client, trade_fields
from lab.timeutil import to_seconds

DIR = Path(os.environ.get("H4B_DIR", "recordings/h4b"))
BOOK_INTERVAL_S = 60
MARKET_REFRESH_S = 600
BOOKS_UNTIL_S = 2 * 3600  # books continue to 2 h before anchor (log, 2026-12-10)
SCHEMA = 1
CAPACITY_SHARE = 0.8  # share of the request budget spent on books
VOLUME_BUDGET_S = 150 * 60  # longest a shift spends on the volume refresh before recording
FIRST_TRADE_WINDOW_S = 120  # first trade poll of a shift looks back this far (the feed is ~100 trades a second)
TRADE_OVERLAP_S = 120  # each poll re-reads this much of the last one; duplicates are dropped
MAX_TRADE_WINDOW_S = 600  # after an outage the feed catches up at most this far back (~60 pages)


def capacity(rate: float) -> int:
    """Markets whose books fit in one BOOK_INTERVAL_S at this request rate,
    leaving room for market refreshes and the trade feed."""
    return max(1, int(rate * BOOK_INTERVAL_S * CAPACITY_SHARE) - 2)


def sample(tickers, cap: int) -> list[str]:
    """Deterministic subset by SHA-256 of the ticker: unrelated to outcomes."""
    return sorted(tickers, key=lambda t: hashlib.sha256(t.encode()).hexdigest())[:cap]


def choose(eligible: dict, current: dict, cap: int) -> dict:
    """At most `cap` markets: those already being recorded stay (lowest SHA-256 first if even they
    exceed the cap), and new ones join in SHA-256 order while there is room. Unrelated to outcomes."""
    if len(eligible) <= cap:
        return eligible
    stay = sample([t for t in eligible if t in current], cap)
    new = [t for t in sample(list(eligible), len(eligible)) if t not in current][: cap - len(stay)]
    return {t: eligible[t] for t in stay + new}


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).isoformat().replace("+00:00", "Z")


class Store:
    def __init__(self, root: Path = DIR):
        self.root = root
        (root / "events").mkdir(parents=True, exist_ok=True)

    def write(self, rec: dict, now: float) -> None:
        rec = {"schema_version": SCHEMA, **rec}
        path = self.root / "events" / f"{iso(now)[:10]}.jsonl"
        with open(path, "a") as f:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")

    def heartbeat(self, info: dict) -> None:
        tmp = self.root / "heartbeat.json.tmp"
        tmp.write_text(json.dumps(info, indent=1))
        tmp.replace(self.root / "heartbeat.json")

    def append_jsonl(self, name: str, rec: dict) -> None:
        with open(self.root / name, "a") as f:
            f.write(json.dumps(rec) + "\n")


# --- qualification ------------------------------------------------------------


def window_volume(client: Client, m: dict) -> float:
    a = h4b.anchor_seconds(m)
    close = float(to_seconds([m["close_time"]])[0])
    lo, hi = a - h4b.WINDOW_START_S, a - h4b.WINDOW_END_S
    total = 0.0
    for t in client.trades(m["ticker"], lo, hi):
        f = trade_fields(t)
        ts = float(to_seconds([f["created_time"]])[0])
        if h4b.in_window(ts, a, close):
            total += f["count"]
    return total


FETCH_ERRORS = (RuntimeError, urllib.error.URLError, TimeoutError)  # HTTPError is a URLError


def volume_status(store: Store) -> dict[str, float]:
    """Series whose volume refresh last finished, and when (Unix seconds)."""
    p = store.root / "volumes_status.json"
    return json.loads(p.read_text()) if p.exists() else {}


def refresh_volumes(client: Client, store: Store, now: float, series=h4b.SERIES,
                    deadline: float = float("inf")) -> pd.DataFrame:
    """Window volume of every settled event closing in the last 29 days.
    Settled events never change, so cached events are not fetched again.
    Progress is saved after every event; a series is marked complete in
    volumes_status.json only when all its events are in."""
    path = store.root / "event_volumes.csv"
    have = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["series", "event_ticker", "close_ts", "contracts", "markets"])
    known = set(have.event_ticker)
    status = volume_status(store)
    lo = int(now - h4b.LOOKBACK_S - 86400)
    rows: list[dict] = []

    def save():
        out = pd.concat([have, pd.DataFrame(rows)], ignore_index=True) if rows else have
        out.to_csv(path, index=False)
        return out

    for s in series:
        if time.time() > deadline:
            print("volume refresh stopped at the deadline; the rest continues next run", flush=True)
            break
        try:
            markets = [m for m in client.markets(s, status="settled", min_close_ts=lo, max_close_ts=int(now))
                       if h4b.is_ladder_market(m) and m.get("result") in ("yes", "no")]
        except FETCH_ERRORS as e:  # too many pages or the API kept failing: the series stays waiting
            print(f"{s}: market list failed ({type(e).__name__}: {e}); series stays waiting", flush=True)
            continue
        by_event: dict[str, list] = {}
        for m in markets:
            by_event.setdefault(m["event_ticker"], []).append(m)
        new, finished = 0, True
        for ev, ms in by_event.items():
            if ev in known:
                continue
            if time.time() > deadline:
                finished = False
                break
            try:
                vol = sum(window_volume(client, m) for m in ms)
            except FETCH_ERRORS as e:
                print(f"{s}: trades failed for {ev} ({type(e).__name__}: {e}); series stays waiting", flush=True)
                finished = False
                break
            close = max(float(to_seconds([m["close_time"]])[0]) for m in ms)
            rows.append({"series": s, "event_ticker": ev, "close_ts": close, "contracts": vol, "markets": len(ms)})
            known.add(ev)
            new += 1
            if new % 25 == 0:
                save()
        save()
        if finished:
            status[s] = now
            tmp = store.root / "volumes_status.json.tmp"
            tmp.write_text(json.dumps(status, indent=1))
            tmp.replace(store.root / "volumes_status.json")
        print(f"{s}: {len(by_event)} settled events in window, {new} new{'' if finished else ', stopped at the deadline'}", flush=True)
    return save()


def qualification(volumes: pd.DataFrame, series: str, as_of: float) -> h4b.Qualification:
    ev = volumes[volumes.series == series]
    return h4b.qualify(series, ev, as_of)


# --- recording -------------------------------------------------------------------


class Recorder:
    def __init__(self, client: Client, store: Store, volumes: pd.DataFrame, rate: float = 3.0,
                 ready: set[str] | None = None):
        """ready: series whose volume refresh has finished. Events of other
        series are neither decided nor recorded until it has (None = all)."""
        self.client, self.store, self.volumes = client, store, volumes
        self.ready = ready
        self.waiting: set[str] = set()
        self.cap = capacity(rate)
        self.eligible = 0
        self.trades_since = None
        self.trade_gaps = 0
        self.markets: dict[str, dict] = {}
        self.last_refresh = 0.0
        self.last_book: dict[str, float] = {}
        self.trade_seen: dict[str, set] = {}
        self.decided: dict[str, bool] = {}
        self.cycle_seconds: list[float] = []

    def refresh_markets(self, now: float) -> None:
        keep = {}
        self.waiting = set()
        for s in h4b.SERIES:
            for m in self.client.markets(s, status="open", min_close_ts=int(now), max_close_ts=int(now + 3 * 86400)):
                if not h4b.is_ladder_market({**m, "volume_fp": 1}):  # open markets may have no volume yet
                    continue
                a = h4b.anchor_seconds(m)
                if not (a - h4b.WINDOW_START_S - MARKET_REFRESH_S <= now <= a - BOOKS_UNTIL_S):
                    continue
                ev = m["event_ticker"]
                if self.ready is not None and s not in self.ready:
                    self.waiting.add(s)
                    continue
                if ev not in self.decided:
                    q = qualification(self.volumes, s, a - h4b.WINDOW_START_S)
                    self.decided[ev] = q.qualifies
                    self.store.append_jsonl("qualification.jsonl", {
                        "event_ticker": ev, "series": s, "as_of": q.as_of, "prior_events": q.prior_events,
                        "median_contracts": q.median_contracts, "qualifies": q.qualifies, "decided_at": now})
                if self.decided[ev]:
                    keep[m["ticker"]] = m
        self.eligible = len(keep)
        keep = choose(keep, self.markets, self.cap)
        for t, m in keep.items():
            if t not in self.markets:
                self.store.write({"event_type": "market_snapshot", "market_id": t, "event_id": m["event_ticker"],
                                  "series": m.get("series_ticker") or t.split("-")[0],
                                  "anchor_ts": h4b.anchor_seconds(m), "close_time": m.get("close_time"),
                                  "occurrence_datetime": m.get("occurrence_datetime"),
                                  "expected_expiration_time": m.get("expected_expiration_time"),
                                  "title": m.get("title"), "yes_sub_title": m.get("yes_sub_title"),
                                  "rules_primary": m.get("rules_primary"), "rules_secondary": m.get("rules_secondary"),
                                  "received_at": iso(now)}, now)
        self.markets = keep
        self.last_refresh = now

    def poll_market(self, t: str, m: dict, now: float) -> None:
        a = h4b.anchor_seconds(m)
        if now > a - BOOKS_UNTIL_S:
            return
        started = time.time()
        book = self.client.orderbook(t)
        received = time.time()
        if book is not None:
            self.store.write({"event_type": "book_snapshot", "market_id": t, "event_id": m["event_ticker"],
                              "yes_bid_levels": book["yes"], "no_bid_levels": book["no"],
                              "request_started_at": iso(started), "received_at": iso(received)}, received)
            self.last_book[t] = received

    def poll_trades(self, now: float) -> None:
        """One exchange-wide trade feed per cycle, kept for tracked markets. A failed poll keeps its
        window and the next cycle reads it again, so a brief failure loses nothing. Only time that is
        really dropped becomes a trade_feed_gap record (from, to): the part of an outage older than
        MAX_TRADE_WINDOW_S, or the oldest part of a window that overflowed the page cap. A failure
        never stops the book polling."""
        lo = self.trades_since if self.trades_since is not None else now - FIRST_TRADE_WINDOW_S
        if lo < now - MAX_TRADE_WINDOW_S:
            self._gap(lo, now - MAX_TRADE_WINDOW_S, 0, "outage", now)
            lo = now - MAX_TRADE_WINDOW_S
            self.trades_since = lo
        try:
            got, complete = self.client.trades_all(int(lo) - 1, int(now) + 1)
        except FETCH_ERRORS as e:
            print(f"[warn] trade feed failed (window kept for the next cycle): {type(e).__name__}: {e}", flush=True)
            self.trades_since = lo
            return
        if not complete:
            ts = to_seconds([x.get("created_time") for x in got]) if got else []
            self._gap(lo, float(min(ts)) if len(ts) else now, len(got), "page cap", now)
        for raw in got:
            t = raw.get("ticker")
            m = self.markets.get(t)
            if m is None:
                continue
            f = trade_fields(raw)
            seen = self.trade_seen.setdefault(t, set())
            key = f["trade_id"] or json.dumps(f, sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            self.store.write({"event_type": "public_trade", "market_id": t, "event_id": m["event_ticker"],
                              **f, "received_at": iso(time.time())}, now)
        self.trades_since = now - TRADE_OVERLAP_S

    def _gap(self, lo: float, hi: float, read: int, reason: str, now: float) -> None:
        self.trade_gaps += 1
        self.store.write({"event_type": "trade_feed_gap", "from": iso(lo), "to": iso(hi), "trades_read": read,
                          "reason": reason, "received_at": iso(time.time())}, now)

    def cycle(self, now: float) -> None:
        if now - self.last_refresh >= MARKET_REFRESH_S:
            self.refresh_markets(now)
        start = time.time()
        self.poll_trades(time.time())
        for t, m in list(self.markets.items()):
            if time.time() - self.last_book.get(t, 0) >= BOOK_INTERVAL_S:
                self.poll_market(t, m, time.time())
        took = time.time() - start
        self.cycle_seconds = (self.cycle_seconds + [took])[-60:]
        self.store.heartbeat({"time": iso(time.time()), "markets": len(self.markets),
                              "eligible_markets": self.eligible, "capacity": self.cap,
                              "series_waiting_for_volumes": sorted(self.waiting),
                              "requests": self.client.requests, "errors": self.client.errors,
                              "trade_feed_gaps": self.trade_gaps, "throttled": getattr(self.client, "throttled", 0),
                              "median_cycle_s": sorted(self.cycle_seconds)[len(self.cycle_seconds) // 2]})


def cmd_qualify(client, store):
    now = time.time()
    vol = refresh_volumes(client, store, now)
    for s in h4b.SERIES:
        q = qualification(vol, s, now)
        print(f"{s:20s} prior events {q.prior_events:4d}  median {q.median_contracts}  qualifies {q.qualifies}")


def cmd_record(client, store, minutes: float | None = None):
    start = time.time()
    stop_at = start + 60 * minutes if minutes else float("inf")
    vol = refresh_volumes(client, store, start, deadline=min(stop_at - 600, start + VOLUME_BUDGET_S))
    rec = Recorder(client, store, vol, rate=client.rate, ready=set(volume_status(store)))
    print(f"recording; series waiting for volumes: {len(h4b.SERIES) - len(rec.ready)}", flush=True)
    last_volume_refresh = time.time()
    while time.time() < stop_at:
        now = time.time()
        if now - last_volume_refresh > 86400:
            rec.volumes = refresh_volumes(client, store, now, deadline=now + VOLUME_BUDGET_S)
            rec.ready = set(volume_status(store))
            last_volume_refresh = now
        try:
            rec.cycle(now)
        except Exception as e:  # keep recording; the heartbeat shows errors
            print(f"[warn] cycle failed: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        time.sleep(5)


def cmd_results(client, store):
    seen = {}
    for p in sorted((store.root / "events").glob("*.jsonl")):
        for line in open(p):
            r = json.loads(line)
            if r["event_type"] == "market_snapshot":
                seen[r["market_id"]] = r["series"]
    path = store.root / "results.csv"
    done = set(pd.read_csv(path).ticker) if path.exists() else set()
    new = []
    for s in sorted(set(seen.values())):
        for m in client.markets(s, status="settled", min_close_ts=int(time.time() - 60 * 86400)):
            if m["ticker"] in seen and m["ticker"] not in done and m.get("result") in ("yes", "no"):
                new.append({"ticker": m["ticker"], "result": m["result"], "close_time": m.get("close_time")})
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ticker", "result", "close_time"])
        if not done:
            w.writeheader()
        w.writerows(new)
    print(f"{len(new)} new results; {len(seen) - len(done) - len(new)} recorded markets not settled yet")


def cmd_status(store):
    hb = store.root / "heartbeat.json"
    print(hb.read_text() if hb.exists() else "no heartbeat")
    for p in sorted((store.root / "events").glob("*.jsonl")):
        counts: dict[str, int] = {}
        for line in open(p):
            k = json.loads(line)["event_type"]
            counts[k] = counts.get(k, 0) + 1
        print(p.name, counts)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["qualify", "record", "results", "status"])
    ap.add_argument("--rate", type=float, default=float(os.environ.get("KALSHI_RATE", "3")))
    ap.add_argument("--minutes", type=float, help="record: stop after this many minutes")
    a = ap.parse_args(argv)
    store = Store()
    if a.command == "status":
        return cmd_status(store)
    client = Client(rate=a.rate)
    if a.command == "record":
        return cmd_record(client, store, a.minutes)
    {"qualify": cmd_qualify, "results": cmd_results}[a.command](client, store)


if __name__ == "__main__":
    main()
