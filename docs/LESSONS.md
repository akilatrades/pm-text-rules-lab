# Lessons carried over

Principles learned in earlier projects (October to December 2026). Their
results, code and verdicts are not carried over; only what they taught.

## What tends to fail

- **Simulation flatters.** Replays that assume first-in-line fills
  overstated live results by roughly the whole edge. Queue position, other
  bots, and the fact that the trades reaching a resting order are not a
  random sample all count.
- **Stale quotes make fake edges.** A rule that looked strongly positive
  turned negative when executed one snapshot later. Every replay is rerun
  late (gate G2).
- **Out-predicting the price rarely works.** Stat models, sportsbook
  comparisons and BTC signals were already in the price. Here models read
  text; they do not forecast.
- **Price gaps between venues close fast**, within a fraction of a second
  where it was measured.
- **Small biases are smaller than fees.** The favourite-longshot bias was
  real but under the taker fee.

## Method

- Write the plan down before running. Count every look; about 30 looks
  make a t of 2 meaningless.
- One contract's settlement has a standard deviation of about 44 cents, and
  contracts in one event move together. Cluster by event, check power
  first, and use markouts (price movement after a fill) to answer sooner.
- Empty or very wide books produce extreme numbers: exclude and count them.
- Never mix live and simulated results.
- Public prints include your own fills when you traded. Those markets and
  dates are excluded unless your fills can be removed.

## Bugs that produced false results

| Bug | Guard |
| --- | --- |
| Microseconds read as nanoseconds | `lab.timeutil.to_seconds`, tested on known values |
| Missing start times put orders after the start | Start-time coverage is reported; rows without one are dropped and counted |
| Comparisons across different players in one event | Explicit key tuples, tested on hand-made fixtures |
| Substring labels ("GAS" inside "LALIGASPREAD") | Families from explicit lists |
| Caps ignored in size replays | Caps enforced inside the simulator |
| A failing test hidden by a pipe | `set -o pipefail` |
| A scheduled job that never fired | Every scheduled job writes a heartbeat |
| A file overwritten by a new one of the same name | Check names before creating |
