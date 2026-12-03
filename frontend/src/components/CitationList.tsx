import React from "react";
import type { Citation } from "../api/types";
import { useLanguage } from "../i18n";
import { BookIcon } from "./Icons";

export const CitationList: React.FC<{ citations: Citation[] }> = ({ citations }) => {
  const { t } = useLanguage();
  if (!citations.length) return null;
  return (
    <details className="citation-list">
      <summary>
        <span className="citation-summary-icon">
          <BookIcon size={14} />
        </span>
        {t("citations")}
        <span className="citation-count">{citations.length}</span>
      </summary>
      <div className="citation-items">
        {citations.map((citation) => (
          <article className="citation-card" key={`${citation.chunk_id}-${citation.page_number}`}>
            <div className="citation-topline">
              <span className="page-pill">
                {t("page")} {citation.page_number}
              </span>
              {citation.section_title ? (
                <span className="citation-section" title={citation.section_title}>
                  {citation.section_title}
                </span>
              ) : null}
              <span className="citation-source" title={citation.source_filename}>
                {citation.source_filename}
              </span>
            </div>
            <p>{citation.relevant_excerpt}</p>
            <div className="citation-footer">
              <span>chunk {citation.chunk_id}</span>
              {citation.similarity > 0 ? (
                <span>{t("relevance")} {Math.round(citation.similarity * 100)}%</span>
              ) : null}
            </div>
          </article>
        ))}
      </div>
    </details>
  );
};
