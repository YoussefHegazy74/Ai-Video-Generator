import React, { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "./api/client";
import type { DocumentSummary, UploadResponse } from "./api/types";
import { AppShell } from "./components/AppShell";
import { LibraryPage } from "./components/LibraryPage";
import { WorkspacePage } from "./components/WorkspacePage";
import { useLanguage } from "./i18n";
import { navigate, useRoute } from "./router";

const GENERATION_DOCUMENT_KEY = "lumina.generation.last-document";

export const App: React.FC = () => {
  const { t } = useLanguage();
  const route = useRoute();
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [backendState, setBackendState] = useState<"checking" | "online" | "offline">(
    "checking",
  );
  const [generationDocumentId, setGenerationDocumentId] = useState<string | null>(
    () => window.localStorage.getItem(GENERATION_DOCUMENT_KEY),
  );

  const loadDocuments = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [health, list] = await Promise.all([api.health(), api.listDocuments()]);
      setBackendState(health.status === "ok" ? "online" : "offline");
      setDocuments(list);
    } catch (err) {
      setBackendState("offline");
      setDocuments([]);
      setError(err instanceof ApiError ? err.detail : t("backendOffline"));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  const handleUploaded = (result: UploadResponse) => {
    setGenerationDocumentId(result.document.document_id);
    window.localStorage.setItem(
      GENERATION_DOCUMENT_KEY,
      result.document.document_id,
    );
    void loadDocuments();
  };

  const dismissGeneration = () => {
    setGenerationDocumentId(null);
    window.localStorage.removeItem(GENERATION_DOCUMENT_KEY);
  };

  const watchGeneratedLesson = (videoId: string) => {
    if (!generationDocumentId) return;
    navigate(
      `/documents/${encodeURIComponent(generationDocumentId)}?video=${encodeURIComponent(videoId)}`,
    );
  };

  const generationDocument =
    documents.find((document) => document.document_id === generationDocumentId) ??
    null;

  return (
    <AppShell
      backendState={backendState}
      active={route.name === "workspace" ? "workspace" : "library"}
    >
      {route.name === "workspace" ? (
        <WorkspacePage documentId={route.documentId} />
      ) : (
        <LibraryPage
          documents={documents}
          loading={loading}
          error={error}
          backendState={backendState}
          generationDocument={generationDocument}
          onRefresh={() => void loadDocuments()}
          onUploaded={handleUploaded}
          onGenerationCompleted={() => void loadDocuments()}
          onWatchGenerated={watchGeneratedLesson}
          onDismissGeneration={dismissGeneration}
        />
      )}
    </AppShell>
  );
};
