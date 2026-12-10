"""The one place timestamps are converted. Never convert by hand elsewhere.

A lesson from earlier projects: microseconds read as nanoseconds silently
turned every fill into zero.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Unix seconds for 2001-09-09 and 2286-11-20: any real market time is inside.
_LOW, _HIGH = 1e9, 1e10


def to_seconds(values) -> np.ndarray:
    """Convert ISO-8601 strings, datetimes or Unix numbers (s, ms, us or ns)
    to float Unix seconds. Missing values become NaN. Raises on anything
    that does not land between 2001 and 2286."""
    s = pd.Series(values)
    if s.empty:
        return np.array([], dtype=float)
    if pd.api.types.is_numeric_dtype(s):
        x = s.astype(float).to_numpy()
        out = np.full(x.shape, np.nan)
        for scale in (1.0, 1e3, 1e6, 1e9):
            y = x / scale
            ok = np.isnan(out) & (y >= _LOW) & (y < _HIGH)
            out[ok] = y[ok]
        bad = ~np.isnan(x) & np.isnan(out)
    else:
        t = pd.to_datetime(s, utc=True, errors="coerce", format="ISO8601")
        out = (t - pd.Timestamp(0, tz="UTC")).dt.total_seconds().to_numpy()
        bad = s.notna().to_numpy() & (s.astype(str) != "").to_numpy() & np.isnan(out)
    if bad.any():
        raise ValueError(f"{int(bad.sum())} timestamps could not be converted")
    if np.any((out < _LOW) | (out >= _HIGH)):
        raise ValueError("timestamp outside 2001-2286")
    return out
