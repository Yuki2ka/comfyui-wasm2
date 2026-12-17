"""Helpers for ComfyUI AUDIO dicts and WAV IO.

An ``AUDIO`` value in ComfyUI is::

    {"waveform": torch.FloatTensor[batch, channels, time], "sample_rate": int}

``comfyui-wasm2`` nodes accept torch tensors *or* numpy arrays for ``waveform``
(so they are testable without torch/ComfyUI) and return the same flavour they
were given.  Generator nodes (no audio input) return torch tensors when torch
is importable (i.e. inside ComfyUI) and numpy arrays otherwise.
"""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Any, Optional

import numpy as np

# Extra key carried on AUDIO dicts: the WAM 2 chain description (list of stage
# dicts).  Core ComfyUI nodes ignore it; WAM 2 nodes append to it.
AUDIO_CHAIN_KEY = "wam2_chain"


def _is_torch(x: Any) -> bool:
    return hasattr(x, "detach") and hasattr(x, "cpu") and hasattr(x, "numpy")


def to_numpy(waveform: Any) -> np.ndarray:
    """Coerce a waveform to float32 ``[batch, channels, time]`` ndarray.

    Accepts torch tensors, numpy arrays, or array-likes.  1-D input is treated
    as a single mono sample stream; 2-D input as ``[channels, time]`` (batch of
    one), matching torchaudio conventions.
    """
    if _is_torch(waveform):
        arr = waveform.detach().cpu().numpy()
    else:
        arr = np.asarray(waveform)
    if arr.ndim == 1:
        arr = arr[None, None, :]
    elif arr.ndim == 2:
        arr = arr[None, :, :]
    elif arr.ndim != 3:
        raise ValueError(
            f"waveform must have 1, 2 or 3 dimensions [batch, channels, time], got shape {arr.shape}"
        )
    return arr.astype(np.float32, copy=False)


def from_numpy(arr: np.ndarray, like: Any = None) -> Any:
    """Return ``arr`` as a torch tensor if ``like`` is a torch tensor (or no
    reference is given and torch is importable), else as a numpy array."""
    arr = np.ascontiguousarray(arr, dtype=np.float32)
    if like is not None:
        if _is_torch(like):
            import torch

            return torch.from_numpy(arr.copy())
        return arr
    try:
        import torch

        return torch.from_numpy(arr.copy())
    except ImportError:
        return arr


def make_audio(
    waveform: np.ndarray,
    sample_rate: int,
    like: Any = None,
    chain: Optional[list] = None,
) -> dict:
    """Build an AUDIO dict from a ``[batch, channels, time]`` (or smaller) array."""
    out = {
        "waveform": from_numpy(to_numpy(waveform), like=like),
        "sample_rate": int(sample_rate),
    }
    if chain is not None:
        out[AUDIO_CHAIN_KEY] = list(chain)
    return out


def validate_audio(audio: Any) -> dict:
    """Check the AUDIO dict shape and return it unchanged."""
    if not isinstance(audio, dict) or "waveform" not in audio or "sample_rate" not in audio:
        raise ValueError("expected an AUDIO dict with 'waveform' and 'sample_rate' keys")
    if not isinstance(audio["sample_rate"], (int, np.integer)) or audio["sample_rate"] <= 0:
        raise ValueError(f"invalid sample_rate: {audio['sample_rate']!r}")
    to_numpy(audio["waveform"])  # shape validation
    return audio


def write_wav(path: str | Path, data: np.ndarray, sample_rate: int) -> Path:
    """Write ``data`` (``[channels, time]`` or ``[batch, channels, time]``) as a
    16-bit PCM WAV file.  Batched input writes only the first item; callers that
    need one file per batch item should loop."""
    arr = to_numpy(data)
    if arr.shape[0] != 1:
        arr = arr[:1]
    pcm = arr[0]  # [channels, time]
    pcm = np.clip(pcm, -1.0, 1.0)
    ints = (pcm * 32767.0).round().astype("<i2")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(int(pcm.shape[0]))
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(ints.T.tobytes())  # interleaved
    return path
