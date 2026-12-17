"""WAM loader node: load a WAM 2 plugin from ``models/wam2/`` into the chain."""

from __future__ import annotations

import json

import numpy as np

from ..audio import make_audio, to_numpy, validate_audio
from ..chain import append_stage, get_chain, wam_stage
from ..registry import (
    default_root,
    load_plugin,
    load_renderer,
    plugin_choices,
)

_NO_PLUGINS = "(no plugins found in models/wam2)"


class WAMLoader:
    """Load a WAM 2 plugin from ``models/wam2/`` and insert it into the chain.

    Offline rendering uses the plugin's ``render.py`` fallback when present
    (see ``models/wam2/README.md``); otherwise audio passes through unchanged
    and the stage is marked ``offline_render: false`` — the real WAM runs when
    the exported chain manifest is played in a WAM 2 host (e.g. ``web/``).
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "plugin": (plugin_choices(),),
                "params_json": ("STRING", {"default": "{}", "multiline": True}),
            }
        }

    RETURN_TYPES = ("AUDIO", "STRING")
    RETURN_NAMES = ("audio", "plugin_info")
    FUNCTION = "load"
    CATEGORY = "WAM 2"

    @classmethod
    def IS_CHANGED(cls, audio, plugin, params_json):
        # plugin store contents may change on disk without widget changes
        return float("nan")

    def load(self, audio, plugin, params_json):
        validate_audio(audio)
        if plugin == _NO_PLUGINS:
            raise RuntimeError(
                f"plugin store is empty: add a WAM 2 plugin folder under {default_root()} "
                "(see models/wam2/README.md)"
            )
        try:
            params = json.loads(params_json) if str(params_json).strip() else {}
        except json.JSONDecodeError as exc:
            raise ValueError(f"params_json is not valid JSON: {exc}") from exc
        if not isinstance(params, dict):
            raise ValueError("params_json must be a JSON object of plugin parameters")

        info = load_plugin(plugin)
        wav = to_numpy(audio["waveform"])  # [B, C, T]
        renderer = load_renderer(info)
        rendered = False
        if renderer is not None:
            out = np.empty_like(wav)
            for b in range(wav.shape[0]):
                processed = renderer.render(wav[b], audio["sample_rate"], params)
                processed = np.asarray(processed, dtype=np.float32)
                if processed.shape != wav[b].shape:
                    raise ValueError(
                        f"plugin {info.name!r} render() returned shape {processed.shape}, "
                        f"expected {wav[b].shape}"
                    )
                out[b] = processed
            wav = out
            rendered = True

        result = make_audio(wav, audio["sample_rate"], like=audio["waveform"], chain=get_chain(audio))
        result = append_stage(
            result,
            wam_stage(
                name=info.name,
                uri=info.uri,
                descriptor=info.descriptor,
                params=params,
                offline_render=rendered,
            ),
        )

        summary = info.summary()
        summary["params"] = params
        summary["rendered_offline"] = rendered
        summary["note"] = (
            "rendered with the plugin's render.py fallback"
            if rendered
            else "no render.py in the plugin folder: audio passed through; "
            "the WAM runs live when the exported chain manifest plays in a WAM 2 host"
        )
        return (result, json.dumps(summary, indent=2))
