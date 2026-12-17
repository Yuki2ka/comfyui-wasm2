"""Sine generator kernel."""

from __future__ import annotations

import numpy as np


def sine(
    frequency: float,
    duration: float,
    sample_rate: int,
    amplitude: float = 0.5,
    channels: int = 1,
    phase: float = 0.0,
) -> np.ndarray:
    """Generate a sine tone as float32 ``[channels, time]``.

    All channels carry the same signal (a common mono source panned to N
    channels), matching what a Web Audio ``OscillatorNode`` feeding a channel
    splitter produces in the browser host.
    """
    frequency = float(frequency)
    duration = float(duration)
    sample_rate = int(sample_rate)
    channels = int(channels)
    if frequency <= 0:
        raise ValueError(f"frequency must be > 0, got {frequency}")
    if duration <= 0:
        raise ValueError(f"duration must be > 0, got {duration}")
    if sample_rate <= 0:
        raise ValueError(f"sample_rate must be > 0, got {sample_rate}")
    if channels < 1:
        raise ValueError(f"channels must be >= 1, got {channels}")

    n_samples = int(round(duration * sample_rate))
    t = np.arange(n_samples, dtype=np.float64) / sample_rate
    sig = float(amplitude) * np.sin(2.0 * np.pi * frequency * t + float(phase))
    return np.tile(sig.astype(np.float32), (channels, 1))
