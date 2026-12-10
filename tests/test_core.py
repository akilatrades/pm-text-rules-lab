import math

import numpy as np
import pytest

from lab import gates
from lab.timeutil import to_seconds

KNOWN = 1789916400.0  # 2026-09-20T15:00:00Z


@pytest.mark.parametrize(
    "value",
    [
        "2026-09-20T15:00:00Z",
        "2026-09-20T15:00:00.000000Z",
        "2026-09-20T15:00:00+00:00",
        KNOWN,
        KNOWN * 1e3,
        KNOWN * 1e6,
        KNOWN * 1e9,
    ],
)
def test_to_seconds_known_value(value):
    assert to_seconds([value])[0] == pytest.approx(KNOWN)


def test_to_seconds_rejects_garbage_and_keeps_missing():
    with pytest.raises(ValueError):
        to_seconds(["not a time"])
    with pytest.raises(ValueError):
        to_seconds([12345.0])
    assert np.isnan(to_seconds(["2026-09-20T15:00:00Z", None])[1])


def good_order(**kw):
    base = dict(
        side="yes", price=0.40, size=1, expected_value=0.05, fee=0.01,
        late_replay_value=0.03, quote_age_s=0.5, best_bid=0.39, best_ask=0.41,
        size_at_limit=5,
    )
    base.update(kw)
    return gates.Order(**base)


def test_all_gates_pass_on_a_clean_order():
    o = good_order()
    assert gates.check(o), o.reasons


@pytest.mark.parametrize(
    "change, gate",
    [
        (dict(expected_value=0.015), "G1 costs"),
        (dict(late_replay_value=-0.01), "G2 late execution"),
        (dict(quote_age_s=1.5), "G3 fresh quote"),
        (dict(best_bid=0.0), "G3 fresh quote"),
        (dict(best_bid=0.20, best_ask=0.40), "G3 fresh quote"),
        (dict(size_at_limit=0), "G4 depth"),
        (dict(is_pair_trade=True, rules_match=None), "G5 rules match"),
        (dict(signal_direction=1, text_published_s=1.0, price_at_text=0.30), "G6 not yet priced"),
        (dict(signal_direction=1, text_published_s=None, price_at_text=0.41), "G6 not yet priced"),
        (dict(expected_value=float("nan")), "G1 costs"),
    ],
)
def test_each_gate_fails_closed(change, gate):
    o = good_order(**change)
    assert not gates.check(o)
    assert gate in o.reasons


def test_kalshi_fee_rounds_up_per_order():
    assert gates.kalshi_fee(0.50, 1, 0.07) == pytest.approx(0.02)  # 1.75c -> 2c
    assert gates.kalshi_fee(0.50, 1, 0.0175) == pytest.approx(0.01)  # 0.44c -> 1c
    assert gates.kalshi_fee(0.50, 100, 0.0175) == pytest.approx(0.0044)
    assert math.isclose(gates.kalshi_fee(0.99, 1, 0.07), 0.01)


def test_holm_steps_down_and_stops():
    from research.h4_02_ex_ante import holm

    assert holm({"a": 0.001, "b": 0.01, "c": 0.02}) == {"a": True, "b": True, "c": True}
    assert holm({"a": 0.001, "b": 0.02, "c": 0.0001}) == {"c": True, "a": True, "b": True}
    assert holm({"a": 0.009, "b": 0.001, "c": 0.5}) == {"b": True, "a": True, "c": False}
    assert holm({"a": 0.012, "b": 0.001, "c": 0.013}) == {"b": True, "a": False, "c": False}
