"""Frozen rule H4-B (RESEARCH_LOG.md, 2026-12-10). Do not edit: a change is
a new research-log entry and a new module.

The rule as it was tested in H4-02, including what the data behind it
implied: event volume and fills both come from public trades between 14
and 3 hours before each market's anchor time, on settled ladder markets
(ticker ending in a number) with positive volume.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from lab.timeutil import to_seconds

SERIES = (
    "KXEPLGOAL", "KXLALIGAGOAL", "KXMARMADPTS", "KXMLBALLSTARHR", "KXMLBASGHR",
    "KXMLBASGKS", "KXMLBHR", "KXMLBKS", "KXMLBOUTS", "KXMLBRBI", "KXMLBTB",
    "KXNBABLK", "KXNBASTL", "KXNCAABBHR", "KXNFLFFPTS", "KXNFLLONGREC",
    "KXNFLPASSTDS", "KXNFLPASSYDS", "KXNFLREC", "KXNFLRECYDS", "KXNFLRSHYDS",
    "KXNHLAST", "KXNHLGOAL", "KXNHLPTS", "KXUCLAST", "KXUCLGOAL", "KXUEFANLGOAL",
    "KXUEFASCGOAL", "KXWBCHR", "KXWBCKS", "KXWCAST", "KXWCCLUBGOALS",
    "KXWCGAMEGOALS", "KXWCGBOOTGOALS", "KXWCGOAL", "KXWCTEAMGOALS",
    "KXWCTEAMTOTALGOALS", "KXWCTOTALGOAL", "KXWNBA3PT", "KXWNBAAST", "KXWNBAPTS",
    "KXWNBAREB",
)  # fmt: skip
THRESHOLD_CONTRACTS = 2911.5  # tier cut printed by H4-02 (2,912 rounded in the log)
LOOKBACK_S = 28 * 86400
MIN_PRIOR_EVENTS = 5
WINDOW_START_S = 14 * 3600  # before anchor
WINDOW_END_S = 3 * 3600  # before anchor
ORDER_SIZE = 1
MAKER_FEE = 0.01  # dollars per 1-contract fill, assumed
_LADDER = re.compile(r"-\d+(\.\d+)?$")


def is_ladder_market(m: dict) -> bool:
    try:
        vol = float(m.get("volume_fp") or m.get("volume") or 0)
    except (TypeError, ValueError):
        vol = 0.0
    return bool(_LADDER.search(str(m.get("ticker", "")))) and vol > 0


def anchor_seconds(m: dict) -> float:
    """occurrence_datetime, else expected_expiration_time, else close_time."""
    for key in ("occurrence_datetime", "expected_expiration_time", "close_time"):
        v = m.get(key)
        if v:
            return float(to_seconds([v])[0])
    return float("nan")


def in_window(ts: float, anchor: float, close: float) -> bool:
    return anchor - WINDOW_START_S <= ts <= anchor - WINDOW_END_S and ts <= close


@dataclass
class Qualification:
    series: str
    as_of: float
    prior_events: int
    median_contracts: float | None
    qualifies: bool


def qualify(series: str, events: pd.DataFrame, as_of: float) -> Qualification:
    """events: one row per settled event of the series, columns close_ts and
    contracts (window volume summed over the event's ladder markets).
    Uses events that closed in the 28 days before as_of."""
    if series not in SERIES:
        return Qualification(series, as_of, 0, None, False)
    prior = events[(events.close_ts < as_of) & (events.close_ts >= as_of - LOOKBACK_S)]
    n = int(len(prior))
    if n < MIN_PRIOR_EVENTS:
        return Qualification(series, as_of, n, None, False)
    med = float(np.median(prior.contracts.to_numpy()))
    return Qualification(series, as_of, n, med, med <= THRESHOLD_CONTRACTS)
