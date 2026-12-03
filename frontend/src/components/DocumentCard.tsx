import React from "react";
import type { DocumentSummary } from "../api/types";
import { useLanguage } from "../i18n";
import { formatDate } from "../lib";
import { ChevronIcon, FileIcon, VideoIcon } from "./Icons";
import { StatusBadge } from "./StatusBadge";

const languageLabel = (code: string, english: string, arabic: string): string => {
  if (code.startsWith("ar")) return arabic;
  if (code.startsWith("en")) return english;
  return code;
};

export const DocumentCard: React.FC<{
  document: DocumentSummary;
  onOpen: (documentId: string) => void;
}> = ({ document, onOpen }) => {
  const { t, language } = useLanguage();
  const languages = Array.from(
    new Set(
      document.video_languages.map((code) =>
        languageLabel(code, t("languageEnglish"), t("languageArabic")),
      ),
    ),
  ).join(" · ");

  return (
    <article className="document-card">
      <button
        className="document-open-area"
        onClick={() => onOpen(document.document_id)}
        aria-label={`${t("openWorkspace")}: ${document.title}`}
      >
        <div className="document-cover" aria-hidden="true">
          <span className="cover-grid" />
          <span className="cover-sheet">
            <FileIcon size={28} />
            <span className="cover-lines" />
            <span className="cover-accent" />
          </span>
          <span className="cover-badge">
            {document.page_count} {t("pages")}
          </span>
        </div>

        <div className="document-body">
          <div className="document-topline">
            <span className="document-type">
              {document.source_filename.split(".").pop()?.toUpperCase() || "DOC"}
            </span>
            <StatusBadge status={document.status} indexStatus={document.index_status} />
          </div>
          <h3>{document.title}</h3>
          <p className="document-filename">{document.source_filename}</p>
          <div className="document-meta">
            <span>{document.chunk_count} {t("chunks")}</span>
            <span className="meta-separator" />
            <span className="video-meta">
              <VideoIcon size={15} />
              {document.video_count > 0
                ? `${document.video_count} ${t("videos")}${languages ? ` · ${languages}` : ""}`
                : t("noVideos")}
            </span>
          </div>
          <div className="document-footer">
            <span>{formatDate(document.updated_at, language)}</span>
            <span className="open-link">
              {t("openWorkspace")}
              <ChevronIcon size={15} />
            </span>
          </div>
        </div>
      </button>
    </article>
  );
};
