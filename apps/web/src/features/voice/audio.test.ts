import { describe, expect, it } from "vitest";
import {
  BargeInDetector,
  float32ToPcm16,
  pcm16BytesToFloat32,
  resampleTo16k,
} from "./audio";
import { INITIAL_VOICE_STATE, voiceReducer } from "./protocol";

describe("voice audio utilities", () => {
  it("downsamples 48kHz audio to 16kHz cleanly", () => {
    const input = new Float32Array(480).fill(0.5);
    const out = resampleTo16k(input, 48_000);
    expect(out.length).toBe(160);
    expect(out[0]).toBeCloseTo(0.5, 4);
  });

  it("round-trips Float32 -> PCM16 -> Float32 within quantization bounds", () => {
    const src = new Float32Array([-1, -0.5, 0, 0.5, 1]);
    const pcm = float32ToPcm16(src);
    const decoded = pcm16BytesToFloat32(pcm.buffer as ArrayBuffer);
    expect(decoded[0]).toBeCloseTo(-1, 3);
    expect(decoded[2]).toBeCloseTo(0, 4);
    expect(decoded[4]).toBeCloseTo(1, 3);
  });
});

describe("voice protocol reducer", () => {
  it("tracks ready state, transcripts, change updates, latency, and interruptions", () => {
    let state = voiceReducer(INITIAL_VOICE_STATE, { type: "connecting" });
    expect(state.status).toBe("connecting");

    state = voiceReducer(state, { type: "state", state: "ready" });
    expect(state.status).toBe("ready");

    state = voiceReducer(state, {
      type: "transcript",
      role: "assistant",
      text: "Shall I open a change record?",
      final: true,
    });
    expect(state.turns).toHaveLength(1);

    state = voiceReducer(state, {
      type: "change_updated",
      change_id: "chg_1",
      state: "evaluated",
      revision: 2,
    });
    expect(state.activeChangeId).toBe("chg_1");
    expect(state.activeRevision).toBe(2);

    state = voiceReducer(state, {
      type: "latency",
      turn: 1,
      first_audio_ms: 42,
      tool_ms: 15,
    });
    expect(state.lastLatencyMs).toBe(42);

    state = voiceReducer(state, { type: "interrupted" });
    expect(state.interruptCount).toBe(1);
  });
});

describe("barge-in", () => {
  const loud = new Float32Array(2048).fill(0.2);
  const quiet = new Float32Array(2048).fill(0.01);

  it("cuts Accord off once the person talks over it for a few frames", () => {
    const detector = new BargeInDetector(0.05, 3);
    expect(detector.hear(loud, true)).toBe(false);
    expect(detector.hear(loud, true)).toBe(false);
    expect(detector.hear(loud, true)).toBe(true);
  });

  it("ignores a single click, echo-level sound, and talking while Accord is silent", () => {
    const detector = new BargeInDetector(0.05, 3);
    expect(detector.hear(loud, true)).toBe(false);
    expect(detector.hear(quiet, true)).toBe(false);
    expect(detector.hear(loud, true)).toBe(false);
    expect(detector.hear(loud, true)).toBe(false);
    expect(detector.hear(loud, false)).toBe(false);
    expect(detector.hear(loud, true)).toBe(false);
  });
});
