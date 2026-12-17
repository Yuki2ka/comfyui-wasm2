import json

import numpy as np
import pytest

from comfyui_wam2.audio import AUDIO_CHAIN_KEY, make_audio
from comfyui_wam2.chain import parse_manifest
from comfyui_wam2.registry import PluginNotFoundError
from comfyui_wam2.nodes import (
    NODE_CLASS_MAPPINGS,
    WAMEcho,
    WAMLevel,
    WAMLoader,
    WAMOutput,
    WAMSinGenerator,
)


class TestNodeRegistry:
    def test_mappings_cover_the_five_nodes(self):
        assert set(NODE_CLASS_MAPPINGS) == {
            "WAMSinGenerator",
            "WAMEcho",
            "WAMLevel",
            "WAMLoader",
            "WAMOutput",
        }
        for cls in NODE_CLASS_MAPPINGS.values():
            assert hasattr(cls, "INPUT_TYPES")
            assert callable(cls.INPUT_TYPES)

    def test_root_init_exposes_mappings(self):
        import importlib.util
        from pathlib import Path

        root_init = Path(__file__).resolve().parents[1] / "__init__.py"
        spec = importlib.util.spec_from_file_location("comfyui_wasm2_custom_node", root_init)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert set(mod.NODE_CLASS_MAPPINGS) == set(NODE_CLASS_MAPPINGS)


class TestSinGenerator:
    def test_generate(self):
        (audio,) = WAMSinGenerator().generate(
            frequency=220.0, duration=0.5, sample_rate=8000, amplitude=0.5, channels=2
        )
        assert audio["sample_rate"] == 8000
        assert audio["waveform"].shape == (1, 2, 4000)
        stages = audio[AUDIO_CHAIN_KEY]
        assert stages == [
            {
                "type": "builtin.sin_generator",
                "params": {
                    "frequency": 220.0,
                    "duration": 0.5,
                    "sample_rate": 8000,
                    "amplitude": 0.5,
                    "channels": 2,
                },
            }
        ]


class TestEffects:
    def test_echo_preserves_shape_and_extends_chain(self, mono_audio):
        (audio,) = WAMEcho().process(mono_audio, delay_seconds=0.1, feedback=0.4, mix=0.5)
        assert audio["waveform"].shape == mono_audio["waveform"].shape
        assert [s["type"] for s in audio[AUDIO_CHAIN_KEY]] == ["builtin.echo"]
        assert audio[AUDIO_CHAIN_KEY][0]["params"]["delay_seconds"] == 0.1

    def test_echo_preserves_upstream_chain(self):
        (audio,) = WAMSinGenerator().generate(440.0, 0.1, 8000, 0.5, 1)
        (audio,) = WAMEcho().process(audio, 0.05, 0.3, 0.3)
        (audio,) = WAMLevel().process(audio, -6.0)
        assert [s["type"] for s in audio[AUDIO_CHAIN_KEY]] == [
            "builtin.sin_generator",
            "builtin.echo",
            "builtin.level",
        ]

    def test_level_applies_gain(self, mono_audio):
        (audio,) = WAMLevel().process(mono_audio, gain_db=-6.0206)
        np.testing.assert_allclose(
            audio["waveform"], np.asarray(mono_audio["waveform"]) * 0.5, atol=1e-3
        )
        assert audio[AUDIO_CHAIN_KEY][0]["params"]["gain_db"] == -6.0206


class TestWAMLoader:
    def test_loads_sample_plugin_with_render(self, mono_audio):
        audio, info_json = WAMLoader().load(mono_audio, "simple-gain", '{"gain_db": -6.0206}')
        np.testing.assert_allclose(
            audio["waveform"], np.asarray(mono_audio["waveform"]) * 0.5, atol=1e-3
        )
        info = json.loads(info_json)
        assert info["name"] == "simple-gain"
        assert info["display_name"] == "Simple Gain"
        assert info["rendered_offline"] is True
        stage = audio[AUDIO_CHAIN_KEY][0]
        assert stage["type"] == "wam2"
        assert stage["uri"] == "models/wam2/simple-gain"
        assert stage["params"] == {"gain_db": -6.0206}
        assert stage["offline_render"] is True

    def test_pass_through_without_render_py(self, tmp_path, monkeypatch, mono_audio):
        store = tmp_path / "store"
        (store / "bare").mkdir(parents=True)
        (store / "bare" / "descriptor.json").write_text(
            '{"name": "Bare", "vendor": "test", "isInstrument": false}'
        )
        monkeypatch.setenv("COMFYUI_WAM2_MODELS_DIR", str(store))
        audio, info_json = WAMLoader().load(mono_audio, "bare", "{}")
        np.testing.assert_allclose(audio["waveform"], mono_audio["waveform"])
        stage = audio[AUDIO_CHAIN_KEY][0]
        assert stage["offline_render"] is False
        assert "passed through" in json.loads(info_json)["note"]

    def test_empty_store_raises(self, tmp_path, monkeypatch, mono_audio):
        monkeypatch.setenv("COMFYUI_WAM2_MODELS_DIR", str(tmp_path / "empty"))
        with pytest.raises(RuntimeError, match="plugin store is empty"):
            WAMLoader().load(mono_audio, "(no plugins found in models/wam2)", "{}")

    def test_unknown_plugin_raises(self, mono_audio):
        with pytest.raises(PluginNotFoundError):
            WAMLoader().load(mono_audio, "definitely-missing", "{}")

    def test_bad_params_json_raises(self, mono_audio):
        with pytest.raises(ValueError, match="params_json"):
            WAMLoader().load(mono_audio, "simple-gain", "{not json")
        with pytest.raises(ValueError, match="JSON object"):
            WAMLoader().load(mono_audio, "simple-gain", "[1, 2]")

    def test_render_shape_mismatch_raises(self, tmp_path, monkeypatch, mono_audio):
        store = tmp_path / "store"
        (store / "weird").mkdir(parents=True)
        (store / "weird" / "descriptor.json").write_text('{"name": "Weird"}')
        (store / "weird" / "render.py").write_text(
            "def render(waveform, sample_rate, params):\n    return waveform[:, :2]\n"
        )
        monkeypatch.setenv("COMFYUI_WAM2_MODELS_DIR", str(store))
        with pytest.raises(ValueError, match="shape"):
            WAMLoader().load(mono_audio, "weird", "{}")

    def test_input_order_combo_lists_store(self, tmp_path, monkeypatch):
        store = tmp_path / "store"
        (store / "aaa").mkdir(parents=True)
        (store / "aaa" / "descriptor.js").write_text("export default { name: 'A' };")
        monkeypatch.setenv("COMFYUI_WAM2_MODELS_DIR", str(store))
        inputs = WAMLoader.INPUT_TYPES()
        assert inputs["required"]["plugin"][0] == ("aaa",)


class TestWAMOutput:
    @staticmethod
    def _file_path(output_dir, result):
        return output_dir / result["subfolder"] / result["filename"]

    def _run_chain(self, **kwargs):
        (audio,) = WAMSinGenerator().generate(440.0, 0.25, 8000, 0.5, 1)
        (audio,) = WAMEcho().process(audio, 0.05, 0.3, 0.3)
        audio, _ = WAMLoader().load(audio, "simple-gain", '{"gain_db": -2.0}')
        (audio,) = WAMLevel().process(audio, -6.0)
        out = WAMOutput().save(audio, kwargs.get("filename_prefix", "wam2/test"), kwargs.get("export_chain", True))
        return out, audio

    def test_writes_wav_and_manifest(self, output_dir):
        out, _ = self._run_chain()
        report = out["result"][0]
        ui = out["ui"]["audio"]
        assert len(ui) == 1
        wav_file = self._file_path(output_dir, ui[0])
        assert wav_file.is_file()
        assert wav_file.suffix == ".wav"
        assert "manifest" in report

        chain_file = wav_file.with_suffix("").with_suffix(".chain.json")
        # filename is e.g. test_00001.wav -> test_00001.chain.json
        chain_file = wav_file.parent / (wav_file.stem + ".chain.json")
        assert chain_file.is_file()
        manifest = parse_manifest(chain_file.read_text())
        assert manifest["name"].endswith("00001")
        assert manifest["sample_rate"] == 8000
        assert manifest["duration"] == pytest.approx(0.25)
        assert [n["type"] for n in manifest["nodes"]] == [
            "builtin.sin_generator",
            "builtin.echo",
            "wam2",
            "builtin.level",
            "builtin.output",
        ]
        assert manifest["nodes"][2]["offline_render"] is True

    def test_wav_header_and_content(self, output_dir):
        import wave

        out, _ = self._run_chain()
        wav_file = self._file_path(output_dir, out["ui"]["audio"][0])
        with wave.open(str(wav_file), "rb") as wf:
            assert wf.getframerate() == 8000
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getnframes() == 2000

    def test_export_chain_false_skips_manifest(self, output_dir):
        out, _ = self._run_chain(export_chain=False)
        assert "manifest" not in out["result"][0]
        assert not list(output_dir.rglob("*.chain.json"))

    def test_batch_writes_one_file_per_item(self, output_dir):
        wav = np.zeros((2, 1, 100), dtype=np.float32)
        audio = make_audio(wav, 8000)
        out = WAMOutput().save(audio, "wam2/batch", False)
        results = out["ui"]["audio"]
        assert len(results) == 2
        assert all(self._file_path(output_dir, r).is_file() for r in results)

    def test_filename_counter_increases(self, output_dir):
        wav = np.zeros((1, 1, 100), dtype=np.float32)
        audio = make_audio(wav, 8000)
        first = WAMOutput().save(audio, "wam2/n", False)["ui"]["audio"][0]["filename"]
        second = WAMOutput().save(audio, "wam2/n", False)["ui"]["audio"][0]["filename"]
        assert first != second
