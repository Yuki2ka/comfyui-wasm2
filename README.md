# comfyui-wasm2

**ComfyUI custom nodes for building WAM 2 (Web Audio Modules 2.0) audio chains.**

Compose audio graphs in ComfyUI — with built-in nodes (**Sin Generator**, **Echo**, **Level**,
**Output**) and real **WAM 2 plugins** loaded from `models/wam2/` — then:

- **render the chain offline** to WAV straight from the graph, and/or
- **export a portable `*.chain.json` manifest** and play the same chain live in any
  WAM 2 host, including the bundled browser host (`web/`).

```
Sin Generator ─▶ Echo ─▶ WAM Loader(models/wam2/simple-gain) ─▶ Level ─▶ Output
                                                          │
                                          demo.wav + demo.chain.json
                                                          │
                                        web/ host: Web Audio + real WAMs
```

See [`docs/DEVELOPMENT_PLAN.md`](docs/DEVELOPMENT_PLAN.md) for the full architecture,
WAM 2 research notes and roadmap (WASM DSP runtime, MIDI/instruments, …).

## Nodes (category `WAM 2`)

| Node | In → Out | What it does |
|---|---|---|
| **Sin Generator** | – → `AUDIO` | sine tone source (frequency, duration, sample rate, amplitude, channels) |
| **Echo** | `AUDIO` → `AUDIO` | feedback delay with dry/wet mix |
| **Level** | `AUDIO` → `AUDIO` | gain in dB |
| **WAM Loader** | `AUDIO` → `AUDIO`, `STRING` | loads a WAM 2 plugin from `models/wam2/` into the chain; second output is plugin info JSON |
| **Output** | `AUDIO` → `STRING` | writes PCM16 WAV + `*.chain.json` chain manifest (node preview in the UI) |

Nodes use ComfyUI's native `AUDIO` type (`waveform [batch, channels, time]` + `sample_rate`),
so they interoperate with core nodes (LoadAudio, SaveAudio, …). Each node also appends a
stage record to the chain carried on the audio — the graph *is* the WAM 2 chain description.

## Install

### As ComfyUI custom nodes

```bash
cd ComfyUI/custom_nodes
git clone <this repo> comfyui-wasm2
# restart ComfyUI — nodes appear under "WAM 2"
```

Only `numpy` is required (ComfyUI already provides `torch`). Plugins can live either in
this repo's `models/wam2/` or in `ComfyUI/models/wam2/`.

### Standalone (no ComfyUI)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python examples/render_chain.py   # renders output/wam2/demo.wav + demo.chain.json
.venv/bin/python -m pytest tests/           # 49 tests
```

## WAM 2 plugins — `models/wam2/`

Each subfolder is one standard WAM 2 distribution (`descriptor.json` or `descriptor.js`,
plus `index.js` entry). For offline rendering in ComfyUI a plugin can additionally ship a
tiny Python fallback `render.py`. Full authoring guide: [`models/wam2/README.md`](models/wam2/README.md).

A complete sample plugin — **simple-gain** (descriptor + real WAM `index.js` + `render.py`) —
is bundled. Try the WAM Loader with `params_json` = `{"gain_db": -3}`.

WAMs execute in the browser (JS/WASM): without a `render.py`, the loader passes audio
through and marks the stage `"offline_render": false` — the exported manifest still
references the plugin by URI and the browser host runs the real WAM.

## Playing chains in the browser (WAM 2 host)

```bash
python3 -m http.server 8000        # from the repository root
# open http://localhost:8000/web/
```

Load a `*.chain.json` exported by the Output node and press **Play**: built-in stages map
to Web Audio primitives (OscillatorNode, DelayNode, GainNode), `wam2` stages are
instantiated as real Web Audio Modules via [`@webaudiomodules/sdk`](https://github.com/webaudiomodules/sdk).

## Repository layout

```
├── __init__.py               # ComfyUI custom-node entry (NODE_CLASS_MAPPINGS)
├── comfyui_wam2/             # Python package: audio, chain manifest, registry, DSP, nodes
├── models/wam2/              # WAM 2 plugin store (+ simple-gain sample)
├── web/                      # browser host for *.chain.json manifests
├── examples/render_chain.py  # headless end-to-end demo
├── tests/                    # pytest suite
└── docs/DEVELOPMENT_PLAN.md  # architecture + roadmap
```

## License

MIT — see [LICENSE](LICENSE).
