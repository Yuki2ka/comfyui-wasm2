"""Built-in effect nodes: echo and level."""

from __future__ import annotations

import numpy as np

from ..audio import make_audio, to_numpy, validate_audio
from ..chain import BUILTIN_ECHO, BUILTIN_LEVEL, append_stage, builtin_stage, get_chain
from ..dsp import echo as echo_kernel
from ..dsp import gain_db as gain_db_kernel


class WAMEcho:
    """Feedback echo (delay line with decaying repeats), dry/wet mixed.

    Offline: exact numpy block recursion.  Browser host: DelayNode + feedback
    GainNode + wet/dry gains.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "delay_seconds": ("FLOAT", {"default": 0.25, "min": 0.001, "max": 10.0, "step": 0.001}),
                "feedback": ("FLOAT", {"default": 0.35, "min": 0.0, "max": 0.95, "step": 0.01}),
                "mix": ("FLOAT", {"default": 0.3, "min": 0.0, "max": 1.0, "step": 0.01}),
            }
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "process"
    CATEGORY = "WAM 2"

    def process(self, audio, delay_seconds, feedback, mix):
        validate_audio(audio)
        wav = to_numpy(audio["waveform"])  # [B, C, T]
        out = np.stack(
            [
                echo_kernel(
                    wav[b],
                    audio["sample_rate"],
                    delay_seconds=delay_seconds,
                    feedback=feedback,
                    mix=mix,
                )
                for b in range(wav.shape[0])
            ]
        )
        result = make_audio(out, audio["sample_rate"], like=audio["waveform"], chain=get_chain(audio))
        result = append_stage(
            result,
            builtin_stage(
                BUILTIN_ECHO,
                delay_seconds=float(delay_seconds),
                feedback=float(feedback),
                mix=float(mix),
            ),
        )
        return (result,)


class WAMLevel:
    """Apply a gain in decibels.

    Offline: linear scaling from dB.  Browser host: GainNode.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "gain_db": ("FLOAT", {"default": 0.0, "min": -60.0, "max": 24.0, "step": 0.1}),
            }
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "process"
    CATEGORY = "WAM 2"

    def process(self, audio, gain_db):
        validate_audio(audio)
        wav = to_numpy(audio["waveform"])
        out = gain_db_kernel(wav, gain_db)
        result = make_audio(out, audio["sample_rate"], like=audio["waveform"], chain=get_chain(audio))
        result = append_stage(
            result,
            builtin_stage(BUILTIN_LEVEL, gain_db=float(gain_db)),
        )
        return (result,)