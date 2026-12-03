import React, { useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import type { UploadResponse } from "../api/types";
import { useLanguage } from "../i18n";
import { AlertIcon, UploadIcon } from "./Icons";

export const UploadCard: React.FC<{
  onUploaded: (result: UploadResponse) => void;
}> = ({ onUploaded }) => {
  const { t } = useLanguage();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const acceptFile = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setMessage(null);
    const extension = file.name.split(".").pop()?.toLowerCase();
    if (extension !== "pdf" && extension !== "docx") {
      setError(`${t("uploadError")} PDF / DOCX`);
      return;
    }
    setUploading(true);
    try {
      const result = await api.uploadDocument(file);
      setMessage(result.duplicate ? t("duplicateUpload") : t("uploadSuccess"));
      onUploaded(result);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : t("uploadError"));
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  return (
    <section className="upload-card" aria-labelledby="upload-title">
      <div className="upload-copy">
        <span className="eyebrow">{t("addDocument")}</span>
        <h2 id="upload-title">{t("uploadTitle")}</h2>
        <p>{t("uploadHint")}</p>
      </div>

      <div
        className={`dropzone ${dragging ? "is-dragging" : ""} ${uploading ? "is-busy" : ""}`}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          void acceptFile(event.dataTransfer.files?.[0]);
        }}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          className="sr-only"
          aria-label={t("uploadButton")}
          onChange={(event) => void acceptFile(event.target.files?.[0])}
        />
        <div className="dropzone-icon">
          <UploadIcon size={24} />
        </div>
        <div>
          <strong>{uploading ? t("uploading") : t("uploadHint")}</strong>
          <span>{t("uploadTypes")}</span>
        </div>
        <button
          type="button"
          className="button secondary"
          disabled={uploading}
          onClick={() => inputRef.current?.click()}
        >
          {uploading ? <span className="spinner small" /> : null}
          {uploading ? t("uploading") : t("uploadButton")}
        </button>
      </div>

      <p className="fine-print">{t("uploadVideoNote")}</p>
      {message ? <div className="inline-message success">{message}</div> : null}
      {error ? (
        <div className="inline-message error" role="alert">
          <AlertIcon size={16} />
          {error}
        </div>
      ) : null}
    </section>
  );
};
