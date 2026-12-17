"""Level (gain) kernel."""

from __future__ import annotations

import numpy as np


def gain_db(x: np.ndarray, db: float) -> np.ndarray:
    """Scale ``x`` by ``db`` decibels (float32 in, float32 out)."""
    arr = np.asarray(x, dtype=np.float32)
    g = 10.0 ** (float(db) / 20.0)
    return (arr * np.float32(g)).astype(np.float32)
