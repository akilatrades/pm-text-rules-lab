# Running the H4-03 recorder

The recorder reads Kalshi's public market data only. It never needs keys
and cannot reach account endpoints (`lab/kalshi_public.py` refuses them).

1. First qualification run (slow the first time: it measures 28 days of
   window volume for 42 series, then caches it):
   `python3 -m research.h4b_recorder qualify`
2. Start the loop: the systemd unit in this folder, or
   `python3 -m research.h4b_recorder record` in a terminal.
3. Daily, without reading outcomes: `python3 -m research.h4b_recorder status`
   (heartbeat, eligible markets against capacity, line counts).
4. After events settle: `python3 -m research.h4b_recorder results`.
5. At the end of the test only (RESEARCH_LOG.md, H4-03):
   `python3 -m research.h4_03_score --events recordings/h4b/events
   --results recordings/h4b/results.csv
   --qualification recordings/h4b/qualification.jsonl`

Capacity: at `KALSHI_RATE=3` the recorder keeps 142 markets' books at a 60 s
cadence. If more markets qualify, it records a fixed subset chosen by a hash
of the ticker, and the heartbeat shows the share recorded.
