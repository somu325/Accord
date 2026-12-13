import React from "react";
import { AbsoluteFill, Sequence } from "remotion";
import { AccordBackground } from "./Background";
import { Captions } from "./Captions";
import { SceneFrame } from "./SceneFrame";
import type { TimelinePlan } from "./script";
import { ClosingCard, OpeningCard } from "./TitleCards";

export type AccordDemoProps = {
  timeline: TimelinePlan;
};

export const AccordDemo: React.FC<AccordDemoProps> = ({ timeline }) => {
  return (
    <AbsoluteFill>
      <AccordBackground />

      <Sequence from={0} durationInFrames={timeline.openingFrames}>
        <OpeningCard />
      </Sequence>

      {timeline.scenes.map((scene) => (
        <Sequence
          key={scene.id}
          from={scene.outStartFrame}
          durationInFrames={scene.outDurationFrames}
        >
          <SceneFrame scene={scene} />
        </Sequence>
      ))}

      <Sequence
        from={timeline.closingStartFrame}
        durationInFrames={timeline.closingFrames}
      >
        <ClosingCard />
      </Sequence>

      <Captions />
    </AbsoluteFill>
  );
};
