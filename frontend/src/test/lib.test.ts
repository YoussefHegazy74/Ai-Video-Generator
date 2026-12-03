import { describe, expect, it } from "vitest";
import type { DocumentSummary, VideoMetadata } from "../api/types";
import {
  documentStats,
  formatDuration,
  groupVideosByLanguage,
  pickDefaultLanguage,
  pickDefaultVideo,
  videoGroupKey,
} from "../lib";

const video = (overrides: Partial<VideoMetadata>): VideoMetadata => ({
  video_id: "video",
  document_id: "doc",
  lesson_id: "lesson",
  title: "Lesson",
  language: "en",
  generation_mode: "full",
  source_filename: "source.pdf",
  media_url: "/api/v1/media/video",
  size_bytes: 100,
  duration_seconds: 60,
  width: 1920,
  height: 1080,
  fps: 30,
  video_codec: "h264",
  audio_codec: "aac",
  sha256: "hash",
  available: true,
  created_at: "2026-01-01T00:00:00Z",
  ...overrides,
});

describe("library helpers", () => {
  it("formats durations", () => {
    expect(formatDuration(0)).toBe("—");
    expect(formatDuration(65)).toBe("1:05");
    expect(formatDuration(3661)).toBe("1:01:01");
  });

  it("groups videos by language and prefers the latest full video", () => {
    const videos = [
      video({ video_id: "preview", generation_mode: "preview", created_at: "2026-02-01T00:00:00Z" }),
      video({ video_id: "v4", created_at: "2026-03-01T00:00:00Z" }),
      video({ video_id: "ar", language: "ar-EG" }),
    ];
    const grouped = groupVideosByLanguage(videos);
    expect(grouped.get("en")?.map((item) => item.video_id)).toEqual(["v4", "preview"]);
    expect(pickDefaultVideo(videos)?.video_id).toBe("v4");
    expect(pickDefaultLanguage(videos)).toBe("en");
  });

  it("merges ar and ar-EG into one Arabic version group", () => {
    expect(videoGroupKey("ar")).toBe("ar-EG");
    expect(videoGroupKey("ar-EG")).toBe("ar-EG");
    expect(videoGroupKey("en")).toBe("en");
    const grouped = groupVideosByLanguage([
      video({
        video_id: "legacy-ar",
        language: "ar-EG",
        created_at: "2026-01-01T00:00:00Z",
      }),
      video({
        video_id: "new-ar",
        language: "ar",
        created_at: "2026-02-01T00:00:00Z",
      }),
    ]);
    expect(grouped.get("ar-EG")?.map((item) => item.video_id)).toEqual([
      "new-ar",
      "legacy-ar",
    ]);
  });

  it("computes document stats from real metadata", () => {
    const docs: DocumentSummary[] = [
      {
        document_id: "a",
        title: "A",
        source_filename: "a.pdf",
        page_count: 2,
        char_count: 100,
        status: "ready",
        index_status: "ready",
        chunk_count: 4,
        content_sha256: "a",
        created_at: "",
        updated_at: "",
        video_count: 2,
        video_languages: ["en"],
      },
      {
        document_id: "b",
        title: "B",
        source_filename: "b.docx",
        page_count: 1,
        char_count: 50,
        status: "ready",
        index_status: "failed",
        chunk_count: 0,
        content_sha256: "b",
        created_at: "",
        updated_at: "",
        video_count: 0,
        video_languages: [],
      },
    ];
    expect(documentStats(docs)).toMatchObject({
      total: 2,
      ready: 1,
      videos: 2,
      indexedChunks: 4,
    });
  });
});
