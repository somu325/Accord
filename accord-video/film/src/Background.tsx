import React from "react";
import { AbsoluteFill } from "remotion";

export const FONT_FAMILY =
  '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';

export const TEAL = "#0f766e";
export const INK = "#16181d";

/**
 * Soft gradient canvas matching the Accord visual identity:
 * teal #99f6e4 top-left, sky #bae6fd right, amber #fde68a bottom, over #eef3f4.
 */
export const AccordBackground: React.FC = () => {
  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#eef3f4",
        backgroundImage: [
          "radial-gradient(ellipse 68% 62% at 10% 8%, rgba(153, 246, 228, 0.82) 0%, rgba(153, 246, 228, 0) 68%)",
          "radial-gradient(ellipse 60% 66% at 92% 38%, rgba(186, 230, 253, 0.85) 0%, rgba(186, 230, 253, 0) 68%)",
          "radial-gradient(ellipse 66% 56% at 50% 98%, rgba(253, 230, 138, 0.78) 0%, rgba(253, 230, 138, 0) 68%)",
        ].join(", "),
      }}
    />
  );
};
