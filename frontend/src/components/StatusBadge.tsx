import React from "react";
import { useLanguage } from "../i18n";

export const StatusBadge: React.FC<{
  status: string;
  indexStatus?: string;
  compact?: boolean;
}> = ({ status, indexStatus, compact = false }) => {
  const { t } = useLanguage();
  const failed = status === "failed" || indexStatus === "failed";
  const ready = indexStatus === "ready" || (status === "ready" && indexStatus !== "failed");
  const label = failed ? t("failed") : ready ? t("ready") : t("indexing");
  const className = failed ? "failed" : ready ? "ready" : "indexing";
  if (compact) {
    return (
      <span className={`status-badge compact ${className}`} title={label}>
        <span className="status-dot" />
        <span className="sr-only">{label}</span>
      </span>
    );
  }
  return (
    <span className={`status-badge ${className}`}>
      <span className="status-dot" />
      {label}
    </span>
  );
};
