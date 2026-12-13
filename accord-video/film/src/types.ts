export interface WaitInterval {
  startMs: number;
  endMs: number;
}

export interface ZoomMarker {
  atMs: number;
  label: string;
}

export interface SceneSegment {
  startMs: number;
  endMs: number;
  persona: string;
  role: string;
}

export interface SceneManifestEntry {
  id: string;
  title: string;
  file: string;
  targetDurationSec: number;
  actualDurationSec?: number;
  segments: SceneSegment[];
  waits: WaitInterval[];
  zooms: ZoomMarker[];
  usedFallback?: boolean;
}

export interface CaptureManifest {
  capturedAt: string;
  appUrl: string;
  viewport: { width: number; height: number };
  scenes: SceneManifestEntry[];
}

export interface CaptionCue {
  startSec: number;
  endSec: number;
  text: string;
}

export interface PlannedSlice {
  sourceStartSec: number;
  sourceEndSec: number;
  playbackRate: number;
  isWait: boolean;
  outStartFrame: number;
  outDurationFrames: number;
}

export interface PlannedLowerThird {
  startFrame: number;
  durationFrames: number;
  persona: string;
  role: string;
}

export interface PlannedZoom {
  startFrame: number;
  durationFrames: number;
  label: string;
}

export interface PlannedScene {
  id: string;
  title: string;
  file: string;
  outStartFrame: number;
  outDurationFrames: number;
  slices: PlannedSlice[];
  lowerThirds: PlannedLowerThird[];
  zooms: PlannedZoom[];
}
