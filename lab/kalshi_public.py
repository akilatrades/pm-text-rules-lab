"""Read-only client for Kalshi's public market data. No keys, no account
endpoints: any path outside the allowlist raises before a request is made.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from lab.timeutil import to_seconds

BASE = os.environ.get("KALSHI_PUBLIC_BASE", "https://external-api.kalshi.com/trade-api/v2")
ALLOWED = ("/series", "/events", "/markets", "/historical/markets", "/historical/trades", "/historical/cutoff")
FORBIDDEN = ("portfolio", "order", "balance", "position", "fills")


def check_path(path: str) -> None:
    low = path.lower()
    if not path.startswith(ALLOWED) or any(w in low for w in FORBIDDEN):
        # "/markets/<t>/orderbook" is the one allowed path containing "order"
        if not (path.startswith("/markets/") and path.endswith("/orderbook")):
            raise PermissionError(f"path not allowed: {path}")


class PageCapError(RuntimeError):
    def __init__(self, msg: str, partial: list):
        super().__init__(msg)
        self.partial = partial


class Client:
    def __init__(self, rate: float = 3.0, timeout: float = 20.0, opener=None):
        if not 0.2 <= rate <= 10:
            raise ValueError("rate must be 0.2-10 requests per second")
        self.rate = rate
        self.gap = 1.0 / rate
        self.timeout = timeout
        self.opener = opener or urllib.request.urlopen
        self._next = 0.0
        self._lock = threading.Lock()
        self.requests = 0
        self.errors = 0
        self.throttled = 0
        self._cutoffs: dict[str, float] = {}
        self._cutoffs_at = -1e18

    def _wait(self):
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next)
            self._next = slot + self.gap
        if slot > now:
            time.sleep(slot - now)

    def get(self, path: str, params: dict | None = None, retries: int = 6):
        """GET with retries. On 429 (too many requests) every request of this client pauses, for
        Kalshi's Retry-After when given, else 1, 2, 4 ... 30 s."""
        check_path(path)
        q = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None})
        url = f"{BASE}{path}" + (f"?{q}" if q else "")
        for attempt in range(retries + 1):
            self._wait()
            self.requests += 1
            wait = min(30, 2**attempt)
            try:
                req = urllib.request.Request(url, headers={"Accept": "application/json"})
                with self.opener(req, timeout=self.timeout) as r:
                    return json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                self.errors += 1
                if e.code == 404:
                    return None
                if e.code not in (429, 500, 502, 503, 504) or attempt == retries:
                    raise
                if e.code == 429:
                    self.throttled += 1
                    try:
                        wait = max(wait, min(60.0, float((e.headers or {}).get("Retry-After"))))
                    except (TypeError, ValueError):
                        pass
                    with self._lock:  # the whole client backs off, not just this request
                        self._next = max(self._next, time.monotonic() + wait)
            except (urllib.error.URLError, TimeoutError):
                self.errors += 1
                if attempt == retries:
                    raise
            time.sleep(wait)
        return None

    def paged(self, path: str, params: dict, key: str, max_pages: int = 200) -> list:
        """All pages; PageCapError (a RuntimeError carrying what was read) past max_pages."""
        out, cursor = [], ""
        for _ in range(max_pages):
            p = dict(params, limit=params.get("limit", 1000))
            if cursor:
                p["cursor"] = cursor
            page = self.get(path, p) or {}
            out.extend(page.get(key) or [])
            cursor = page.get("cursor") or ""
            if not cursor or not page.get(key):
                return out
        raise PageCapError(f"{path}: more than {max_pages} pages", out)

    def cutoffs(self) -> dict[str, float]:
        """Unix seconds before which markets (settled) and trades (created)
        live only in the historical archive. Refreshed hourly; {} if unknown."""
        if time.monotonic() - self._cutoffs_at > 3600:
            self._cutoffs_at = time.monotonic()
            try:
                c = self.get("/historical/cutoff") or {}
                self._cutoffs = {k: float(to_seconds([c[k]])[0]) for k in ("market_settled_ts", "trades_created_ts") if c.get(k)}
            except (urllib.error.URLError, TimeoutError, ValueError):
                self._cutoffs = {}
        return self._cutoffs

    def markets(self, series: str, status: str | None = None, **ts) -> list:
        """/historical/markets takes no close-time filter (it returns the
        series' whole archive), so it is skipped when the window starts after
        the archive cutoff, and otherwise filtered here by close_time."""
        rows = {}
        lo, hi = ts.get("min_close_ts"), ts.get("max_close_ts")
        for path in ("/historical/markets", "/markets"):
            params = {"series_ticker": series, **ts}
            if status and path == "/markets":
                params["status"] = status
            if path == "/historical/markets":
                if status == "open":
                    continue
                cut = self.cutoffs().get("market_settled_ts")
                if lo is not None and cut is not None and lo >= cut:
                    continue
                params = {"series_ticker": series}
            got = [m for m in self.paged(path, params, "markets") if m.get("ticker")]
            if path == "/historical/markets" and (lo is not None or hi is not None) and got:
                close = to_seconds([m.get("close_time") for m in got])
                got = [m for m, c in zip(got, close, strict=True)
                       if not math.isnan(c) and (lo is None or c >= lo) and (hi is None or c <= hi)]
            for m in got:
                rows[m["ticker"]] = m
        return list(rows.values())

    def trades(self, ticker: str, min_ts: int, max_ts: int) -> list:
        rows = {}
        cut = self.cutoffs().get("trades_created_ts")
        paths = ("/markets/trades",) if cut is not None and min_ts >= cut else ("/historical/trades", "/markets/trades")
        for path in paths:
            got = self.paged(path, {"ticker": ticker, "min_ts": int(min_ts), "max_ts": int(max_ts)}, "trades")
            for t in got:
                rows[t.get("trade_id") or (t.get("created_time"), t.get("count_fp"), t.get("yes_price_dollars"))] = t
            if got:
                break
        return list(rows.values())

    def trades_all(self, min_ts: int, max_ts: int, max_pages: int = 100) -> tuple[list, bool]:
        """Every public trade on the exchange between two Unix times (newest first), and whether the
        whole window was read. The exchange prints about 100 trades a second, so a window longer
        than about 15 minutes overflows the page cap: then the oldest trades are missing (False)."""
        try:
            return self.paged("/markets/trades", {"min_ts": int(min_ts), "max_ts": int(max_ts)}, "trades", max_pages), True
        except PageCapError as e:
            return e.partial, False

    def orderbook(self, ticker: str, depth: int = 10) -> dict | None:
        payload = self.get(f"/markets/{urllib.parse.quote(ticker, safe='')}/orderbook", {"depth": depth})
        return parse_orderbook(payload)


def _levels(rows, cents: bool) -> list[list[float]]:
    out = []
    for price, size in rows or []:
        p = float(price) / (100 if cents else 1)
        out.append([round(p, 4), float(size)])
    return sorted(out)  # ascending price: best bid last


def parse_orderbook(payload: dict | None) -> dict | None:
    """Both sides as ascending [[price_dollars, size], ...] bid lists."""
    if not payload:
        return None
    if isinstance(payload.get("orderbook_fp"), dict):
        b = payload["orderbook_fp"]
        return {"yes": _levels(b.get("yes_dollars"), False), "no": _levels(b.get("no_dollars"), False)}
    if isinstance(payload.get("orderbook"), dict):
        b = payload["orderbook"]
        if "yes_dollars" in b or "no_dollars" in b:
            return {"yes": _levels(b.get("yes_dollars"), False), "no": _levels(b.get("no_dollars"), False)}
        return {"yes": _levels(b.get("yes"), True), "no": _levels(b.get("no"), True)}
    return None


def trade_fields(t: dict) -> dict:
    price = t.get("yes_price_dollars")
    if price is None and t.get("yes_price") is not None:
        price = float(t["yes_price"]) / 100
    return {
        "trade_id": t.get("trade_id"),
        "created_time": t.get("created_time"),
        "yes_price": float(price) if price is not None else None,
        "count": float(t.get("count_fp", t.get("count", 0)) or 0),
        "taker_outcome_side": t.get("taker_outcome_side") or t.get("taker_side"),
        "is_block_trade": bool(t.get("is_block_trade", False)),
    }
