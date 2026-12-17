"""WAM 2 chain description and manifest ("wam2-chain" format).

Every WAM 2 node appends a *stage* record to the ``wam2_chain`` list carried on
the AUDIO dict.  ``WAMOutput`` turns the accumulated chain into a JSON manifest
that a WAM 2 host (e.g. the bundled ``web/`` host) can play:

- ``builtin.*`` stages map to native Web Audio primitives in the browser and to
  numpy DSP kernels offline;
- ``wam2`` stages reference a plugin folder in ``models/wam2/`` by URI and are
  instantiated as real Web Audio Modules by WAM 2 hosts.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from .audio import AUDIO_CHAIN_KEY

FORMAT_NAME = "wam2-chain"
FORMAT_VERSION = 1

BUILTIN_SIN = "builtin.sin_generator"
BUILTIN_ECHO = "builtin.echo"
BUILTIN_LEVEL = "builtin.level"
BUILTIN_OUTPUT = "builtin.output"
WAM_STAGE = "wam2"


def get_chain(audio: dict) -> list:
    """Return a copy of the chain carried by ``audio`` (empty if none)."""
    chain = audio.get(AUDIO_CHAIN_KEY) or []
    return list(chain)


def append_stage(audio: dict, stage: dict) -> dict:
    """Return a new AUDIO dict with ``stage`` appended to its chain.

    The input dict is not mutated (ComfyUI caches node outputs, so outputs
    must be treated as immutable).
    """
    out = dict(audio)
    chain = get_chain(audio)
    chain.append(stage)
    out[AUDIO_CHAIN_KEY] = chain
    return out


def builtin_stage(type_: str, **params: Any) -> dict:
    """Stage record for one of the built-in nodes."""
    return {"type": type_, "params": dict(params)}


def wam_stage(
    name: str,
    uri: str,
    descriptor: dict,
    params: dict,
    offline_render: bool,
) -> dict:
    """Stage record for a plugin loaded from ``models/wam2/``."""
    return {
        "type": WAM_STAGE,
        "name": name,
        "uri": uri,
        "descriptor": dict(descriptor),
        "params": dict(params),
        "offline_render": bool(offline_render),
    }


def build_manifest(
    chain: list,
    sample_rate: int,
    name: Optional[str] = None,
    duration: Optional[float] = None,
) -> dict:
    manifest = {
        "format": FORMAT_NAME,
        "version": FORMAT_VERSION,
        "sample_rate": int(sample_rate),
        "nodes": [dict(stage) for stage in chain],
    }
    if name is not None:
        manifest["name"] = name
    if duration is not None:
        manifest["duration"] = round(float(duration), 6)
    return manifest


def parse_manifest(data: str | dict) -> dict:
    """Parse and validate a chain manifest (JSON string or dict)."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError as exc:
            raise ValueError(f"chain manifest is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("chain manifest must be a JSON object")
    if data.get("format") != FORMAT_NAME:
        raise ValueError(f"unknown chain manifest format: {data.get('format')!r}")
    if not isinstance(data.get("version"), int):
        raise ValueError("chain manifest missing integer 'version'")
    if not isinstance(data.get("nodes"), list):
        raise ValueError("chain manifest missing 'nodes' list")
    if not isinstance(data.get("sample_rate"), int) or data["sample_rate"] <= 0:
        raise ValueError("chain manifest missing positive integer 'sample_rate'")
    for i, stage in enumerate(data["nodes"]):
        if not isinstance(stage, dict) or "type" not in stage:
            raise ValueError(f"chain manifest node #{i} is missing a 'type'")
    return data


def dumps_manifest(manifest: dict) -> str:
    return json.dumps(parse_manifest(manifest), indent=2, ensure_ascii=False) + "\n"
