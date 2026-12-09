export type DocumentSummary = {
  document_id: string;
  title: string;
  source_filename: string;
  page_count: number;
  char_count: number;
  status: string;
  index_status: string;
  chunk_count: number;
  content_sha256: string;
  created_at: string;
  updated_at: string;
  video_count: number;
  video_languages: string[];
};

export type VideoMetadata = {
  video_id: string;
  document_id: string;
  lesson_id: string;
  title: string;
  language: string;
  generation_mode: string;
  source_filename: string;
  media_url: string;
  size_bytes: number;
  duration_seconds: number;
  width: number;
  height: number;
  fps: number;
  video_codec: string;
  audio_codec: string;
  sha256: string;
  available: boolean;
  created_at: string;
};

export type DocumentDetail = DocumentSummary & {
  metadata: Record<string, unknown>;
  videos: VideoMetadata[];
  chat_ready: boolean;
};

export type DocumentStatus = {
  document_id: string;
  status: string;
  index_status: string;
  chunk_count: number;
  chat_ready: boolean;
  message: string;
};

export type Citation = {
  document_id: string;
  source_filename: string;
  page_number: number;
  chunk_id: string;
  chunk_index: number;
  section_title: string;
  relevant_excerpt: string;
  similarity: number;
};

export type ChatMessage = {
  message_id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  language: string;
  citations: Citation[];
  retrieval_metadata: Record<string, unknown>;
  created_at: string;
};

export type ChatResponse = {
  conversation_id: string;
  document_id: string;
  message: ChatMessage;
  citations: Citation[];
  retrieval_metadata: Record<string, unknown>;
  grounding_status: "supported" | "partial" | "unsupported" | string;
  additional_information: string | null;
};

export type ConversationSummary = {
  conversation_id: string;
  document_id: string;
  title: string;
  language: string;
  created_at: string;
  updated_at: string;
  message_count: number;
};

export type ConversationHistory = {
  conversation: ConversationSummary;
  messages: ChatMessage[];
};

export type UploadResponse = {
  document: DocumentSummary;
  duplicate: boolean;
  indexed_chunks: number;
  index_reused: boolean;
};

export type GenerationLanguage = "en" | "ar";

export type GenerationAudience = "beginner" | "intermediate" | "advanced";

/** Analogy style sent through the legacy `teaching_style` field name. */
export type GenerationTeachingStyle =
  | "none"
  | "football"
  | "cooking"
  | "gaming";

export type GenerationStatus = "queued" | "processing" | "completed" | "failed";

export type GenerationJob = {
  job_id: string;
  document_id: string;
  language: GenerationLanguage;
  audience_level: GenerationAudience;
  teaching_style: string;
  custom_guidance: string;
  status: GenerationStatus;
  stage: string;
  stage_message: string;
  error: string | null;
  video_id: string | null;
  video: VideoMetadata | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string;
};

export type HealthResponse = {
  status: string;
  database: string;
  version: string;
};
