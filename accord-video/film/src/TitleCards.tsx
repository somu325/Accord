import React from "react";
import {
  AbsoluteFill,
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { AccordBackground, FONT_FAMILY, INK, TEAL } from "./Background";

/**
 * Opening title card (4 s):
 * "Accord" (teal #0f766e), subtitle "Say what changed. Accord gets it agreed."
 */
export const OpeningCard: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const titleSpring = spring({
    frame,
    fps,
    config: { damping: 18, stiffness: 110, mass: 0.9 },
  });
  const subSpring = spring({
    frame: Math.max(0, frame - 14),
    fps,
    config: { damping: 20, stiffness: 100, mass: 0.9 },
  });

  const fadeOut = interpolate(
    frame,
    [durationInFrames - 18, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) },
  );

  return (
    <AbsoluteFill>
      <AccordBackground />
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
          paddingBottom: 70,
          opacity: fadeOut,
          fontFamily: FONT_FAMILY,
        }}
      >
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 24,
            background: "rgba(255, 255, 255, 0.56)",
            backdropFilter: "blur(24px)",
            border: "1px solid rgba(255, 255, 255, 0.78)",
            borderRadius: 32,
            padding: "64px 96px",
            boxShadow: "0 24px 64px rgba(15, 23, 42, 0.10)",
            transform: `translateY(${(1 - titleSpring) * 28}px) scale(${0.96 + titleSpring * 0.04})`,
            opacity: titleSpring,
          }}
        >
          <div
            style={{
              fontSize: 108,
              fontWeight: 800,
              letterSpacing: "-0.04em",
              color: TEAL,
              lineHeight: 1.05,
            }}
          >
            Accord
          </div>
          <div
            style={{
              fontSize: 36,
              fontWeight: 500,
              color: INK,
              letterSpacing: "-0.015em",
              opacity: subSpring,
              transform: `translateY(${(1 - subSpring) * 16}px)`,
            }}
          >
            Say what changed. Accord gets it agreed.
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/**
 * Closing card (6 s):
 * "Say it. Accord prepares it. One tap agrees it." Then "Accord".
 */
export const ClosingCard: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const taglineIn = spring({
    frame,
    fps,
    config: { damping: 18, stiffness: 105 },
  });
  const taglineOut = interpolate(frame, [88, 108], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.inOut(Easing.cubic),
  });

  const logoIn = spring({
    frame: Math.max(0, frame - 98),
    fps,
    config: { damping: 18, stiffness: 110 },
  });

  const endFade = interpolate(
    frame,
    [durationInFrames - 15, durationInFrames],
    [1, 0.92],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  return (
    <AbsoluteFill>
      <AccordBackground />
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
          paddingBottom: 70,
          fontFamily: FONT_FAMILY,
          opacity: endFade,
        }}
      >
        {/* Phase 1: tagline */}
        <div
          style={{
            position: "absolute",
            textAlign: "center",
            maxWidth: 1360,
            padding: "56px 84px",
            background: "rgba(255, 255, 255, 0.56)",
            border: "1px solid rgba(255, 255, 255, 0.78)",
            borderRadius: 32,
            boxShadow: "0 24px 64px rgba(15, 23, 42, 0.10)",
            opacity: taglineIn * taglineOut,
            transform: `translateY(${(1 - taglineIn) * 24}px)`,
          }}
        >
          <div
            style={{
              fontSize: 54,
              fontWeight: 700,
              letterSpacing: "-0.03em",
              color: INK,
              lineHeight: 1.25,
            }}
          >
            Say it.{" "}
            <span style={{ color: TEAL }}>Accord prepares it.</span>{" "}
            One tap agrees it.
          </div>
        </div>

        {/* Phase 2: Accord brand mark */}
        <div
          style={{
            position: "absolute",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 18,
            padding: "60px 104px",
            background: "rgba(255, 255, 255, 0.62)",
            border: "1px solid rgba(255, 255, 255, 0.82)",
            borderRadius: 32,
            boxShadow: "0 24px 64px rgba(15, 23, 42, 0.10)",
            opacity: logoIn,
            transform: `scale(${0.92 + logoIn * 0.08})`,
          }}
        >
          <div
            style={{
              fontSize: 112,
              fontWeight: 800,
              letterSpacing: "-0.04em",
              color: TEAL,
              lineHeight: 1.05,
            }}
          >
            Accord
          </div>
          <div
            style={{
              fontSize: 28,
              fontWeight: 500,
              color: "rgba(22, 24, 29, 0.72)",
              letterSpacing: "-0.01em",
            }}
          >
            Say what changed. Accord gets it agreed.
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
