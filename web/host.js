// comfyui-wasm2 — WAM 2 chain host.
// Replays a "wam2-chain" manifest (from the ComfyUI Output node):
//   builtin.* stages -> native Web Audio primitives
//   wam2 stages      -> real WAM 2 plugins loaded from models/wam2/
//
// WAMs with bare "@webaudiomodules/sdk" imports need either a bundled build
// or an import map in this page; the bundled sample plugin imports the SDK
// from a CDN URL so it works out of the box.

import { initializeWamHost } from "https://esm.sh/@webaudiomodules/sdk";

const MAX_FEEDBACK = 0.95;
const ECHO_TAIL_SECONDS = 1.5;

const els = {
  file: document.getElementById("chainFile"),
  base: document.getElementById("pluginBase"),
  play: document.getElementById("playBtn"),
  stop: document.getElementById("stopBtn"),
  stages: document.getElementById("stages"),
  log: document.getElementById("log"),
};

let manifest = null;
let audioCtx = null;
let activeChain = null;

function log(msg) {
  els.log.textContent += msg + "\n";
  els.log.scrollTop = els.log.scrollHeight;
}

function validateManifest(m) {
  if (!m || typeof m !== "object") throw new Error("manifest must be a JSON object");
  if (m.format !== "wam2-chain") throw new Error(`unknown manifest format: ${m.format}`);
  if (!Array.isArray(m.nodes)) throw new Error("manifest missing 'nodes' array");
  if (!Number.isInteger(m.sample_rate) || m.sample_rate <= 0) {
    throw new Error("manifest missing positive integer 'sample_rate'");
  }
  return m;
}

function fmtParams(params) {
  return Object.entries(params || {})
    .map(([k, v]) => `${k}=${v}`)
    .join(" ");
}

function renderStageList() {
  els.stages.innerHTML = "";
  for (const stage of manifest.nodes) {
    const li = document.createElement("li");
    let html = `<b>${stage.type}</b>`;
    if (stage.type === "wam2") {
      html += ` <span class="tag wam">${stage.name || stage.uri}</span>`;
      if (stage.offline_render === false) {
        html += ` <span class="tag warn">offline render skipped — playing live here</span>`;
      }
    }
    html += ` <span class="params">${fmtParams(stage.params)}</span>`;
    li.innerHTML = html;
    els.stages.appendChild(li);
  }
}

// --------------------------------------------------------------------- //
// Stage builders — each returns { input, output, sources }
// sources: AudioScheduledSourceNodes, started by buildChain
// --------------------------------------------------------------------- //

function buildSin(ctx, params) {
  const osc = ctx.createOscillator();
  osc.type = "sine";
  osc.frequency.value = params.frequency ?? 440;
  const gain = ctx.createGain();
  gain.gain.value = params.amplitude ?? 0.5;
  osc.connect(gain);
  return {
    input: gain,
    output: gain,
    sources: [{ node: osc, duration: params.duration ?? 1 }],
  };
}

function buildEcho(ctx, params) {
  const delay = ctx.createDelay(Math.max(params.delay_seconds ?? 0.25, 0.01) + 1);
  delay.delayTime.value = params.delay_seconds ?? 0.25;
  const feedback = ctx.createGain();
  feedback.gain.value = Math.min(params.feedback ?? 0.35, MAX_FEEDBACK);
  const mix = params.mix ?? 0.3;
  const dry = ctx.createGain();
  dry.gain.value = 1 - mix;
  const wet = ctx.createGain();
  wet.gain.value = mix;
  const input = ctx.createGain();
  const output = ctx.createGain();
  input.connect(dry).connect(output);
  input.connect(delay);
  delay.connect(feedback).connect(delay);
  delay.connect(wet).connect(output);
  return { input, output, sources: [] };
}

function buildLevel(ctx, params) {
  const gain = ctx.createGain();
  gain.gain.value = Math.pow(10, (params.gain_db ?? 0) / 20);
  return { input: gain, output: gain, sources: [] };
}

async function buildWam(ctx, groupId, stage, base) {
  const rel = `${base}${stage.uri}/index.js`;
  const url = new URL(rel, location.href).href;
  log(`loading WAM ${stage.name || stage.uri} from ${url}`);
  const mod = await import(url);
  const WAM = mod.default;
  if (typeof WAM !== "function" || !WAM.isWebAudioModuleConstructor) {
    throw new Error(`${rel} does not export a WebAudioModule constructor`);
  }
  const plugin = await WAM.createInstance(groupId, ctx);
  if (stage.params && typeof plugin.setState === "function") {
    try {
      const state = { ...(typeof plugin.getState === "function" ? plugin.getState() : {}) };
      plugin.setState({ ...state, ...stage.params });
    } catch (err) {
      log(`warning: could not apply params to ${stage.name}: ${err.message}`);
    }
  }
  return { input: plugin.audioNode, output: plugin.audioNode, sources: [], plugin };
}

async function buildChain(ctx, m, base) {
  const [groupId] = await initializeWamHost(ctx);
  const stages = m.nodes.filter((n) => n.type !== "builtin.output");
  if (stages.length === 0) throw new Error("manifest has no stages");
  const hasSource = stages.some(
    (n) => n.type === "builtin.sin_generator" || (n.type === "wam2" && n.descriptor?.isInstrument)
  );
  if (!hasSource) {
    log("note: chain has no source stage (sin generator / instrument) — output will be silent");
  }

  let head = null;
  let tail = null;
  const built = [];
  for (const stage of stages) {
    let node;
    switch (stage.type) {
      case "builtin.sin_generator":
        node = buildSin(ctx, stage.params);
        break;
      case "builtin.echo":
        node = buildEcho(ctx, stage.params);
        break;
      case "builtin.level":
        node = buildLevel(ctx, stage.params);
        break;
      case "wam2":
        node = await buildWam(ctx, groupId, stage, base);
        break;
      default:
        throw new Error(`unknown stage type: ${stage.type}`);
    }
    if (!head) head = node.input;
    if (tail) tail.connect(node.input);
    tail = node.output;
    built.push(node);
  }
  tail.connect(ctx.destination);

  // start scheduled sources now (Play is a user gesture, so the context runs)
  for (const node of built) {
    for (const { node: src, duration } of node.sources) {
      src.start();
      src.stop(ctx.currentTime + duration + ECHO_TAIL_SECONDS);
    }
  }

  return {
    stop() {
      for (const node of built) {
        for (const { node: src } of node.sources) {
          try { src.stop(); } catch { /* not started / already stopped */ }
          try { src.disconnect(); } catch { /* already gone */ }
        }
        try { node.input.disconnect(); } catch { /* already gone */ }
        try { node.output.disconnect(); } catch { /* already gone */ }
        if (node.plugin && typeof node.plugin.dispose === "function") node.plugin.dispose();
      }
    },
  };
}

// --------------------------------------------------------------------- //
// UI wiring
// --------------------------------------------------------------------- //

els.file.addEventListener("change", async () => {
  const file = els.file.files[0];
  if (!file) return;
  try {
    manifest = validateManifest(JSON.parse(await file.text()));
    renderStageList();
    els.play.disabled = false;
    log(`loaded ${file.name}: ${manifest.nodes.length} stage(s), ${manifest.sample_rate} Hz`
      + (manifest.duration ? `, ${manifest.duration}s` : ""));
  } catch (err) {
    manifest = null;
    els.play.disabled = true;
    log(`error: ${err.message}`);
  }
});

els.play.addEventListener("click", async () => {
  if (!manifest) return;
  try {
    activeChain?.stop();
    await audioCtx?.close();
    audioCtx = new AudioContext({ sampleRate: manifest.sample_rate });
    await audioCtx.resume();
    activeChain = await buildChain(audioCtx, manifest, els.base.value || "../");
    log("playing chain…");
    els.stop.disabled = false;
  } catch (err) {
    log(`error: ${err.message}`);
  }
});

els.stop.addEventListener("click", async () => {
  activeChain?.stop();
  activeChain = null;
  await audioCtx?.close();
  audioCtx = null;
  els.stop.disabled = true;
  log("stopped.");
});
