import React from "react";
import { AbsoluteFill, Series } from "remotion";
import { SceneView } from "./SceneView";
import { TitleCard } from "./TitleCard";
import type { LessonProps } from "./types";

export const LessonVideo: React.FC<LessonProps> = (props) => {
  return (
    <AbsoluteFill style={{ background: "#efe9dc" }}>
      <Series>
        <Series.Sequence durationInFrames={Math.max(1, props.titleDurationInFrames)}>
          <TitleCard
            lessonTitle={props.lessonTitle}
            sourceTitle={props.sourceTitle}
            durationSeconds={props.durationSeconds}
            language={props.language}
          />
        </Series.Sequence>
        {props.scenes.map((scene, index) => (
          <Series.Sequence
            key={scene.sceneId}
            durationInFrames={Math.max(1, scene.durationInFrames)}
          >
            <SceneView
              scene={scene}
              index={index + 1}
              totalScenes={props.scenes.length}
              lessonTitle={props.lessonTitle}
              language={props.language}
            />
          </Series.Sequence>
        ))}
      </Series>
    </AbsoluteFill>
  );
};
