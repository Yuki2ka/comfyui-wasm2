# comfyui-wasm2 — Development Plan

**Goal:** a system built on ComfyUI custom nodes for composing **WAM 2 (Web Audio Modules 2.0) audio chains**:
node graphs that render audio offline *and* export a portable **WAM 2 chain manifest** that any WAM 2 host
(including the bundled browser host) can play live with real WAM plugins.

---

## 1. Investigation summary — what WAM 2 is

Sources: [WAM 2 docs](https://www.webaudiomodules.com/docs/intro/),
[webaudiomodules/api](https://github.com/webaudiomodules/api),
[webaudiomodules/sdk](https://github.com/webaudiomodules/sdk),
[WAM 2.0 paper](https://www.researchgate.net/publication/362727709_Web_Audio_Modules_20_An_Open_Web_Audio_Plugin_Standard).

- WAM 2.0 (released 2021) is the open "VSTs for the Web" standard: audio/MIDI/video/OSC plugins that run in
  every major browser (incl. iOS Safari) on top of WebAudio / WebMIDI / WebGL2.
- A **WAM distribution** is a folder served from a single URI, containing at least:
  - a **JSON descriptor** (`descriptor.json`, or `descriptor.js` exporting the same object) — name, vendor,
    version, `apiVersion`, `isInstrument`, keywords, IO capability flags (`hasAudioInput/Output`,
    `hasMidiInput/Output`, …);
  - an **ES module entry** (typically `index.js`, historically `main.js`) whose default export is a
    `WebAudioModule` subclass with `createInstance()`, `createAudioNode()`, `getState()/setState()`,
    `getParameterInfo()`, optional `createGui()`.
- Hosts load a plugin by URI (`WebAudioModule.loadPlugin(url)` / dynamic `import()`), get `plugin.audioNode`
  and wire it into a Web Audio graph. `initializeWamHost(audioContext)` sets up the shared `WamEnv`
  (groups, processors, event queues) so several WAMs can coexist.
- Performance design: host↔plugin communication avoids the audio-thread barrier (SharedArrayBuffer ring
  buffers) — important for DAW-style hosts.
- The `wam-community` collection ships 40+ ready-made WAM 2 plugins (effects and instruments).

**Implication for this project:** WAMs execute in the *browser* (JS/WASM). ComfyUI custom nodes execute in
*Python*. The system therefore has two cooperating halves:

1. **ComfyUI side (authoring + offline render)** — custom nodes build the chain, render it to WAV headlessly
   with built-in numpy DSP, and export the chain manifest.
2. **Browser side (live WAM 2 host)** — the manifest is replayed by a small host page: built-in stages map to
   native Web Audio primitives, `wam2` stages load the real plugins from `models/wam2/` via the WAM 2 SDK.

---

## 2. Architecture

```
             ComfyUI graph (Python)                         Browser (WAM 2 host)
  ┌─────────────────────────────────────┐            ┌────────────────────────────────────┐
  │  SinGenerator ─▶ Echo ─▶ Level      │            │  chain.json                        │
  │        │                            │  export    │   ├─ builtin.sin_generator → Osc.  │
  │   WAMLoader (models/wam2/<plugin>)  │ ────────▶  │   ├─ builtin.echo        → Delay.  │
  │        │                            │  *.wav +   │   ├─ wam2 (real plugin)  → WAM    │
  │   WAMOutput                         │  *.chain   │   ├─ builtin.level       → Gain.  │
  │   (renders WAV + chain manifest)    │   .json    │   └─ builtin.output      → dest.   │
  └─────────────────────────────────────┘            └────────────────────────────────────┘
```

### 2.1 Data type

Nodes use ComfyUI's **native `AUDIO` type** so they interoperate with core nodes (LoadAudio, SaveAudio, …):

```python
{ "waveform": torch.FloatTensor[batch, channels, time], "sample_rate": int }
```

Every WAM 2 node additionally carries the chain description on the same dict (ignored by core nodes):

```python
{ ..., "wam2_chain": [ {"type": "builtin.sin_generator", "params": {...}}, ... ] }
```

### 2.2 Chain manifest (`format: "wam2-chain"`, version 1)

```json
{
  "format": "wam2-chain",
  "version": 1,
  "name": "wam2/output_00001",
  "sample_rate": 44100,
  "duration": 2.0,
  "nodes": [
    {"type": "builtin.sin_generator", "params": {"frequency": 220, "amplitude": 0.5, ...}},
    {"type": "builtin.echo",          "params": {"delay_seconds": 0.25, "feedback": 0.35, "mix": 0.3}},
    {"type": "wam2", "name": "simple-gain", "uri": "models/wam2/simple-gain",
     "descriptor": {"name": "Simple Gain", "vendor": "...", "version": "0.1.0",
                    "apiVersion": "2.0.0", "isInstrument": false},
     "params": {"gain_db": -3.0}, "offline_render": true},
    {"type": "builtin.level",  "params": {"gain_db": -6.0}},
    {"type": "builtin.output", "params": {"filename_prefix": "wam2/output"}}
  ]
}
```

- `builtin.*` stages render offline in Python and map to Web Audio primitives in the host.
- `wam2` stages reference a plugin folder under `models/wam2/` by URI; the browser host loads the real
  plugin (`index.js` + SDK) and inserts it into the live graph.

### 2.3 Offline rendering of `wam2` stages

WAMs are JS/WASM, so headless Python rendering cannot execute arbitrary plugins. Strategy (in order of
preference, per plugin folder):

1. **`render.py` fallback** — a plugin folder may ship a tiny Python renderer
   `render(waveform[C,T] float32, sample_rate, params: dict) -> np.ndarray[C,T]`. This is the documented
   convention for making a plugin renderable headlessly (the bundled `simple-gain` sample uses it).
2. **Pass-through + flag** — otherwise audio is passed through unchanged, the stage is marked
   `"offline_render": false`, and the real processing happens when the manifest is played in the WAM 2
   browser host. The loader surfaces this in its `plugin_info` output.
3. **Roadmap (M3): WASM DSP execution** — run Faust-compiled plugin WASM in Python via `wasmtime`
   (Faust WAM ABI: `getNumInputs/getNumOutputs/compute/...`), unlocking offline render for most
   community DSP plugins.

---

## 3. Node specifications

Category: `WAM 2`. Exactly five nodes:

| Node class | Display name | Inputs | Outputs | Offline behaviour |
|---|---|---|---|---|
| `WAMSinGenerator` | Sin Generator | `frequency` 440 Hz, `duration` 2.0 s, `sample_rate` 44100, `amplitude` 0.5, `channels` 1 | `AUDIO` | numpy sine synthesis |
| `WAMEcho` | Echo | `AUDIO`, `delay_seconds` 0.25, `feedback` 0.35, `mix` 0.3 | `AUDIO` | feedback comb delay (exact block recursion) |
| `WAMLevel` | Level | `AUDIO`, `gain_db` 0.0 | `AUDIO` | linear gain from dB |
| `WAMLoader` | WAM Loader | `AUDIO`, `plugin` (from `models/wam2/`), `params_json` `"{}"` | `AUDIO`, `plugin_info` (STRING) | `render.py` if present, else pass-through + flag |
| `WAMOutput` | Output | `AUDIO`, `filename_prefix` `"wam2/output"`, `export_chain` True | `report` (STRING), UI audio preview | writes PCM16 WAV + `*.chain.json` manifest |

Notes:

- `Echo` feedback is clamped to 0…0.95 to stay stable; `delay_seconds` ≥ 0.001.
- `WAMLoader.plugin` is a dynamic combo populated from the plugin store; `params_json` is forwarded to the
  plugin renderer and recorded in the manifest.
- `WAMOutput` is an `OUTPUT_NODE`; saves into ComfyUI's output directory (or `./output` standalone) and
  returns `{"ui": {"audio": [...]}, "result": (report,)}`.

## 4. Plugin store — `models/wam2/`

```
models/wam2/
├── README.md            # layout + authoring guide for plugin folders
└── simple-gain/         # bundled sample plugin
    ├── descriptor.json  # WAM 2 descriptor (required)
    ├── index.js         # WAM 2 ES module entry (used by the browser host)
    └── render.py        # optional offline renderer (Python convention)
```

Loader root resolution: `$COMFYUI_WAM2_MODELS_DIR` → `ComfyUI/models/wam2` (when running inside ComfyUI)
→ `<repo>/models/wam2`. Descriptor parsing supports both `descriptor.json` and `descriptor.js`
(`export default {...}` — extracted with a balanced-brace scanner).

## 5. Repository layout

```
├── __init__.py               # ComfyUI custom-node entry (NODE_CLASS_MAPPINGS)
├── comfyui_wam2/             # Python package
│   ├── audio.py              # AUDIO helpers (torch↔numpy, WAV IO)
│   ├── chain.py              # chain stages + manifest build/parse
│   ├── registry.py           # models/wam2 discovery + descriptor parsing
│   ├── dsp/                  # numpy DSP (sin, echo, level)
│   └── nodes/                # the five node classes
├── models/wam2/              # WAM plugin store (+ sample plugin)
├── web/                      # WAM 2 browser host (chain.json player)
├── examples/render_chain.py  # headless end-to-end demo
├── tests/                    # pytest suite
└── docs/DEVELOPMENT_PLAN.md  # this file
```

## 6. Milestones

- **M1 — Core audio pipeline** *(this iteration)*: AUDIO helpers, DSP kernels (sin/echo/level), the four
  built-in nodes, chain tracking, WAV + manifest export, tests.
- **M2 — WAM plugin store & loader** *(this iteration)*: `models/wam2/` convention, descriptor parsing
  (JSON + JS), dynamic loader node, `render.py` offline-render convention, sample plugin, tests.
- **M3 — WASM DSP runtime**: execute Faust-ABI plugin `dsp.wasm` via `wasmtime` for offline render;
  manifest records the wasm variant used.
- **M4 — Browser host polish** *(basics this iteration)*: chain.json player with native Web Audio mappings
  + SDK-based WAM loading; GUI embedding for loaded WAMs; transport/seek; import-map fallback for plugins
  with bare specifiers.
- **M5 — MIDI & instruments**: `isInstrument` chains, MIDI clip input node, event scheduling in the
  manifest (`wamEvents`), instrument offline render.
- **M6 — Ergonomics**: ComfyUI frontend widgets for WAM parameter introspection, chain round-trip
  (manifest → graph), batch rendering, audio preview nodes.

## 7. Testing strategy

- Pure-numpy unit tests for DSP kernels (impulse response of echo incl. feedback correctness vs. a naive
  per-sample reference, sine frequency via zero crossings, dB gain).
- Registry tests: discovery, `descriptor.json`/`descriptor.js` parsing, missing-plugin errors.
- Node tests: call each node's `FUNCTION` headlessly with numpy-backed AUDIO dicts; assert shapes, chain
  accumulation, manifest schema, WAV/header output, `render.py` execution.
- Integration: `examples/render_chain.py` renders Sin → Echo → WAMLoader(simple-gain) → Level → Output.
- CI-friendly: no torch/ComfyUI required (outputs are torch tensors only when torch is importable or the
  input was a torch tensor).

## 8. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Arbitrary WAMs cannot run in Python | honest pass-through + `offline_render` flag; manifest plays them in the browser host; M3 wasm runtime |
| Hyphenated repo name as Python package | root `__init__.py` imports via relative + absolute fallback, never crashes ComfyUI |
| Descriptor JS variants in the wild | balanced-brace JSON extraction; strict JSON path first; clear errors |
| Feedback delay divergence | clamp feedback ≤ 0.95; document |
| AUDIO dict compatibility across ComfyUI versions | only rely on `waveform` + `sample_rate`; extra `wam2_chain` key is additive |
