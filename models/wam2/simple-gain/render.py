"""Offline renderer for the Simple Gain demo plugin (comfyui-wasm2 convention).

Called by the WAM Loader node as render(waveform, sample_rate, params) where
waveform is a numpy float32 array of shape [channels, time].
"""

import numpy as np

PARAMS = {
    "gain_db": {"default": 0.0, "min": -60.0, "max": 24.0},
}


def render(waveform, sample_rate, params):
    gain_db = float(params.get("gain_db", PARAMS["gain_db"]["default"]))
    gain_db = max(PARAMS["gain_db"]["min"], min(PARAMS["gain_db"]["max"], gain_db))
    gain = 10.0 ** (gain_db / 20.0)
    return (np.asarray(waveform, dtype=np.float32) * np.float32(gain)).astype(np.float32)
