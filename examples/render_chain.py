#!/usr/bin/env python3
"""Headless end-to-end demo: render a WAM 2 audio chain without ComfyUI.

    Sin Generator -> Echo -> WAM Loader (simple-gain) -> Level -> Output

Writes a WAV render and a portable ``*.chain.json`` manifest (playable in the
browser host under ``web/``).  Run from the repository root:

    python3 examples/render_chain.py
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from comfyui_wam2.nodes import (  # noqa: E402
    WAMEcho,
    WAMLevel,
    WAMLoader,
    WAMOutput,
    WAMSinGenerator,
)


def main() -> None:
    print("== comfyui-wasm2 chain demo ==")

    (audio,) = WAMSinGenerator().generate(
        frequency=220.0, duration=2.0, sample_rate=44100, amplitude=0.5, channels=1
    )
    print("sin generator:", audio["waveform"].shape)

    (audio,) = WAMEcho().process(audio, delay_seconds=0.25, feedback=0.35, mix=0.3)

    audio, plugin_info = WAMLoader().load(audio, "simple-gain", '{"gain_db": -3.0}')
    print("wam loader:", plugin_info.splitlines()[1].strip())

    (audio,) = WAMLevel().process(audio, gain_db=-6.0)

    out = WAMOutput().save(audio, "wam2/demo", True)
    print(out["result"][0])

    print("\nChain stages:")
    for stage in audio["wam2_chain"]:
        print(f"  - {stage['type']}: {stage['params']}")


if __name__ == "__main__":
    main()
