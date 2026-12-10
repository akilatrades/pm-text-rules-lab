# Notes for AI assistants

Read `README.md`, `docs/LESSONS.md` and `RESEARCH_LOG.md` first.

This lab is separate from `sports-market-maker`, `kalshi-maker`,
`polymarket-us-crypto-bot` and `prediction-market-arbitrage-research`. It
takes their lessons and their captured public data, nothing else: no code,
no results, no verdicts, no open leads, no test count.

## Hard rules

- Never place, cancel or change orders, and never call any exchange's order
  or portfolio endpoints. Research code reads files.
- Never add, print or ask for secrets: keys, tokens, server addresses,
  account numbers or balances.
- Commit only public market data and derived aggregates. No licensed
  sportsbook data, no private account data (`smm-private-data`).
- Captured data is read-only and pinned by SHA-256 in `data/manifest.json`.
  Studies refuse a file whose hash does not match.
- Files with a date in the name are records: add a new one instead of editing.

## Research rules

- **Pre-register.** Every study gets a `RESEARCH_LOG.md` entry (question,
  data, method, cells, pass bar, kill rule), committed before it runs.
- **Count every test.** The lab's count starts at m = 0. Report m with every
  result; pass bars are Holm-adjusted over all tests counted so far.
- **Captured data is for discovery.** Data earlier projects searched can
  suggest a rule, never confirm it. Confirmation uses data recorded after
  the rule is frozen.
- **Markouts first, settlement confirms.** Cluster statistics by event.
- **Label every number:** simulated, paper or live; in-sample or out of
  sample; first in line or queue-adjusted. A replay is not a forecast.
- **Never loosen a bar after seeing a result.** A new idea gets a new entry.
- **Language models read, never predict.** They extract fields from text.
  Prompts never ask what happened or for a probability. Extraction is
  checked against at least 100 hand labels before use.
- **Every order passes `lab/gates.py`.**

## Engineering rules

- Convert every timestamp with `lab.timeutil.to_seconds`.
- Assert non-zero counts at every pipeline stage; report what each filter
  dropped.
- Group by explicit keys (event, market, side), never substrings.
- Run tests with `set -o pipefail`; never commit with failing tests.

## Commands

```bash
set -o pipefail
python -m pytest -q
python -m lab.manifest --check
```
