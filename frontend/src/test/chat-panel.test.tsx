import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ConversationHistory, ConversationSummary } from "../api/types";
import { LanguageProvider } from "../i18n";

const apiMock = vi.hoisted(() => ({
  listConversations: vi.fn(),
  getMessages: vi.fn(),
  createConversation: vi.fn(),
  sendMessage: vi.fn(),
}));

vi.mock("../api/client", () => ({
  api: apiMock,
  ApiError: class ApiError extends Error {
    status = 500;
    code = "error";
    detail = "error";
  },
}));

import { ChatPanel } from "../components/ChatPanel";

const conversation: ConversationSummary = {
  conversation_id: "conv-1",
  document_id: "doc-1",
  title: "Chat about a guide",
  language: "en",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  message_count: 2,
};

const history: ConversationHistory = {
  conversation,
  messages: [
    {
      message_id: "user-1",
      conversation_id: "conv-1",
      role: "user",
      content: "What is deep learning?",
      language: "en",
      citations: [],
      retrieval_metadata: {},
      created_at: "2026-01-01T00:00:00Z",
    },
    {
      message_id: "assistant-1",
      conversation_id: "conv-1",
      role: "assistant",
      content: "الـ CNN هي شبكة عصبية للصور.",
      language: "ar-EG",
      citations: [
        {
          document_id: "doc-1",
          source_filename: "guide.pdf",
          page_number: 6,
          chunk_id: "chunk-010",
          chunk_index: 9,
          section_title: "4. Major Architectures",
          relevant_excerpt: "CNNs are designed for grid-like data such as images.",
          similarity: 0.81,
        },
      ],
      retrieval_metadata: { grounding_status: "supported" },
      created_at: "2026-01-01T00:00:01Z",
    },
  ],
};

describe("ChatPanel", () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.history.replaceState({}, "", "/documents/doc-1");
    apiMock.listConversations.mockReset();
    apiMock.getMessages.mockReset();
    apiMock.createConversation.mockReset();
    apiMock.sendMessage.mockReset();
    apiMock.listConversations.mockResolvedValue([conversation]);
    apiMock.getMessages.mockResolvedValue(history);
  });

  it("loads history, renders Arabic RTL content, and exposes real citations", async () => {
    render(
      <LanguageProvider>
        <ChatPanel documentId="doc-1" documentTitle="Guide" chatReady />
      </LanguageProvider>,
    );

    const arabic = await screen.findByText("الـ CNN هي شبكة عصبية للصور.");
    const bubble = arabic.closest(".message-bubble");
    expect(bubble).toHaveAttribute("dir", "rtl");
    expect(screen.getByText("What is deep learning?")).toBeInTheDocument();
    expect(screen.getByText("Supported")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Sources"));
    expect(screen.getByText("Page 6")).toBeInTheDocument();
    expect(screen.getByText(/chunk-010/)).toBeInTheDocument();
    expect(screen.queryByText(/unavailable/i)).not.toBeInTheDocument();
  });

  it("shows the configured conversation and grounded notice", async () => {
    render(
      <LanguageProvider>
        <ChatPanel documentId="doc-1" documentTitle="Guide" chatReady />
      </LanguageProvider>,
    );
    expect(await screen.findByText(/Chat about a guide/)).toBeInTheDocument();
    expect(
      screen.getByText(/Answers are grounded in the selected document/i),
    ).toBeInTheDocument();
  });
});
