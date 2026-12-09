import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient } from "../api/client";

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });

describe("API client", () => {
  it("sends the student header and resolves typed data", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse([
        {
          document_id: "doc-1",
          title: "A document",
        },
      ]),
    );
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
      studentId: "student-test",
    });
    const documents = await client.listDocuments();
    expect(documents[0].document_id).toBe("doc-1");
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe("http://api.test/api/v1/documents");
    expect((call[1].headers as Headers).get("X-Student-Id")).toBe("student-test");
  });

  it("maps API errors to ApiError", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({ code: "document_not_found", detail: "Document not found." }, 404),
    );
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
      studentId: "student-test",
    });
    await expect(client.getDocument("missing")).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      code: "document_not_found",
      detail: "Document not found.",
    } satisfies Partial<ApiError>);
  });

  it("builds media URLs safely", () => {
    const client = createApiClient({
      baseUrl: "http://api.test/",
      fetchImpl: (() => undefined) as unknown as typeof fetch,
      studentId: "student-test",
    });
    expect(client.mediaUrl("/api/v1/media/video-1")).toBe(
      "http://api.test/api/v1/media/video-1",
    );
    expect(client.mediaUrl("https://cdn.test/v.mp4")).toBe("https://cdn.test/v.mp4");
  });

  it("starts generation with one language and personalization defaults", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({
        job_id: "gen-1",
        document_id: "doc-1",
        language: "ar",
        status: "queued",
      }),
    );
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
      studentId: "student-test",
    });
    const job = await client.startGeneration("doc-1", "ar");
    expect(job.job_id).toBe("gen-1");
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe("http://api.test/api/v1/documents/doc-1/generate");
    expect(call[1].method).toBe("POST");
    expect(JSON.parse(String(call[1].body))).toEqual({
      language: "ar",
      audience_level: "intermediate",
      teaching_style: "none",
      custom_guidance: "",
    });
  });

  it("sends the selected personalization configuration", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({
        job_id: "gen-2",
        document_id: "doc-1",
        language: "en",
        audience_level: "advanced",
        teaching_style: "football",
        custom_guidance: "Use a match example.",
        status: "queued",
      }),
    );
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
      studentId: "student-test",
    });
    await client.startGeneration("doc-1", "en", {
      audienceLevel: "advanced",
      teachingStyle: "football",
      customGuidance: "Use a match example.",
    });
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(JSON.parse(String(call[1].body))).toEqual({
      language: "en",
      audience_level: "advanced",
      teaching_style: "football",
      custom_guidance: "Use a match example.",
    });
  });

  it("fetches a persisted generation job by ID", async () => {
    const fetchMock = vi.fn(async () =>
      jsonResponse({
        job_id: "gen-1",
        document_id: "doc-1",
        language: "en",
        status: "processing",
        stage: "rendering",
      }),
    );
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
      studentId: "student-test",
    });
    const job = await client.getGenerationJob("gen-1");
    expect(job.status).toBe("processing");
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe("http://api.test/api/v1/generation-jobs/gen-1");
  });

  it("uploads a document as multipart form data", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ document: {}, duplicate: false }));
    const client = createApiClient({
      baseUrl: "http://api.test",
      fetchImpl: fetchMock as unknown as typeof fetch,
      studentId: "student-test",
    });
    const file = new File(["hello"], "notes.pdf", { type: "application/pdf" });
    await client.uploadDocument(file);
    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe("http://api.test/api/v1/documents");
    expect(call[1].method).toBe("POST");
    expect(call[1].body).toBeInstanceOf(FormData);
    const headers = call[1].headers as Headers;
    expect(headers.get("Content-Type")).toBeNull();
  });
});
