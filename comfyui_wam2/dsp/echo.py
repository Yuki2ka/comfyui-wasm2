"""Feedback echo / delay kernel.

Signal model (per channel)::

    e[n] = x[n - D] + feedback * e[n - D]     (e[n] = 0 for n < D)
    y[n] = (1 - mix) * x[n] + mix * e[n]

i.e. a delay line with feedback (repeats decaying by ``feedback`` per repeat),
blended dry/wet with ``mix``.  The recursion is evaluated exactly with a
block algorithm: since the recursion depth is exactly D samples, a block of D
output samples only depends on the previous block, so each block is a single
vectorised numpy operation (O(T / D) loop iterations instead of O(T)).
"""

from __future__ import annotations

import numpy as np

MAX_FEEDBACK = 0.95


def echo(
    x: np.ndarray,
    sample_rate: int,
    delay_seconds: float = 0.25,
    feedback: float = 0.35,
    mix: float = 0.3,
) -> np.ndarray:
    """Apply the feedback echo to ``x`` (``[channels, time]``), float32 out."""
    arr = np.asarray(x, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"echo expects [channels, time], got shape {arr.shape}")
    n_channels, n_samples = arr.shape

    delay_seconds = float(delay_seconds)
    if delay_seconds <= 0:
        raise ValueError(f"delay_seconds must be > 0, got {delay_seconds}")
    delay = int(round(delay_seconds * int(sample_rate)))
    delay = max(delay, 1)

    fb = float(feedback)
    if not 0.0 <= fb <= MAX_FEEDBACK:
        # clamp rather than fail: hosts drag parameters, keep rendering stable
        fb = float(np.clip(fb, 0.0, MAX_FEEDBACK))
    mix = float(np.clip(float(mix), 0.0, 1.0))

    wet = np.zeros_like(arr)
    if n_samples > delay:
        wet[:, delay:] = arr[:, : n_samples - delay]
        # block recursion over blocks of `delay` samples
        for start in range(2 * delay, n_samples, delay):
            stop = min(start + delay, n_samples)
            wet[:, start:stop] += fb * wet[:, start - delay : stop - delay]

    out = (1.0 - mix) * arr + mix * wet
    return out.astype(np.float32)
