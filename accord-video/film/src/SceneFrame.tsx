import React from "react";
import {
  AbsoluteFill,
  Easing,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FONT_FAMILY, INK } from "./Background";
import type { PlannedLowerThird, PlannedScene, PlannedZoom } from "./types";

const LowerThirdPill: React.FC<{ item: PlannedLowerThird; frame: number }> = ({
  item,
  frame,
}) => {
  const local = frame - item.startFrame;
  if (local < 0 || local > item.durationFrames) {
    return null;
  }

  const fadeIn = interpolate(local, [0, 14], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const fadeOut = interpolate(
    local,
    [item.durationFrames - 14, item.durationFrames],
    [1, 0],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.in(Easing.cubic),
    },
  );
  const opacity = fadeIn * fadeOut;
  const translateY = (1 - fadeIn) * 14;

  return (
    <div
      style={{
        position: "absolute",
        left: 68,
        bottom: 118,
        backgroundColor: INK,
        color: "#ffffff",
        fontFamily: FONT_FAMILY,
        fontSize: 24,
        fontWeight: 600,
        letterSpacing: "-0.01em",
        padding: "12px 24px",
        borderRadius: 999,
        boxShadow: "0 12px 32px rgba(15, 23, 42, 0.28)",
        border: "1px solid rgba(255, 255, 255, 0.14)",
        display: "flex",
        alignItems: "center",
        gap: 10,
        opacity,
        transform: `translateY(${translateY}px)`,
        zIndex: 20,
      }}
    >
      <span>{item.persona}</span>
      <span style={{ opacity: 0.45 }}>·</span>
      <span style={{ fontWeight: 400, opacity: 0.9 }}>{item.role}</span>
    </div>
  );
};

function computeZoom(
  zooms: PlannedZoom[],
  frame: number,
): { scale: number; originY: string } {
  let scale = 1;
  let originY = "55%";
  for (const z of zooms) {
    const local = frame - z.startFrame;
    if (local >= 0 && local <= z.durationFrames) {
      const ramp = Math.min(20, Math.floor(z.durationFrames / 3));
      const inPart = interpolate(local, [0, ramp], [1, 1.35], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
        easing: Easing.inOut(Easing.cubic),
      });
      const outPart = interpolate(
        local,
        [z.durationFrames - ramp, z.durationFrames],
        [1.35, 1],
        {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
          easing: Easing.inOut(Easing.cubic),
        },
      );
      const current = local < z.durationFrames - ramp ? inPart : outPart;
      if (current > scale) {
        scale = current;
        // Bottom sheets (S03, S06) and lower banners (S05, S07) sit lower in the phone column
        if (/popup|Confirm|Approve this/i.test(z.label)) {
          originY = "82%";
        } else if (/banner|Posted/i.test(z.label)) {
          originY = "76%";
        } else {
          originY = "62%";
        }
      }
    }
  }
  return { scale, originY };
}

/**
 * Renders one scene centred inside 1920x1080 with 40px margin, 24px rounded corners,
 * soft shadow, 4x wait speed-up with top-right ⏩ badge, 1.0->1.35 zoom moments,
 * and 3s bottom-left persona lower-thirds.
 */
export const SceneFrame: React.FC<{ scene: PlannedScene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const { scale: zoomScale, originY } = computeZoom(scene.zooms, frame);
  const activeSlice = scene.slices.find(
    (s) =>
      frame >= s.outStartFrame &&
      frame < s.outStartFrame + s.outDurationFrames,
  );
  const isFastForward = Boolean(activeSlice?.isWait);

  // Smooth 6-frame cross-fade in/out on scene boundaries
  const sceneOpacity = interpolate(
    frame,
    [0, 6, Math.max(7, durationInFrames - 6), durationInFrames],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  const src = staticFile(scene.file);

  // 1440x900 clip (16:10) fitted into 1920x1080 with >= 40px margin -> 1600x1000
  const frameWidth = 1600;
  const frameHeight = 1000;

  return (
    <AbsoluteFill
      style={{
        justifyContent: "center",
        alignItems: "center",
        opacity: sceneOpacity,
      }}
    >
      <div
        style={{
          width: frameWidth,
          height: frameHeight,
          borderRadius: 24,
          overflow: "hidden",
          boxShadow:
            "0 28px 80px rgba(15, 23, 42, 0.18), 0 4px 16px rgba(15, 23, 42, 0.08)",
          border: "1px solid rgba(255, 255, 255, 0.72)",
          position: "relative",
          backgroundColor: "#eef3f4",
        }}
      >
        <div
          style={{
            width: "100%",
            height: "100%",
            transform: `scale(${zoomScale})`,
            transformOrigin: `50% ${originY}`,
            willChange: "transform",
          }}
        >
          {scene.slices.map((slice, idx) => (
            <Sequence
              key={`${scene.id}-slice-${idx}`}
              from={slice.outStartFrame}
              durationInFrames={slice.outDurationFrames}
            >
              <OffthreadVideo
                src={src}
                startFrom={Math.round(slice.sourceStartSec * fps)}
                endAt={Math.round(slice.sourceEndSec * fps)}
                playbackRate={slice.playbackRate}
                muted
                style={{
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                }}
              />
            </Sequence>
          ))}
        </div>

        {/* 4x fast-forward badge for waits > 3 s */}
        {isFastForward && (
          <div
            style={{
              position: "absolute",
              top: 24,
              right: 24,
              backgroundColor: "rgba(22, 24, 29, 0.80)",
              color: "#ffffff",
              fontFamily: FONT_FAMILY,
              fontSize: 22,
              fontWeight: 600,
              padding: "8px 16px",
              borderRadius: 999,
              boxShadow: "0 8px 20px rgba(0, 0, 0, 0.22)",
              display: "flex",
              alignItems: "center",
              gap: 6,
              zIndex: 15,
            }}
          >
            <span>⏩</span>
            <span>4×</span>
          </div>
        )}
      </div>

      {/* Persona lower-thirds */}
      {scene.lowerThirds.map((lt, idx) => (
        <LowerThirdPill key={`${scene.id}-lt-${idx}`} item={lt} frame={frame} />
      ))}
    </AbsoluteFill>
  );
};
