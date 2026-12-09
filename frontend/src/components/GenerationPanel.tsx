import React, { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import type {
  DocumentSummary,
  GenerationAudience,
  GenerationJob,
  GenerationLanguage,
  GenerationTeachingStyle,
} from "../api/types";
import { useLanguage, type CopyKey } from "../i18n";
import {
  AlertIcon,
  CheckIcon,
  ChatIcon,
  FileIcon,
  SparkIcon,
} from "./Icons";

const JOB_KEY = (documentId: string) => `lumina.generation.job.${documentId}`;
const LANGUAGE_KEY = (documentId: string) =>
  `lumina.generation.language.${documentId}`;
const AUDIENCE_KEY = (documentId: string) =>
  `lumina.generation.audience.${documentId}`;
const STYLE_KEY = (documentId: string) =>
  `lumina.generation.style.${documentId}`;
const CUSTOM_GUIDANCE_MAX = 2000;

const AUDIENCES: GenerationAudience[] = [
  "beginner",
  "intermediate",
  "advanced",
];
const TEACHING_STYLES: GenerationTeachingStyle[] = [
  "none",
  "football",
  "cooking",
  "gaming",
];

const isAudience = (value: string | null): value is GenerationAudience =>
  value === "beginner" || value === "intermediate" || value === "advanced";

const isTeachingStyle = (
  value: string | null,
): value is GenerationTeachingStyle =>
  value === "none" ||
  value === "football" ||
  value === "cooking" ||
  value === "gaming";

const STAGE_KEYS: Record<string, CopyKey> = {
  queued: "generationStageQueued",
  starting: "generationStageStarting",
  restoring_checkpoints: "generationStageRestoring",
  ingesting: "generationStageIngesting",
  personalizing: "generationStagePersonalizing",
  planning: "generationStagePlanning",
  generating_scenes: "generationStageScenes",
  narration: "generationStageNarration",
  rendering: "generationStageRendering",
  validating: "generationStageValidating",
  visual_qa: "generationStageQa",
  finalizing: "generationStageFinalizing",
  completed: "generationReady",
  failed: "generationFailed",
};

const isActiveJob = (job: GenerationJob | null): boolean =>
  Boolean(job && (job.status === "queued" || job.status === "processing"));

const sceneProgress = (
  message: string,
  language: "en" | "ar",
): string | null => {
  const match = message.match(/Generating scene\s+(\d+)\s+of\s+(\d+)/i);
  if (!match) return null;
  return language === "ar"
    ? `المشهد ${match[1]} من ${match[2]}`
    : `Scene ${match[1]} of ${match[2]}`;
};

const languageName = (
  code: GenerationLanguage,
  t: (key: CopyKey) => string,
): string => (code === "ar" ? t("generationOptionArabic") : t("generationOptionEnglish"));

const audienceName = (
  value: GenerationAudience,
  t: (key: CopyKey) => string,
): string => {
  if (value === "beginner") return t("generationAudienceBeginner");
  if (value === "advanced") return t("generationAudienceAdvanced");
  return t("generationAudienceIntermediate");
};

const teachingStyleName = (
  value: GenerationTeachingStyle,
  t: (key: CopyKey) => string,
): string => {
  if (value === "football") return t("generationStyleFootball");
  if (value === "cooking") return t("generationStyleCooking");
  if (value === "gaming") return t("generationStyleGaming");
  return t("generationStyleNone");
};

export const GenerationPanel: React.FC<{
  document: DocumentSummary;
  onCompleted?: (job: GenerationJob) => void;
  onWatch?: (videoId: string, language: GenerationLanguage) => void;
  onDismiss?: () => void;
  pollIntervalMs?: number;
}> = ({
  document,
  onCompleted,
  onWatch,
  onDismiss,
  pollIntervalMs = 2500,
}) => {
  const { t, language } = useLanguage();
  const documentId = document.document_id;
  const jobKey = JOB_KEY(documentId);
  const languageKey = LANGUAGE_KEY(documentId);
  const audienceKey = AUDIENCE_KEY(documentId);
  const styleKey = STYLE_KEY(documentId);
  const [jobId, setJobId] = useState<string | null>(() =>
    window.localStorage.getItem(jobKey),
  );
  const [job, setJob] = useState<GenerationJob | null>(null);
  const [selectedLanguage, setSelectedLanguage] = useState<GenerationLanguage>(
    () => (window.localStorage.getItem(languageKey) === "ar" ? "ar" : "en"),
  );
  const [selectedAudience, setSelectedAudience] =
    useState<GenerationAudience>(() => {
      const stored = window.localStorage.getItem(audienceKey);
      return isAudience(stored) ? stored : "intermediate";
    });
  const [selectedStyle, setSelectedStyle] =
    useState<GenerationTeachingStyle>(() => {
      const stored = window.localStorage.getItem(styleKey);
      if (stored === "whiteboard") return "none";
      return isTeachingStyle(stored) ? stored : "none";
    });
  const [customGuidance, setCustomGuidance] = useState("");
  const [loadingJob, setLoadingJob] = useState(Boolean(jobId));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pollWarning, setPollWarning] = useState<string | null>(null);
  const notifiedRef = useRef<string | null>(null);
  const onCompletedRef = useRef(onCompleted);

  useEffect(() => {
    onCompletedRef.current = onCompleted;
  }, [onCompleted]);

  const clearJob = useCallback(() => {
    window.localStorage.removeItem(jobKey);
    setJobId(null);
    setJob(null);
    setError(null);
    setPollWarning(null);
    setLoadingJob(false);
  }, [jobKey]);

  useEffect(() => {
    if (!jobId) {
      setLoadingJob(false);
      return;
    }
    let cancelled = false;
    let timer = 0;

    const tick = async () => {
      try {
        const next = await api.getGenerationJob(jobId);
        if (cancelled) return;
        setJob(next);
        setLoadingJob(false);
        setError(null);
        setPollWarning(null);
        window.localStorage.setItem(languageKey, next.language);
        setSelectedLanguage(next.language);
        if (next.status === "completed") {
          if (
            next.video_id &&
            notifiedRef.current !== `${next.job_id}:${next.video_id}`
          ) {
            notifiedRef.current = `${next.job_id}:${next.video_id}`;
            onCompletedRef.current?.(next);
          }
          return;
        }
        if (next.status === "failed") return;
        timer = window.setTimeout(() => void tick(), pollIntervalMs);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) {
          window.localStorage.removeItem(jobKey);
          setJobId(null);
          setJob(null);
          setLoadingJob(false);
          setError(t("generationJobLost"));
          return;
        }
        // Keep the job in a non-startable state while retrying. A network
        // failure must never expose the form and create a second job.
        setLoadingJob(true);
        setPollWarning(t("generationPollWarning"));
        timer = window.setTimeout(
          () => void tick(),
          Math.max(pollIntervalMs, 5000),
        );
      }
    };

    void tick();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [jobId, jobKey, languageKey, pollIntervalMs, t]);

  const startGeneration = async () => {
    if (
      submitting ||
      Boolean(jobId) ||
      isActiveJob(job) ||
      document.index_status !== "ready"
    ) {
      return;
    }
    setSubmitting(true);
    setError(null);
    setPollWarning(null);
    window.localStorage.setItem(languageKey, selectedLanguage);
    try {
      const created = await api.startGeneration(documentId, selectedLanguage, {
        audienceLevel: selectedAudience,
        teachingStyle: selectedStyle,
        customGuidance: customGuidance.trim(),
      });
      window.localStorage.setItem(jobKey, created.job_id);
      setJob(created);
      setJobId(created.job_id);
      setLoadingJob(false);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : t("generationStartError"),
      );
    } finally {
      setSubmitting(false);
    }
  };

  const stageLabel = (value: GenerationJob): string => {
    if (value.stage === "generating_scenes") {
      return (
        sceneProgress(value.stage_message, language) ??
        t("generationStageScenes")
      );
    }
    const key = STAGE_KEYS[value.stage];
    return key ? t(key) : t("generationProcessing");
  };

  const active = isActiveJob(job);
  const completed = job?.status === "completed" && Boolean(job.video_id);
  const failed =
    job?.status === "failed" ||
    (job?.status === "completed" && !job.video_id);
  const selectedExisting = document.video_languages?.some((code) =>
    code.toLowerCase().startsWith(selectedLanguage),
  );
  const canStart =
    document.index_status === "ready" && !submitting && !active;
  const canDismiss = !active && !loadingJob && !submitting;

  return (
    <section
      className="generation-panel"
      aria-labelledby={`generation-title-${documentId}`}
    >
      <header className="generation-header">
        <span className="generation-mark" aria-hidden="true">
          <SparkIcon size={21} />
        </span>
        <div className="generation-copy">
          <span className="eyebrow">{t("workspaceLesson")}</span>
          <h2 id={`generation-title-${documentId}`}>{t("generationTitle")}</h2>
          <p>{t("generationDescription")}</p>
        </div>
        {onDismiss && canDismiss ? (
          <button
            type="button"
            className="generation-close"
            onClick={() => {
              window.localStorage.removeItem(jobKey);
              onDismiss?.();
            }}
            aria-label={t("close")}
            title={t("close")}
          >
            ×
          </button>
        ) : null}
      </header>

      <div className="generation-document">
        <span className="generation-document-icon" aria-hidden="true">
          <FileIcon size={18} />
        </span>
        <div>
          <strong>{document.title}</strong>
          <span>{document.source_filename}</span>
        </div>
        <span className="generation-ready-pill">
          {document.index_status === "ready"
            ? t("chatReady")
            : t("chatNotReady")}
        </span>
      </div>

      {pollWarning ? (
        <div className="generation-poll-warning" role="status">
          <AlertIcon size={15} />
          {pollWarning}
        </div>
      ) : null}

      {loadingJob && !job ? (
        <div className="generation-loading" role="status">
          <span className="spinner small" />
          {t("generationLoading")}
        </div>
      ) : null}

      {active && job ? (
        <div className="generation-status" role="status" aria-live="polite">
          <div className="generation-status-top">
            <div>
              <span className="generation-kicker">
                {job.status === "queued"
                  ? t("generationQueued")
                  : t("generationProcessing")}
              </span>
              <h3>{stageLabel(job)}</h3>
            </div>
            <span className="generation-language-pill">
              {languageName(job.language, t)}
            </span>
          </div>
          <div className="generation-progress" aria-hidden="true">
            <span />
          </div>
          <p className="generation-chat-note">
            <ChatIcon size={15} />
            {t("generationChatAvailable")}
          </p>
        </div>
      ) : null}

      {completed && job?.video_id ? (
        <div className="generation-ready">
          <span className="generation-ready-icon" aria-hidden="true">
            <CheckIcon size={27} />
          </span>
          <div className="generation-ready-copy">
            <h3>{t("generationReady")}</h3>
            <p>{t("generationReadyText")}</p>
            <span className="generation-language-pill">
              {languageName(job.language, t)}
            </span>
          </div>
          <div className="generation-actions">
            <button
              type="button"
              className="button primary"
              onClick={() => onWatch?.(job.video_id as string, job.language)}
              disabled={!onWatch}
            >
              {t("generationWatch")}
            </button>
            <button
              type="button"
              className="button ghost"
              onClick={clearJob}
            >
              {t("generationAnother")}
            </button>
          </div>
        </div>
      ) : null}

      {failed && job ? (
        <div className="generation-failure" role="alert">
          <span className="generation-failure-icon" aria-hidden="true">
            <AlertIcon size={22} />
          </span>
          <div className="generation-failure-copy">
            <h3>{t("generationFailed")}</h3>
            <p>
              {job.error ||
                (job.status === "completed"
                  ? t("generationVideoMissing")
                  : t("generationStartError"))}
            </p>
            <small>{t("generationFailedHint")}</small>
            <small>{t("generationCheckpointNote")}</small>
          </div>
          <button
            type="button"
            className="button secondary"
            onClick={clearJob}
          >
            {t("generationRetry")}
          </button>
        </div>
      ) : null}

      {!job && !loadingJob && !jobId ? (
        <div className="generation-form">
          <div className="generation-config">
            <fieldset className="generation-language-choice">
              <legend>{t("generationLanguage")}</legend>
              {(["en", "ar"] as const).map((code) => {
                const selected = selectedLanguage === code;
                return (
                  <label
                    key={code}
                    className={`generation-language-option ${
                      selected ? "is-selected" : ""
                    }`}
                  >
                    <input
                      type="radio"
                      name={`generation-language-${documentId}`}
                      value={code}
                      checked={selected}
                      onChange={() => {
                        setSelectedLanguage(code);
                        window.localStorage.setItem(languageKey, code);
                      }}
                      disabled={submitting}
                    />
                    <span className="generation-language-code" aria-hidden="true">
                      {code.toUpperCase()}
                    </span>
                    <span className="generation-language-name">
                      <strong>
                        {code === "ar"
                          ? t("generationOptionArabic")
                          : t("generationOptionEnglish")}
                      </strong>
                      <small>
                        {code === "ar"
                          ? t("languageArabic")
                          : t("languageEnglish")}
                      </small>
                    </span>
                    {selected ? <CheckIcon size={17} /> : null}
                  </label>
                );
              })}
            </fieldset>

            <fieldset className="generation-language-choice generation-choice-three">
              <legend>{t("generationAudience")}</legend>
              {AUDIENCES.map((audience) => {
                const selected = selectedAudience === audience;
                const code =
                  audience === "beginner"
                    ? "B"
                    : audience === "advanced"
                      ? "A"
                      : "I";
                return (
                  <label
                    key={audience}
                    className={`generation-language-option generation-option-compact ${
                      selected ? "is-selected" : ""
                    }`}
                  >
                    <input
                      type="radio"
                      name={`generation-audience-${documentId}`}
                      value={audience}
                      checked={selected}
                      onChange={() => {
                        setSelectedAudience(audience);
                        window.localStorage.setItem(audienceKey, audience);
                      }}
                      disabled={submitting}
                    />
                    <span className="generation-language-code" aria-hidden="true">
                      {code}
                    </span>
                    <span className="generation-language-name">
                      <strong>{audienceName(audience, t)}</strong>
                    </span>
                    {selected ? <CheckIcon size={15} /> : null}
                  </label>
                );
              })}
            </fieldset>

            <fieldset className="generation-language-choice">
              <legend>{t("generationStyle")}</legend>
              {TEACHING_STYLES.map((style) => {
                const selected = selectedStyle === style;
                const code =
                  style === "football"
                    ? "FB"
                    : style === "cooking"
                      ? "CK"
                      : style === "gaming"
                        ? "GM"
                        : "N";
                return (
                  <label
                    key={style}
                    className={`generation-language-option generation-option-compact ${
                      selected ? "is-selected" : ""
                    }`}
                  >
                    <input
                      type="radio"
                      name={`generation-style-${documentId}`}
                      value={style}
                      checked={selected}
                      onChange={() => {
                        setSelectedStyle(style);
                        window.localStorage.setItem(styleKey, style);
                      }}
                      disabled={submitting}
                    />
                    <span className="generation-language-code" aria-hidden="true">
                      {code}
                    </span>
                    <span className="generation-language-name">
                      <strong>{teachingStyleName(style, t)}</strong>
                    </span>
                    {selected ? <CheckIcon size={15} /> : null}
                  </label>
                );
              })}
            </fieldset>
            <p className="generation-style-help">
              {t("generationAnalogyHelp")}
            </p>
          </div>

          <div className="generation-action">
            <label className="generation-custom">
              <span>{t("generationCustomGuidance")}</span>
              <textarea
                value={customGuidance}
                onChange={(event) => setCustomGuidance(event.target.value)}
                maxLength={CUSTOM_GUIDANCE_MAX}
                rows={3}
                placeholder={t("generationCustomPlaceholder")}
                disabled={submitting}
              />
              <small>{t("generationCustomHint")}</small>
            </label>
            <div className="generation-selected">
              <span>{t("generationSelected")}</span>
              <strong>{languageName(selectedLanguage, t)}</strong>
            </div>
            {selectedExisting ? (
              <p className="generation-existing">
                {t("generationExisting")}
              </p>
            ) : null}
            <button
              type="button"
              className="button primary generation-start"
              onClick={() => void startGeneration()}
              disabled={!canStart}
            >
              {submitting ? <span className="spinner small" /> : null}
              {submitting ? t("generationStarting") : t("generationStart")}
            </button>
            <p className="generation-note">{t("generationNote")}</p>
          </div>
        </div>
      ) : null}

      {!active && !completed && !failed && error ? (
        <div className="generation-error" role="alert">
          <AlertIcon size={16} />
          {error}
        </div>
      ) : null}

      {document.index_status !== "ready" && !job ? (
        <div className="generation-unavailable">
          <AlertIcon size={16} />
          {t("generationUnavailable")}
        </div>
      ) : null}
    </section>
  );
};
