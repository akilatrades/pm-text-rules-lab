"""H2-01: how fast do NBA prop prices react to the official injury report?
Descriptive; decides H2's gate. See RESEARCH_LOG.md.

    python -m research.h2_01_injury_latency --reports DIR_WITH_nba_injury_reports_*.jsonl.gz
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
from pathlib import Path

import numpy as np
import pandas as pd

from lab.manifest import verified_path
from lab.timeutil import to_seconds

DATASET, PREFIX = "kalshi_nba_2025_26", "data/public/nba_2025_26/"
SERIES = ("KXNBAPTS", "KXNBAREB", "KXNBAAST", "KXNBA3PT")
STATUSES = ("Available", "Probable", "Questionable", "Doubtful", "Out")
RANK = {s: i for i, s in enumerate(STATUSES)}
NAME = r"[A-Z][A-Za-z'.\-]*(?: [A-Za-z'.\-]+)*"
ROW = re.compile(r"(?<!\S)(" + NAME + ", " + NAME + r")\s{2,}(" + "|".join(STATUSES) + r")(?=\s{2,}|\s*$)")
STATUS_COL = re.compile(r"\s{2,}(" + "|".join(STATUSES) + r")(?=\s{2,}|\s*$)")
GAME = re.compile(r"(\d{2}/\d{2}/\d{4})\s+\d{2}:\d{2} \(ET\)\s+([A-Z]{2,4}@[A-Z]{2,4})")
MATCHUP = re.compile(r"^\s{0,40}(\d{2}:\d{2} \(ET\)\s+)?([A-Z]{2,4}@[A-Z]{2,4})\b")
OUT = Path(__file__).resolve().parents[1] / "outputs" / "h2_01"


def norm(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", name.lower())).strip()


def player_key(last_first: str) -> str:
    last, first = last_first.split(", ", 1)
    return norm(f"{first} {last}")


def parse_report(text: str) -> list[dict]:
    rows, date, matchup = [], None, None
    for line in text.splitlines():
        g = GAME.search(line)
        if g:
            date = pd.Timestamp(g.group(1)).strftime("%Y-%m-%d")
            matchup = g.group(2)
        else:
            mm = MATCHUP.match(line)
            if mm and "@" in mm.group(2):
                matchup = mm.group(2)
        for r in ROW.finditer(line):
            if date and matchup:
                rows.append({"game_date": date, "matchup": matchup, "player_key": player_key(r.group(1).strip()),
                             "status": r.group(2)})
    return rows


def status_lines(text: str) -> int:
    """Status words standing alone in a column: an independent count to check
    the parser against (it does not look at names)."""
    return sum(1 for line in text.splitlines() for _ in STATUS_COL.finditer(line))


def load_reports(d: Path):
    reps = []
    for p in sorted(d.glob("nba_injury_reports_*.jsonl.gz")):
        for line in gzip.open(p, "rt"):
            r = json.loads(line)
            reps.append(r)
    reps.sort(key=lambda r: r["slot_et"])
    return reps


def load_prices():
    ms, ts = [], []
    for s in SERIES:
        m = pd.read_parquet(verified_path(DATASET, f"{PREFIX}markets_{s}.parquet"))
        t = pd.read_parquet(verified_path(DATASET, f"{PREFIX}trades_{s}.parquet"))
        ms.append(m[["ticker", "player_key", "game_date"]])
        ts.append(t)
    m = pd.concat(ms).drop_duplicates("ticker")
    m["pkey"] = m.player_key.map(norm)
    m["game_date"] = pd.to_datetime(m.game_date.astype(str)).dt.strftime("%Y-%m-%d")
    t = pd.concat(ts)
    t = t[~t.is_block_trade.astype(bool)]
    t["ts"] = to_seconds(t.created_time)
    return m, t


def path_metrics(tr: pd.DataFrame, u: float) -> dict | None:
    """Minute-bin VWAP path from -30 to +60 minutes around upload time u."""
    w = tr[(tr.ts >= u - 1800) & (tr.ts <= u + 3600)]
    if not ((w.ts < u).any() and (w.ts > u).any()):
        return None
    k = np.floor((w.ts - u) / 60).astype(int)
    v = (w.yes_price * w["count"]).groupby(k).sum() / w["count"].groupby(k).sum()
    path = v.reindex(range(-30, 60)).ffill()
    if path.isna().all():
        return None
    path = path.bfill()  # bins before the first trade take its price
    p_start, p0, p_end = path.loc[-30], path.loc[-1], path.loc[59]
    total = p_end - p_start
    post = p_end - p0
    out = {"p_start": p_start, "p_upload": p0, "p_end": p_end, "total_move": total, "post_move": post,
           "trades": int(len(w))}
    out["pre_share"] = (p0 - p_start) / total if abs(total) >= 0.02 else np.nan
    if abs(post) >= 0.01:
        reached = (path.loc[0:59] - p0) * np.sign(post) >= 0.8 * abs(post)
        out["latency_min"] = int(reached.idxmax()) + 1 if reached.any() else np.nan
    else:
        out["latency_min"] = np.nan
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", type=Path, required=True)
    a = ap.parse_args(argv)
    reps = load_reports(a.reports)
    res = {"labels": "descriptive; captured 2025-26 prices (discovery data)", "m": 5,
           "reports": len(reps), "first_slot": reps[0]["slot_et"], "last_slot": reps[-1]["slot_et"]}
    # parser cross-check on 50 random reports: parsed rows vs status lines
    rnd = random.Random(20261210)
    sample = rnd.sample(reps, 50)
    chk = [(len(parse_report(r["text"])), status_lines(r["text"])) for r in sample]
    res["parser_check_50"] = {"reports_equal": sum(a == b for a, b in chk), "rows_parsed": sum(a for a, _ in chk),
                              "status_lines": sum(b for _, b in chk)}
    # upload delay against the slot time
    rows, delays = [], []
    for r in reps:
        u = to_seconds([r["last_modified_utc"]])[0] if r.get("last_modified_utc") else np.nan
        slot = pd.Timestamp(r["slot_et"]).tz_localize("America/New_York").tz_convert("UTC").timestamp()
        delays.append(u - slot)
        for x in parse_report(r["text"]):
            rows.append({**x, "slot_et": r["slot_et"], "upload": u})
    d = np.array(delays)
    res["upload_minus_slot_s"] = {k: float(np.nanpercentile(d, q)) for k, q in (("p05", 5), ("median", 50), ("p95", 95))}
    st = pd.DataFrame(rows)
    assert len(st) > 0
    res["parsed_rows"] = len(st)
    # consecutive reports, game day only, player listed in both
    order = {s: i for i, s in enumerate(sorted({r["slot_et"] for r in reps}))}
    st["i"] = st.slot_et.map(order)
    st = st[st.slot_et.str[:10] == st.game_date].drop_duplicates(["i", "game_date", "player_key"])
    st = st.sort_values(["game_date", "player_key", "i"])
    prev = st.groupby(["game_date", "player_key"]).shift(1)
    ch = st[(prev.i == st.i - 1) & (prev.status != st.status)].copy()
    ch["from_status"] = prev.loc[ch.index, "status"]
    ch["direction"] = np.where(ch.status.map(RANK) > ch["from_status"].map(RANK), "worse", "better")
    res["status_changes_game_day"] = len(ch)
    m, t = load_prices()
    ev = []
    t_by = {k: g for k, g in t.groupby("ticker")}
    for c in ch.itertuples():
        tickers = m[(m.pkey == c.player_key) & (m.game_date == c.game_date)].ticker
        best = None
        for tk in tickers:
            g = t_by.get(tk)
            if g is None:
                continue
            pm = path_metrics(g, c.upload)
            if pm and (best is None or pm["trades"] > best["trades"]):
                best = {**pm, "ticker": tk}
        if best:
            ev.append({"game_date": c.game_date, "player_key": c.player_key, "from": c.from_status,
                       "to": c.status, "direction": c.direction, "upload": c.upload, **best})
    e = pd.DataFrame(ev)
    res["events_with_prices"] = len(e)
    res["events_with_player_markets"] = int(ch.apply(lambda c: ((m.pkey == c.player_key) & (m.game_date == c.game_date)).any(), axis=1).sum())
    assert len(e) > 0, "no status change has prices around it"

    def summary(x: pd.DataFrame) -> dict:
        q = lambda s: {k: (round(float(np.nanpercentile(s, p)), 3) if s.notna().any() else None) for k, p in (("q25", 25), ("median", 50), ("q75", 75))}
        return {"events": len(x), "with_total_move_2c": int(x.pre_share.notna().sum()),
                "with_post_move_1c": int(x.latency_min.notna().sum()),
                "pre_share": q(x.pre_share), "latency_min": q(x.latency_min),
                "abs_total_move_cents": q(100 * x.total_move.abs())}

    res["all"] = summary(e)
    for k, g in e.groupby("direction"):
        res[k] = summary(g)
    res["by_transition"] = {f"{a} -> {b}": int(n) for (a, b), n in e.groupby(["from", "to"]).size().sort_values(ascending=False).head(10).items()}
    med_lat, med_pre = res["all"]["latency_min"]["median"], res["all"]["pre_share"]["median"]
    res["decision"] = {"median_latency_min": med_lat, "median_pre_share": med_pre,
                       "no_window": (med_lat is not None and med_lat <= 2) or (med_pre is not None and med_pre > 0.5)}
    OUT.mkdir(parents=True, exist_ok=True)
    e.to_csv(OUT / "events.csv", index=False)
    (OUT / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
