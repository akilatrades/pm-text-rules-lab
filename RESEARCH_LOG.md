# Research log

Newest entries at the bottom. Every plan is committed before its run.
Tests counted so far: **m = 1** (after H4-01).

## 2026-12-10: Phase 0, captured data pinned

`data/manifest.json` pins 621 files from three source repositories: git blob
id and size for every file, plus SHA-256 and row counts for the 538 read
locally (Kalshi ladder history and NBA 2025–26 props). The order-book
recordings (`kalshi_crypto`, `nba`, `mentions`, Polymarket US
`snapshots_v2`, `results_v2`) are pinned by git blob id, to be hashed when
first downloaded. Not yet reachable: the Kalshi survey archives (GitHub
Actions files expiring 27 December 2026); this workspace's network blocks
GitHub's artifact storage.

## 2026-12-10: H4-01, do makers earn more in small markets? (plan, written before the run)

**Status:** exploratory discovery screen on captured data that earlier
projects partly searched. Counted as test 1 (m = 1). It can kill H4 on this
data; it cannot confirm an edge.

**Question.** On Kalshi sports and novelty markets, does the passive
(maker) side of public pregame trades earn money after the maker fee in the
smallest events, as the "anchored retail in niche markets" idea predicts?

**Data.** `kalshi_ladders`: the 46 series with trade files. Four are
excluded by a lesson, because their prints overlap the old NBA bot's live
trading (20 Oct – 26 Nov 2026): KXNBAPTS, KXNBAREB, KXNBAAST, KXNBA3PT.
That leaves 42 series. Prints keep: not block trades, price 1–99¢, time at
or before the market's close, market settled yes or no. Every filter's drop
is reported.

**Method.**
- Each print is one fill of a hypothetical 1-contract resting order on the
  passive side, first in line. If the taker bought YES at p, the maker holds
  NO at 1 − p; if the taker bought NO, the maker holds YES at p.
- Settlement net per fill = payoff of the maker's side − maker price −
  1¢ maker fee (Kalshi's 0.0175 × p × (1 − p), rounded up per order; 1¢ at
  every price for one contract; charged in every series, conservatively).
- Close markout per fill = maker side's value at the market's last print in
  the data − maker price, before fees. The last print of each market is
  excluded from this cell.
- Size tier = tercile of each event's total traded contracts (events
  weighted equally). **This uses the whole event's volume, which is not
  known at trade time**; a positive result would need a follow-up with a
  tier known in advance.
- Means are per fill. Standard errors cluster by event. Halves split events
  at the median event date.

**Cells.** Primary (the counted test): small tier, settlement net. Reported
but not counted: the other two tiers, close markouts, and small-tier maker
price buckets (under 15¢, 15–85¢, over 85¢).

**Pass bar (to keep H4 alive).** Small-tier settlement net mean > 0,
event-clustered t ≥ 2 (Holm at m = 1, one-sided p ≤ 0.0228), positive in
both halves, at least 100 events and 2,000 fills.

**Kill rule.** If the bar fails, H4 (resting orders in small markets) stops
on this data. A pass only earns a pre-registered follow-up with a tier rule
known in advance, scored on newly recorded data.

**Labels.** Simulated, in-sample (discovery), first in line.
