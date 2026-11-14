// Svaara recorder: captures raw PCM with the Web Audio API and encodes a
// 16 kHz mono 16-bit WAV in the browser. This avoids MediaRecorder entirely,
// whose output format differs between iOS Safari (mp4/aac), Chrome (webm/opus)
// and Firefox (ogg) - every device uploads the same lossless format.
"use strict";

const TARGET_RATE = 16000;

export class WavRecorder {
  constructor({ onLevel } = {}) {
    this.onLevel = onLevel || (() => {});
    this.chunks = [];
    this.recording = false;
  }

  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
    const Ctx = window.AudioContext || window.webkitAudioContext;
    this.ctx = new Ctx();
    if (this.ctx.state === "suspended") await this.ctx.resume();
    this.rate = this.ctx.sampleRate;
    this.source = this.ctx.createMediaStreamSource(this.stream);
    this.chunks = [];
    const push = (data) => {
      if (!this.recording) return;
      this.chunks.push(data);
      let peak = 0;
      for (let i = 0; i < data.length; i += 4) { const v = Math.abs(data[i]); if (v > peak) peak = v; }
      this.onLevel(peak);
    };
    try {
      await this.ctx.audioWorklet.addModule("/static/js/recorder-worklet.js");
      this.node = new AudioWorkletNode(this.ctx, "capture-processor");
      this.node.port.onmessage = (e) => push(e.data);
    } catch (_) {
      // older iOS: ScriptProcessor fallback
      this.node = this.ctx.createScriptProcessor(4096, 1, 1);
      this.node.onaudioprocess = (e) => push(new Float32Array(e.inputBuffer.getChannelData(0)));
    }
    this.mute = this.ctx.createGain();
    this.mute.gain.value = 0;
    this.source.connect(this.node);
    this.node.connect(this.mute).connect(this.ctx.destination);
    this.recording = true;
    this.startIndex = 0;
  }

  /** Discard everything captured so far (used after the on-screen countdown). */
  markStart() { this.startIndex = this.chunks.length; }

  async stop() {
    this.recording = false;
    try { this.source.disconnect(); this.node.disconnect(); } catch (_) {}
    if (this.stream) this.stream.getTracks().forEach((t) => t.stop());
    if (this.ctx) await this.ctx.close();
    const chunks = this.chunks.slice(this.startIndex || 0);
    const total = chunks.reduce((n, c) => n + c.length, 0);
    const pcm = new Float32Array(total);
    let off = 0;
    for (const c of chunks) { pcm.set(c, off); off += c.length; }
    const down = downsample(pcm, this.rate, TARGET_RATE);
    return { blob: encodeWav(down, TARGET_RATE), seconds: down.length / TARGET_RATE };
  }
}

// Anti-aliased downsampling: average over each output sample's input window.
export function downsample(input, fromRate, toRate) {
  if (fromRate === toRate) return input;
  const ratio = fromRate / toRate;
  const out = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = start; j < end; j++) sum += input[j];
    out[i] = sum / Math.max(1, end - start);
  }
  return out;
}

export function encodeWav(samples, rate) {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); str(8, "WAVE");
  str(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  str(36, "data"); v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buf], { type: "audio/wav" });
}
