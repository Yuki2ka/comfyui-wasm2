"""Output node: render the chain to WAV and export the WAM 2 chain manifest."""

from __future__ import annotations

import os
from pathlib import Path

from ..audio import to_numpy, validate_audio, write_wav
from ..chain import BUILTIN_OUTPUT, build_manifest, builtin_stage, dumps_manifest, get_chain


def _save_paths(filename_prefix: str):
    """Resolve (folder, base filename, counter, subfolder) like ComfyUI does.

    Uses ``folder_paths.get_save_image_path`` inside ComfyUI (handles counters,
    subfolders and ``%date%`` patterns); falls back to a plain counter under
    ``$COMFYUI_WAM2_OUTPUT_DIR`` or ``./output`` standalone.
    """
    try:
        import folder_paths  # type: ignore

        output_dir = folder_paths.get_output_directory()
        full_folder, filename, counter, subfolder, _ = folder_paths.get_save_image_path(
            filename_prefix, output_dir
        )
        return Path(full_folder), filename, int(counter), subfolder
    except Exception:
        base = Path(os.environ.get("COMFYUI_WAM2_OUTPUT_DIR", "output"))
        prefix = str(filename_prefix).replace("\\", "/").strip("/") or "wam2/output"
        subfolder = os.path.dirname(prefix)
        stem = os.path.basename(prefix) or "audio"
        folder = base / subfolder
        folder.mkdir(parents=True, exist_ok=True)
        counter = 1
        while (folder / f"{stem}_{counter:05}.wav").exists():
            counter += 1
        return folder, stem, counter, subfolder


class WAMOutput:
    """Save the audio as WAV and export the chain as a ``*.chain.json`` manifest.

    The manifest is what makes the graph a *WAM 2 audio chain*: it can be
    loaded by the bundled browser host (``web/``) which replays the built-in
    stages with Web Audio primitives and instantiates the real WAM 2 plugins.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "filename_prefix": ("STRING", {"default": "wam2/output"}),
                "export_chain": ("BOOLEAN", {"default": True}),
            }
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("report",)
    FUNCTION = "save"
    CATEGORY = "WAM 2"
    OUTPUT_NODE = True

    def save(self, audio, filename_prefix, export_chain):
        validate_audio(audio)
        wav = to_numpy(audio["waveform"])  # [B, C, T]
        batch, _, n_samples = wav.shape
        sample_rate = int(audio["sample_rate"])

        folder, base, counter, subfolder = _save_paths(filename_prefix)

        results = []
        for b in range(batch):
            fname = f"{base}_{counter:05}.wav" if b == 0 else f"{base}_{counter:05}_b{b}.wav"
            write_wav(folder / fname, wav[b], sample_rate)
            results.append({"filename": fname, "subfolder": subfolder, "type": "output"})

        files = [r["filename"] for r in results]
        duration = n_samples / sample_rate

        chain = get_chain(audio)
        chain.append(builtin_stage(BUILTIN_OUTPUT, filename_prefix=str(filename_prefix), export_chain=bool(export_chain)))

        chain_file = None
        if export_chain:
            manifest = build_manifest(
                chain,
                sample_rate,
                name=f"{base}_{counter:05}",
                duration=duration,
            )
            chain_file = f"{base}_{counter:05}.chain.json"
            (folder / chain_file).write_text(dumps_manifest(manifest), encoding="utf-8")

        lines = [
            f"WAM 2 output: {', '.join(files)}",
            f"  sample_rate={sample_rate} duration={duration:.3f}s batch={batch}",
            f"  chain: {len(chain)} stage(s): " + " -> ".join(s["type"] for s in chain),
        ]
        if chain_file:
            lines.append(f"  manifest: {chain_file} (load it in web/ to play the chain in a WAM 2 host)")
        report = "\n".join(lines)

        return {"ui": {"audio": results}, "result": (report,)}
