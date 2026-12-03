import React, { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { VideoMetadata } from "../api/types";
import { useLanguage } from "../i18n";
import {
  formatBytes,
  formatDate,
  formatDuration,
  formatMode,
  groupVideosByLanguage,
  isArabicLanguage,
  isPreviewVideo,
  pickDefaultLanguage,
  videoGroupKey,
} from "../lib";
import { AlertIcon, ClockIcon, PlayIcon, VideoIcon } from "./Icons";

const languageLabel = (code: string, english: string, arabic: string): string => {
  if (code.startsWith("ar")) return arabic;
  if (code.startsWith("en")) return english;
  return code;
};

const POSTER_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#071526"/><stop offset="1" stop-color="#123a4d"/>
</linearGradient>
<pattern id="grid" width="48" height="48" patternUnits="userSpaceOnUse">
<path d="M48 0H0V48" fill="none" stroke="#99f6e4" stroke-opacity="0.08"/>
</pattern>
</defs>
<rect width="1280" height="720" fill="url(#bg)"/>
<rect width="1280" height="720" fill="url(#grid)"/>
<circle cx="640" cy="330" r="66" fill="#0f766e" fill-opacity="0.4" stroke="#99f6e4" stroke-opacity="0.55" stroke-width="2"/>
<path d="M624 298 L692 330 L624 362 Z" fill="#99f6e4"/>
<text x="640" y="452" text-anchor="middle" fill="#94a3b8" font-family="Segoe UI, Tahoma, Arial, sans-serif" font-size="19" font-weight="700" letter-spacing="7">LUMINA LEARN</text>
</svg>`;

const VIDEO_POSTER = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(POSTER_SVG)}`;

export const VideoStage: React.FC<{
  documentTitle: string;
  videos: VideoMetadata[];
  loading: boolean;
  preferredVideoId?: string | null;
}> = ({ documentTitle, videos, loading, preferredVideoId = null }) => {
  const { t, language } = useLanguage();
  const groups = useMemo(() => groupVideosByLanguage(videos), [videos]);
  const [languageCode, setLanguageCode] = useState(() => pickDefaultLanguage(videos));
  const [videoId, setVideoId] = useState<string>("");
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const preferred = preferredVideoId
      ? videos.find(
          (video) => video.video_id === preferredVideoId && video.available,
        )
      : undefined;
    const nextLanguage = preferred
      ? videoGroupKey(preferred.language)
      : pickDefaultLanguage(videos);
    setLanguageCode(nextLanguage);
    setVideoId(
      preferred?.video_id ??
        groups.get(nextLanguage)?.[0]?.video_id ??
        "",
    );
    setFailed(false);
  }, [videos, groups, preferredVideoId]);

  const languageVideos = groups.get(languageCode) ?? [];
  const selected =
    languageVideos.find((video) => video.video_id === videoId) ?? languageVideos[0];

  const changeLanguage = (code: string) => {
    setLanguageCode(code);
    setVideoId(groups.get(code)?.[0]?.video_id ?? "");
    setFailed(false);
  };

  if (loading) {
    return (
      <section className="video-panel">
        <div className="video-frame skeleton-video" aria-label={t("loading")}>
          <span className="spinner" />
        </div>
      </section>
    );
  }

  if (!videos.length) {
    return (
      <section className="video-panel">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">{t("workspaceLesson")}</span>
            <h2>{t("videoHeading")}</h2>
          </div>
        </div>
        <div className="video-empty">
          <span className="empty-icon"><VideoIcon size={26} /></span>
          <h3>{t("noVideoTitle")}</h3>
          <p>{t("noVideoText")}</p>
          <div className="callout neutral">
            <ClockIcon size={17} />
            <span>{t("videoGenerationNote")}</span>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="video-panel">
      <div className="panel-heading video-heading-row">
        <div>
          <span className="eyebrow">{t("workspaceLesson")}</span>
          <h2>{t("videoHeading")}</h2>
          <p>{t("videoSubheading")}</p>
        </div>
        <div className="language-tabs" role="tablist" aria-label={t("videoHeading")}>
          {[...groups.keys()].map((code) => (
            <button
              key={code}
              role="tab"
              aria-selected={code === languageCode}
              className={code === languageCode ? "is-active" : ""}
              onClick={() => changeLanguage(code)}
            >
              {languageLabel(code, t("languageEnglish"), t("languageArabic"))}
            </button>
          ))}
        </div>
      </div>

      <div className="video-frame">
        {failed ? (
          <div className="video-error" role="alert">
            <AlertIcon size={22} />
            <strong>{t("videoError")}</strong>
            <button
              className="button secondary small"
              onClick={() => {
                setFailed(false);
                setVideoId(selected?.video_id ?? "");
              }}
            >
              {t("retry")}
            </button>
          </div>
        ) : (
          <video
            key={selected?.video_id}
            controls
            preload="none"
            playsInline
            poster={VIDEO_POSTER}
            src={selected ? api.mediaUrl(selected.media_url) : undefined}
            aria-label={selected?.title || documentTitle}
            onError={() => setFailed(true)}
          >
            {t("videoError")}
          </video>
        )}
        {selected ? (
          <div className="video-corner-label">
            <PlayIcon size={13} />
            {isPreviewVideo(selected) ? t("preview") : t("full")}
          </div>
        ) : null}
      </div>

      {selected ? (
        <div className="video-details">
          <div
            className="video-title-block"
            dir={isArabicLanguage(selected.language) ? "rtl" : "ltr"}
            lang={selected.language}
          >
            <span className="video-language">
              {languageLabel(selected.language, t("languageEnglish"), t("languageArabic"))}
            </span>
            <h3>{selected.title}</h3>
            <p>
              {formatDuration(selected.duration_seconds)} · {selected.width}×{selected.height} ·{" "}
              {formatBytes(selected.size_bytes)} · {formatDate(selected.created_at, language)}
            </p>
          </div>
          {languageVideos.length > 1 ? (
            <label className="version-select">
              <span>{t("version")}</span>
              <select
                value={selected.video_id}
                dir={isArabicLanguage(selected.language) ? "rtl" : "ltr"}
                onChange={(event) => {
                  setVideoId(event.target.value);
                  setFailed(false);
                }}
              >
                {languageVideos.map((video) => (
                  <option key={video.video_id} value={video.video_id}>
                    {formatMode(video.generation_mode, {
                      preview: t("preview"),
                      full: t("full"),
                      unknown: t("unknown"),
                    })}
                    {" · "}
                    {formatDuration(video.duration_seconds)}
                    {" · "}
                    {video.title}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
      ) : null}
    </section>
  );
};
