import React from "react";
import { Composition } from "remotion";
import manifestJson from "../../clips/manifest.json";
import { AccordDemo } from "./AccordDemo";
import { FPS, HEIGHT, WIDTH, buildTimeline } from "./script";
import type { CaptureManifest } from "./types";

const manifest = manifestJson as CaptureManifest;
const timeline = buildTimeline(manifest);

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="AccordDemo"
      component={AccordDemo}
      durationInFrames={timeline.totalFrames}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
      defaultProps={{ timeline }}
    />
  );
};
