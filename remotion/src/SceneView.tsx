import React from "react";
import {
  AbsoluteFill,
  Audio,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
} from "remotion";
import type { SceneData } from "./types";
import { VisualPanel } from "./VisualPanel";
import { WhiteboardCanvas } from "./WhiteboardCanvas";
import { cleanText } from "./text";
import { fontForLanguage, isRtlLanguage, uiText } from "./i18n";

const TEAL = "#0f766e";
const AMBER = "#d97706";
const NAVY = "#0b1f38";

export const SceneView: React.FC<{
  scene: SceneData;
  index: number;
  totalScenes: number;
  lessonTitle: string;
  language: string;
}> = ({ scene, index, totalScenes, lessonTitle, language }) => {
  const rtl = isRtlLanguage(language);
  const t = uiText(language);
  const textAlign = rtl ? "right" : "left";
  const frame = useCurrentFrame();
  const fadeIn = interpolate(frame, [0, 14], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(
    frame,
    [scene.durationInFrames - 14, scene.durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const activeSegment =
    [...scene.audioSegments]
      .reverse()
      .find((segment) => frame >= segment.startFrame) ??
    scene.audioSegments[0];
  const activeKeyPoint =
    scene.keyPoints.find((point) =>
      activeSegment?.keyPointIds.includes(point.keyPointId),
    ) ?? scene.keyPoints[0];
  const activeExplanation =
    scene.explanations?.find((card) =>
      card.segmentIds.includes(activeSegment?.segmentId ?? ""),
    ) ?? scene.explanations?.[0];
  const captionOpacity = activeSegment
    ? interpolate(
        frame,
        [
          activeSegment.startFrame,
          activeSegment.startFrame + 6,
          activeSegment.startFrame + activeSegment.durationInFrames - 6,
          activeSegment.startFrame + activeSegment.durationInFrames,
        ],
        [0, 1, 1, 0],
        { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
      )
    : 0;
  const progress =
    ((index - 1) / Math.max(1, totalScenes) +
      frame / Math.max(1, scene.durationInFrames) / Math.max(1, totalScenes)) *
    100;
  const titleFontSize = scene.title.length > 54 ? 38 : 44;

  return (
    <AbsoluteFill
      style={{
        background: "#efe9dc",
        fontFamily: fontForLanguage(language),
        opacity: fadeIn * fadeOut,
        padding: "30px 46px 22px",
        display: "flex",
        flexDirection: "column",
        gap: 13,
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage:
            "radial-gradient(rgba(15,23,42,0.10) 1px, transparent 1px)",
          backgroundSize: "26px 26px",
          opacity: 0.5,
          pointerEvents: "none",
        }}
      />

      {scene.audioSegments.map((segment) => (
        <Sequence
          key={segment.segmentId}
          from={segment.startFrame}
          durationInFrames={segment.durationInFrames}
        >
          <Audio src={staticFile(segment.src)} />
        </Sequence>
      ))}

      <div
        style={{
          position: "relative",
          display: "flex",
          alignItems: "flex-start",
          justifyContent: "space-between",
          gap: 24,
        }}
      >
        <div style={{ minWidth: 0, maxWidth: 1500 }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              fontSize: 13,
              fontWeight: 800,
              letterSpacing: rtl ? 0 : 2.4,
              color: TEAL,
              textTransform: rtl ? "none" : "uppercase",
              marginBottom: 6,
              direction: rtl ? "rtl" : "ltr",
            }}
          >
            <span
              style={{
                display: "inline-block",
                width: 9,
                height: 9,
                borderRadius: 99,
                background: TEAL,
                boxShadow: `0 0 12px ${TEAL}`,
              }}
            />
            {t.whiteboardLesson}
          </div>
          <div
            style={{
              fontSize: titleFontSize,
              lineHeight: rtl ? 1.22 : 1.06,
              fontWeight: 800,
              color: NAVY,
              letterSpacing: rtl ? 0 : -0.7,
              direction: rtl ? "rtl" : "ltr",
              textAlign,
            }}
          >
            {cleanText(scene.title)}
          </div>
          <div
            style={{
              marginTop: 6,
              fontSize: 18,
              lineHeight: 1.3,
              color: "#64748b",
              maxWidth: 1250,
              display: "-webkit-box",
              WebkitLineClamp: 2,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
              direction: rtl ? "rtl" : "ltr",
              textAlign,
            }}
          >
            {cleanText(scene.objective)}
          </div>
        </div>
        <div
          style={{
            flex: "0 0 auto",
            textAlign: "right",
            color: "#64748b",
            fontSize: 15,
            lineHeight: 1.35,
            maxWidth: 300,
            paddingTop: 6,
            direction: rtl ? "rtl" : "ltr",
          }}
        >
          <div
            style={{
              fontWeight: 700,
              letterSpacing: rtl ? 0 : 1.2,
              textTransform: rtl ? "none" : "uppercase",
              fontSize: 11,
              color: "#94a3b8",
              marginBottom: 4,
            }}
          >
            {t.lesson}
          </div>
          {cleanText(lessonTitle)}
        </div>
      </div>

      <div
        style={{
          position: "relative",
          flex: 1,
          minHeight: 0,
          display: "flex",
          gap: 18,
        }}
      >
        <div
          style={{
            flex: "1.85 1 0",
            minWidth: 0,
            background: "#fbfaf5",
            border: "1px solid rgba(15,23,42,0.14)",
            borderRadius: 20,
            boxShadow: "0 18px 45px rgba(15,23,42,0.10)",
            padding: 10,
            overflow: "hidden",
            position: "relative",
          }}
        >
          <div
            style={{
              position: "absolute",
              left: 24,
              top: -9,
              width: 80,
              height: 20,
              background: "rgba(250,204,21,0.48)",
              transform: "rotate(-2deg)",
              borderRadius: 2,
              zIndex: 2,
            }}
          />
          <div
            style={{
              position: "absolute",
              right: 30,
              top: -9,
              width: 68,
              height: 18,
              background: "rgba(153,246,228,0.55)",
              transform: "rotate(2deg)",
              borderRadius: 2,
              zIndex: 2,
            }}
          />
          <div
            style={{
              position: "relative",
              width: "100%",
              height: "100%",
              borderRadius: 12,
              overflow: "hidden",
              backgroundImage:
                "radial-gradient(rgba(15,23,42,0.14) 0.7px, transparent 0.7px)",
              backgroundSize: "18px 18px",
            }}
          >
            <WhiteboardCanvas
              scene={scene}
              frame={frame}
              activeSegmentId={activeSegment?.segmentId}
              activeExplanation={activeExplanation}
              language={language}
            />
          </div>
        </div>

        <VisualPanel
          explanations={scene.explanations}
          activeSegmentId={activeSegment?.segmentId}
          activeSegmentStartFrame={activeSegment?.startFrame}
          items={scene.visualItems}
          keyPoint={activeKeyPoint}
          objective={scene.objective}
          mainConcept={scene.mainConcept}
          frame={frame}
          language={language}
        />
      </div>

      <div
        style={{
          position: "relative",
          height: 76,
          borderRadius: 14,
          background: "rgba(11,31,56,0.95)",
          color: "#f8fafc",
          display: "flex",
          alignItems: "center",
          gap: 14,
          padding: "10px 20px",
          opacity: captionOpacity,
          boxShadow: "0 10px 24px rgba(15,23,42,0.18)",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            flex: "0 0 auto",
            width: 32,
            height: 32,
            borderRadius: 99,
            background: TEAL,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 18,
          }}
        >
          ▸
        </div>
        <div
          style={{
            fontSize: 23,
            lineHeight: rtl ? 1.42 : 1.28,
            display: "-webkit-box",
            WebkitLineClamp: 2,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
            direction: rtl ? "rtl" : "ltr",
            textAlign,
            flex: "1 1 auto",
          }}
        >
          {cleanText(activeSegment?.text)}
        </div>
        <div
          style={{
            marginLeft: rtl ? 0 : "auto",
            marginRight: rtl ? "auto" : 0,
            flex: "0 0 auto",
            display: "flex",
            alignItems: "center",
            gap: 8,
            fontSize: 12,
            color: "#94a3b8",
            letterSpacing: rtl ? 0 : 1.4,
            textTransform: rtl ? "none" : "uppercase",
          }}
        >
          <span
            style={{
              display: "inline-block",
              width: 8,
              height: 8,
              borderRadius: 99,
              background: AMBER,
            }}
          />
          {t.narration}
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: 0,
          height: 7,
          background: "rgba(15,23,42,0.12)",
        }}
      >
        <div
          style={{
            width: `${Math.min(100, Math.max(0, progress))}%`,
            height: "100%",
            background: `linear-gradient(90deg, ${TEAL}, ${AMBER})`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
