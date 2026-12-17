// Simple Gain — minimal WAM 2 plugin (demo for comfyui-wasm2).
// Runs in any WAM 2 host, e.g. the bundled web/host.js chain player.
// The SDK is imported from a CDN URL so this file works without a bundler;
// plugins with bare "@webaudiomodules/sdk" imports need an import map in the host.

import { WebAudioModule } from "https://esm.sh/@webaudiomodules/sdk";

export default class SimpleGainPlugin extends WebAudioModule {
  static descriptor = {
    name: "Simple Gain",
    vendor: "comfyui-wasm2",
    version: "0.1.0",
    apiVersion: "2.0.0",
    isInstrument: false,
    hasAudioInput: true,
    hasAudioOutput: true,
    hasMidiInput: false,
    hasMidiOutput: false,
  };

  _gainNode = null;

  async createAudioNode(options = {}) {
    // A plain GainNode is a valid WamNode backend (see webaudiomodules/sdk examples)
    this._gainNode = new GainNode(this.audioContext, options);
    return this._gainNode;
  }

  getParameterInfo() {
    return [
      {
        id: "gain_db",
        name: "Gain",
        label: "dB",
        type: "float",
        minValue: -60,
        maxValue: 24,
        defaultValue: 0,
      },
    ];
  }

  getState() {
    const g = this._gainNode ? this._gainNode.gain.value : 1;
    return { gain_db: 20 * Math.log10(Math.max(g, 1e-6)) };
  }

  setState(state) {
    if (state && typeof state.gain_db === "number" && this._gainNode) {
      this._gainNode.gain.value = Math.pow(10, state.gain_db / 20);
    }
  }
}
