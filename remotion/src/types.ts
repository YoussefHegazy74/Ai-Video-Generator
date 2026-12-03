export type Point = { x: number; y: number };

export type SentenceBoundary = {
  start_seconds: number;
  duration_seconds: number;
  text: string;
};

export type AudioSegment = {
  segmentId: string;
  src: string;
  startFrame: number;
  durationInFrames: number;
  durationSeconds: number;
  text: string;
  keyPointIds: string[];
  sentenceBoundaries?: SentenceBoundary[];
};

export type KeyPoint = {
  keyPointId: string;
  text: string;
  importance: string;
  sourceIds: string[];
};

export type Action = {
  actionId: string;
  actionType:
    | "write_text"
    | "write_equation"
    | "write_label"
    | "draw_line"
    | "draw_arrow"
    | "draw_rectangle"
    | "draw_circle"
    | "draw_path"
    | "draw_curve"
    | "draw_polygon"
    | "draw_grid"
    | "draw_axis"
    | "draw_dot"
    | "erase";
  segmentId: string;
  regionId: string;
  order: number;
  text: string | null;
  points: Point[];
  handwritingMode: string | null;
  strokeWidth?: number | null;
  rows?: number | null;
  columns?: number | null;
  semanticRole?: string | null;
  revealStartFrame: number;
  revealDurationInFrames: number;
};

export type Highlight = {
  highlightId: string;
  targetActionId: string;
  segmentId: string;
  style: string;
  startFrame: number;
  durationInFrames: number;
};

export type VisualItem = {
  visualId: string;
  purpose: string;
  kind: string;
  description: string;
  exactText: string[];
  accessibilityNotes: string[];
};

export type ExplanationCard = {
  explanationId: string;
  segmentIds: string[];
  title: string;
  definition: string;
  howItWorks: string[];
  keyTerms: string[];
  relationship: string | null;
  formula: string | null;
  example: string | null;
  takeaway: string;
  whyItMatters: string | null;
};

export type SceneData = {
  sceneId: string;
  sequence: number;
  title: string;
  objective: string;
  mainConcept?: string | null;
  visualFocus?: string | null;
  durationInFrames: number;
  audioSegments: AudioSegment[];
  actions: Action[];
  highlights: Highlight[];
  visualItems: VisualItem[];
  explanations?: ExplanationCard[];
  keyPoints: KeyPoint[];
  layout: Record<string, unknown>;
  continuity: Record<string, unknown>;
  presentationNotes: string[];
};

export type LessonProps = {
  lessonId: string;
  lessonTitle: string;
  sourceTitle?: string;
  language: string;
  generationPolicyVersion?: string;
  width: number;
  height: number;
  fps: number;
  titleDurationInFrames: number;
  totalDurationInFrames: number;
  durationSeconds: number;
  generatedAt: string;
  scenes: SceneData[];
};
