import React from "react";
import type { DocumentSummary, UploadResponse } from "../api/types";
import { useLanguage } from "../i18n";
import { documentStats } from "../lib";
import { navigate } from "../router";
import { AlertIcon, BookIcon, CheckIcon, SparkIcon, VideoIcon } from "./Icons";
import { DocumentCard } from "./DocumentCard";
import { GenerationPanel } from "./GenerationPanel";
import { UploadCard } from "./UploadCard";

const SkeletonCard: React.FC = () => (
  <div className="document-card skeleton-card" aria-hidden="true">
    <div className="skeleton cover" />
    <div className="skeleton-copy">
      <div className="skeleton line short" />
      <div className="skeleton line" />
      <div className="skeleton line medium" />
    </div>
  </div>
);

export const LibraryPage: React.FC<{
  documents: DocumentSummary[];
  loading: boolean;
  error: string | null;
  backendState: "checking" | "online" | "offline";
  generationDocument: DocumentSummary | null;
  onRefresh: () => void;
  onUploaded: (result: UploadResponse) => void;
  onGenerationCompleted: () => void;
  onWatchGenerated: (videoId: string) => void;
  onDismissGeneration: () => void;
}> = ({
  documents,
  loading,
  error,
  backendState,
  generationDocument,
  onRefresh,
  onUploaded,
  onGenerationCompleted,
  onWatchGenerated,
  onDismissGeneration,
}) => {
  const { t } = useLanguage();
  const stats = documentStats(documents);
  const openDocument = (documentId: string) => navigate(`/documents/${encodeURIComponent(documentId)}`);

  return (
    <div className="library-page page-enter">
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow">
            <SparkIcon size={15} />
            {t("libraryEyebrow")}
          </span>
          <h1>{t("libraryTitle")}</h1>
          <p>{t("librarySubtitle")}</p>
          <div className="hero-actions">
            <button className="button primary" onClick={() => document.getElementById("add-document")?.scrollIntoView({ behavior: "smooth" })}>
              {t("addDocument")}
            </button>
            <button className="button ghost" onClick={onRefresh} disabled={loading}>
              {loading ? <span className="spinner small" /> : null}
              {t("refresh")}
            </button>
          </div>
          <div className="hero-stats" aria-label="Library summary">
            <div>
              <strong>{stats.total}</strong>
              <span>{t("statDocuments")}</span>
            </div>
            <div>
              <strong>{stats.ready}</strong>
              <span>{t("statReady")}</span>
            </div>
            <div>
              <strong>{stats.videos}</strong>
              <span>{t("statVideos")}</span>
            </div>
          </div>
        </div>
        <div className="hero-visual" aria-hidden="true">
          <div className="hero-board">
            <div className="board-topline">
              <span />
              <span />
              <span />
            </div>
            <div className="board-title-line" />
            <div className="board-diagram">
              <span className="node node-a" />
              <span className="node node-b" />
              <span className="node node-c" />
              <span className="node-link link-a" />
              <span className="node-link link-b" />
              <span className="node-link link-c" />
            </div>
            <div className="board-notes">
              <span />
              <span />
              <span />
            </div>
            <div className="board-sticky">
              <SparkIcon size={16} />
              ask anything
            </div>
          </div>
          <div className="floating-card floating-chat">
            <span className="floating-dot" />
            Grounded answer
          </div>
          <div className="floating-card floating-source">
            <BookIcon size={15} />
            page 4 · source
          </div>
        </div>
      </section>

      {backendState === "offline" ? (
        <div className="banner error" role="alert">
          <AlertIcon size={18} />
          <span>{t("backendOffline")}</span>
        </div>
      ) : null}

      {error ? (
        <div className="banner error" role="alert">
          <AlertIcon size={18} />
          <span>{error}</span>
          <button className="button small secondary" onClick={onRefresh}>
            {t("retry")}
          </button>
        </div>
      ) : null}

      <section id="add-document" className="upload-section">
        <UploadCard onUploaded={onUploaded} />
      </section>

      {generationDocument ? (
        <GenerationPanel
          key={generationDocument.document_id}
          document={generationDocument}
          onCompleted={() => onGenerationCompleted()}
          onWatch={(videoId) => onWatchGenerated(videoId)}
          onDismiss={onDismissGeneration}
        />
      ) : null}

      <section className="library-section" aria-labelledby="library-heading">
        <div className="section-heading">
          <div>
            <span className="eyebrow">{t("navLibrary")}</span>
            <h2 id="library-heading">{t("documentsTitle")}</h2>
            <p>{t("documentsSubtitle")}</p>
          </div>
          <span className="section-count">
            <BookIcon size={15} />
            {documents.length}
          </span>
        </div>

        {loading && documents.length === 0 ? (
          <div className="document-grid">
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </div>
        ) : documents.length === 0 ? (
          <div className="empty-state large">
            <span className="empty-icon">
              <BookIcon size={28} />
            </span>
            <h3>{t("emptyTitle")}</h3>
            <p>{t("emptyText")}</p>
            <button
              className="button primary"
              onClick={() => document.getElementById("add-document")?.scrollIntoView({ behavior: "smooth" })}
            >
              {t("addDocument")}
            </button>
          </div>
        ) : (
          <div className="document-grid">
            {documents.map((document) => (
              <DocumentCard
                key={document.document_id}
                document={document}
                onOpen={openDocument}
              />
            ))}
          </div>
        )}
      </section>

      <section className="feature-strip" aria-label="Platform capabilities">
        <div>
          <span className="feature-icon"><VideoIcon size={19} /></span>
          <strong>Generated lessons</strong>
          <p>English and Arabic whiteboard videos stay tied to the same document.</p>
        </div>
        <div>
          <span className="feature-icon"><SparkIcon size={19} /></span>
          <strong>Source-grounded chat</strong>
          <p>Answers return citations with real page numbers from the indexed document.</p>
        </div>
        <div>
          <span className="feature-icon"><CheckIcon size={19} /></span>
          <strong>One workspace</strong>
          <p>Watch, pause, ask, and continue the conversation without losing your place.</p>
        </div>
      </section>
    </div>
  );
};
