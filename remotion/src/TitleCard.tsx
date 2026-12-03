import React from "react";
import {
  AbsoluteFill,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { LessonProps } from "./types";
import { fontForLanguage, isRtlLanguage, uiText } from "./i18n";

const NAVY = "#0b1f38";
const TEAL = "#0f766e";
const AMBER = "#f59e0b";

export const TitleCard: React.FC<{
  lessonTitle: string;
  sourceTitle?: string;
  durationSeconds: number;
  language: string;
}> = ({ lessonTitle, sourceTitle, durationSeconds, language }) => {
  const rtl = isRtlLanguage(language);
  const t = uiText(language);
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const fadeIn = interpolate(frame, [0, 24], [0, 1], {
    extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(
    frame,
    [durationInFrames - 24, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const ruleWidth = interpolate(frame, [18, 58], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const rise = interpolate(frame, [8, 36], [26, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const minutes = Math.floor(durationSeconds / 60);
  const seconds = Math.round(durationSeconds % 60)
    .toString()
    .padStart(2, "0");

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(135deg, ${NAVY} 0%, #123a52 58%, #0f2a3d 100%)`,
        color: "#f8fafc",
        fontFamily: fontForLanguage(language),
        opacity: fadeIn * fadeOut,
        direction: rtl ? "rtl" : "ltr",
      }}
    >
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          maskImage:
            "radial-gradient(circle at 50% 45%, black 0%, transparent 78%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: 96,
          top: 70,
          display: "flex",
          alignItems: "center",
          gap: 16,
          fontSize: 22,
          letterSpacing: 4,
          textTransform: "uppercase",
          color: "#99f6e4",
        }}
      >
        <span
          style={{
            display: "inline-block",
            width: 10,
            height: 10,
            borderRadius: 99,
            background: TEAL,
            boxShadow: `0 0 18px ${TEAL}`,
          }}
        />
        AI Educational Video Generator
      </div>
      <div
        style={{
          position: "absolute",
          left: rtl ? 140 : 96,
          right: rtl ? 96 : 140,
          top: 270,
          transform: `translateY(${rise}px)`,
          textAlign: rtl ? "right" : "left",
        }}
      >
        <div
          style={{
            color: "#99f6e4",
            fontSize: 26,
            fontWeight: 600,
            letterSpacing: rtl ? 0 : 2,
            textTransform: rtl ? "none" : "uppercase",
            marginBottom: 24,
          }}
        >
          {t.intermediateWhiteboard}
        </div>
        <div
          style={{
            fontSize: 88,
            lineHeight: rtl ? 1.28 : 1.04,
            fontWeight: 800,
            maxWidth: 1500,
            textWrap: "balance",
          }}
        >
          {lessonTitle}
        </div>
        <div
          style={{
            height: 8,
            width: `${ruleWidth * 560}px`,
            background: `linear-gradient(90deg, ${AMBER}, ${TEAL})`,
            borderRadius: 99,
            marginTop: 34,
          }}
        />
        <div
          style={{
            marginTop: 32,
            fontSize: 30,
            color: "#cbd5e1",
            maxWidth: 1100,
          }}
        >
          {sourceTitle ? `${t.basedOn} ${sourceTitle}` : t.sourceGrounded}
        </div>
      </div>
      <div
        style={{
          position: "absolute",
          left: rtl ? "auto" : 96,
          right: rtl ? 96 : "auto",
          bottom: 80,
          display: "flex",
          flexDirection: rtl ? "row-reverse" : "row",
          gap: 20,
          fontSize: 23,
          color: "#94a3b8",
        }}
      >
        <span
          style={{
            border: "1px solid rgba(148,163,184,0.4)",
            borderRadius: 999,
            padding: "10px 20px",
          }}
        >
          {minutes}:{seconds}
        </span>
        <span
          style={{
            border: "1px solid rgba(148,163,184,0.4)",
            borderRadius: 999,
            padding: "10px 20px",
          }}
        >
          {t.whiteboardNoInstructor}
        </span>
      </div>
      <div
        style={{
          position: "absolute",
          right: 80,
          top: 76,
          width: 210,
          height: 140,
          border: "1px solid rgba(153,246,228,0.25)",
          borderRadius: 18,
          transform: "rotate(3deg)",
          background: "rgba(15,118,110,0.08)",
        }}
      >
        <div
          style={{
            position: "absolute",
            inset: 22,
            border: "1px dashed rgba(153,246,228,0.35)",
            borderRadius: 12,
          }}
        />
        <div
          style={{
            position: "absolute",
            left: rtl ? "auto" : 34,
            right: rtl ? 34 : "auto",
            bottom: 28,
            fontFamily: fontForLanguage(language),
            fontSize: 26,
            color: "#99f6e4",
            transform: "rotate(-4deg)",
            direction: rtl ? "rtl" : "ltr",
          }}
        >
          {t.learnByDrawing}
        </div>
      </div>
    </AbsoluteFill>
  );
};
