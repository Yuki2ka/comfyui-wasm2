"""Built-in source node."""

from __future__ import annotations

from ..audio import make_audio
from ..chain import BUILTIN_SIN, append_stage, builtin_stage
from ..dsp import sine


class WAMSinGenerator:
    """Generate a sine tone as a WAM 2 chain source.

    Offline: numpy sine synthesis.  Browser host: OscillatorNode + gain.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "frequency": ("FLOAT", {"default": 440.0, "min": 0.01, "max": 20000.0, "step": 0.01}),
                "duration": ("FLOAT", {"default": 2.0, "min": 0.01, "max": 600.0, "step": 0.01}),
                "sample_rate": ("INT", {"default": 44100, "min": 8000, "max": 96000, "step": 1}),
                "amplitude": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01}),
                "channels": ("INT", {"default": 1, "min": 1, "max": 8, "step": 1}),
            }
        }

    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    FUNCTION = "generate"
    CATEGORY = "WAM 2"

    def generate(self, frequency, duration, sample_rate, amplitude, channels):
        wave = sine(frequency, duration, sample_rate, amplitude, channels)
        audio = make_audio(wave, sample_rate)
        audio = append_stage(
            audio,
            builtin_stage(
                BUILTIN_SIN,
                frequency=float(frequency),
                duration=float(duration),
                sample_rate=int(sample_rate),
                amplitude=float(amplitude),
                channels=int(channels),
            ),
        )
        return (audio,)
