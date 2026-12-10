"""The six execution gates. Every simulated, paper or live order passes all
of them. A gate that cannot be evaluated (missing input) fails.

Thresholds are starting values; each confirmatory test freezes its own in
RESEARCH_LOG.md before it runs, and may only make them stricter.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

MAX_QUOTE_AGE_S = 1.0
MAX_SPREAD = 0.15  # dollars
COST_STRESS = 0.01  # dollars per contract


@dataclass
class Order:
    side: str  # "yes" or "no"
    price: float  # dollars, the limit
    size: int  # contracts
    expected_value: float | None = None  # dollars per contract, before costs
    fee: float | None = None  # dollars per contract
    late_replay_value: float | None = None  # same rule, executed one snapshot later
    quote_age_s: float | None = None
    best_bid: float | None = None  # on the order's side
    best_ask: float | None = None
    size_at_limit: float | None = None
    rules_match: bool | None = None  # None when the order is not a pair trade
    is_pair_trade: bool = False
    text_published_s: float | None = None  # when the source text appeared
    price_at_text: float | None = None  # order side's price when it appeared
    signal_direction: int | None = None  # +1 expects the price up, -1 down
    reasons: list[str] = field(default_factory=list)


def _missing(*xs) -> bool:
    return any(x is None or (isinstance(x, float) and math.isnan(x)) for x in xs)


def g1_costs(o: Order, bar: float = 0.0) -> bool:
    if _missing(o.expected_value, o.fee):
        return False
    return o.expected_value - o.fee - COST_STRESS > bar


def g2_late_execution(o: Order) -> bool:
    if _missing(o.expected_value, o.late_replay_value):
        return False
    return (o.late_replay_value > 0) == (o.expected_value > 0) and o.late_replay_value > 0


def g3_fresh_quote(o: Order, max_age_s: float | None = None) -> bool:
    if _missing(o.quote_age_s, o.best_bid, o.best_ask):
        return False
    if not (0 < o.best_bid < o.best_ask < 1):
        return False  # an empty or crossed side
    limit = MAX_QUOTE_AGE_S if max_age_s is None else max_age_s
    return o.quote_age_s <= limit and o.best_ask - o.best_bid <= MAX_SPREAD + 1e-9


def g4_depth(o: Order) -> bool:
    if _missing(o.size_at_limit):
        return False
    return o.size_at_limit >= o.size


def g5_rules_match(o: Order) -> bool:
    if not o.is_pair_trade:
        return True
    return o.rules_match is True


def g6_not_yet_priced(o: Order, max_move: float = 0.02) -> bool:
    """Only for text-driven orders: the text has a known time, and the price
    has not already moved more than max_move toward the signal since then."""
    if o.signal_direction is None:
        return True
    if _missing(o.text_published_s, o.price_at_text, o.best_ask):
        return False
    moved = (o.best_ask - o.price_at_text) * o.signal_direction
    return moved <= max_move


GATES = {
    "G1 costs": g1_costs,
    "G2 late execution": g2_late_execution,
    "G3 fresh quote": g3_fresh_quote,
    "G4 depth": g4_depth,
    "G5 rules match": g5_rules_match,
    "G6 not yet priced": g6_not_yet_priced,
}


def check(o: Order) -> bool:
    """True only if every gate passes; failed gate names go in o.reasons."""
    o.reasons = [name for name, g in GATES.items() if not g(o)]
    return not o.reasons


def kalshi_fee(price: float, count: float, rate: float) -> float:
    """Kalshi's published fee, rounded up to the cent per order, in dollars
    per contract. rate is 0.07 for takers and 0.0175 for makers in series
    that charge makers. An assumption until checked against real fills."""
    if count <= 0:
        raise ValueError("count must be positive")
    cents = math.ceil(round(100 * rate * count * price * (1 - price), 9))
    return cents / 100 / count
