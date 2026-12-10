"""Fetch public data for H1-01, H1-02 and H2-01 (RESEARCH_LOG.md, 10 Dec 2026).
Runs in GitHub Actions; read-only; no keys.

    python -m research.fetch_public kalshi-series OUT
    python -m research.fetch_public kalshi-events OUT
    python -m research.fetch_public kalshi-crypto-results OUT --start 2026-11-28 --end 2026-12-10
    python -m research.fetch_public pmus-catalog OUT
    python -m research.fetch_public nba-injury OUT --start 2025-10-21 --end 2026-06-20

Every output is gzipped JSON lines with the fetch time on each record.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

from lab.kalshi_public import Client
from lab.timeutil import to_seconds

CRYPTO_15M = ("KXBTC15M", "KXETH15M", "KXSOL15M", "KXXRP15M")
NBA_URL = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_{d}_{hh}_{mm}{ap}.pdf"


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class Out:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = gzip.open(path, "wt")
        self.n = 0

    def write(self, rec: dict):
        self.f.write(json.dumps({"fetched_at": now_iso(), **rec}, separators=(",", ":")) + "\n")
        self.n += 1

    def close(self):
        self.f.close()
        return self.n


def kalshi_series(out: Path, c: Client):
    o = Out(out / "kalshi_series.jsonl.gz")
    for s in c.paged("/series", {}, "series"):
        o.write({"series": s})
    print("series:", o.close())


def kalshi_events(out: Path, c: Client):
    o = Out(out / "kalshi_open_events.jsonl.gz")
    for e in c.paged("/events", {"status": "open", "with_nested_markets": "true", "limit": 200}, "events", max_pages=2000):
        o.write({"event": e})
    print("open events:", o.close())


def kalshi_crypto_results(out: Path, c: Client, start: str, end: str):
    lo, hi = (int(x) for x in to_seconds([f"{start}T00:00:00Z", f"{end}T00:00:00Z"]))
    o = Out(out / "kalshi_crypto15m_settled.jsonl.gz")
    for s in CRYPTO_15M:
        ms = c.markets(s, status="settled", min_close_ts=lo, max_close_ts=hi)
        for m in ms:
            o.write({"series": s, "market": m})
        print(s, len(ms))
    print("crypto markets:", o.close())


def pmus_catalog(out: Path):
    from polymarket_us import PolymarketUS  # public client: no keys, cannot trade

    client = PolymarketUS()
    for kind, call in (("events", client.events.list), ("markets", client.markets.list)):
        o = Out(out / f"pmus_{kind}.jsonl.gz")
        for offset in range(0, 200_000, 100):
            reply = call({"active": True, "closed": False, "limit": 100, "offset": offset})
            batch = reply.get(kind) if isinstance(reply, dict) else None
            if not isinstance(batch, list):
                raise ValueError(f"unexpected {kind} response")
            for x in batch:
                o.write({kind[:-1]: x})
            if len(batch) < 100:
                break
            time.sleep(0.2)
        print(f"pmus {kind}:", o.close())


def _slot_urls(d: date):
    for minute in range(0, 24 * 60, 15):
        h, mm = divmod(minute, 60)
        ap = "AM" if h < 12 else "PM"
        hh = h % 12 or 12
        yield f"{d.isoformat()}T{h:02d}:{mm:02d}", NBA_URL.format(d=d.isoformat(), hh=f"{hh:02d}", mm=f"{mm:02d}", ap=ap)


def _get(url: str, method: str):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": "pm-text-rules-lab research (public data)"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, dict(r.headers), (r.read() if method == "GET" else b"")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return e.code, dict(e.headers or {}), b""
            time.sleep(2**attempt)
        except (urllib.error.URLError, TimeoutError):
            time.sleep(2**attempt)
    return None, {}, b""


def _one_report(slot_url):
    slot, url = slot_url
    status, headers, body = _get(url, "GET")
    if status != 200 or not body.startswith(b"%PDF"):
        return {"slot_et": slot, "url": url, "status": status}
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(body)
        f.flush()
        text = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, text=True).stdout
    lm = headers.get("Last-Modified")
    return {"slot_et": slot, "url": url, "status": 200, "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(), "last_modified": lm,
            "last_modified_utc": parsedate_to_datetime(lm).astimezone(UTC).isoformat() if lm else None,
            "etag": headers.get("ETag"), "text": text}


def nba_injury(out: Path, start: str, end: str, workers: int = 8):
    d0, d1 = date.fromisoformat(start), date.fromisoformat(end)
    o = Out(out / f"nba_injury_reports_{start}_{end}.jsonl.gz")
    found = missing = 0
    d = d0
    while d <= d1:
        with ThreadPoolExecutor(workers) as ex:
            for rec in ex.map(_one_report, list(_slot_urls(d))):
                if rec.get("status") == 200:
                    o.write(rec)
                    found += 1
                else:
                    missing += 1
        print(d, "found so far", found, flush=True)
        d += timedelta(days=1)
    o.close()
    (out / f"nba_injury_scan_{start}_{end}.json").write_text(
        json.dumps({"start": start, "end": end, "slots": found + missing, "found": found, "fetched_at": now_iso()}))
    print("reports:", found, "of", found + missing, "slots")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["kalshi-series", "kalshi-events", "kalshi-crypto-results", "pmus-catalog", "nba-injury"])
    ap.add_argument("out", type=Path)
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--rate", type=float, default=5.0)
    a = ap.parse_args(argv)
    c = Client(rate=a.rate)
    if a.what == "kalshi-series":
        kalshi_series(a.out, c)
    elif a.what == "kalshi-events":
        kalshi_events(a.out, c)
    elif a.what == "kalshi-crypto-results":
        kalshi_crypto_results(a.out, c, a.start, a.end)
    elif a.what == "pmus-catalog":
        pmus_catalog(a.out)
    else:
        nba_injury(a.out, a.start, a.end)


if __name__ == "__main__":
    main()
