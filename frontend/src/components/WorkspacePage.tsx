import React, { useEffect, useState } from "react";
import { ApiError, api } from "../api/client";
import type { DocumentDetail } from "../api/types";
import { useLanguage } from "../i18n";
import { formatDate } from "../lib";
import { navigate, videoFromUrl } from "../router";
import { ChatPanel } from "./ChatPanel";
import { AlertIcon, BookIcon, ChevronIcon, FileIcon, VideoIcon } from "./Icons";
import { StatusBadge } from "./StatusBadge";
import { VideoStage } from "./VideoStage";

export const WorkspacePage: React.FC<{ documentId: string }> = ({ documentId }) => {
  const { t, language } = useLanguage();
  const [document, setDocument] = useState<DocumentDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getDocument(documentId)
      .then((detail) => {
        if (!cancelled) setDocument(detail);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.detail : t("documentError"));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [documentId, t]);

  if (loading) {
    return (
      <div className="workspace-page page-enter">
        <div className="workspace-loading">
          <span className="spinner" />
          {t("loading")}
        </div>
      </div>
    );
  }

  if (error || !document) {
    return (
      <div className="workspace-page page-enter">
        <button className="back-link" onClick={() => navigate("/")}>
          <ChevronIcon size={16} />
          {t("workspaceBack")}
        </button>
        <div className="empty-state large">
          <span className="empty-icon error-icon">
            <AlertIcon size={26} />
          </span>
          <h2>{error || t("documentError")}</h2>
          <p>{t("backendOffline")}</p>
          <button className="button primary" onClick={() => window.location.reload()}>
            {t("retry")}
          </button>
        </div>
      </div>
    );
  }

  const languages = Array.from(
    new Set(
      document.video_languages.map((code) =>
        code.startsWith("ar")
          ? t("languageArabic")
          : code.startsWith("en")
            ? t("languageEnglish")
            : code,
      ),
    ),
  ).join(" · ");

  return (
    <div className="workspace-page page-enter">
      <button className="back-link" onClick={() => navigate("/")}>
        <ChevronIcon size={16} />
        {t("workspaceBack")}
      </button>

      <header className="workspace-header">
        <div className="workspace-title">
          <span className="eyebrow">
            <BookIcon size={15} />
            {t("workspaceLesson")}
          </span>
          <h1>{document.title}</h1>
          <div className="workspace-subline">
            <span>{document.source_filename}</span>
            <span className="dot-separator" />
            <span>{document.page_count} {t("pages")}</span>
            <span className="dot-separator" />
            <span>{document.chunk_count} {t("chunks")}</span>
            <span className="dot-separator" />
            <span>{document.video_count} {t("videos")}{languages ? ` · ${languages}` : ""}</span>
            <span className="dot-separator" />
            <span>{formatDate(document.updated_at, language)}</span>
          </div>
        </div>
        <div className="workspace-status">
          <StatusBadge status={document.status} indexStatus={document.index_status} />
          <span className={`chat-ready-pill ${document.chat_ready ? "ready" : "waiting"}`}>
            <span className="status-dot" />
            {document.chat_ready ? t("chatReady") : t("chatNotReady")}
          </span>
        </div>
      </header>

      <div className="workspace-grid">
        <div className="workspace-main">
          <VideoStage
            documentTitle={document.title}
            videos={document.videos}
            loading={false}
            preferredVideoId={videoFromUrl()}
          />
          <div className="workspace-info-strip">
            <span className="info-strip-icon"><FileIcon size={17} /></span>
            <div>
              <strong>{document.source_filename}</strong>
              <span>
                {document.page_count} {t("pages")} · {document.chunk_count} {t("chunks")} ·{" "}
                <VideoIcon size={13} /> {document.video_count} {t("videos")}
              </span>
            </div>
            <span className="info-strip-meta">{document.content_sha256.slice(0, 10)}</span>
          </div>
        </div>

        <ChatPanel
          key={document.document_id}
          documentId={document.document_id}
          documentTitle={document.title}
          chatReady={document.chat_ready}
        />
      </div>
    </div>
  );
};
