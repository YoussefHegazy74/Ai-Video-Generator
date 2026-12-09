import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  DocumentSummary,
  GenerationJob,
  GenerationLanguage,
} from "../api/types";
import { LanguageProvider } from "../i18n";

const apiMock = vi.hoisted(() => ({
  startGeneration: vi.fn(),
  getGenerationJob: vi.fn(),
}));

vi.mock("../api/client", () => ({
  api: apiMock,
  ApiError: class ApiError extends Error {
    status = 0;
    code = "error";
    detail = "error";
  },
}));

import { GenerationPanel } from "../components/GenerationPanel";

const DOCUMENT: DocumentSummary = {
  document_id: "doc-generation",
  title: "Generation Guide",
  source_filename: "generation_guide.pdf",
  page_count: 3,
  char_count: 300,
  status: "ready",
  index_status: "ready",
  chunk_count: 6,
  content_sha256: "abc123",
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
  video_count: 0,
  video_languages: [],
};

const job = (overrides: Partial<GenerationJob> = {}): GenerationJob => ({
  job_id: "gen-1",
  document_id: DOCUMENT.document_id,
  language: "en" as GenerationLanguage,
  audience_level: "intermediate",
  teaching_style: "none",
  custom_guidance: "",
  status: "queued",
  stage: "queued",
  stage_message: "Waiting to start",
  error: null,
  video_id: null,
  video: null,
  created_at: "2026-12-01T00:00:00Z",
  started_at: null,
  completed_at: null,
  updated_at: "2026-12-01T00:00:00Z",
  ...overrides,
});

const renderPanel = (pollIntervalMs = 10, onWatch = vi.fn()) => {
  render(
    <LanguageProvider>
      <GenerationPanel
        document={DOCUMENT}
        onWatch={onWatch}
        pollIntervalMs={pollIntervalMs}
      />
    </LanguageProvider>,
  );
  return { onWatch };
};

describe("GenerationPanel", () => {
  beforeEach(() => {
    window.localStorage.clear();
    apiMock.startGeneration.mockReset();
    apiMock.getGenerationJob.mockReset();
    apiMock.startGeneration.mockResolvedValue(job());
    apiMock.getGenerationJob.mockResolvedValue(
      job({
        status: "completed",
        stage: "completed",
        stage_message: "Your lesson is ready",
        video_id: "video-new",
        video: {
          video_id: "video-new",
          document_id: DOCUMENT.document_id,
          lesson_id: "lesson-new",
          title: "Generated lesson",
          language: "en",
          generation_mode: "full",
          source_filename: DOCUMENT.source_filename,
          media_url: "/api/v1/media/video-new",
          size_bytes: 100,
          duration_seconds: 120,
          width: 1920,
          height: 1080,
          fps: 30,
          video_codec: "h264",
          audio_codec: "aac",
          sha256: "hash",
          available: true,
          created_at: "2026-12-01T00:00:00Z",
        },
        completed_at: "2026-12-01T00:01:00Z",
      }),
    );
  });

  it("selects exactly one of English and Arabic", async () => {
    renderPanel();
    const english = screen.getByRole("radio", { name: /English/i });
    const arabic = screen.getByRole("radio", { name: /العربية/i });
    expect(english).toBeChecked();
    expect(arabic).not.toBeChecked();
    await userEvent.click(arabic);
    expect(arabic).toBeChecked();
    expect(english).not.toBeChecked();
    expect(
      screen.getByText("Selected language"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("العربية").length).toBeGreaterThan(0);
  });

  it("defaults to intermediate audience and no analogies", () => {
    renderPanel();
    expect(screen.getByText("Analogy Style")).toBeInTheDocument();
    expect(screen.queryByText("Teaching style")).not.toBeInTheDocument();
    expect(
      screen.getByRole("radio", { name: /Intermediate/i }),
    ).toBeChecked();
    expect(
      screen.getByRole("radio", { name: /No Analogies/i }),
    ).toBeChecked();
    expect(
      screen.getByText(
        "The video always uses Whiteboard visuals. This setting only changes how concepts are explained.",
      ),
    ).toBeInTheDocument();
  });

  it("treats a legacy whiteboard selection as no analogies", () => {
    window.localStorage.setItem(
      `lumina.generation.style.${DOCUMENT.document_id}`,
      "whiteboard",
    );
    renderPanel();
    expect(
      screen.getByRole("radio", { name: /No Analogies/i }),
    ).toBeChecked();
  });

  it("sends only en when English is selected", async () => {
    renderPanel();
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(apiMock.startGeneration).toHaveBeenCalledTimes(1);
    expect(apiMock.startGeneration).toHaveBeenCalledWith(
      DOCUMENT.document_id,
      "en",
      {
        audienceLevel: "intermediate",
        teachingStyle: "none",
        customGuidance: "",
      },
    );
  });

  it("sends only ar when Arabic is selected", async () => {
    renderPanel();
    await userEvent.click(screen.getByRole("radio", { name: /العربية/i }));
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(apiMock.startGeneration).toHaveBeenCalledTimes(1);
    expect(apiMock.startGeneration).toHaveBeenCalledWith(
      DOCUMENT.document_id,
      "ar",
      {
        audienceLevel: "intermediate",
        teachingStyle: "none",
        customGuidance: "",
      },
    );
  });

  it("sends none when No Analogies is selected", async () => {
    renderPanel();
    await userEvent.click(
      screen.getByRole("radio", { name: /Football Analogies/i }),
    );
    await userEvent.click(
      screen.getByRole("radio", { name: /No Analogies/i }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(apiMock.startGeneration).toHaveBeenCalledWith(
      DOCUMENT.document_id,
      "en",
      {
        audienceLevel: "intermediate",
        teachingStyle: "none",
        customGuidance: "",
      },
    );
  });

  it("sends audience, style, and custom guidance selections", async () => {
    renderPanel();
    await userEvent.click(screen.getByRole("radio", { name: /Advanced/i }));
    await userEvent.click(
      screen.getByRole("radio", { name: /Cooking analogies/i }),
    );
    await userEvent.type(
      screen.getByRole("textbox", { name: /Additional instructions/i }),
      "Use a short kitchen example.",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(apiMock.startGeneration).toHaveBeenCalledWith(
      DOCUMENT.document_id,
      "en",
      {
        audienceLevel: "advanced",
        teachingStyle: "cooking",
        customGuidance: "Use a short kitchen example.",
      },
    );
  });

  it("limits custom guidance to the backend maximum", () => {
    renderPanel();
    const field = screen.getByRole("textbox", {
      name: /Additional instructions/i,
    });
    expect(field).toHaveAttribute("maxlength", "2000");
  });

  it("does not start generation on mount", () => {
    renderPanel();
    expect(apiMock.startGeneration).not.toHaveBeenCalled();
  });

  it("does not create a second request after repeated clicks", async () => {
    let resolveStart: (value: GenerationJob) => void = () => undefined;
    apiMock.startGeneration.mockReturnValue(
      new Promise<GenerationJob>((resolve) => {
        resolveStart = resolve;
      }),
    );
    renderPanel();
    const button = screen.getByRole("button", { name: "Generate Lesson" });
    await userEvent.click(button);
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(apiMock.startGeneration).toHaveBeenCalledTimes(1);
    await act(async () => {
      resolveStart(job());
    });
  });

  it("displays queued and stage-based processing status", async () => {
    apiMock.startGeneration.mockResolvedValue(job());
    apiMock.getGenerationJob.mockResolvedValue(
      job({
        status: "processing",
        stage: "generating_scenes",
        stage_message: "Generating scene 2 of 4",
      }),
    );
    renderPanel();
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(
      await screen.findByText("Generating your lesson"),
    ).toBeInTheDocument();
    expect(await screen.findByText("Scene 2 of 4")).toBeInTheDocument();
  });

  it("shows the checkpoint-restoring stage during a resume", async () => {
    apiMock.startGeneration.mockResolvedValue(job());
    apiMock.getGenerationJob.mockResolvedValue(
      job({
        status: "processing",
        stage: "restoring_checkpoints",
        stage_message: "Restoring completed scene checkpoints",
      }),
    );
    renderPanel(50);
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(
      await screen.findByText("Restoring completed scenes"),
    ).toBeInTheDocument();
  });

  it("restores a persisted job after the page is reopened", async () => {
    window.localStorage.setItem(
      `lumina.generation.job.${DOCUMENT.document_id}`,
      "gen-1",
    );
    apiMock.getGenerationJob.mockResolvedValue(
      job({
        status: "completed",
        stage: "completed",
        stage_message: "Your lesson is ready",
        video_id: "video-restored",
        completed_at: "2026-12-01T00:01:00Z",
      }),
    );
    renderPanel();
    expect(
      await screen.findByText("Your lesson is ready"),
    ).toBeInTheDocument();
    expect(apiMock.getGenerationJob).toHaveBeenCalledWith("gen-1");
    expect(apiMock.startGeneration).not.toHaveBeenCalled();
  });

  it("does not expose the generate form when status polling fails", async () => {
    window.localStorage.setItem(
      `lumina.generation.job.${DOCUMENT.document_id}`,
      "gen-1",
    );
    apiMock.getGenerationJob.mockRejectedValue(new Error("network down"));
    renderPanel();
    expect(
      await screen.findByText(/Connection lost while checking progress/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Generate Lesson" }),
    ).not.toBeInTheDocument();
    expect(apiMock.startGeneration).not.toHaveBeenCalled();
  });

  it("loads the generated video and calls watch with its real ID", async () => {
    const { onWatch } = renderPanel();
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(
      await screen.findByText("Your lesson is ready"),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Watch lesson" }));
    expect(onWatch).toHaveBeenCalledWith("video-new", "en");
  });

  it("shows a failed job and requires a deliberate retry", async () => {
    apiMock.startGeneration.mockResolvedValue(job());
    apiMock.getGenerationJob.mockResolvedValue(
      job({
        status: "failed",
        stage: "failed",
        stage_message: "Generation failed",
        error: "The renderer failed during validation.",
        completed_at: "2026-12-01T00:01:00Z",
      }),
    );
    renderPanel();
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(
      await screen.findByText("The renderer failed during validation."),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Your document is still indexed/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Completed scenes are saved/i),
    ).toBeInTheDocument();
    expect(apiMock.startGeneration).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      screen.getByRole("button", { name: "Generate Lesson" }),
    ).toBeInTheDocument();
    expect(apiMock.startGeneration).toHaveBeenCalledTimes(1);
    apiMock.getGenerationJob.mockResolvedValue(
      job({
        status: "processing",
        stage: "starting",
        stage_message: "Starting the generation worker",
      }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    await waitFor(() =>
      expect(apiMock.startGeneration).toHaveBeenCalledTimes(2),
    );
  });

  it("shows queued status before the worker claims the job", async () => {
    apiMock.startGeneration.mockResolvedValue(job());
    apiMock.getGenerationJob.mockResolvedValue(job());
    renderPanel(50);
    await userEvent.click(
      screen.getByRole("button", { name: "Generate Lesson" }),
    );
    expect(await screen.findByText("Queued")).toBeInTheDocument();
    expect(screen.getByText("Waiting to start")).toBeInTheDocument();
  });
});
