import type { DocumentSummary, VideoMetadata } from "./api/types";

export const isArabicLanguage = (language: string | null | undefined): boolean =>
  Boolean(language && language.toLowerCase().startsWith("ar"));

export const formatDuration = (seconds: number): string => {
  if (!Number.isFinite(seconds) || seconds <= 0) return "—";
  const total = Math.round(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) return `${hours}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  return `${minutes}:${String(secs).padStart(2, "0")}`;
};

export const formatBytes = (bytes: number): string => {
  if (!Number.isFinite(bytes) || bytes <= 0) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
};

export const formatDate = (value: string, locale: string): string => {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(locale === "ar" ? "ar-EG" : "en", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(date);
};

export const videoGroupKey = (language: string): string => {
  const normalized = language.trim().toLowerCase();
  if (normalized.startsWith("ar")) return "ar-EG";
  if (normalized.startsWith("en")) return "en";
  return language;
};

export const groupVideosByLanguage = (videos: VideoMetadata[]): Map<string, VideoMetadata[]> => {
  const groups = new Map<string, VideoMetadata[]>();
  for (const video of videos) {
    if (!video.available) continue;
    const key = videoGroupKey(video.language);
    const group = groups.get(key) ?? [];
    group.push(video);
    groups.set(key, group);
  }
  for (const group of groups.values()) {
    group.sort((a, b) => {
      const aFull = a.generation_mode === "full" ? 1 : 0;
      const bFull = b.generation_mode === "full" ? 1 : 0;
      if (aFull !== bFull) return bFull - aFull;
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    });
  }
  return groups;
};

export const pickDefaultVideo = (videos: VideoMetadata[]): VideoMetadata | undefined => {
  const groups = groupVideosByLanguage(videos);
  const preferred = groups.get("en") ?? [...groups.values()][0];
  return preferred?.[0];
};

export const pickDefaultLanguage = (videos: VideoMetadata[]): string => {
  const groups = groupVideosByLanguage(videos);
  if (groups.has("en")) return "en";
  if (groups.has("ar-EG")) return "ar-EG";
  return groups.keys().next().value ?? "";
};

export const documentStats = (documents: DocumentSummary[]) => ({
  total: documents.length,
  ready: documents.filter((document) => document.index_status === "ready").length,
  videos: documents.reduce((sum, document) => sum + document.video_count, 0),
  indexedChunks: documents.reduce((sum, document) => sum + document.chunk_count, 0),
});

export const isPreviewVideo = (video: VideoMetadata): boolean =>
  video.generation_mode === "preview";

export const formatMode = (
  mode: string,
  labels: { preview: string; full: string; unknown: string },
): string => {
  if (mode === "preview") return labels.preview;
  if (mode === "full" || mode === "automatic") return labels.full;
  return labels.unknown;
};

export const retrievalCount = (metadata: Record<string, unknown>): number => {
  const value = metadata.retrieved_chunks;
  return typeof value === "number" ? value : 0;
};
