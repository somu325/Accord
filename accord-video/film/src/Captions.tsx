import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FONT_FAMILY } from "./Background";
import { VOICEOVER_CUES } from "./script";

/**
 * Narration captions: bottom-centre, white text on 70% ink pill, max 2 lines.
 */
export const Captions: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentSec = frame / fps;

  const activeCue = VOICEOVER_CUES.find(
    (cue) => currentSec >= cue.startSec && currentSec < cue.endSec,
  );
  if (!activeCue) {
    return null;
  }

  const cueStartFrame = activeCue.startSec * fps;
  const cueEndFrame = activeCue.endSec * fps;
  const fadeFrames = 8;

  const opacity = interpolate(
    frame,
    [
      cueStartFrame,
      cueStartFrame + fadeFrames,
      cueEndFrame - fadeFrames,
      cueEndFrame,
    ],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: 30,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          maxWidth: 1180,
          padding: "14px 28px",
          borderRadius: 16,
          backgroundColor: "rgba(22, 24, 29, 0.72)",
          color: "#ffffff",
          fontFamily: FONT_FAMILY,
          fontSize: 27,
          fontWeight: 500,
          lineHeight: 1.35,
          textAlign: "center",
          letterSpacing: "-0.01em",
          opacity,
          boxShadow: "0 10px 28px rgba(0, 0, 0, 0.20)",
          display: "-webkit-box",
          WebkitLineClamp: 2,
          WebkitBoxOrient: "vertical",
          overflow: "hidden",
        }}
      >
        {activeCue.text}
      </div>
    </AbsoluteFill>
  );
};
