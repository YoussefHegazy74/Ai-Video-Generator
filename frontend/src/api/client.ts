import type {
  ChatMessage,
  ChatResponse,
  ConversationHistory,
  ConversationSummary,
  DocumentDetail,
  DocumentStatus,
  DocumentSummary,
  GenerationAudience,
  GenerationJob,
  GenerationLanguage,
  GenerationTeachingStyle,
  HealthResponse,
  UploadResponse,
  VideoMetadata,
} from "./types";

const DEFAULT_BASE_URL = "http://127.0.0.1:8000";
const STUDENT_KEY = "lumina.student-id";

export class ApiError extends Error {
  status: number;
  code: string;
  detail: string;

  constructor(status: number, code: string, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

export type ApiClientOptions = {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  studentId?: string;
};

export type GenerationOptions = {
  audienceLevel?: GenerationAudience;
  teachingStyle?: GenerationTeachingStyle;
  customGuidance?: string;
};

export type ApiClient = ReturnType<typeof createApiClient>;

function defaultStudentId(): string {
  if (typeof window === "undefined") {
    return "local-student";
  }
  const existing = window.localStorage.getItem(STUDENT_KEY);
  if (existing) return existing;
  const created =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? `student-${crypto.randomUUID()}`
      : `student-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  window.localStorage.setItem(STUDENT_KEY, created);
  return created;
}

function errorDetail(payload: unknown, fallback: string): { code: string; detail: string } {
  if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;
    const code = typeof record.code === "string" ? record.code : "request_failed";
    const detail =
      typeof record.detail === "string"
        ? record.detail
        : typeof record.message === "string"
          ? record.message
          : fallback;
    return { code, detail };
  }
  return { code: "request_failed", detail: fallback };
}

export function createApiClient(options: ApiClientOptions = {}) {
  const baseUrl = (options.baseUrl ?? import.meta.env.VITE_API_BASE_URL ?? DEFAULT_BASE_URL).replace(
    /\/$/,
    "",
  );
  const fetchImpl = options.fetchImpl ?? fetch.bind(globalThis);
  const studentId = options.studentId ?? defaultStudentId();

  async function request<T>(
    path: string,
    init: RequestInit = {},
    timeoutMs = 60_000,
  ): Promise<T> {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
    try {
      const headers = new Headers(init.headers);
      headers.set("Accept", "application/json");
      headers.set("X-Student-Id", studentId);
      if (init.body && !(init.body instanceof FormData)) {
        headers.set("Content-Type", "application/json");
      }
      const response = await fetchImpl(`${baseUrl}${path}`, {
        ...init,
        headers,
        signal: controller.signal,
      });
      const contentType = response.headers.get("content-type") || "";
      const payload = contentType.includes("application/json")
        ? await response.json()
        : await response.text();
      if (!response.ok) {
        const { code, detail } = errorDetail(payload, `Request failed (${response.status}).`);
        throw new ApiError(response.status, code, detail);
      }
      return payload as T;
    } catch (error) {
      if (error instanceof ApiError) throw error;
      if (error instanceof DOMException && error.name === "AbortError") {
        throw new ApiError(0, "request_timeout", "The request timed out. Please try again.");
      }
      throw new ApiError(
        0,
        "network_error",
        "Could not reach the learning backend. Check that the API server is running.",
      );
    } finally {
      window.clearTimeout(timeout);
    }
  }

  return {
    baseUrl,
    studentId,

    health: () => request<HealthResponse>("/api/v1/health"),

    listDocuments: () => request<DocumentSummary[]>("/api/v1/documents"),

    getDocument: (documentId: string) =>
      request<DocumentDetail>(`/api/v1/documents/${encodeURIComponent(documentId)}`),

    getDocumentStatus: (documentId: string) =>
      request<DocumentStatus>(
        `/api/v1/documents/${encodeURIComponent(documentId)}/status`,
      ),

    getDocumentVideos: (documentId: string) =>
      request<VideoMetadata[]>(
        `/api/v1/documents/${encodeURIComponent(documentId)}/videos`,
      ),

    startGeneration: (
      documentId: string,
      language: GenerationLanguage,
      options: GenerationOptions = {},
    ) =>
      request<GenerationJob>(
        `/api/v1/documents/${encodeURIComponent(documentId)}/generate`,
        {
          method: "POST",
          body: JSON.stringify({
            language,
            audience_level: options.audienceLevel ?? "intermediate",
            teaching_style: options.teachingStyle ?? "none",
            custom_guidance: options.customGuidance ?? "",
          }),
        },
        60_000,
      ),

    getGenerationJob: (jobId: string) =>
      request<GenerationJob>(
        `/api/v1/generation-jobs/${encodeURIComponent(jobId)}`,
        { cache: "no-store" },
        30_000,
      ),

    listGenerationJobs: (documentId: string) =>
      request<GenerationJob[]>(
        `/api/v1/documents/${encodeURIComponent(documentId)}/generation-jobs`,
      ),

    uploadDocument: async (file: File) => {
      const form = new FormData();
      form.append("file", file, file.name);
      return request<UploadResponse>(
        "/api/v1/documents",
        { method: "POST", body: form },
        180_000,
      );
    },

    createConversation: (
      documentId: string,
      options: { language?: string; title?: string } = {},
    ) =>
      request<ConversationSummary>(
        `/api/v1/documents/${encodeURIComponent(documentId)}/conversations`,
        {
          method: "POST",
          body: JSON.stringify({
            language: options.language,
            title: options.title,
          }),
        },
        60_000,
      ),

    listConversations: (documentId: string) =>
      request<ConversationSummary[]>(
        `/api/v1/documents/${encodeURIComponent(documentId)}/conversations`,
      ),

    getMessages: (conversationId: string) =>
      request<ConversationHistory>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
      ),

    sendMessage: (
      conversationId: string,
      content: string,
      language?: string,
    ) =>
      request<ChatResponse>(
        `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
        {
          method: "POST",
          body: JSON.stringify({ content, language }),
        },
        240_000,
      ),

    mediaUrl: (mediaPath: string) => {
      if (/^https?:\/\//i.test(mediaPath)) return mediaPath;
      return `${baseUrl}${mediaPath.startsWith("/") ? mediaPath : `/${mediaPath}`}`;
    },
  };
}

export const api = createApiClient();

export type { ChatMessage };
