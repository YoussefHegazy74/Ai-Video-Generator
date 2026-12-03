import React from "react";
import { Composition } from "remotion";
import { LessonVideo } from "./LessonVideo";
import type { LessonProps } from "./types";

const defaultProps: LessonProps = {
  lessonId: "preview",
  lessonTitle: "Deep Learning: A Practical Guide",
  sourceTitle: "Deep Learning: A Practical Guide",
  language: "en",
  width: 1920,
  height: 1080,
  fps: 30,
  titleDurationInFrames: 120,
  totalDurationInFrames: 300,
  durationSeconds: 10,
  generatedAt: new Date().toISOString(),
  scenes: [],
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="LessonVideo"
      component={LessonVideo}
      durationInFrames={300}
      fps={30}
      width={1920}
      height={1080}
      defaultProps={defaultProps}
      calculateMetadata={({ props }) => {
        return {
          durationInFrames: Math.max(1, props.totalDurationInFrames),
          fps: props.fps,
          width: props.width,
          height: props.height,
        };
      }}
    />
  );
};
