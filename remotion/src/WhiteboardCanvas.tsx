import React from "react";
import { interpolate } from "remotion";
import type { Action, ExplanationCard, SceneData } from "./types";
import { cleanMultilineText, cleanText } from "./text";
import {
  EQUATION_FONT_STACK,
  fontForLanguage,
  isRtlLanguage,
  uiText,
} from "./i18n";

type Region = {
  region_id: string;
  kind: string;
  x: number;
  y: number;
  width: number;
  height: number;
  label?: string;
};

type Box = { x: number; y: number; width: number; height: number };

type LabelPlacement = {
  action: Action;
  text: string;
  x: number;
  y: number;
  width: number;
  height: number;
  opacity: number;
};

const VIRTUAL_WIDTH = 1000;
const VIRTUAL_HEIGHT = 600;
const COLORS = ["#0f766e", "#b45309", "#1d4ed8", "#be123c", "#4d7c0f"];
const SEMANTIC_COLORS: Record<string, string> = {
  structure: "#0f766e",
  component: "#1d4ed8",
  flow: "#b45309",
  data: "#7c3aed",
  equation: "#be123c",
  label: "#0f766e",
  emphasis: "#be123c",
  annotation: "#475569",
};
const MARKER_COLORS = Array.from(
  new Set([...COLORS, ...Object.values(SEMANTIC_COLORS)]),
);

const progressFor = (frame: number, action: Action): number =>
  interpolate(
    frame,
    [action.revealStartFrame, action.revealStartFrame + action.revealDurationInFrames],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

const pointsFor = (action: Action) =>
  action.points.length >= 2
    ? action.points
    : action.points.length === 1
      ? [action.points[0], action.points[0]]
      : [
          { x: 0.2, y: 0.5 },
          { x: 0.8, y: 0.5 },
        ];

const truncate = (value: string, length: number): string =>
  value.length > length ? `${value.slice(0, length - 1).trimEnd()}…` : value;

const labelText = (value: string | null | undefined): string => {
  const text = cleanMultilineText(value);
  if (text.length <= 62) return text;
  const match = text.match(/^(.{3,62}?)[:\u2014\u2013]/);
  if (match) return match[1].trim();
  return truncate(text, 62);
};

const smoothPath = (points: { x: number; y: number }[]): string => {
  if (points.length < 2) return "";
  const p = points.map((point) => ({
    x: point.x * VIRTUAL_WIDTH,
    y: point.y * VIRTUAL_HEIGHT,
  }));
  if (p.length === 2) {
    return `M ${p[0].x} ${p[0].y} L ${p[1].x} ${p[1].y}`;
  }
  let d = `M ${p[0].x} ${p[0].y}`;
  for (let index = 0; index < p.length - 1; index += 1) {
    const p0 = p[index - 1] ?? p[index];
    const p1 = p[index];
    const p2 = p[index + 1];
    const p3 = p[index + 2] ?? p2;
    const cp1x = p1.x + (p2.x - p0.x) / 6;
    const cp1y = p1.y + (p2.y - p0.y) / 6;
    const cp2x = p2.x - (p3.x - p1.x) / 6;
    const cp2y = p2.y - (p3.y - p1.y) / 6;
    d += ` C ${cp1x} ${cp1y}, ${cp2x} ${cp2y}, ${p2.x} ${p2.y}`;
  }
  return d;
};

const polylinePath = (points: { x: number; y: number }[]): string =>
  points
    .map(
      (point, index) =>
        `${index === 0 ? "M" : "L"} ${point.x * VIRTUAL_WIDTH} ${
          point.y * VIRTUAL_HEIGHT
        }`,
    )
    .join(" ");

const containerBoxesFor = (shapes: Action[]): Box[] => {
  const boxes: Box[] = [];
  for (const action of shapes) {
    if (
      ![
        "draw_rectangle",
        "draw_grid",
        "draw_circle",
        "draw_polygon",
      ].includes(action.actionType) ||
      action.points.length < 2
    ) {
      continue;
    }
    const points = action.points.map((point) => ({
      x: point.x * VIRTUAL_WIDTH,
      y: point.y * VIRTUAL_HEIGHT,
    }));
    const xs = points.map((point) => point.x);
    const ys = points.map((point) => point.y);
    const box = {
      x: Math.min(...xs),
      y: Math.min(...ys),
      width: Math.max(0, Math.max(...xs) - Math.min(...xs)),
      height: Math.max(0, Math.max(...ys) - Math.min(...ys)),
    };
    if (box.width * box.height >= VIRTUAL_WIDTH * VIRTUAL_HEIGHT * 0.004) {
      boxes.push(box);
    }
  }
  return boxes;
};

const insideContainer = (
  anchorX: number,
  anchorY: number,
  boxes: Box[],
): boolean =>
  boxes.some(
    (box) =>
      anchorX >= box.x - 24 &&
      anchorX <= box.x + box.width + 24 &&
      anchorY >= box.y - 24 &&
      anchorY <= box.y + box.height + 24,
  );

const dominantRegion = (regions: Region[]): Region | undefined => {
  const content = regions.filter((region) => region.kind !== "title");
  if (!content.length) return undefined;
  return [...content].sort(
    (left, right) =>
      right.width * right.height - left.width * left.height,
  )[0];
};

const scaleToDominant = (
  actions: Action[],
  regions: Region[],
): Action[] => {
  const region = dominantRegion(regions);
  if (!region) return actions;
  const shapes = actions.filter(
    (action) =>
      action.regionId === region.region_id &&
      action.actionType.startsWith("draw_") &&
      action.points.length > 0,
  );
  if (shapes.length < 2) return actions;
  const points = shapes.flatMap((action) => pointsFor(action));
  const minX = Math.min(...points.map((point) => point.x));
  const maxX = Math.max(...points.map((point) => point.x));
  const minY = Math.min(...points.map((point) => point.y));
  const maxY = Math.max(...points.map((point) => point.y));
  const spanX = Math.max(0.0001, maxX - minX);
  const spanY = Math.max(0.0001, maxY - minY);
  const padding = 0.025;
  const scale = Math.min(
    (region.width - padding * 2) / spanX,
    (region.height - padding * 2) / spanY,
    2.5,
  );
  if (scale < 1.10) return actions;
  const offsetX =
    region.x +
    (region.width - spanX * scale) / 2 -
    minX * scale;
  const offsetY =
    region.y +
    (region.height - spanY * scale) / 2 -
    minY * scale;
  return actions.map((action) => {
    if (
      action.regionId !== region.region_id ||
      !action.points.length ||
      (!action.actionType.startsWith("draw_") &&
        action.actionType !== "write_label")
    ) {
      return action;
    }
    return {
      ...action,
      points: action.points.map((point) => ({
        x: Math.max(0, Math.min(1, offsetX + point.x * scale)),
        y: Math.max(0, Math.min(1, offsetY + point.y * scale)),
      })),
    };
  });
};

const overlaps = (left: Box, right: Box, gap = 5): boolean =>
  left.x < right.x + right.width + gap &&
  right.x < left.x + left.width + gap &&
  left.y < right.y + right.height + gap &&
  right.y < left.y + left.height + gap;

const MAX_VISIBLE_LABELS = 14;
const OCCUPANCY_CELL = 20;
const OCCUPANCY_COLS = Math.ceil(VIRTUAL_WIDTH / OCCUPANCY_CELL);
const OCCUPANCY_ROWS = Math.ceil(VIRTUAL_HEIGHT / OCCUPANCY_CELL);

const buildOccupancy = (
  shapes: Action[],
  frame: number,
  reservedRegions: Region[] = [],
): boolean[] => {
  const cells = new Array<boolean>(OCCUPANCY_COLS * OCCUPANCY_ROWS).fill(false);
  const mark = (x: number, y: number, inflate = 1): void => {
    const column = Math.floor(x / OCCUPANCY_CELL);
    const row = Math.floor(y / OCCUPANCY_CELL);
    for (let dy = -inflate; dy <= inflate; dy += 1) {
      for (let dx = -inflate; dx <= inflate; dx += 1) {
        const targetX = column + dx;
        const targetY = row + dy;
        if (
          targetX >= 0 &&
          targetX < OCCUPANCY_COLS &&
          targetY >= 0 &&
          targetY < OCCUPANCY_ROWS
        ) {
          cells[targetY * OCCUPANCY_COLS + targetX] = true;
        }
      }
    }
  };
  const markLine = (
    start: { x: number; y: number },
    end: { x: number; y: number },
    inflate = 1,
  ): void => {
    const distance = Math.hypot(end.x - start.x, end.y - start.y);
    const steps = Math.max(2, Math.ceil(distance / 8));
    for (let index = 0; index <= steps; index += 1) {
      const fraction = index / steps;
      mark(
        start.x + (end.x - start.x) * fraction,
        start.y + (end.y - start.y) * fraction,
        inflate,
      );
    }
  };
  const markBox = (box: Box, inflate = 1): void => {
    for (
      let x = box.x;
      x <= box.x + box.width + OCCUPANCY_CELL;
      x += OCCUPANCY_CELL
    ) {
      for (
        let y = box.y;
        y <= box.y + box.height + OCCUPANCY_CELL;
        y += OCCUPANCY_CELL
      ) {
        mark(x, y, inflate);
      }
    }
  };

  for (const action of shapes) {
    if (frame < action.revealStartFrame || progressFor(frame, action) <= 0) {
      continue;
    }
    const points = pointsFor(action).map((point) => ({
      x: point.x * VIRTUAL_WIDTH,
      y: point.y * VIRTUAL_HEIGHT,
    }));
    if (action.actionType === "draw_dot") {
      mark(points[0].x, points[0].y, 1);
      continue;
    }
    if (action.actionType === "draw_axis") {
      markLine(points[0], { x: points[1].x, y: points[0].y }, 1);
      markLine(points[0], { x: points[0].x, y: points[1].y }, 1);
      continue;
    }
    if (
      action.actionType === "draw_line" ||
      action.actionType === "draw_arrow"
    ) {
      markLine(points[0], points[points.length - 1], 1);
      continue;
    }
    if (
      action.actionType === "draw_path" ||
      action.actionType === "draw_curve"
    ) {
      for (let index = 0; index < points.length - 1; index += 1) {
        markLine(points[index], points[index + 1], 1);
      }
      continue;
    }
    const xs = points.map((point) => point.x);
    const ys = points.map((point) => point.y);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);

    if (action.actionType === "draw_circle") {
      const centerX = (minX + maxX) / 2;
      const centerY = (minY + maxY) / 2;
      const radiusX = Math.max(4, (maxX - minX) / 2);
      const radiusY = Math.max(4, (maxY - minY) / 2);
      for (let step = 0; step < 40; step += 1) {
        const angle = (Math.PI * 2 * step) / 40;
        mark(
          centerX + Math.cos(angle) * radiusX,
          centerY + Math.sin(angle) * radiusY,
          1,
        );
      }
      continue;
    }

    if (action.actionType === "draw_polygon") {
      for (let index = 0; index < points.length; index += 1) {
        markLine(points[index], points[(index + 1) % points.length], 1);
      }
      continue;
    }

    if (
      action.actionType === "draw_rectangle" ||
      action.actionType === "draw_grid"
    ) {
      markLine({ x: minX, y: minY }, { x: maxX, y: minY }, 1);
      markLine({ x: maxX, y: minY }, { x: maxX, y: maxY }, 1);
      markLine({ x: maxX, y: maxY }, { x: minX, y: maxY }, 1);
      markLine({ x: minX, y: maxY }, { x: minX, y: minY }, 1);
      const rows = Math.max(
        1,
        action.actionType === "draw_grid" ? action.rows ?? 3 : action.rows ?? 1,
      );
      const columns = Math.max(
        1,
        action.actionType === "draw_grid"
          ? action.columns ?? 4
          : action.columns ?? 1,
      );
      for (let row = 1; row < rows; row += 1) {
        const y = minY + ((maxY - minY) * row) / rows;
        markLine({ x: minX, y }, { x: maxX, y }, 0);
      }
      for (let column = 1; column < columns; column += 1) {
        const x = minX + ((maxX - minX) * column) / columns;
        markLine({ x, y: minY }, { x, y: maxY }, 0);
      }
      continue;
    }

    markBox(
      {
        x: minX,
        y: minY,
        width: Math.max(5, maxX - minX),
        height: Math.max(5, maxY - minY),
      },
      1,
    );
  }
  for (const region of reservedRegions) {
    markBox(
      {
        x: region.x * VIRTUAL_WIDTH,
        y: region.y * VIRTUAL_HEIGHT,
        width: region.width * VIRTUAL_WIDTH,
        height: region.height * VIRTUAL_HEIGHT,
      },
      0,
    );
  }
  return cells;
};

const boxIsFree = (box: Box, occupancy: boolean[]): boolean => {
  const startColumn = Math.max(0, Math.floor(box.x / OCCUPANCY_CELL));
  const endColumn = Math.min(
    OCCUPANCY_COLS - 1,
    Math.ceil((box.x + box.width) / OCCUPANCY_CELL),
  );
  const startRow = Math.max(0, Math.floor(box.y / OCCUPANCY_CELL));
  const endRow = Math.min(
    OCCUPANCY_ROWS - 1,
    Math.ceil((box.y + box.height) / OCCUPANCY_CELL),
  );
  for (let row = startRow; row <= endRow; row += 1) {
    for (let column = startColumn; column <= endColumn; column += 1) {
      if (occupancy[row * OCCUPANCY_COLS + column]) return false;
    }
  }
  return true;
};

const layoutLabels = (
  actions: Action[],
  frame: number,
  activeSegmentId: string | undefined,
  segmentOrder: Map<string, number>,
  segmentCount: number,
  sceneTitle: string,
  occupancy: boolean[],
  containerBoxes: Box[],
): LabelPlacement[] => {
  const activeIndex = activeSegmentId
    ? (segmentOrder.get(activeSegmentId) ?? 0)
    : 0;
  const title = cleanText(sceneTitle).toLowerCase();
  const candidates = actions
    .filter(
      (action) =>
        action.actionType === "write_label" &&
        action.points.length === 1 &&
        frame >= action.revealStartFrame,
    )
    .map((action) => {
      const text = labelText(action.text);
      const width = Math.min(260, Math.max(132, text.length * 7.8 + 28));
      const height = Math.min(
        68,
        Math.max(32, 24 + Math.ceil(text.length / 26) * 15),
      );
      const anchorX = action.points[0].x * VIRTUAL_WIDTH;
      const anchorY = action.points[0].y * VIRTUAL_HEIGHT;
      const segmentIndex = segmentOrder.get(action.segmentId) ?? 0;
      const priority =
        segmentIndex === activeIndex
          ? 0
          : segmentIndex === activeIndex - 1
            ? 1
            : 2;
      return {
        action,
        text,
        width,
        height,
        anchorX,
        anchorY,
        priority,
      };
    })
    .filter(
      (candidate) =>
        candidate.text.length > 0 &&
        candidate.text.toLowerCase() !== title,
    )
    .sort(
      (left, right) =>
        left.priority - right.priority || left.action.order - right.action.order,
    );
  const activeCandidates = candidates.filter(
    (candidate) => candidate.priority === 0,
  );
  const olderCandidates = candidates.filter(
    (candidate) => candidate.priority > 0,
  );
  const isInsideCandidate = (candidate: {
    anchorX: number;
    anchorY: number;
  }): boolean =>
    insideContainer(candidate.anchorX, candidate.anchorY, containerBoxes);
  const limited = [
    ...activeCandidates,
    ...olderCandidates
      .filter(isInsideCandidate)
      .slice(0, 28 - activeCandidates.length),
    ...olderCandidates
      .filter((candidate) => !isInsideCandidate(candidate))
      .slice(0, MAX_VISIBLE_LABELS),
  ];

  const placed: Box[] = [];
  const placedTexts = new Set<string>();
  const placements: LabelPlacement[] = [];
  const centerX = VIRTUAL_WIDTH * 0.5;
  const centerY = VIRTUAL_HEIGHT * 0.5;
  for (const candidate of limited) {
    const textKey = candidate.text.toLowerCase();
    if (placedTexts.has(textKey)) continue;
    const nearCenter =
      Math.abs(candidate.anchorX - centerX) < VIRTUAL_WIDTH * 0.14 &&
      Math.abs(candidate.anchorY - centerY) < VIRTUAL_HEIGHT * 0.24;
    const inside = insideContainer(
      candidate.anchorX,
      candidate.anchorY,
      containerBoxes,
    );
    const sides = inside
      ? ["center", "above", "below", "right", "left"]
      : nearCenter
        ? ["above", "below", "right", "left"]
        : candidate.anchorX < centerX
          ? ["left", "right", "above", "below"]
          : ["right", "left", "above", "below"];
    let chosen: Box | null = null;
    for (const side of sides) {
      for (const offset of [0, 1, -1, 2, -2, 3, -3]) {
        let x = candidate.anchorX + 12;
        let y = candidate.anchorY - candidate.height / 2;
        if (side === "center") {
          x =
            candidate.anchorX -
            candidate.width / 2 +
            offset * candidate.width * 0.18;
          y = candidate.anchorY - candidate.height / 2;
        } else if (side === "left") {
          x = candidate.anchorX - candidate.width - 12;
          y += offset * (candidate.height + 5);
        } else if (side === "right") {
          x = candidate.anchorX + 12;
          y += offset * (candidate.height + 5);
        } else if (side === "above") {
          x = candidate.anchorX - candidate.width / 2 + offset * candidate.width * 0.28;
          y = candidate.anchorY - candidate.height - 10;
        } else {
          x = candidate.anchorX - candidate.width / 2 + offset * candidate.width * 0.28;
          y = candidate.anchorY + 10;
        }
        const box = {
          x: Math.max(6, Math.min(VIRTUAL_WIDTH - candidate.width - 6, x)),
          y: Math.max(6, Math.min(VIRTUAL_HEIGHT - candidate.height - 6, y)),
          width: candidate.width,
          height: candidate.height,
        };
        if (
          !placed.some((existing) => overlaps(box, existing)) &&
          (inside || boxIsFree(box, occupancy))
        ) {
          chosen = box;
          break;
        }
      }
      if (chosen) break;
    }
    if (!chosen && candidate.priority === 0) {
      const x = inside
        ? candidate.anchorX - candidate.width / 2
        : candidate.anchorX < centerX
          ? candidate.anchorX - candidate.width - 12
          : candidate.anchorX + 12;
      chosen = {
        x: Math.max(6, Math.min(VIRTUAL_WIDTH - candidate.width - 6, x)),
        y: Math.max(
          6,
          Math.min(
            VIRTUAL_HEIGHT - candidate.height - 6,
            candidate.anchorY - candidate.height / 2,
          ),
        ),
        width: candidate.width,
        height: candidate.height,
      };
    }
    if (!chosen) continue;
    placed.push(chosen);
    placedTexts.add(textKey);
    placements.push({
      action: candidate.action,
      text: candidate.text,
      x: chosen.x,
      y: chosen.y,
      width: chosen.width,
      height: chosen.height,
      opacity:
        candidate.priority === 0
          ? 1
          : inside
            ? 0.7
            : candidate.priority === 1
              ? 0.6
              : 0.42,
    });
  }
  return placements;
};

const compactLabelPlacements = (
  actions: Action[],
  frame: number,
  activeSegmentId: string | undefined,
  segmentOrder: Map<string, number>,
  segmentCount: number,
  sceneTitle: string,
): LabelPlacement[] => {
  const activeIndex = activeSegmentId
    ? (segmentOrder.get(activeSegmentId) ?? 0)
    : 0;
  const allowOlder = activeIndex >= Math.max(0, segmentCount - 1);
  const title = cleanText(sceneTitle).toLowerCase();
  return actions
    .filter(
      (action) =>
        action.actionType === "write_label" &&
        action.points.length === 1 &&
        frame >= action.revealStartFrame,
    )
    .map((action) => {
      const segmentIndex = segmentOrder.get(action.segmentId) ?? 0;
      const priority =
        segmentIndex === activeIndex
          ? 0
          : segmentIndex === activeIndex - 1
            ? 1
            : 2;
      return { action, priority, text: labelText(action.text) };
    })
    .filter(
      (candidate) =>
        candidate.text.length > 0 &&
        candidate.text.toLowerCase() !== title &&
        (allowOlder || candidate.priority < 2),
    )
    .sort(
      (left, right) =>
        left.priority - right.priority ||
        left.action.order - right.action.order,
    )
    .slice(0, Math.max(10, 0))
    .map((candidate) => ({
      action: candidate.action,
      text: candidate.text,
      x: candidate.action.points[0].x * VIRTUAL_WIDTH,
      y: candidate.action.points[0].y * VIRTUAL_HEIGHT,
      width: 0,
      height: 0,
      opacity:
        candidate.priority === 0 ? 1 : candidate.priority === 1 ? 0.75 : 0.52,
    }));
};

const ShapeBody: React.FC<{ action: Action; frame: number; color: string }> = ({
  action,
  frame,
  color,
}) => {
  const progress = progressFor(frame, action);
  if (progress <= 0 || frame < action.revealStartFrame) return null;
  const points = pointsFor(action);
  const x1 = points[0].x * VIRTUAL_WIDTH;
  const y1 = points[0].y * VIRTUAL_HEIGHT;
  const x2 = points[points.length - 1].x * VIRTUAL_WIDTH;
  const y2 = points[points.length - 1].y * VIRTUAL_HEIGHT;
  const minX = Math.min(x1, x2);
  const minY = Math.min(y1, y2);
  const width = Math.max(5, Math.abs(x2 - x1));
  const height = Math.max(5, Math.abs(y2 - y1));
  const strokeWidth = action.strokeWidth ?? 3.2;
  const common = {
    fill: "none",
    stroke: color,
    strokeWidth,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    pathLength: 1,
    strokeDasharray: 1,
    strokeDashoffset: 1 - progress,
  };

  if (action.actionType === "draw_rectangle") {
    const rows = Math.max(1, action.rows ?? 1);
    const columns = Math.max(1, action.columns ?? 1);
    const cells: React.ReactNode[] = [];
    if (rows > 1 || columns > 1) {
      for (let row = 1; row < rows; row += 1) {
        const y = minY + (height * row) / rows;
        cells.push(
          <line
            key={`r-${row}`}
            x1={minX}
            y1={y}
            x2={minX + width}
            y2={y}
            stroke={color}
            strokeWidth={Math.max(1, strokeWidth * 0.45)}
            opacity={progress * 0.72}
          />,
        );
      }
      for (let column = 1; column < columns; column += 1) {
        const x = minX + (width * column) / columns;
        cells.push(
          <line
            key={`c-${column}`}
            x1={x}
            y1={minY}
            x2={x}
            y2={minY + height}
            stroke={color}
            strokeWidth={Math.max(1, strokeWidth * 0.45)}
            opacity={progress * 0.72}
          />,
        );
      }
    }
    return (
      <g>
        <rect x={minX} y={minY} width={width} height={height} rx={5} {...common} />
        {cells}
      </g>
    );
  }

  if (action.actionType === "draw_circle" || action.actionType === "draw_dot") {
    const isDot = action.actionType === "draw_dot";
    const centerX = isDot ? x1 : (x1 + x2) / 2;
    const centerY = isDot ? y1 : (y1 + y2) / 2;
    return (
      <circle
        cx={centerX}
        cy={centerY}
        r={(isDot ? 6 : Math.max(6, Math.max(width, height) / 2)) * progress}
        fill={isDot ? color : "none"}
        stroke={color}
        strokeWidth={isDot ? 1 : strokeWidth}
        opacity={isDot ? progress : 1}
        pathLength={isDot ? undefined : 1}
        strokeDasharray={isDot ? undefined : 1}
        strokeDashoffset={isDot ? undefined : 1 - progress}
      />
    );
  }

  if (action.actionType === "draw_grid") {
    const rows = Math.max(2, action.rows ?? 3);
    const columns = Math.max(2, action.columns ?? 4);
    const cells: React.ReactNode[] = [];
    for (let row = 1; row < rows; row += 1) {
      const y = minY + (height * row) / rows;
      cells.push(
        <line
          key={`gr-${row}`}
          x1={minX}
          y1={y}
          x2={minX + width}
          y2={y}
          stroke={color}
          strokeWidth={Math.max(1, strokeWidth * 0.45)}
          opacity={progress * 0.75}
        />,
      );
    }
    for (let column = 1; column < columns; column += 1) {
      const x = minX + (width * column) / columns;
      cells.push(
        <line
          key={`gc-${column}`}
          x1={x}
          y1={minY}
          x2={x}
          y2={minY + height}
          stroke={color}
          strokeWidth={Math.max(1, strokeWidth * 0.45)}
          opacity={progress * 0.75}
        />,
      );
    }
    return (
      <g>
        <rect x={minX} y={minY} width={width} height={height} rx={3} {...common} />
        {cells}
      </g>
    );
  }

  if (action.actionType === "draw_axis") {
    const axisPath = `M ${x1} ${y1} L ${x2} ${y1} M ${x1} ${y1} L ${x1} ${y2}`;
    const ticks: React.ReactNode[] = [];
    for (let index = 1; index <= 4; index += 1) {
      const fraction = index / 5;
      const tickX = x1 + (x2 - x1) * fraction;
      const tickY = y1 + (y2 - y1) * fraction;
      ticks.push(
        <line
          key={`xt-${index}`}
          x1={tickX}
          y1={y1 - 5}
          x2={tickX}
          y2={y1 + 5}
          stroke={color}
          strokeWidth={1.5}
          opacity={progress}
        />,
        <line
          key={`yt-${index}`}
          x1={x1 - 5}
          y1={tickY}
          x2={x1 + 5}
          y2={tickY}
          stroke={color}
          strokeWidth={1.5}
          opacity={progress}
        />,
      );
    }
    return (
      <g>
        <path d={axisPath} {...common} markerEnd={`url(#arrow-${color.slice(1)})`} />
        {ticks}
      </g>
    );
  }

  if (action.actionType === "draw_polygon") {
    if (points.length < 3) return null;
    return (
      <polygon
        points={points
          .map(
            (point) =>
              `${point.x * VIRTUAL_WIDTH},${point.y * VIRTUAL_HEIGHT}`,
          )
          .join(" ")}
        fill={color}
        fillOpacity={0.13 * progress}
        stroke={color}
        strokeWidth={strokeWidth}
        strokeLinejoin="round"
        pathLength={1}
        strokeDasharray={1}
        strokeDashoffset={1 - progress}
      />
    );
  }

  if (action.actionType === "draw_curve") {
    return <path d={smoothPath(points)} {...common} fill="none" />;
  }

  if (action.actionType === "draw_path") {
    return <path d={polylinePath(points)} {...common} fill="none" />;
  }

  return (
    <line
      x1={x1}
      y1={y1}
      x2={x2}
      y2={y2}
      {...common}
      markerEnd={
        action.actionType === "draw_arrow"
          ? `url(#arrow-${color.slice(1)})`
          : undefined
      }
    />
  );
};

const Shape: React.FC<{
  action: Action;
  frame: number;
  color: string;
  opacity: number;
}> = ({ action, frame, color, opacity }) => (
  <g opacity={opacity}>
    <ShapeBody action={action} frame={frame} color={color} />
  </g>
);

const CompactLabel: React.FC<{
  placement: LabelPlacement;
  color: string;
  language: string;
}> = ({ placement, color, language }) => {
  const rtl = isRtlLanguage(language);
  const anchorX = placement.action.points[0].x * VIRTUAL_WIDTH;
  const anchorY = placement.action.points[0].y * VIRTUAL_HEIGHT;
  const textAnchor =
    anchorX < VIRTUAL_WIDTH * 0.12
      ? "start"
      : anchorX > VIRTUAL_WIDTH * 0.88
        ? "end"
        : "middle";
  return (
    <g opacity={placement.opacity}>
      <circle cx={anchorX} cy={anchorY} r={2.8} fill={color} />
      <text
        x={Math.max(4, Math.min(VIRTUAL_WIDTH - 4, anchorX))}
        y={Math.max(12, Math.min(VIRTUAL_HEIGHT - 6, anchorY - 7))}
        textAnchor={textAnchor}
        fontFamily={fontForLanguage(language)}
        fontSize={11.5}
        fontWeight={650}
        fill={color}
        stroke="#fbfaf5"
        strokeWidth={3.2}
        paintOrder="stroke"
        strokeLinejoin="round"
        direction={rtl ? "rtl" : "ltr"}
        unicodeBidi="plaintext"
      >
        {placement.text}
      </text>
    </g>
  );
};

const AnchorLabel: React.FC<{
  placement: LabelPlacement;
  frame: number;
  color: string;
  highlighted: boolean;
  language: string;
}> = ({ placement, frame, color, highlighted, language }) => {
  const rtl = isRtlLanguage(language);
  const { action, text, x, y, width, height, opacity } = placement;
  const anchorX = action.points[0].x * VIRTUAL_WIDTH;
  const anchorY = action.points[0].y * VIRTUAL_HEIGHT;
  const placeLeft = x + width / 2 < anchorX;
  const chars = Math.floor(
    interpolate(
      frame,
      [action.revealStartFrame, action.revealStartFrame + action.revealDurationInFrames],
      [0, text.length],
      { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
    ),
  );
  const revealed = text.slice(0, chars);
  const isEquation = action.actionType === "write_equation";
  const fontSize = text.length > 54 ? 12.5 : 13;

  return (
    <g opacity={opacity}>
      <line
        x1={anchorX}
        y1={anchorY}
        x2={placeLeft ? x + width : x}
        y2={y + height / 2}
        stroke={color}
        strokeWidth={1.0}
        opacity={0.38}
      />
      <circle cx={anchorX} cy={anchorY} r={2.8} fill={color} />
      <foreignObject x={x} y={y} width={width} height={height}>
        <div
          style={{
            boxSizing: "border-box",
            width: "100%",
            height: "100%",
            background: highlighted
              ? "rgba(254,243,199,0.52)"
              : "transparent",
            borderLeft: highlighted && !rtl ? "3px solid #d97706" : "none",
            borderRight: highlighted && rtl ? "3px solid #d97706" : "none",
            borderRadius: 3,
            padding: "1px 2px",
            color: "#0b1f38",
            fontFamily: isEquation
              ? EQUATION_FONT_STACK
              : fontForLanguage(language),
            fontSize,
            lineHeight: rtl && !isEquation ? 1.32 : 1.2,
            fontWeight: 650,
            overflow: "hidden",
            direction: isEquation ? "ltr" : rtl ? "rtl" : "ltr",
            textAlign: isEquation ? "left" : rtl ? "right" : "left",
            textShadow:
              "0 1px 0 #fbfaf5, 0 -1px 0 #fbfaf5, 1px 0 0 #fbfaf5, -1px 0 0 #fbfaf5",
          }}
        >
          {revealed}
          {chars < text.length && Math.floor(frame / 7) % 2 === 0 ? (
            <span style={{ color, fontWeight: 800 }}>▌</span>
          ) : null}
        </div>
      </foreignObject>
    </g>
  );
};

const fitFontSize = (texts: string[], width: number, height: number): number => {
  for (let size = 22; size >= 10; size -= 1) {
    const charsPerLine = Math.max(8, Math.floor(width / (size * 0.56)));
    const totalHeight = texts.reduce((total, text) => {
      const lines = Math.max(1, Math.ceil(text.length / charsPerLine));
      return total + lines * size * 1.18 + 2;
    }, 0);
    if (totalHeight <= height - 2) return size;
  }
  return 10;
};

const RegionText: React.FC<{
  region: Region;
  actions: Action[];
  frame: number;
  color: string;
  language: string;
}> = ({ region, actions, frame, color, language }) => {
  const rtl = isRtlLanguage(language);
  if (!actions.length) return null;
  const x = region.x * VIRTUAL_WIDTH + 7;
  const y = region.y * VIRTUAL_HEIGHT + 3;
  const width = region.width * VIRTUAL_WIDTH - 14;
  const height = region.height * VIRTUAL_HEIGHT - 6;
  const fontSize = Math.min(
    14,
    fitFontSize(
      actions.map((action) => cleanMultilineText(action.text)),
      width,
      height,
    ),
  );
  return (
    <foreignObject x={x} y={y} width={width} height={height}>
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          gap: 2,
          overflow: "hidden",
          background: "rgba(251,250,245,0.34)",
          borderRadius: 4,
          padding: "2px 4px",
          direction: rtl ? "rtl" : "ltr",
        }}
      >
        {actions.map((action) => {
          const text = cleanMultilineText(action.text);
          const started = frame >= action.revealStartFrame;
          const chars = Math.floor(
            interpolate(
              frame,
              [
                action.revealStartFrame,
                action.revealStartFrame + action.revealDurationInFrames,
              ],
              [0, text.length],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
            ),
          );
          return (
            <div
              key={action.actionId}
              style={{
                opacity: started ? 1 : 0,
                borderLeft:
                  rtl && action.actionType !== "write_equation"
                    ? "none"
                    : `3px solid ${color}`,
                borderRight:
                  rtl && action.actionType !== "write_equation"
                    ? `3px solid ${color}`
                    : "none",
                paddingLeft:
                  rtl && action.actionType !== "write_equation" ? 0 : 6,
                paddingRight:
                  rtl && action.actionType !== "write_equation" ? 6 : 0,
                color: "#0b1f38",
                fontFamily:
                  action.actionType === "write_equation"
                    ? EQUATION_FONT_STACK
                    : fontForLanguage(language),
                fontSize,
                lineHeight: rtl ? 1.28 : 1.16,
                fontWeight: 600,
                overflow: "hidden",
                direction:
                  action.actionType === "write_equation"
                    ? "ltr"
                    : rtl
                      ? "rtl"
                      : "ltr",
                textAlign:
                  action.actionType === "write_equation"
                    ? "left"
                    : rtl
                      ? "right"
                      : "left",
              }}
            >
              {text.slice(0, chars)}
              {chars < text.length && Math.floor(frame / 7) % 2 === 0 ? (
                <span style={{ color, fontWeight: 800 }}>▌</span>
              ) : null}
            </div>
          );
        })}
      </div>
    </foreignObject>
  );
};

const DominantTextTray: React.FC<{
  region: Region;
  actions: Action[];
  frame: number;
  color: string;
  language: string;
}> = ({ region, actions, frame, color, language }) => {
  const rtl = isRtlLanguage(language);
  if (!actions.length) return null;
  const trayHeight = Math.min(54, region.height * VIRTUAL_HEIGHT * 0.16);
  const x = region.x * VIRTUAL_WIDTH + 7;
  const y = (region.y + region.height) * VIRTUAL_HEIGHT - trayHeight - 3;
  const width = region.width * VIRTUAL_WIDTH - 14;
  const columns = actions.length > 2 ? 2 : 1;
  return (
    <foreignObject x={x} y={y} width={width} height={trayHeight}>
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "grid",
          gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
          gap: 4,
          overflow: "hidden",
          background: "rgba(251,250,245,0.30)",
          borderTop: "1px dashed rgba(15,23,42,0.16)",
          borderRadius: 4,
          padding: "2px 4px",
          direction: rtl ? "rtl" : "ltr",
        }}
      >
        {actions.map((action) => {
          const text = truncate(cleanMultilineText(action.text), 96);
          const started = frame >= action.revealStartFrame;
          const chars = Math.floor(
            interpolate(
              frame,
              [
                action.revealStartFrame,
                action.revealStartFrame + action.revealDurationInFrames,
              ],
              [0, text.length],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
            ),
          );
          return (
            <div
              key={action.actionId}
              style={{
                opacity: started ? 1 : 0,
                borderLeft:
                  rtl && action.actionType !== "write_equation"
                    ? "none"
                    : `3px solid ${color}`,
                borderRight:
                  rtl && action.actionType !== "write_equation"
                    ? `3px solid ${color}`
                    : "none",
                paddingLeft:
                  rtl && action.actionType !== "write_equation" ? 0 : 5,
                paddingRight:
                  rtl && action.actionType !== "write_equation" ? 5 : 0,
                color: "#0b1f38",
                fontFamily:
                  action.actionType === "write_equation"
                    ? EQUATION_FONT_STACK
                    : fontForLanguage(language),
                fontSize: 11.8,
                lineHeight: rtl ? 1.28 : 1.15,
                fontWeight: 600,
                overflow: "hidden",
                direction:
                  action.actionType === "write_equation"
                    ? "ltr"
                    : rtl
                      ? "rtl"
                      : "ltr",
                textAlign:
                  action.actionType === "write_equation"
                    ? "left"
                    : rtl
                      ? "right"
                      : "left",
              }}
            >
              {text.slice(0, chars)}
              {chars < text.length && Math.floor(frame / 7) % 2 === 0 ? (
                <span style={{ color, fontWeight: 800 }}>▌</span>
              ) : null}
            </div>
          );
        })}
      </div>
    </foreignObject>
  );
};

const TakeawayStrip: React.FC<{
  region: Region;
  text: string;
  frame: number;
  language: string;
}> = ({ region, text, frame, language }) => {
  const rtl = isRtlLanguage(language);
  const t = uiText(language);
  const opacity = interpolate(frame, [4, 14], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const x = region.x * VIRTUAL_WIDTH + 7;
  const y = region.y * VIRTUAL_HEIGHT + 3;
  const width = region.width * VIRTUAL_WIDTH - 14;
  const height = region.height * VIRTUAL_HEIGHT - 6;
  const maxLines = rtl ? (height >= 50 ? 2 : 1) : height >= 62 ? 2 : 1;
  const fontSize = Math.max(
    18,
    Math.min(20, fitFontSize([text], width - 62, height - 10)),
  );
  return (
    <foreignObject x={x} y={y} width={width} height={height} opacity={opacity}>
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          gap: 9,
          direction: rtl ? "rtl" : "ltr",
          background: "#fff7ed",
          border: "1px solid #fed7aa",
          borderRadius: 7,
          padding: "5px 10px",
          overflow: "hidden",
        }}
      >
        <span
          style={{
            flex: "0 0 auto",
            fontSize: 10,
            fontWeight: 800,
            letterSpacing: rtl ? 0 : 1.1,
            textTransform: rtl ? "none" : "uppercase",
            color: "#b45309",
            direction: rtl ? "rtl" : "ltr",
          }}
        >
          {t.takeaway}
        </span>
        <span
          style={{
            fontSize,
            lineHeight: rtl ? 1.4 : 1.3,
            fontWeight: 700,
            color: "#7c2d12",
            display: "-webkit-box",
            WebkitLineClamp: maxLines,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
            direction: rtl ? "rtl" : "ltr",
            textAlign: rtl ? "right" : "left",
          }}
        >
          {text}
        </span>
      </div>
    </foreignObject>
  );
};

export const WhiteboardCanvas: React.FC<{
  scene: SceneData;
  frame: number;
  activeSegmentId?: string;
  activeExplanation?: ExplanationCard;
  language: string;
}> = ({ scene, frame, activeSegmentId, activeExplanation, language }) => {
  const regions = ((scene.layout as { regions?: Region[] }).regions ?? []) as Region[];
  const dominant = dominantRegion(regions);
  const regionOrder = new Map(
    regions.map((region, index) => [region.region_id, index]),
  );
  const segmentOrder = new Map(
    scene.audioSegments.map((segment, index) => [segment.segmentId, index]),
  );
  const activeSegmentIndex = activeSegmentId
    ? (segmentOrder.get(activeSegmentId) ?? 0)
    : 0;
  const isRecentAction = (action: Action): boolean =>
    (segmentOrder.get(action.segmentId) ?? 0) >= activeSegmentIndex - 1;
  const opacityFor = (action: Action): number => {
    const index = segmentOrder.get(action.segmentId) ?? 0;
    if (index === activeSegmentIndex) return 1;
    if (index === activeSegmentIndex - 1) return 0.74;
    return 0.36;
  };
  const colorFor = (action: Action): string => {
    if (action.semanticRole && SEMANTIC_COLORS[action.semanticRole]) {
      return SEMANTIC_COLORS[action.semanticRole];
    }
    return COLORS[(regionOrder.get(action.regionId) ?? 0) % COLORS.length];
  };

  const actions = scaleToDominant(
    [...scene.actions].sort((a, b) => a.order - b.order),
    regions,
  );
  const shapes = actions.filter(
    (action) =>
      action.actionType.startsWith("draw_") && action.actionType !== "erase",
  );
  const occupancy = buildOccupancy(
    shapes,
    frame,
    regions.filter(
      (region) =>
        region.region_id !== dominant?.region_id &&
        region.kind !== "title",
    ),
  );
  const containerBoxes = containerBoxesFor(shapes);
  const labelActions = actions.filter(
    (action) =>
      action.actionType === "write_label" && action.points.length === 1,
  );
  const quadrants = new Set(
    labelActions.map(
      (action) =>
        `${action.points[0].x < 0.5 ? "L" : "R"}${
          action.points[0].y < 0.5 ? "T" : "B"
        }`,
    ),
  );
  const hasCentralCircle = shapes.some((action) => {
    if (
      action.actionType !== "draw_circle" ||
      action.points.length < 2
    ) {
      return false;
    }
    const centerX = (action.points[0].x + action.points[1].x) / 2;
    const centerY = (action.points[0].y + action.points[1].y) / 2;
    return (
      Math.abs(centerX - 0.5) < 0.12 &&
      Math.abs(centerY - 0.5) < 0.16 &&
      Math.abs(action.points[0].x - action.points[1].x) > 0.12
    );
  });
  const compactLabels =
    labelActions.length >= 6 && quadrants.size >= 3 && hasCentralCircle;
  const anchoredLabels = compactLabels
    ? compactLabelPlacements(
        actions,
        frame,
        activeSegmentId,
        segmentOrder,
        scene.audioSegments.length,
        scene.title,
      )
    : layoutLabels(
        actions,
        frame,
        activeSegmentId,
        segmentOrder,
        scene.audioSegments.length,
        scene.title,
        occupancy,
        containerBoxes,
      );
  const unanchored = actions.filter(
    (action) =>
      (action.actionType === "write_text" ||
        action.actionType === "write_equation") &&
      cleanText(action.text).toLowerCase() !== cleanText(scene.title).toLowerCase() &&
      isRecentAction(action) &&
      frame >= action.revealStartFrame,
  );
  const regionText = new Map<string, Action[]>();
  const trayActions: Action[] = [];
  for (const action of unanchored) {
    const region = regions.find((item) => item.region_id === action.regionId);
    if (
      region &&
      region.region_id !== dominant?.region_id &&
      ["summary", "equation", "content", "example"].includes(region.kind)
    ) {
      const list = regionText.get(region.region_id) ?? [];
      list.push(action);
      regionText.set(region.region_id, list);
    } else {
      trayActions.push(action);
    }
  }
  const summaryRegion = regions.find(
    (region) =>
      region.kind === "summary" &&
      region.region_id !== dominant?.region_id,
  );
  const summaryActions = summaryRegion
    ? regionText.get(summaryRegion.region_id) ?? []
    : [];
  const hasVisibleSummary = summaryActions.some(
    (action) => frame >= action.revealStartFrame,
  );
  const activeTakeaway = activeExplanation?.takeaway
    ?.replace(/\s+/g, " ")
    .trim();

  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
      <svg
        viewBox={`0 0 ${VIRTUAL_WIDTH} ${VIRTUAL_HEIGHT}`}
        width="100%"
        height="100%"
        preserveAspectRatio="xMidYMid meet"
        style={{ position: "absolute", inset: 0 }}
      >
        <defs>
          {MARKER_COLORS.map((color) => (
            <marker
              key={color}
              id={`arrow-${color.slice(1)}`}
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <polygon points="0 0, 8 4, 0 8" fill={color} />
            </marker>
          ))}
        </defs>
        {shapes.map((action) => (
          <Shape
            key={action.actionId}
            action={action}
            frame={frame}
            color={colorFor(action)}
            opacity={opacityFor(action)}
          />
        ))}
        {compactLabels
          ? anchoredLabels.map((placement) => (
              <CompactLabel
                key={placement.action.actionId}
                placement={placement}
                color={colorFor(placement.action)}
                language={language}
              />
            ))
          : anchoredLabels.map((placement) => {
              const highlight = scene.highlights.find(
                (item) =>
                  item.targetActionId === placement.action.actionId &&
                  frame >= item.startFrame &&
                  frame < item.startFrame + item.durationInFrames,
              );
              return (
                <AnchorLabel
                  key={placement.action.actionId}
                  placement={placement}
                  frame={frame}
                  color={colorFor(placement.action)}
                  highlighted={Boolean(highlight)}
                  language={language}
                />
              );
            })}
        {regions.map((region) => (
          <RegionText
            key={region.region_id}
            region={region}
            actions={regionText.get(region.region_id) ?? []}
            frame={frame}
            color={COLORS[(regionOrder.get(region.region_id) ?? 0) % COLORS.length]}
            language={language}
          />
        ))}
        {summaryRegion && !hasVisibleSummary && activeTakeaway ? (
          <TakeawayStrip
            region={summaryRegion}
            text={activeTakeaway}
            frame={frame}
            language={language}
          />
        ) : null}
        {dominant && trayActions.length ? (
          <DominantTextTray
            region={dominant}
            actions={trayActions.slice(0, 4)}
            frame={frame}
            color={COLORS[(regionOrder.get(dominant.region_id) ?? 0) % COLORS.length]}
            language={language}
          />
        ) : null}
      </svg>
    </div>
  );
};
