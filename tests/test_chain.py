import json

import pytest

from comfyui_wam2.audio import AUDIO_CHAIN_KEY, make_audio
from comfyui_wam2.chain import (
    BUILTIN_ECHO,
    BUILTIN_OUTPUT,
    BUILTIN_SIN,
    FORMAT_NAME,
    append_stage,
    build_manifest,
    builtin_stage,
    dumps_manifest,
    get_chain,
    parse_manifest,
    wam_stage,
)


def test_append_stage_accumulates_without_mutating_input():
    audio = make_audio([[0.0]], 44100)
    a1 = append_stage(audio, builtin_stage(BUILTIN_SIN, frequency=440.0))
    a2 = append_stage(a1, builtin_stage(BUILTIN_ECHO, mix=0.3))
    assert AUDIO_CHAIN_KEY not in audio  # original untouched
    assert get_chain(a1) == [builtin_stage(BUILTIN_SIN, frequency=440.0)]
    assert [s["type"] for s in get_chain(a2)] == [BUILTIN_SIN, BUILTIN_ECHO]
    # the waveform itself passes through
    assert a2["sample_rate"] == 44100


def test_get_chain_defaults_to_empty():
    assert get_chain({"waveform": None, "sample_rate": 1}) == []
    assert get_chain({AUDIO_CHAIN_KEY: [{"type": "x"}]}) == [{"type": "x"}]


def test_build_and_parse_manifest_roundtrip():
    chain = [
        builtin_stage(BUILTIN_SIN, frequency=220.0, duration=2.0),
        wam_stage(
            name="simple-gain",
            uri="models/wam2/simple-gain",
            descriptor={"name": "Simple Gain", "vendor": "demo"},
            params={"gain_db": -3.0},
            offline_render=True,
        ),
        builtin_stage(BUILTIN_OUTPUT, filename_prefix="wam2/out"),
    ]
    manifest = build_manifest(chain, 44100, name="demo", duration=2.0)
    text = dumps_manifest(manifest)
    parsed = parse_manifest(text)
    assert parsed["format"] == FORMAT_NAME
    assert parsed["version"] == 1
    assert parsed["sample_rate"] == 44100
    assert parsed["name"] == "demo"
    assert parsed["duration"] == 2.0
    assert [n["type"] for n in parsed["nodes"]] == [BUILTIN_SIN, "wam2", BUILTIN_OUTPUT]
    assert parsed["nodes"][1]["params"] == {"gain_db": -3.0}
    assert parsed["nodes"][1]["offline_render"] is True
    # serialisable as plain JSON
    assert json.loads(text)["nodes"][0]["params"]["frequency"] == 220.0


def test_parse_manifest_rejects_bad_input():
    with pytest.raises(ValueError, match="not valid JSON"):
        parse_manifest("{nope")
    with pytest.raises(ValueError, match="format"):
        parse_manifest({"format": "other", "version": 1, "nodes": [], "sample_rate": 44100})
    with pytest.raises(ValueError, match="nodes"):
        parse_manifest({"format": FORMAT_NAME, "version": 1, "sample_rate": 44100})
    with pytest.raises(ValueError, match="sample_rate"):
        parse_manifest({"format": FORMAT_NAME, "version": 1, "nodes": [], "sample_rate": 0})
    with pytest.raises(ValueError, match="node #1"):
        parse_manifest(
            {"format": FORMAT_NAME, "version": 1, "sample_rate": 44100, "nodes": [{"type": "a"}, {}]}
        )
