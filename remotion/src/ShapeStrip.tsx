import React from "react";
import { interpolate } from "remotion";
import type { Action } from "./types";

const COLORS = ["#0f766e", "#b45309", "#1d4ed8", "#be123c", "#4d7c0f"];

export const ShapeStrip: React.FC<{
  actions: Action[];
  frame: number;
}> = ({ actions, frame }) => {
  const shapes = actions.filter(
    (action) =>
      action.actionType !== "write_text" &&
      action.actionType !== "write_equation" &&
      action.actionType !== "erase",
  );
  if (!shapes.length) {
    return null;
  }

  return (
    <div
      style={{
        marginTop: 12,
        borderTop: "1px dashed rgba(15,23,42,0.18)",
        paddingTop: 10,
      }}
    >
      <div
        style={{
          fontSize: 13,
          fontWeight: 700,
          letterSpacing: 2,
          color: "#64748b",
          textTransform: "uppercase",
          marginBottom: 4,
        }}
      >
        Marker work
      </div>
      <svg width="100%" height="92" viewBox="0 0 100 30">
        <defs>
          <marker
            id="strip-arrow"
            markerWidth="4"
            markerHeight="4"
            refX="3"
            refY="2"
            orient="auto"
          >
            <polygon points="0 0, 4 2, 0 4" fill={COLORS[0]} />
          </marker>
        </defs>
        {shapes.map((action, index) => {
          const progress = interpolate(
            frame,
            [action.revealStartFrame, action.revealStartFrame + action.revealDurationInFrames],
            [0, 1],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
          );
          const color = COLORS[index % COLORS.length];
          const points =
            action.points.length >= 2
              ? action.points
              : action.points.length === 1
                ? [action.points[0], { x: 0.8, y: 0.5 }]
                : [
                    { x: 0.2, y: 0.5 },
                    { x: 0.8, y: 0.5 },
                  ];
          const pathPoints = points
            .map((point) => `${point.x * 100},${point.y * 28 + 1}`)
            .join(" ");
          const first = points[0];
          const last = points[points.length - 1];
          const x1 = first.x * 100;
          const y1 = first.y * 28 + 1;
          const x2 = last.x * 100;
          const y2 = last.y * 28 + 1;
          const minX = Math.min(x1, x2);
          const minY = Math.min(y1, y2);
          const width = Math.max(4, Math.abs(x2 - x1));
          const height = Math.max(4, Math.abs(y2 - y1));

          return (
            <g key={action.actionId} opacity={progress}>
              {action.actionType === "draw_rectangle" ? (
                <rect
                  x={minX}
                  y={minY}
                  width={width}
                  height={height}
                  fill="none"
                  stroke={color}
                  strokeWidth={0.8}
                  pathLength={1}
                  strokeDasharray={1}
                  strokeDashoffset={1 - progress}
                  rx={1}
                />
              ) : action.actionType === "draw_circle" ? (
                <circle
                  cx={(x1 + x2) / 2}
                  cy={(y1 + y2) / 2}
                  r={Math.max(2, Math.min(width, height) / 2)}
                  fill="none"
                  stroke={color}
                  strokeWidth={0.8}
                  pathLength={1}
                  strokeDasharray={1}
                  strokeDashoffset={1 - progress}
                />
              ) : action.actionType === "draw_path" ? (
                <polyline
                  points={pathPoints}
                  fill="none"
                  stroke={color}
                  strokeWidth={0.8}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  pathLength={1}
                  strokeDasharray={1}
                  strokeDashoffset={1 - progress}
                />
              ) : (
                <line
                  x1={x1}
                  y1={y1}
                  x2={x2}
                  y2={y2}
                  stroke={color}
                  strokeWidth={0.8}
                  strokeLinecap="round"
                  markerEnd={
                    action.actionType === "draw_arrow" ? "url(#strip-arrow)" : undefined
                  }
                  pathLength={1}
                  strokeDasharray={1}
                  strokeDashoffset={1 - progress}
                />
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
};
