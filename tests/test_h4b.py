import json
import urllib.error
import urllib.parse

import pandas as pd
import pytest

from lab import h4b, kalshi_public
from research import h4_03_score as sc
from research import h4b_recorder as rec

A = 1_800_000_000.0  # anchor (Unix seconds)


def test_qualify_uses_prior_28_days_and_min_events():
    ev = pd.DataFrame({"close_ts": [A - 86400 * d for d in (1, 2, 3, 4, 40)],
                       "contracts": [100, 200, 300, 400, 10]})
    q = h4b.qualify("KXNHLPTS", ev, A)
    assert q.prior_events == 4 and not q.qualifies  # the 40-day-old event is out
    ev.loc[4, "close_ts"] = A - 86400 * 5
    q = h4b.qualify("KXNHLPTS", ev, A)
    assert q.prior_events == 5 and q.median_contracts == 200 and q.qualifies
    assert not h4b.qualify("KXNBAPTS", ev, A).qualifies  # not in the frozen universe
    ev["contracts"] = 2912
    assert not h4b.qualify("KXNHLPTS", ev, A).qualifies
    ev["contracts"] = 2911.5
    assert h4b.qualify("KXNHLPTS", ev, A).qualifies


def test_ladder_and_window():
    assert h4b.is_ladder_market({"ticker": "KXNHLPTS-26DEC10BOSNYR-BOSDPASTRNAK88-2", "volume_fp": "5"})
    assert not h4b.is_ladder_market({"ticker": "KXNHLPTS-26DEC10BOSNYR-BOSDPASTRNAK88-2", "volume_fp": "0"})
    assert not h4b.is_ladder_market({"ticker": "KXNHLGAME-26DEC10BOSNYR-BOS", "volume_fp": "5"})
    assert h4b.in_window(A - 5 * 3600, A, A)
    assert not h4b.in_window(A - 2 * 3600, A, A)
    assert not h4b.in_window(A - 15 * 3600, A, A)
    m = {"occurrence_datetime": None, "expected_expiration_time": "2027-01-15T08:00:00Z", "close_time": "x"}
    from lab.timeutil import to_seconds

    assert h4b.anchor_seconds(m) == pytest.approx(to_seconds(["2027-01-15T08:00:00Z"])[0])


def test_client_refuses_account_paths():
    for p in ("/portfolio/balance", "/portfolio/orders", "/markets/X/orders", "/fills"):
        with pytest.raises(PermissionError):
            kalshi_public.check_path(p)
    kalshi_public.check_path("/markets/KXNHLPTS-1/orderbook")
    kalshi_public.check_path("/markets/trades")


def test_orderbook_shapes():
    fp = {"orderbook_fp": {"yes_dollars": [["0.40", "5"], ["0.38", "2"]], "no_dollars": [["0.55", "1"]]}}
    assert kalshi_public.parse_orderbook(fp) == {"yes": [[0.38, 2.0], [0.40, 5.0]], "no": [[0.55, 1.0]]}
    legacy = {"orderbook": {"yes": [[40, 5]], "no": None}}
    assert kalshi_public.parse_orderbook(legacy) == {"yes": [[0.40, 5.0]], "no": []}
    assert kalshi_public.parse_orderbook({}) is None


def test_client_backs_off_on_429_then_reads():
    calls = []

    class Resp:
        def __init__(self, body):
            self.body = body

        def read(self):
            return json.dumps(self.body).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "slow", {}, None)
        return Resp({"markets": [{"ticker": "T"}], "cursor": ""})

    c = kalshi_public.Client(rate=10, opener=opener)
    c_sleep = kalshi_public.time.sleep
    kalshi_public.time.sleep = lambda s: None
    try:
        assert c.paged("/markets", {"series_ticker": "S"}, "markets") == [{"ticker": "T"}]
    finally:
        kalshi_public.time.sleep = c_sleep
    assert len(calls) == 2 and c.errors == 1


def fake_api(routes):
    """opener answering by URL path; routes: path -> body or callable(query) -> body."""
    calls = []

    class Resp:
        def __init__(self, body):
            self.body = body

        def read(self):
            return json.dumps(self.body).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout):
        u = urllib.parse.urlparse(req.full_url)
        path = u.path.split("/trade-api/v2", 1)[1]
        calls.append(path)
        body = routes.get(path)
        if body is None:
            raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)
        return Resp(body(urllib.parse.parse_qs(u.query)) if callable(body) else body)

    return opener, calls


def iso_s(ts):
    return pd.Timestamp(ts, unit="s", tz="UTC").isoformat().replace("+00:00", "Z")


def test_historical_markets_skipped_after_cutoff_else_filtered_by_close_time():
    now = A
    old = {"ticker": "S-OLD-1", "close_time": iso_s(now - 400 * 86400)}
    recent = {"ticker": "S-NEW-1", "close_time": iso_s(now - 40 * 86400)}
    live = {"ticker": "S-LIVE-1", "close_time": iso_s(now - 2 * 86400)}
    hist = {"markets": [old, recent], "cursor": ""}
    opener, calls = fake_api({"/historical/cutoff": {"market_settled_ts": iso_s(now - 60 * 86400), "trades_created_ts": iso_s(now - 60 * 86400)},
                              "/historical/markets": hist, "/markets": {"markets": [live], "cursor": ""}})
    c = kalshi_public.Client(rate=10, opener=opener)
    got = c.markets("S", status="settled", min_close_ts=int(now - 29 * 86400), max_close_ts=int(now))
    assert [m["ticker"] for m in got] == ["S-LIVE-1"] and "/historical/markets" not in calls
    got = c.markets("S", status="settled", min_close_ts=int(now - 90 * 86400), max_close_ts=int(now))
    assert sorted(m["ticker"] for m in got) == ["S-LIVE-1", "S-NEW-1"]  # the 400-day-old market is dropped
    # no cutoff available: the archive is read and still filtered by close time
    opener, calls = fake_api({"/historical/markets": hist, "/markets": {"markets": [live], "cursor": ""}})
    c = kalshi_public.Client(rate=10, opener=opener)
    got = c.markets("S", status="settled", min_close_ts=int(now - 29 * 86400), max_close_ts=int(now))
    assert [m["ticker"] for m in got] == ["S-LIVE-1"] and "/historical/markets" in calls


class VolumeClient:
    requests = errors = 0
    rate = 3.0

    def __init__(self, now):
        self.now = now

    def markets(self, series, status=None, **ts):
        if series != "KXNHLPTS":
            return []
        c = iso_s(self.now - 86400)
        return [{"ticker": f"KXNHLPTS-E{i}-P-1", "event_ticker": f"KXNHLPTS-E{i}", "occurrence_datetime": c,
                 "close_time": c, "volume_fp": "3", "result": "yes"} for i in range(3)]

    def trades(self, ticker, lo, hi):
        return [{"trade_id": "t", "created_time": iso_s(lo + 60), "yes_price_dollars": "0.4", "count_fp": "2"}]


def test_volume_refresh_marks_series_complete_and_recorder_waits_for_the_rest(tmp_path):
    store = rec.Store(tmp_path)
    vol = rec.refresh_volumes(VolumeClient(A), store, A, series=("KXNHLPTS", "KXNHLGOAL"))
    assert len(vol) == 3 and set(vol.contracts) == {2.0}
    assert set(rec.volume_status(store)) == {"KXNHLPTS", "KXNHLGOAL"}
    # a refresh stopped at its deadline marks nothing complete
    store2 = rec.Store(tmp_path / "b")
    rec.refresh_volumes(VolumeClient(A), store2, A, series=("KXNHLPTS",), deadline=0)
    assert rec.volume_status(store2) == {}
    # the API failing after its retries leaves the series waiting instead of ending the shift
    class Failing(VolumeClient):
        def trades(self, ticker, lo, hi):
            raise urllib.error.HTTPError("u", 429, "slow", {}, None)

    store3 = rec.Store(tmp_path / "c")
    rec.refresh_volumes(Failing(A), store3, A, series=("KXNHLPTS", "KXNHLGOAL"))
    assert set(rec.volume_status(store3)) == {"KXNHLGOAL"}
    r = rec.Recorder(FakeClient(A), store2, vol, ready=set())
    r.refresh_markets(A)
    assert r.markets == {} and r.waiting == {"KXNHLPTS"} and not (store2.root / "qualification.jsonl").exists()


# --- queue model -------------------------------------------------------------------


def books_every_minute(t0, t1, yes, no):
    return [sc.Book(t, yes, no) for t in range(int(t0), int(t1), 60)]


def trade(ts, yes_price, count, taker):
    return {"ts": ts, "yes_price": yes_price, "count": count, "taker_outcome_side": taker}


def run(trades, yes=None, no=None, improve=0):
    lo, hi = A - h4b.WINDOW_START_S, A - 2 * 3600
    b = books_every_minute(lo - 300, hi, yes or [[0.40, 10.0]], no or [[0.55, 4.0]])
    return sc.simulate_market(b, pd.DataFrame(trades, columns=["ts", "yes_price", "count", "taker_outcome_side"]),
                              A, improve=improve)


def test_join_waits_for_the_queue_ahead():
    lo = A - h4b.WINDOW_START_S
    # YES bid 0.40 x 10 ahead. Takers selling YES at 0.40 (taker buys NO): 6, then 5.
    out = run([trade(lo + 100, 0.40, 6, "no"), trade(lo + 200, 0.40, 5, "no")])
    yes = [o for o in out if o["side"] == "yes"]
    assert yes[0]["status"] == "filled" and yes[0]["fill_ts"] == lo + 200
    assert yes[0]["markout"] == pytest.approx((0.40 + 0.45) / 2 - 0.40)


def test_trade_through_fills_at_once_and_wrong_side_does_not():
    lo = A - h4b.WINDOW_START_S
    out = run([trade(lo + 100, 0.45, 50, "yes"), trade(lo + 150, 0.39, 1, "no")])
    yes = [o for o in out if o["side"] == "yes"]
    assert yes[0]["fill_ts"] == lo + 150  # the YES buy at 0.45 does not fill a YES bid


def test_no_side_fills_from_yes_buyers():
    lo = A - h4b.WINDOW_START_S
    # NO bid 0.55 x 4: a taker buying YES at 0.45 sells NO at 0.55.
    out = run([trade(lo + 100, 0.45, 5, "yes")])
    no = [o for o in out if o["side"] == "no"]
    assert no[0]["status"] == "filled" and no[0]["price"] == 0.55


def test_unfilled_order_rests_until_window_end_and_wide_books_are_gated():
    out = run([])
    assert {o["status"] for o in out} == {"unfilled"} and len(out) == 2
    out = run([], yes=[[0.20, 1.0]], no=[[0.60, 1.0]])  # spread 20c
    assert out and all(o["status"] == "gated" for o in out)


def test_refill_starts_next_hour_after_a_fill():
    lo = A - h4b.WINDOW_START_S
    out = run([trade(lo + 100, 0.39, 1, "no")])
    yes = [o for o in out if o["side"] == "yes"]
    assert yes[0]["status"] == "filled" and len(yes) == 2 and yes[1]["status"] == "unfilled"
    assert yes[1]["placed"] == lo + 3600  # next hourly slot


# --- recorder -------------------------------------------------------------------------


class FakeClient:
    requests = errors = 0

    def __init__(self, now):
        self.now = now

    def markets(self, series, status=None, **ts):
        if series != "KXNHLPTS":
            return []
        occ = pd.Timestamp(self.now + 5 * 3600, unit="s", tz="UTC").isoformat().replace("+00:00", "Z")
        return [{"ticker": "KXNHLPTS-E1-P-1", "event_ticker": "KXNHLPTS-E1", "occurrence_datetime": occ,
                 "close_time": occ, "volume_fp": "3", "series_ticker": "KXNHLPTS"}]

    def orderbook(self, t):
        return {"yes": [[0.40, 3.0]], "no": [[0.55, 2.0]]}

    def trades_all(self, lo, hi):
        one = {"trade_id": "a", "ticker": "KXNHLPTS-E1-P-1", "created_time": "2027-01-15T00:00:00Z",
               "yes_price_dollars": "0.40", "count_fp": "1", "taker_outcome_side": "no"}
        other = dict(one, trade_id="b", ticker="KXNBAPTS-X-Y-1")
        self.windows = getattr(self, "windows", []) + [(lo, hi)]
        return [one, one, other], True


class BrokenFeedClient(FakeClient):
    def trades_all(self, lo, hi):
        raise RuntimeError("/markets/trades: more than 100 pages")


def test_trade_feed_failure_keeps_its_window_and_books_still_poll(tmp_path):
    now = A
    vol = pd.DataFrame({"series": ["KXNHLPTS"] * 5, "event_ticker": list("abcde"),
                        "close_ts": [now - 86400 * d for d in range(1, 6)], "contracts": [10] * 5})
    r = rec.Recorder(BrokenFeedClient(now), rec.Store(tmp_path), vol)
    r.cycle(now)  # the cycle polls at wall-clock time; books still come in
    lines = [json.loads(x) for p in (tmp_path / "events").glob("*.jsonl") for x in p.read_text().splitlines()]
    kinds = [x["event_type"] for x in lines]
    assert kinds.count("book_snapshot") == 1 and kinds.count("trade_feed_gap") == 0
    # brief failures keep the window: nothing is lost, nothing recorded as a gap
    r2 = rec.Recorder(BrokenFeedClient(now), rec.Store(tmp_path / "b"), vol)
    r2.poll_trades(now)
    r2.poll_trades(now + 60)
    assert r2.trades_since == now - rec.FIRST_TRADE_WINDOW_S and r2.trade_gaps == 0
    # an outage longer than the catch-up limit drops only the part beyond it, as a gap
    r2.poll_trades(now + 900)
    gaps = [json.loads(x) for p in (tmp_path / "b" / "events").glob("*.jsonl") for x in p.read_text().splitlines()]
    assert len(gaps) == 1 and gaps[0]["reason"] == "outage"
    assert gaps[0]["from"] == rec.iso(now - rec.FIRST_TRADE_WINDOW_S) and gaps[0]["to"] == rec.iso(now + 900 - rec.MAX_TRADE_WINDOW_S)
    # once the feed works again it reads from the catch-up limit, not from before the outage
    r2.client = FakeClient(now)
    r2.poll_trades(now + 900)
    assert r2.client.windows[0][0] == int(now + 900 - rec.MAX_TRADE_WINDOW_S) - 1 and r2.trade_gaps == 1


def test_client_backs_off_on_429_and_honours_retry_after(monkeypatch):
    slept = []
    monkeypatch.setattr(kalshi_public.time, "sleep", lambda s: slept.append(s))
    n = {"calls": 0}

    def body(q):
        n["calls"] += 1
        if n["calls"] == 1:
            raise urllib.error.HTTPError("u", 429, "slow", {"Retry-After": "7"}, None)
        return {"ok": 1}

    opener, _ = fake_api({"/markets": body})
    c = kalshi_public.Client(rate=10, opener=opener)
    assert c.get("/markets") == {"ok": 1} and c.throttled == 1 and 7.0 in slept


def test_trades_all_returns_what_it_read_when_the_window_overflows():
    page = {"trades": [{"trade_id": "x", "created_time": "2027-01-15T00:00:00Z"}], "cursor": "more"}
    opener, calls = fake_api({"/markets/trades": page})
    c = kalshi_public.Client(rate=10, opener=opener)
    got, complete = c.trades_all(0, 10, max_pages=3)
    assert len(got) == 3 and complete is False and len(calls) == 3
    opener, _ = fake_api({"/markets/trades": dict(page, cursor="")})
    got, complete = kalshi_public.Client(rate=10, opener=opener).trades_all(0, 10)
    assert len(got) == 1 and complete is True


def test_recorder_records_only_qualifying_events_and_dedupes(tmp_path):
    now = A
    store = rec.Store(tmp_path)
    vol = pd.DataFrame({"series": ["KXNHLPTS"] * 5, "event_ticker": list("abcde"),
                        "close_ts": [now - 86400 * d for d in range(1, 6)], "contracts": [10] * 5})
    r = rec.Recorder(FakeClient(now), store, vol)
    r.refresh_markets(now)
    assert list(r.markets) == ["KXNHLPTS-E1-P-1"]
    r.poll_market("KXNHLPTS-E1-P-1", r.markets["KXNHLPTS-E1-P-1"], now)
    r.poll_trades(now)
    r.poll_trades(now)
    assert r.client.windows[0][0] == now - rec.FIRST_TRADE_WINDOW_S - 1
    lines = [json.loads(x) for p in (tmp_path / "events").glob("*.jsonl") for x in open(p)]
    kinds = [x["event_type"] for x in lines]
    assert kinds.count("market_snapshot") == 1 and kinds.count("book_snapshot") == 1
    assert kinds.count("public_trade") == 1  # duplicate ids and untracked markets are dropped
    q = [json.loads(x) for x in open(tmp_path / "qualification.jsonl")]
    assert q[0]["qualifies"] and q[0]["prior_events"] == 5
    vol["contracts"] = 5000
    r2 = rec.Recorder(FakeClient(now), rec.Store(tmp_path / "b"), vol)
    r2.refresh_markets(now)
    assert r2.markets == {}


def test_sampling_is_deterministic_and_capped():
    ts = [f"KXNHLPTS-E{i}-P-1" for i in range(50)]
    a = rec.sample(ts, 10)
    assert len(a) == 10 and a == rec.sample(list(reversed(ts)), 10)
    assert rec.capacity(3.0) == 142


def test_choose_never_exceeds_capacity_and_keeps_markets_being_recorded():
    first = {f"M-{i}": {} for i in range(5)}
    cur = rec.choose(first, {}, 3)
    assert len(cur) == 3 and list(cur) == rec.sample(first, 3)
    more = {**first, **{f"N-{i}": {} for i in range(20)}}  # later windows open
    nxt = rec.choose(more, cur, 3)
    assert nxt.keys() == cur.keys()  # full: the markets being recorded stay, nothing is added
    gone = {t: m for t, m in more.items() if t not in list(cur)[:1]}  # one recorded market's window closed
    after = rec.choose(gone, {t: {} for t in list(cur)[1:]}, 3)
    assert len(after) == 3 and set(list(cur)[1:]) <= set(after)
    added = (set(after) - set(cur)).pop()
    assert added == next(t for t in rec.sample(list(gone), len(gone)) if t not in cur)  # SHA-256 order
    assert rec.choose(first, {}, 10) == first


def test_nba_report_urls_match_the_published_pattern():
    from datetime import date

    from research.fetch_public import _slot_urls

    urls = dict(_slot_urls(date(2026, 11, 19)))
    assert len(urls) == 96
    base = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-11-19_"
    assert urls["2026-11-19T00:00"] == base + "12_00AM.pdf"
    assert urls["2026-11-19T06:00"] == base + "06_00AM.pdf"
    assert urls["2026-11-19T11:30"] == base + "11_30AM.pdf"
    assert urls["2026-11-19T12:15"] == base + "12_15PM.pdf"
    assert urls["2026-11-19T21:45"] == base + "09_45PM.pdf"
