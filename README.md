# pm-text-rules-lab

A research lab for prediction markets that tests where retail traders say
edge still exists: contract rule wording, text turned into structured
fields, and small niche markets. Language models only read and structure
text. Every order, simulated or real, passes six fixed execution gates
(`lab/gates.py`).

**Status (10 December 2026): research only. Nothing trades.**

Separate from earlier projects: it takes their lessons
([`docs/LESSONS.md`](docs/LESSONS.md)) and their captured public data
(pinned in `data/manifest.json`), and none of their code or results.

## Hypotheses

| # | Idea | Status |
| --- | --- | --- |
| H1 | Rule wording: look-alike contracts that resolve differently, across Kalshi and Polymarket US | Needs Kalshi rules text (fetch) |
| H2 | Text into features: how fast prices react to injury reports and Fed text | Needs timestamped text (fetch) |
| H3 | Media sentiment against large-trader positioning | Parked: no data |
| H4 | Resting orders in small niche markets | Rule H4-B: +2.28¢ a fill counting every trade as ours (H4-02), but −1.27¢ under the earlier projects' queue and 2¢ live haircut (H4-04). Forward test H4-03 ready; low expectations |

## Commands

```bash
set -o pipefail
python -m pytest -q
python -m lab.manifest --check      # needs data/sources.json (local paths)
python -m research.h4_01_niche      # writes outputs/h4_01/
python -m research.h4_02_ex_ante    # writes outputs/h4_02/
python -m research.h4b_recorder qualify|record|results|status   # see deploy/README.md
```
