# Research log

Newest entries at the bottom. Every plan is committed before its run.
Tests counted so far: **m = 5**.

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

## 2026-12-10: H4-01, do makers earn more in small markets? (result)

**Passes the screen, weakly. H4 stays alive; nothing is promoted.**
Simulated, in-sample discovery, first in line. m = 1.

Funnel: 46 series → 42 after the NBA exclusion; 6,006,308 prints; none
dropped as unsettled, block or out of the 1–99¢ range; 84 dropped as after
close. 14,229 events, split into terciles at 3,255 and 25,858 contracts.

| Tier | Fills | Events | Settlement net, ¢ per fill (t) | First / second half, ¢ | Close markout, ¢ (t) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Small | 100,949 | 4,743 | **+1.39 (3.42)** | +2.34 / +0.33 | +0.15 (1.41) |
| Medium | 745,013 | 4,743 | +0.41 (1.34) | +0.94 / +0.11 | +0.19 (2.82) |
| Large | 5,160,262 | 4,743 | +0.56 (0.57) | −0.00 / +0.86 | −0.13 (−1.62) |

Every item of the bar is met: mean above 0, t 3.42 against 2, both halves
positive, 4,743 events and 100,949 fills.

Checks: settlement net recomputed independently as minus the taker's
profit minus the fee, matching to 1e-16. Three rows checked by hand. The
top 20 of 4,743 small events supply $570 of the $1,403 simulated total; the
bottom 20 lose $617.

Small tier by maker price (descriptive, not counted): under 15¢ +8.43¢
(t 5.32, 3,512 fills); 15–85¢ +1.31¢ (t 2.94, 88,853 fills); over 85¢
−0.69¢ (t −1.13, 8,584 fills). The close markout swings with price in the
same way (+8.33¢, −0.04¢, −1.44¢), which is partly the bounce between bid
and ask, not information.

**Why it is weak:**
1. The tier uses each event's final volume, which is not known at trade
   time. Events where news moved prices draw volume and land in the larger
   tiers, so "small" partly means "nothing happened". The planned follow-up
   needs a tier known in advance.
2. The second half (+0.33¢) is a seventh of the first (+2.34¢).
3. The close markout does not confirm it (t 1.41).
4. First in line: queue position and other makers are not modelled. Every
   fill here happened to someone; it may not have reached our order.

**Next (to be pre-registered before running):** H4-02, the same question
with a tier known in advance: the event's traded volume *before* each fill
and the series' median event volume in earlier weeks. That still uses
discovery data and counts as test 2. Only a pass there earns a frozen rule
and forward recording of new small markets with depth.

## 2026-12-10: H4-02, small markets with a size known in advance (plan, written before the run)

**Status:** exploratory, same discovery data as H4-01. Two counted tests,
2 and 3, so m = 3 after this entry.

**Question.** Does H4-01's small-market maker profit survive when "small"
is measured only with information available before each fill?

**Data and fills.** Exactly as H4-01: the same 42 series, filters, maker
side, 1¢ fee, settlement net, close markout, event clustering and halves.

**Two size measures, each a counted test:**
- **A (test 2), event volume so far:** contracts traded in the same event
  strictly before the print. Tier = tercile over all fills of this measure.
  Primary cell: bottom tercile.
- **B (test 3), series history:** for each event, the median total
  contracts of the same series' events that closed in the 28 days before
  the event's first print. Events with fewer than 5 such earlier events are
  dropped and counted. Tier = tercile over events of this measure, events
  weighted equally. Primary cell: bottom tercile.

Tier cut points use only the size measure, never outcomes.

**Pass bar, for each test separately:** settlement net mean > 0; one-sided
p passes Holm across every test counted so far (H4-01, A, B) at family level
0.0228; positive in both halves; close markout mean > 0 (new, stricter than
H4-01); at least 100 events and 2,000 fills.

**Kill rule.** If both A and B fail, H4 stops on captured data and the stop
is logged. If either passes, its rule is frozen exactly as run, and the only
next step is forward recording of new small markets with order-book depth,
scored first on markouts and then with a queue model.

**Labels.** Simulated, in-sample discovery, first in line.

## 2026-12-10: H4-02, small markets with a size known in advance (result)

**B passes, A fails. H4 continues with rule B frozen; nothing trades.**
Simulated, in-sample discovery, first in line. m = 3.

Holm over the three tests (family level 0.0228): H4-02B p = 0.00002 passes,
H4-01 p = 0.0003 passes, H4-02A p = 0.48 fails.

| Measure, smallest tier | Fills | Events | Settlement net, ¢ per fill (t) | First / second half, ¢ | Close markout, ¢ (t) | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A: event volume before the fill | 2,002,075 | 14,229 | +0.01 (0.06) | +0.43 / −0.28 | −0.11 (−2.82) | Fail |
| B: series' median event volume, prior 28 days | 177,972 | 4,619 | **+2.28 (4.10)** | +2.66 / +1.90 | +0.26 (0.63) | **Pass** |

B dropped 373 of 14,229 events with fewer than 5 earlier events in the
window. B's small tier holds events whose series' recent median is at most
2,912 contracts.

Diagnostics on B's small tier (descriptive, not counted):
- 19 series; the largest supplies 15.6% of fills. Dropping any one series
  leaves at least +2.16¢ (t 3.63).
- 15–85¢ maker prices: +2.25¢ (t 3.57, 155,178 fills). Under 15¢: +9.68¢
  (5,699 fills). Over 85¢: +0.11¢ (17,095 fills).
- An extra 1¢ of cost per fill leaves +1.28¢.
- Positive in 10 of 11 calendar months (June 2026: −0.50¢).

Measure A failing says the H4-01 signal was mostly the after-the-fact
sizing problem flagged there. B is a different claim: makers do better in
series that are usually small.

**Still unproven:** queue position (an earlier project's
small-market selection lost its whole margin to it), the weak markout
(t 0.63), the maker-fee assumption, and that this data was partly searched
before.

**Frozen rule H4-B (do not change; a change is a new entry):** a resting
1-contract order on either side of a Kalshi sports or novelty market, before
close, when the median total traded contracts of the same series' events
closing in the 28 days before this event's first print is at most 2,912,
with at least 5 such events. Every order also passes `lab/gates.py`.

**Next:** forward recording of markets that qualify under H4-B, with
order-book depth and trades, from a date after this entry. Scored first on
markouts with a pessimistic queue model, then on settlement.

## 2026-12-10: H4-B clarifications (no change to the rule)

Facts about the data behind H4-02 that the frozen rule inherits, written
down before any forward data exists. The old download (`backfill_ladders`
in `sports-market-maker`, read to establish provenance only) kept settled
markets whose ticker ends in a number and whose volume is positive, and
trades only from 14 to 3 hours before each market's anchor time
(occurrence time, else expected expiration, else close). So H4-B's event
volume and its fills both come from that window, and the forward test uses
the same window. `lab/h4b.py` implements the rule. On the historical data it
agrees with H4-02's small tier for 14,212 of 14,229 events; the other 17
are ties at exactly 2,911.5 contracts, which "at most 2,912" includes.

## 2026-12-10: H4-03, forward paper test of H4-B (plan, written before any data is recorded)

**Status:** confirmatory. Counted as test 4 (m = 4). Paper: simulated fills
on order books recorded after this entry. Out of sample.

**Question.** Do 1-contract resting orders placed under H4-B earn a positive
price movement after their fills on new data, with a pessimistic queue?

**Universe and qualification.** The 42 series in `lab/h4b.py`. Each day the
recorder computes, per series, the median window volume of events that
closed in the prior 28 days, from Kalshi's public trades. A series
qualifies for an event if that median, as of the event's window start, is
at most 2,911.5 contracts with at least 5 earlier events.

**Recording.** For qualifying events, from 14 to 3 hours before the anchor:
order books (10 levels per side) for every ladder market, target every 60 s,
achieved cadence reported; all public trades; market results after
settlement. Public endpoints only, read-only. Every file carries receipt
times. The recorder writes a heartbeat; a stale heartbeat is a gap, and gaps
are reported, never filled.

**Orders (simulated).** On the hour, at the first book received in that hour
for each market side with no resting simulated order, place one contract at
that side's best bid (join, not improve). Queue ahead = displayed size at
that price. The order fills when contracts traded at its price after it was
placed exceed the queue ahead, or at once on any trade through its price.
Cancellations ahead are ignored (pessimistic). Unfilled orders cancel at 3
hours before the anchor. One open order per market side. Every order passes
`lab/gates.py`; G3 uses the book's receipt age at placement (at most 90 s
here, since books arrive every 60 s) and G4 is met by construction.

**Measures, per filled order.** Primary: 60-minute markout = the held
side's midpoint 60 minutes after the fill minus the fill price, before fee.
Secondary: settlement net = payoff − price − 1¢ fee. Also reported: the same
markouts for unfilled orders, from placement time, and improve-by-1¢ orders
(descriptive, not counted).

**Pass bar.**
1. Mean 60-minute markout > 0, event-clustered, one-sided p passing Holm
   over all four tests at family level 0.0228.
2. Mean settlement net ≥ 0.
3. Mean markout positive in both halves (split by event date).
4. At least 1,000 filled orders and 100 events.

**Duration.** Recording starts once deployed and runs until both minimums
are met or 10 weeks pass, whichever is first. Before the end, only coverage
and heartbeat are read, never outcomes. If the minimums are not met at 10
weeks, the result is "inconclusive" and nothing is promoted.

**Power.** One contract's settlement has a standard deviation of about 44¢;
at 1,000 fills with a design effect of 2, the standard error is about 2¢, so
settlement alone cannot detect +2¢. That is why the markout is primary. Its
standard deviation is measured at the end and the minimum detectable effect
reported.

**Kill rule.** Mean markout ≤ 0 or settlement net < 0: H4 stops. Passing
earns a small live check with a budget the owner sets, scored on the same
measures against these paper results.

## 2026-12-10: H4-03 recording detail (before any data exists)

Books are recorded until 2 hours before the anchor, not 3, so that fills in
the last order hour have a 60-minute markout. Orders, fills and every other
part of H4-03 are unchanged: orders are still placed and cancelled within
14 to 3 hours before the anchor. A fill whose 60-minute mark has no book
received within the 120 s before it has a missing markout, counted and
reported.

## 2026-12-10: H4-03 recording capacity and scorer dry run (before any H4-03 data)

**Capacity.** At 3 requests a second the recorder keeps 142 markets' books
at a 60 s cadence. Trades come from one exchange-wide feed per cycle rather
than one call per market. When more markets qualify than fit, the recorder
keeps a fixed subset chosen by SHA-256 of the ticker, which is unrelated to
outcomes; markets already being recorded are kept. The share recorded is in
the heartbeat and is reported with the result.

**G3 in the scorer.** An order is placed when a book arrives. Its quote age
for G3 is the gap since that market's previous book, at most 90 s.

**Dry run (engineering check, not counted, not a verdict).** The scorer ran
on the captured NBA prop books of 2–9 December 2026 (blob ids match the
manifest), with qualification ignored and the quote-age limit loosened to
900 s, because those series are outside H4-B and that collector reached each
market only about every 20–25 minutes. 59,037 orders: 51,055 gated (49,968
on quote age alone), 5,032 unfilled, 2,950 filled; 2,417 fills had no book
within 120 s of their 60-minute mark. One fill was traced by hand: NO bid
38¢ with 75 contracts ahead, cleared by takers selling NO 59, then 16, then
6.5 contracts; the scorer's fill time matches the third. The numbers say
nothing about H4-B. They show that the pipeline works and that a 60 s
cadence is needed.

## 2026-12-10: H4-04, H4-B under the earlier projects' fill standard (plan, written before the run)

**Status:** exploratory, on the same captured data as H4-01 and H4-02.
Counted as test 5 (m = 5). It cannot confirm H4-B; it shows whether
H4-B's +2.28¢ survives the fill rule and live haircut the earlier projects
used (the "tourist map", `sports-market-maker` log, 26 Nov 2026). It does
not change H4-03, which runs as registered whatever this shows.

**Data.** `kalshi_ladders`, the same 42 series, prints and filters as H4-02,
plus the hourly candles (closing YES bid and ask of each hour with activity).
Events are H4-B-qualifying exactly as in H4-02 (series median ≤ 2,911.5
contracts in the prior 28 days, at least 5 events). All qualifying and
non-qualifying events are scored; only the qualifying ones are tested.

**Orders.** For each market and each hour starting from 14 to 4 hours before
the anchor (so every order ends by 3 hours before): take the candle that
ends exactly at the hour's start. Skip, and count, when there is none, when
either side is empty (YES bid 0 or YES ask 1), or when the spread is under
2¢ or over 15¢. Otherwise rest one YES bid at the YES bid + 1¢ and one NO
bid at (1 − YES ask) + 1¢, for that hour only.

**Fill.** An order fills, at its own price, if trades selling its side
*strictly through* its price during that hour add up to at least 5
contracts. YES bid at p: takers buying NO at YES prices below p. NO bid at
q: takers buying YES at YES prices above 1 − q.

**Measures.** Settlement net per fill = payoff − price − 1¢ fee. "After
haircut" subtracts 2¢ more, the earlier projects' measured gap between
paper and live NBA fills. Markout (descriptive): the held side's midpoint
from the candle ending 2 hours after the order's hour start, minus the
price, when that candle exists. Event-clustered; halves split at the median
first-print date of qualifying events.

**Bar ("survives the earlier standard").** On qualifying events: mean
settlement net after the 2¢ haircut > 0, with the one-sided p of that
passing Holm over all five tests at family level 0.0228; positive after the
haircut in both halves; at least 1,000 fills and 100 events. Reported
alongside: the same numbers before the haircut, and for non-qualifying
events.

**What follows.** Pass: H4-03 is the lab's top priority. Fail: H4-03 still
runs as registered, but expectations are written down as low, and H1 and
H2 get equal priority.

**Labels.** Simulated, in-sample discovery, 5-contract trade-through queue.

## 2026-12-10: H4-04, H4-B under the earlier projects' fill standard (result)

**Fails. H4-B does not survive the earlier projects' standard.** Simulated,
in-sample discovery, 5-contract trade-through. m = 5.

| Events | Orders | Fill rate | Settlement net, ¢ per fill (t) | After 2¢ haircut, ¢ (t) | Markout, ¢ (t) |
| --- | ---: | ---: | ---: | ---: | ---: |
| H4-B qualifying | 236,506 | 8.5% | +0.73 (1.44) | **−1.27 (−2.48)** | +0.57 (7.56) |
| Not qualifying | 1,311,954 | 14.8% | −1.04 (−5.01) | −3.04 (−14.67) | +0.49 (22.95) |
| All | 1,548,460 | 13.9% | −0.87 (−4.50) | −2.87 (−14.81) | +0.50 (24.17) |

Qualifying: 20,200 fills in 3,028 events; after the haircut −1.56¢ and
−0.96¢ in the halves (split at 6 May 2026). Funnel: 1,451,598 order hours
with a candle at the hour's start; 676,135 skipped for an empty side or a
spread outside 2–15¢. One fill traced by hand (KXNHLPTS, NO bid at 50¢,
503.5 contracts sold through it, settled NO, +49¢ net): matches.

Reading: with a queue and a 1¢-inside price, H4-B's selection still beats
the rest by about 1.8¢ a fill (+0.73¢ against −1.04¢), but the level is
under the 2¢ gap the earlier projects measured between paper and live
fills. The markout here is positive everywhere because the order rests 1¢
inside the bid, below the later midpoint; it reflects the spread, not
information. H4-02's +2.28¢ came mostly from counting every trade as a fill.

**Consequence, as registered:** H4-03 still runs unchanged; expectations
for it are low; H1 and H2 now have equal priority with H4.

## 2026-12-10: H1-01, rules census across Kalshi and Polymarket US (plan, before any fetch)

**Status:** descriptive. Not a hypothesis test; not counted (m stays 5).

**Question.** Which kinds of contract do both venues list, and what do their
rules texts say about the measured quantity, the source, the cutoff time
and edge cases?

**Data (fetched by `.github/workflows/fetch-public.yml`, public endpoints
only).** Kalshi: every series' metadata (`/series`: category, settlement
sources, contract terms link) and every open event with its markets
(`/events`, nested markets: title, subtitle, `rules_primary`,
`rules_secondary`, strike fields, close and expiration times). Polymarket
US: every active event and market from the public catalog (`description`
is its rules text). Raw responses are kept, gzipped, with fetch times.

**Output.** Counts of events and markets per category per venue, and the
categories both venues list. No pairing claims and no language model yet:
a hand-labelled sample of at least 100 pairs comes before any model reads
these texts (CLAUDE.md).

## 2026-12-10: H1-02, do matching crypto windows settle the same on both venues? (plan, before the Kalshi results are fetched)

**Status:** descriptive measurement; not counted.

**Question.** For the same asset and the same 15-minute window, how often
do Kalshi's "up in next 15 mins" contract and Polymarket US's up/down
contract settle differently, and how close is the move when they do?

**Data.** Polymarket US: captured `results_v2` (29 Nov – 9 Dec 2026:
window start and end, price to beat, settlement, settlement price).
Kalshi: settled KXBTC15M, KXETH15M, KXSOL15M and KXXRP15M markets closing
in the same dates, fetched from the public API (result, strike fields,
expiration value, rules text).

**Method.** Pair on asset and window end (Kalshi close time = Polymarket US
window end, to the second). Report the funnel (unmatched on each side and
why). For each pair: both outcomes, both reference prices, both settlement
values. Measures: share of pairs with different outcomes, overall and by
the size of the Polymarket US move (|settlement price − price to beat|
relative to price to beat: under 0.01%, 0.01–0.05%, over 0.05%); and the
difference between the two venues' reference prices.

**Use.** A non-zero disagreement rate shows that same-looking contracts are
different bets; it sets gate G5 for any cross-venue rule. A profit test on
it, if any, is a separate later entry.

## 2026-12-10: H2-01, how fast do NBA prop prices react to the official injury report? (plan, before any report is fetched)

**Status:** descriptive measurement that decides H2's gate ("a reaction
window exists"); not counted.

**Data.** Official NBA injury reports, 2025–26 season: every 15-minute
slot from 21 October 2025 to 20 June 2026 is requested; each existing PDF
is stored as extracted text with its server upload time (HTTP
Last-Modified) and SHA-256. Since 19 December 2025 the league publishes
every 15 minutes. Prices: the captured Kalshi NBA 2025–26 prop trades
(`kalshi_nba_2025_26`, 6 hours before tip-off only) and tip-off times.

**Events.** A player's status changing between two consecutive reports
(for example Questionable → Out, or Questionable → Available) on a game
day, where that player has a Kalshi prop with at least one trade in the 30
minutes before and the 60 minutes after the later report's upload time.
Report parsing is deterministic (no language model); 50 parsed reports are
checked by hand against their PDFs first.

**Measures.** For each event's markets: the volume-weighted price in
1-minute bins from 30 minutes before to 60 minutes after upload. The total
move = price at +60 min minus price at −30 min. Pre-move share = the part
of the move already done at upload time. Latency = the first minute after
upload by which 80% of the post-upload move is done. Medians and quartiles
across events; split by status direction.

**Decision rule.** If the median latency is 2 minutes or less, or the
median pre-move share is above 50%, there is no reaction window a
REST-polling reader can use: H2 stops for injury reports. Otherwise H2-02,
a pre-registered profit test, is written.

## 2026-12-10: H1-02 result: matching crypto windows settle differently 0.15% of the time, all XRP, all from rounding

Descriptive; settled outcomes, not trades; not counted (m = 5).

Data: 4,117 Polymarket US 15-minute windows (captured `results_v2`, 29 Nov –
9 Dec 2026; blob ids match the manifest) and Kalshi's settled KXBTC15M,
KXETH15M, KXSOL15M and KXXRP15M markets fetched on 10 Dec (110,418 markets
returned; the date filter was not applied server-side, so it is applied
here). Funnel: 4,128 Kalshi markets in the date range, 4,085 pairs on asset
and window end to the second, 32 Polymarket US and 43 Kalshi windows
unmatched, all 4,085 pairs settled on both venues.

| Asset | Pairs | Different outcomes |
| --- | ---: | ---: |
| BTC | 1,022 | 0 |
| ETH | 1,021 | 0 |
| SOL | 1,021 | 0 |
| XRP | 1,021 | **6** |

All 6 had a Polymarket US move under 0.01% (93 pairs in that bucket), and
all 6 are Kalshi YES against Polymarket US DOWN. Mechanism, from the rules
text and the market fields: Kalshi resolves YES if the 60-second average of
CF Benchmarks' index before close is **at least** the one before open, and
rounds XRP (and SOL) to 4 decimals (`custom_strike.round_digits`); BTC and
ETH to 2. Polymarket US reports XRP to 5 decimals. A fall smaller than
$0.0001 is a tie on Kalshi, so YES, and a fall on Polymarket US, so DOWN.
Example: Polymarket US 0.93444 → 0.93443 (DOWN); Kalshi 0.9344 → 0.9344
(YES). Polymarket US's two exact ties both settled UP, so the tie rule
itself appears to be the same; the difference is the rounding.

Reference prices otherwise agree closely: the 5th–95th percentile of the
relative difference between Kalshi's strike and Polymarket US's price to
beat is −0.0038% to +0.0036%, median 0.

**Use.** G5 for any Kalshi–Polymarket US crypto pair must compare rounding
precision as well as the index and the tie rule. Unconditionally, the gap is
far too rare to trade (6 in 1,021 XRP windows, worth about 0.6¢ a $1 pair
before fees). A pair bought only when XRP sits within the rounding band of
the strike in the last minute could be different; that would be a separate,
pre-registered H1-03, using the captured quote recordings.

## 2026-12-10: H2-01 result: the gate is technically open, but trades are too sparse to time the reaction

Descriptive; captured 2025–26 prices (discovery data); not counted (m = 5).

**Reports.** 13,006 official injury reports fetched (30 Dec 2025 – 12 Feb
2026 and 1 Mar – 30 May 2026, 96 a day; none are served for 21 Oct – 29 Dec
2025 or 13 – 28 Feb 2026). Each is uploaded 4–9 s after its slot (median
5 s, from HTTP Last-Modified). Parser: 852,030 player rows; on 300 random
reports (50 required) the parsed rows equal an independent count of status
words in the status column, 3,152 of 3,152 in the 50 reported. An earlier
version swept the team name into the first player of each team; the
independent count was added because the first check shared the parser's
pattern and could not see that.

**Events.** 2,886 game-day status changes between consecutive reports; 317
for players with a Kalshi prop that day; 108 with trades both in the 30
minutes before and the 60 minutes after the upload. All 108 are
improvements (61 Questionable → Available, 44 Probable → Available, 3
Questionable → Probable): no change to a worse status had trades on both
sides of the upload in that player's own markets.

| Measure (108 events) | Q1 | Median | Q3 |
| --- | ---: | ---: | ---: |
| Absolute move, −30 to +60 min, ¢ | 1.0 | 2.0 | 3.8 |
| Share of the move done before upload (53 events with a move of 2¢+) | 0.0 | 0.0 | 0.5 |
| Minutes to 80% of the post-upload move (75 events with 1¢+) | 14 | 24 | 39 |

**Decision, as registered:** median latency 24 minutes (> 2) and median
pre-move share 0 (< 50%), so the rule says a reaction window exists.

**Reading, which limits that.** These are trade prices in thin markets. In
the largest event (Keyonte George assists, 9 Mar 2026, +14¢), the first
trade after the upload came 8.8 minutes later and was already at the new
price: quotes may have moved within seconds and the next trade simply
arrived later. Trade-based latency therefore overstates the window, and
the median move (2¢) is about the size of one taker fee plus the spread.
The registered next step (H2-02, a profit test) would not be informative on
this data. A new entry first measures **quote** latency around report
uploads with books recorded every few seconds, forward, before any profit
test.

## 2026-12-10: H1-01 result: rules census

Descriptive; open or active catalog on 10 Dec 2026; not counted.

Kalshi: 18,461 open events, 160,586 markets, every one with `rules_primary`.
Polymarket US: 4,048 active events, 68,408 markets, every one with a
`description`. The venues name categories differently. Both list sports
(Kalshi 93,585 markets, Polymarket US 60,689), crypto (4,951 / 1,467) and
politics (4,497 / 1,697). Economics, finance and climate appear under
different labels on each (Kalshi "economics", "financials", "climate and
weather"; Polymarket US "macro", "finance", "climate"). Kalshi alone lists
elections, mentions, entertainment and commodities; Polymarket US alone
lists "culture" (2,762 markets). Polymarket US sports markets: 21,449
props, 15,575 totals, 11,087 spreads, 8,930 futures, 2,169 moneylines,
1,479 three-way.

**Next for H1 (not yet registered):** pair sports props and totals across
the venues, then hand-label at least 100 pairs for whether they settle on
the same thing (as H1-02 did for crypto) before any language model reads
the texts.

## 2026-12-11: H4-03 operations: the first shift recorded nothing (engineering fix, no rule change)

**What happened.** The first recorder shift (started 10 Dec 18:45 UTC) spent
its whole 355-minute job limit refreshing event volumes and was cancelled
before recording began. It wrote no books, trades, qualification decisions
or heartbeat. `event_volumes.csv` received 385 events, only 73 of them inside
the 29-day window. No scheduled shift had started by 00:59 UTC. Coverage gap:
from 10 Dec 18:45 UTC to the next shift's first heartbeat. Reported, never
filled.

**Cause.** `GET /historical/markets` takes no close-time filter. The client
passed one anyway, so each series' whole archive came back, and the trades of
every archived event were fetched (two requests per market at 3 a second).

**Fix (engineering only).**
- The archive is skipped when the window starts after `GET /historical/cutoff`
  (public). Otherwise archive markets are filtered by `close_time` in the
  client. The trade cutoff is used the same way.
- The volume refresh is capped at 150 minutes a shift. Progress is saved
  after every event, and the next shift continues from there.
- A series counts as refreshed only when all its in-window events are in.
  Until then its events are neither decided nor recorded, because the
  registered rule needs the 28-day median, which cannot be taken from part of
  the events. Waiting series are listed in the heartbeat
  (`series_waiting_for_volumes`) and reported as coverage gaps.
- The 312 out-of-window rows stay in `event_volumes.csv` (append-only).
  Qualification reads only the 28 days before each window start, so they are
  unused.

Rule H4-B, the orders, the measures and the pass bar are unchanged. No
outcomes were read. m = 5.

Later the same day, also engineering only: a volume fetch that still fails
after its retries (for example repeated 429s) leaves that series waiting
instead of ending the shift. Because the 00:07 UTC scheduled shift never
started, each shift that recorded for at least an hour now starts the next
one. The 6-hourly schedule stays as a backup. The first fixed shift started
by hand at 01:02 UTC was stopped about 20 minutes in so the next one runs
this code; its volume progress was published, and recording had not begun.

## 2026-12-11 (07:30 UTC): H4-03 operations: the second shift recorded no books or trades (engineering fix, no rule change)

**What happened.** Shift 2 (01:15 to 06:57 UTC, 11 Dec, commit d2372e2)
refreshed volumes for 21 of 42 series in its 150 minutes, as designed. It then
wrote 44 market snapshots and 8 qualification decisions, but all 156 of its
recording cycles failed before polling a single order book. It wrote no
books, no trades and no heartbeat. Coverage gap: the whole shift, so the 8
events decided in it have no recording.

**Cause.**
- The first exchange-wide trade poll of a shift looked back one hour. The
  exchange prints about 100 trades a second (measured 11 Dec 07:25 UTC: 1,000
  trades in 10 seconds), so that window needed about 360 pages against a cap
  of 200.
- The error was raised before the feed advanced, so every cycle repeated it.
- The trade poll ran before the book polls, so the books were skipped too.

**Fix (engineering only).**
- The first trade window is 2 minutes.
- A window that cannot be read whole (page cap now 100 per poll, about 16
  minutes of trades) is written as a `trade_feed_gap` record (from, to,
  trades read), and the feed moves on.
- A failed trade feed no longer stops the book polling.
- The heartbeat counts `trade_feed_gaps`.
- **Scoring requirement, added before any scoring:** an order whose resting
  time overlaps a `trade_feed_gap` is unscorable and reported as a coverage
  gap. It is never counted as unfilled.

Shift 3 (started 06:57 UTC by the chain, on the same code) was stopped and
restarted on the fix. Its volume progress was published first.

Rule H4-B, the orders, the measures and the pass bar are unchanged. No
outcomes were read. m = 5.

## 2026-12-11 (13:40 UTC): H4-03 operations: shift 4 recorded; rate limits handled more gently (engineering only)

**Shift 4 recorded** (07:24 to 13:05 UTC, commit 47a4f65).
- The volume refresh covered 40 of 42 series. NHL points and NHL goals still
  wait after repeated 429s ("too many requests").
- Recording began about 09:15 UTC.
- Order books: 830 snapshots across 83 markets in 3 events, all after 12:53
  UTC. That is when the first qualifying events' windows opened, about 14
  hours before their anchors.
- Trades: 2 prints, which fits thin markets.
- 27 `trade_feed_gap` records, all caused by 429s, each 129 to 237 seconds
  long. Neighbouring polls overlap by 120 seconds, so the polls before and
  after each gap covered all of it.
- **Scoring rule for gaps recorded before this fix:** a gap's uncovered span
  is from its start plus 120 s to its end minus 120 s, and is empty when the
  gap is under 240 s. On that rule, shift 4 lost no trade time.
- Heartbeat: 33,736 requests, 1,188 errors (3.5%), median cycle 6.8 s.
- The chain started shift 5 at 13:05 UTC.

**Fix (engineering only; shift 5 keeps the old code, and the next shift
starts from `main`).**
- On a 429, every request of the client pauses, for Kalshi's `Retry-After`
  when it is given, else 1, 2, 4 ... 30 s, with up to 6 retries.
- A failed trade poll keeps its window, and the next cycle (about 7 s later)
  reads it again.
- Only time that is really dropped becomes a `trade_feed_gap`, now with a
  `reason`:
  - an outage's part older than 10 minutes (the catch-up limit, about 60
    pages);
  - the oldest part of a window that overflowed the page cap.
- Gaps recorded from this fix on are exact, so no 120 s adjustment applies to
  them.
- The heartbeat adds `throttled` (429 count).

Rule H4-B, the orders, the measures and the pass bar are unchanged. No
outcomes were read. m = 5.

## 2026-12-12 (01:05 UTC): H4-03 operations: shift 6 clean; capacity cap enforced (engineering only)

**Shift 6 was clean** (18:46 UTC 11 Dec to 00:27 UTC 12 Dec, commit
5ff22f8).
- All 42 series had their volumes, including NHL points and NHL goals.
- No 429s, no failed trade polls, no failed cycles, no `trade_feed_gap`
  records. The only gaps on file are the 27 from shift 4 (pre-fix; none
  longer than 240 s).
- Heartbeat: 53,788 requests, 0 errors, 0 throttled.
- 11 Dec, cumulative since the first books: 64,984 book snapshots across 152
  markets in 5 events, and 1,087 public trades.
- 40 qualification decisions so far.
- The chain started shift 7 at 00:27 UTC.

**Problem.** The heartbeat showed 151 markets tracked against a capacity of
142, and a median cycle of 74 s against the registered 60 s cadence. The
scorer's G3 counts a quote as stale after 90 s, so on a busy slate orders
would have been gated.

**Cause.** The SHA-256 subset was taken from all eligible markets, and the
markets already being recorded were then added on top, so the tracked set
grew past the cap as more windows opened.

**Fix.** At most `capacity` markets are tracked:
- markets already being recorded stay;
- new markets join in SHA-256 order only while there is room.

This is what the 2026-12-10 capacity entry describes. The share recorded
(markets against eligible markets) stays in the heartbeat and is reported
with the result. Shift 7 runs the old code, but Friday's windows close
during it and Saturday's open after it ends. Shift 8 starts from `main`
with the fix.

Rule H4-B, the orders, the measures and the pass bar are unchanged. No
outcomes were read. m = 5.
