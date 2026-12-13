import type {
  CaptionCue,
  CaptureManifest,
  PlannedLowerThird,
  PlannedScene,
  PlannedSlice,
  PlannedZoom,
  SceneManifestEntry,
} from "./types";

export const FPS = 30;
export const WIDTH = 1920;
export const HEIGHT = 1080;
export const OPENING_SEC = 4;
export const CLOSING_SEC = 6;

/**
 * Target duration per scene tuned to match the voiceover timeline exactly
 * (4s intro + 140s scenes + 6s closing = 150s total).
 */
const SCENE_TARGET_SEC: Record<string, number> = {
  S01: 8,
  S02: 52,
  S03: 12,
  S04: 5,
  S05: 17,
  S06: 17,
  S07: 10,
  S08: 19,
};

/**
 * Exact narration lines and timestamps from out/voiceover.md.
 */
export const VOICEOVER_CUES: CaptionCue[] = [
  {
    startSec: 0,
    endSec: 8,
    text: "On a job site, plans change in a hallway conversation, and by billing day nobody agrees what was promised.",
  },
  {
    startSec: 8,
    endSec: 12,
    text: "Accord is one voice app for everyone in that change.",
  },
  {
    startSec: 12,
    endSec: 20,
    text: "Yogesh, the technician, just says what the customer wants.",
  },
  {
    startSec: 20,
    endSec: 35,
    text: "Accord asks before it opens anything, checks the agreement, and prices it from the rate card, never from the AI.",
  },
  {
    startSec: 35,
    endSec: 48,
    text: "Yogesh corrects the count, three units become four, and Accord keeps both versions.",
  },
  {
    startSec: 48,
    endSec: 57,
    text: "Swapping refrigerant is a safety call, so it goes to a human expert.",
  },
  {
    startSec: 57,
    endSec: 65,
    text: "The conversation is saved as a transcript, and the change opens with one tap.",
  },
  {
    startSec: 65,
    endSec: 80,
    text: 'Ibrahim, who is also the expert, sees only what the rules can\'t settle, says "accept it", and one tap records it.',
  },
  {
    startSec: 80,
    endSec: 90,
    text: "Arjun asks Accord what's waiting, and it reads it out.",
  },
  {
    startSec: 90,
    endSec: 98,
    text: "Arjun's limit is three thousand rupees, so the system stops the approval. Authority is checked, not trusted.",
  },
  {
    startSec: 98,
    endSec: 115,
    text: 'The client signs off this exact version and price. Ibrahim just says "approve it", checks the popup, and taps once.',
  },
  {
    startSec: 115,
    endSec: 125,
    text: "Only now does Yogesh post it, and every write to the work order, stock and billing is verified.",
  },
  {
    startSec: 125,
    endSec: 140,
    text: "Operations sees the systems change, every conversation, and the money from approved to paid.",
  },
  {
    startSec: 140,
    endSec: 149.5,
    text: "One sentence on site, to a posted, agreed change in minutes. That's Accord.",
  },
];

interface RawSubSlice {
  sourceStartSec: number;
  sourceEndSec: number;
  isWait: boolean;
  segmentIndex: number;
}

function splitSegmentByWaits(
  startSec: number,
  endSec: number,
  waits: { startMs: number; endMs: number }[],
  segmentIndex: number,
): RawSubSlice[] {
  const overlapping = waits
    .map((w) => ({
      start: Math.max(startSec, w.startMs / 1000),
      end: Math.min(endSec, w.endMs / 1000),
    }))
    .filter((w) => w.end - w.start > 3.0)
    .sort((a, b) => a.start - b.start);

  const merged: { start: number; end: number }[] = [];
  for (const w of overlapping) {
    const prev = merged[merged.length - 1];
    if (prev && w.start <= prev.end + 0.1) {
      prev.end = Math.max(prev.end, w.end);
    } else {
      merged.push({ ...w });
    }
  }

  const out: RawSubSlice[] = [];
  let cursor = startSec;
  for (const w of merged) {
    if (w.start > cursor + 0.08) {
      out.push({
        sourceStartSec: cursor,
        sourceEndSec: w.start,
        isWait: false,
        segmentIndex,
      });
    }
    out.push({
      sourceStartSec: w.start,
      sourceEndSec: w.end,
      isWait: true,
      segmentIndex,
    });
    cursor = w.end;
  }
  if (endSec > cursor + 0.08) {
    out.push({
      sourceStartSec: cursor,
      sourceEndSec: endSec,
      isWait: false,
      segmentIndex,
    });
  }
  return out;
}

function planSingleScene(
  scene: SceneManifestEntry,
  sceneStartFrame: number,
): PlannedScene {
  const targetSec = SCENE_TARGET_SEC[scene.id] ?? scene.targetDurationSec;
  const maxSourceSec =
    scene.actualDurationSec && scene.actualDurationSec > 0.5
      ? scene.actualDurationSec - 0.12
      : Number.POSITIVE_INFINITY;

  const rawSlices: RawSubSlice[] = [];
  scene.segments.forEach((seg, segIdx) => {
    const s = Math.max(0, seg.startMs / 1000);
    const e = Math.min(maxSourceSec, seg.endMs / 1000);
    if (e > s + 0.15) {
      rawSlices.push(...splitSegmentByWaits(s, e, scene.waits, segIdx));
    }
  });

  if (rawSlices.length === 0) {
    rawSlices.push({
      sourceStartSec: 0,
      sourceEndSec: Math.min(
        maxSourceSec === Number.POSITIVE_INFINITY ? targetSec : maxSourceSec,
        targetSec,
      ),
      isWait: false,
      segmentIndex: 0,
    });
  }

  const waitOutSec = rawSlices
    .filter((s) => s.isWait)
    .reduce((acc, s) => acc + (s.sourceEndSec - s.sourceStartSec) / 4, 0);
  const rawNormalSec = rawSlices
    .filter((s) => !s.isWait)
    .reduce((acc, s) => acc + (s.sourceEndSec - s.sourceStartSec), 0);

  const targetNormalSec = Math.max(2, targetSec - waitOutSec);
  const normalRate =
    rawNormalSec > 0 ? Math.max(0.65, Math.min(2.6, rawNormalSec / targetNormalSec)) : 1;

  const targetTotalFrames = Math.round(targetSec * FPS);
  const slices: PlannedSlice[] = [];
  const lowerThirds: PlannedLowerThird[] = [];
  const seenSegments = new Set<number>();

  let frameCursor = 0;
  const sourceToOutFrame = (sourceSec: number): number => {
    for (const sl of slices) {
      if (sourceSec >= sl.sourceStartSec && sourceSec <= sl.sourceEndSec) {
        const offsetSec = (sourceSec - sl.sourceStartSec) / sl.playbackRate;
        return sl.outStartFrame + Math.round(offsetSec * FPS);
      }
    }
    // Nearest slice fallback
    let bestFrame = Math.floor(targetTotalFrames * 0.5);
    let bestDist = Number.POSITIVE_INFINITY;
    for (const sl of slices) {
      const dist = Math.min(
        Math.abs(sourceSec - sl.sourceStartSec),
        Math.abs(sourceSec - sl.sourceEndSec),
      );
      if (dist < bestDist) {
        bestDist = dist;
        bestFrame =
          sourceSec < sl.sourceStartSec
            ? sl.outStartFrame
            : sl.outStartFrame + sl.outDurationFrames;
      }
    }
    return bestFrame;
  };

  for (let i = 0; i < rawSlices.length; i++) {
    const raw = rawSlices[i];
    const rate = raw.isWait ? 4 : normalRate;
    const rawFrames = Math.max(
      1,
      Math.round(((raw.sourceEndSec - raw.sourceStartSec) / rate) * FPS),
    );

    if (!seenSegments.has(raw.segmentIndex) && scene.segments[raw.segmentIndex]) {
      seenSegments.add(raw.segmentIndex);
      const seg = scene.segments[raw.segmentIndex];
      lowerThirds.push({
        startFrame: frameCursor + 6,
        durationFrames: 3 * FPS,
        persona: seg.persona,
        role: seg.role,
      });
    }

    slices.push({
      sourceStartSec: raw.sourceStartSec,
      sourceEndSec: raw.sourceEndSec,
      playbackRate: rate,
      isWait: raw.isWait,
      outStartFrame: frameCursor,
      outDurationFrames: rawFrames,
    });
    frameCursor += rawFrames;
  }

  // Adjust last slice by a few frames so rounding matches targetTotalFrames cleanly
  if (slices.length > 0 && Math.abs(frameCursor - targetTotalFrames) <= 18) {
    const last = slices[slices.length - 1];
    const adjusted = Math.max(10, last.outDurationFrames + (targetTotalFrames - frameCursor));
    const delta = adjusted - last.outDurationFrames;
    last.outDurationFrames = adjusted;
    frameCursor += delta;
  }

  const outDurationFrames = frameCursor;

  const zoomDuration = 3 * FPS; // 3 seconds ease-in-out
  const zooms: PlannedZoom[] = scene.zooms.map((z) => {
    const mapped = sourceToOutFrame(z.atMs / 1000);
    const start = Math.max(
      0,
      Math.min(outDurationFrames - zoomDuration, mapped - 8),
    );
    return {
      startFrame: start,
      durationFrames: Math.min(zoomDuration, outDurationFrames),
      label: z.label,
    };
  });

  return {
    id: scene.id,
    title: scene.title,
    file: scene.file,
    outStartFrame: sceneStartFrame,
    outDurationFrames,
    slices,
    lowerThirds,
    zooms,
  };
}

export interface TimelinePlan {
  openingFrames: number;
  closingFrames: number;
  closingStartFrame: number;
  totalFrames: number;
  scenes: PlannedScene[];
}

export function buildTimeline(manifest: CaptureManifest): TimelinePlan {
  const openingFrames = OPENING_SEC * FPS;
  const closingFrames = CLOSING_SEC * FPS;
  let cursor = openingFrames;

  const scenes: PlannedScene[] = [];
  for (const entry of manifest.scenes) {
    const planned = planSingleScene(entry, cursor);
    scenes.push(planned);
    cursor += planned.outDurationFrames;
  }

  const closingStartFrame = cursor;
  const totalFrames = closingStartFrame + closingFrames;

  return {
    openingFrames,
    closingFrames,
    closingStartFrame,
    totalFrames,
    scenes,
  };
}
