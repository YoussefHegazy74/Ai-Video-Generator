"""Typed runtime settings for the MVP pipeline.

Values are loaded from the project-local ``.env`` file and environment
variables. Secrets are kept out of ``repr`` and are never logged by callers.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    return int(raw) if raw else default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    return float(raw) if raw else default


def _project_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


@dataclass(slots=True)
class Settings:
    """Application settings for the local educational-video MVP."""

    project_root: Path
    data_dir: Path
    uploads_dir: Path
    generated_dir: Path
    artifacts_dir: Path
    chroma_dir: Path

    opencode_go_api_key: str = field(repr=False)
    opencode_go_base_url: str
    opencode_go_model: str
    opencode_go_embedding_model: str
    opencode_go_user_agent: str
    opencode_go_session_prefix: str
    opencode_go_max_weekly_percent: int
    opencode_go_max_monthly_percent: int
    opencode_go_connect_timeout_seconds: float
    opencode_go_timeout_seconds: float
    opencode_go_generation_timeout_seconds: float
    opencode_go_max_retries: int
    opencode_go_retry_base_seconds: float
    opencode_go_retry_max_seconds: float
    opencode_go_retry_jitter: float
    opencode_go_max_output_tokens: int
    # Provider metadata for deepseek-v4.1-flash reports a 1,000,000-token
    # context window. Keep it configurable so a provider change is explicit.
    opencode_go_context_window_tokens: int
    llm_fallback_provider: str

    tts_provider: str
    tts_voice_en: str
    tts_voice_ar: str
    tts_fallback: str
    tts_rate: str
    tts_volume: str

    video_width: int
    video_height: int
    video_fps: int
    video_crf: int
    remotion_project_dir: Path
    node_bin: Path
    npm_cmd: Path
    chrome_executable: Path
    ffmpeg_exe: str

    audience_level: str
    teaching_style: str
    language: str

    @classmethod
    def load(cls) -> "Settings":
        api_key = _env("OPENCODE_GO_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENCODE_GO_API_KEY is not configured. Add it to the project .env file."
            )
        fallback = _env("LLM_FALLBACK_PROVIDER", "none").lower()
        if fallback not in {"none", ""}:
            raise RuntimeError(
                "This project requires LLM_FALLBACK_PROVIDER=none. "
                "No silent provider fallback is allowed."
            )

        ffmpeg_exe = ""
        try:
            import imageio_ffmpeg

            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ffmpeg_exe = ""

        node_bin = _project_path(
            _env("NODE_BIN", ".tools/node-v24.22.3-win-x64/node.exe")
        )
        npm_cmd = _project_path(
            _env("NPM_CMD", ".tools/node-v24.22.3-win-x64/npm.cmd")
        )

        settings = cls(
            project_root=PROJECT_ROOT,
            data_dir=_project_path(_env("DATA_DIR", "data")),
            uploads_dir=_project_path(_env("UPLOADS_DIR", "data/uploads")),
            generated_dir=_project_path(_env("GENERATED_DIR", "data/generated")),
            artifacts_dir=_project_path(_env("ARTIFACTS_DIR", "artifacts")),
            chroma_dir=_project_path(_env("CHROMA_DIR", "data/vector_store")),
            opencode_go_api_key=api_key,
            opencode_go_base_url=_env(
                "OPENCODE_GO_BASE_URL",
                "https://opencode.ai/inference/go/openai/v1",
            ).rstrip("/"),
            opencode_go_model=_env("OPENCODE_GO_MODEL", "deepseek-v4.1-flash"),
            opencode_go_embedding_model=_env(
                "OPENCODE_GO_EMBEDDING_MODEL", "text-embedding-3-small"
            ),
            opencode_go_user_agent=_env(
                "OPENCODE_GO_USER_AGENT", "ai-educational-video-generator/0.1"
            ),
            opencode_go_session_prefix=_env(
                "OPENCODE_GO_SESSION_PREFIX", "ses_edu"
            ),
            opencode_go_max_weekly_percent=_env_int(
                "OPENCODE_GO_MAX_WEEKLY_PERCENT", 85
            ),
            opencode_go_max_monthly_percent=_env_int(
                "OPENCODE_GO_MAX_MONTHLY_PERCENT", 90
            ),
            opencode_go_connect_timeout_seconds=_env_float(
                "OPENCODE_GO_CONNECT_TIMEOUT_SECONDS", 30.0
            ),
            opencode_go_timeout_seconds=_env_float(
                "OPENCODE_GO_TIMEOUT_SECONDS", 180.0
            ),
            opencode_go_generation_timeout_seconds=_env_float(
                "OPENCODE_GO_GENERATION_TIMEOUT_SECONDS", 600.0
            ),
            opencode_go_max_retries=_env_int("OPENCODE_GO_MAX_RETRIES", 2),
            opencode_go_retry_base_seconds=_env_float(
                "OPENCODE_GO_RETRY_BASE_SECONDS", 1.5
            ),
            opencode_go_retry_max_seconds=_env_float(
                "OPENCODE_GO_RETRY_MAX_SECONDS", 30.0
            ),
            opencode_go_retry_jitter=_env_float(
                "OPENCODE_GO_RETRY_JITTER", 0.25
            ),
            opencode_go_max_output_tokens=_env_int(
                "OPENCODE_GO_MAX_OUTPUT_TOKENS", 16_384
            ),
            opencode_go_context_window_tokens=_env_int(
                "OPENCODE_GO_CONTEXT_WINDOW_TOKENS", 1_000_000
            ),
            llm_fallback_provider="none",
            tts_provider=_env("TTS_PROVIDER", "edge").lower(),
            tts_voice_en=_env("TTS_VOICE_EN", "en-US-AriaNeural"),
            tts_voice_ar=_env("TTS_VOICE_AR", "ar-EG-ShakirNeural"),
            tts_fallback=_env("TTS_FALLBACK", "windows_sapi").lower(),
            tts_rate=_env("TTS_RATE", "+0%"),
            tts_volume=_env("TTS_VOLUME", "+0%"),
            video_width=_env_int("VIDEO_WIDTH", 1920),
            video_height=_env_int("VIDEO_HEIGHT", 1080),
            video_fps=_env_int("VIDEO_FPS", 30),
            video_crf=_env_int("VIDEO_CRF", 18),
            remotion_project_dir=_project_path(
                _env("REMOTION_PROJECT_DIR", "remotion")
            ),
            node_bin=node_bin,
            npm_cmd=npm_cmd,
            chrome_executable=_project_path(
                _env(
                    "CHROME_EXECUTABLE",
                    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                )
            ),
            ffmpeg_exe=ffmpeg_exe,
            audience_level=_env("AUDIENCE_LEVEL", "intermediate").lower(),
            teaching_style=_env("TEACHING_STYLE", "whiteboard").lower(),
            language=_env("LANGUAGE", "en").lower(),
        )
        settings.ensure_directories()
        return settings

    def ensure_directories(self) -> None:
        for path in (
            self.data_dir,
            self.uploads_dir,
            self.generated_dir,
            self.artifacts_dir,
            self.chroma_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def voice_for_language(self, language: str) -> str:
        return self.tts_voice_ar if language.lower().startswith("ar") else self.tts_voice_en

    def redacted_summary(self) -> dict[str, object]:
        """Return non-secret configuration for logs and run metadata."""
        return {
            "provider": "opencode-go",
            "base_url": self.opencode_go_base_url,
            "model": self.opencode_go_model,
            "embedding_model": self.opencode_go_embedding_model,
            "context_window_tokens": self.opencode_go_context_window_tokens,
            "user_agent": self.opencode_go_user_agent,
            "chat_read_timeout_seconds": self.opencode_go_timeout_seconds,
            "generation_read_timeout_seconds": (
                self.opencode_go_generation_timeout_seconds
            ),
            "connect_timeout_seconds": self.opencode_go_connect_timeout_seconds,
            "max_retry_attempts": self.opencode_go_max_retries + 1,
            "retry_base_seconds": self.opencode_go_retry_base_seconds,
            "retry_max_seconds": self.opencode_go_retry_max_seconds,
            "retry_jitter": self.opencode_go_retry_jitter,
            "fallback_provider": self.llm_fallback_provider,
            "tts_provider": self.tts_provider,
            "tts_voice_en": self.tts_voice_en,
            "tts_voice_ar": self.tts_voice_ar,
            "video_width": self.video_width,
            "video_height": self.video_height,
            "video_fps": self.video_fps,
            "api_key_configured": bool(self.opencode_go_api_key),
        }


__all__ = ["PROJECT_ROOT", "Settings"]
