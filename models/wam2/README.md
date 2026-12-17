# WAM 2 plugin store (`models/wam2/`)

Each **subfolder** here is one WAM 2 plugin, loaded by the **WAM Loader** node.
The folder layout follows the [WAM 2 distribution format](https://www.webaudiomodules.com/docs/intro/)
(the same folders you would serve from a web host):

```
models/wam2/<plugin-name>/
├── descriptor.json   # REQUIRED — WAM 2 descriptor (or descriptor.js, see below)
├── index.js          # entry ES module (default export: WebAudioModule subclass)
│                     # older plugins may use main.js
├── gui.js            # OPTIONAL — GUI factory (createElement(plugin) -> HTMLElement)
├── render.py         # OPTIONAL — offline renderer for ComfyUI (convention below)
└── dsp.wasm          # OPTIONAL — portable WASM DSP (used by milestone M3 runtime)
```

## Descriptor

`descriptor.json` is the standard WAM 2 descriptor object:

```json
{
  "name": "Simple Gain",
  "vendor": "you",
  "version": "0.1.0",
  "apiVersion": "2.0.0",
  "description": "What it does",
  "isInstrument": false,
  "hasAudioInput": true,
  "hasAudioOutput": true,
  "hasMidiInput": false,
  "hasMidiOutput": false,
  "keywords": ["gain"]
}
```

`descriptor.js` is also accepted (an ES module that exports the same object,
e.g. `export default { ... }`) — common in wam-community builds. It is parsed
by extracting the exported JSON object.

## Offline rendering (`render.py`) — optional

WAMs execute in the browser, so for **headless rendering inside ComfyUI** a
plugin folder may ship a tiny Python fallback:

```python
PARAMS = {"gain_db": {"default": 0.0, "min": -60.0, "max": 24.0}}  # documentation

def render(waveform, sample_rate, params):
    """waveform: numpy float32 [channels, time]; returns the same shape."""
    ...
```

- `params` is the dict the user typed into the WAM Loader node (`params_json`).
- If `render.py` is missing, the loader passes audio through unchanged and
  marks the stage `"offline_render": false` — the exported `*.chain.json`
  manifest still references the plugin by URI, and the bundled browser host
  (`web/`) runs the real WAM when playing the chain.

## Where the loader looks

1. `$COMFYUI_WAM2_MODELS_DIR` (explicit override)
2. `ComfyUI/models/wam2/` (when running inside ComfyUI)
3. `<this repo>/models/wam2/` (default)

Restart ComfyUI (or refresh node definitions) after adding a plugin so the
WAM Loader's plugin list updates.

## Bundled sample

`simple-gain/` is a complete demo plugin: WAM 2 descriptor + `index.js`
(runnable in the browser host) + `render.py` (renders offline at −∞…+24 dB via
`params_json`, e.g. `{"gain_db": -3}`).
