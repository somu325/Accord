export const CAPTURE_SAMPLE_RATE = 16_000;
export const PLAYBACK_SAMPLE_RATE = 24_000;
const PLAYBACK_LEAD_SECONDS = 0.06;

export function resampleTo16k(
  samples: Float32Array,
  inputSampleRate: number,
): Float32Array {
  if (inputSampleRate === CAPTURE_SAMPLE_RATE || samples.length === 0) {
    return new Float32Array(samples);
  }
  const ratio = inputSampleRate / CAPTURE_SAMPLE_RATE;
  const outputLength = Math.max(1, Math.floor(samples.length / ratio));
  const out = new Float32Array(outputLength);
  for (let i = 0; i < outputLength; i += 1) {
    const srcIdx = i * ratio;
    const low = Math.floor(srcIdx);
    const high = Math.min(samples.length - 1, low + 1);
    const frac = srcIdx - low;
    out[i] = samples[low] * (1 - frac) + samples[high] * frac;
  }
  return out;
}

export function float32ToPcm16(samples: Float32Array): Int16Array {
  const out = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    out[i] =
      clamped < 0 ? Math.round(clamped * 0x8000) : Math.round(clamped * 0x7fff);
  }
  return out;
}

export function pcm16BytesToFloat32(buffer: ArrayBuffer): Float32Array {
  const view = new Int16Array(buffer);
  const out = new Float32Array(view.length);
  for (let i = 0; i < view.length; i += 1) {
    out[i] = view[i] / 0x8000;
  }
  return out;
}

export class Pcm24kPlayer {
  private ctx: AudioContext | null = null;
  private nextStartTime = 0;
  private activeSources = new Set<AudioBufferSourceNode>();

  private ensureContext(): AudioContext | null {
    if (typeof window === "undefined" || typeof AudioContext === "undefined") {
      return null;
    }
    if (!this.ctx) {
      this.ctx = new AudioContext({ sampleRate: PLAYBACK_SAMPLE_RATE });
    }
    return this.ctx;
  }

  enqueue(pcm24kBuffer: ArrayBuffer): void {
    const ctx = this.ensureContext();
    if (!ctx || pcm24kBuffer.byteLength < 2) return;
    const floats = pcm16BytesToFloat32(pcm24kBuffer);
    const audioBuffer = ctx.createBuffer(
      1,
      floats.length,
      PLAYBACK_SAMPLE_RATE,
    );
    audioBuffer.getChannelData(0).set(floats);

    const source = ctx.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(ctx.destination);
    // When playback has run dry, start the new reply a moment ahead so the next chunks,
    // which arrive in bursts over the network, join it without gaps or clicks.
    const startAt =
      this.nextStartTime > ctx.currentTime
        ? this.nextStartTime
        : ctx.currentTime + PLAYBACK_LEAD_SECONDS;
    source.start(startAt);
    this.nextStartTime = startAt + audioBuffer.duration;
    this.activeSources.add(source);
    source.onended = () => {
      this.activeSources.delete(source);
    };
  }

  /** True while queued speech is still coming out of the speaker. */
  isPlaying(): boolean {
    return this.ctx !== null && this.nextStartTime > this.ctx.currentTime;
  }

  flush(): void {
    for (const source of this.activeSources) {
      try {
        source.stop();
      } catch {
        // Ignore already-stopped nodes
      }
    }
    this.activeSources.clear();
    if (this.ctx) {
      this.nextStartTime = this.ctx.currentTime;
    }
  }

  close(): void {
    this.flush();
    if (this.ctx) {
      void this.ctx.close();
      this.ctx = null;
    }
  }
}

/** Loudness of one mic frame (root mean square, 0..1). */
export function rms(samples: Float32Array): number {
  if (samples.length === 0) return 0;
  let sum = 0;
  for (let i = 0; i < samples.length; i += 1) sum += samples[i] * samples[i];
  return Math.sqrt(sum / samples.length);
}

/**
 * Hears the person start talking over Accord. The browser's echo cancellation removes most of
 * Accord's own voice from the mic, so a few loud frames in a row mean a person is speaking.
 */
export class BargeInDetector {
  private loudFrames = 0;

  constructor(
    private readonly threshold = 0.05,
    private readonly framesNeeded = 4,
  ) {}

  /** Feed one mic frame; true once the person has spoken over playback long enough. */
  hear(samples: Float32Array, accordSpeaking: boolean): boolean {
    if (!accordSpeaking) {
      this.loudFrames = 0;
      return false;
    }
    this.loudFrames = rms(samples) >= this.threshold ? this.loudFrames + 1 : 0;
    if (this.loudFrames >= this.framesNeeded) {
      this.loudFrames = 0;
      return true;
    }
    return false;
  }
}
