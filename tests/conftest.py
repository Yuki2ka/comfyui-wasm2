import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture
def rng():
    return np.random.default_rng(1234)


@pytest.fixture
def mono_audio():
    """Small AUDIO dict (numpy flavour) with a single chain source stage."""
    from comfyui_wam2.audio import make_audio

    wav = np.zeros((1, 1, 800), dtype=np.float32)
    wav[0, 0, 0] = 1.0
    return make_audio(wav, 8000)


@pytest.fixture
def output_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("COMFYUI_WAM2_OUTPUT_DIR", str(tmp_path / "output"))
    return tmp_path / "output"
