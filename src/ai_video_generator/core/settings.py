"""Typed application settings loaded from YAML and ``AIVG_*`` environment variables.

Precedence, from lowest to highest:

1. Model defaults in this module.
2. ``config/settings.yaml``.
3. ``config/video_generation.yaml`` (generation/validation/assembly sections).
4. Explicit ``AIVG_*`` environment variables.

Relative paths are resolved against the repository root, not the process working
directory. ``OPENCODE_API_KEY``, ``GEMINI_API_KEY``, and ``GROQ_API_KEY`` are read
from the environment; each is stored in a Pydantic ``SecretStr``, excluded from
serialization and repr, and never logged.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
)

from ai_video_generator.core.exceptions import ConfigurationError
from ai_video_generator.video.assembly import AssemblyOptions
from ai_video_generator.video.audio_video_validation import ValidationPolicy

_SUPPORTED_LOG_LEVELS = {
    "CRITICAL",
    "ERROR",
    "WARNING",
    "INFO",
    "DEBUG",
    "NOTSET",
}
_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}


class StorageSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root: Path = Path("artifacts")
    temp_root: Path | None = None
    registry_path: Path | None = None


class MediaSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ffmpeg_path: str = Field(default="ffmpeg", min_length=1)
    ffprobe_path: str = Field(default="ffprobe", min_length=1)
    probe_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    render_timeout_seconds: float = Field(default=1800.0, gt=0, le=7200)


class GeminiSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str = Field(default="gemini-omni-1.1-flash", min_length=1)
    aspect_ratio: str = "16:9"
    resolution: str = "720p"

    @field_validator("aspect_ratio")
    @classmethod
    def _valid_aspect_ratio(cls, value: str) -> str:
        if value not in {"16:9", "9:16"}:
            raise ValueError("Gemini aspect ratio must be '16:9' or '9:16'")
        return value

    @field_validator("resolution")
    @classmethod
    def _valid_resolution(cls, value: str) -> str:
        if value not in {"360p", "720p", "1080p", "4K"}:
            raise ValueError("Gemini resolution must be 360p, 720p, 1080p, or 4K")
        return value


class WhiteboardSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    width: int = Field(default=1280, ge=160, le=3840)
    height: int = Field(default=720, ge=90, le=2160)
    fps: int = Field(default=24, ge=1, le=60)
    preset: str = Field(default="veryfast", min_length=1)
    crf: int = Field(default=20, ge=0, le=51)
    narrator: str = "auto"
    # Arabic narration is selected independently so the English Kokoro path is
    # untouched. Gemini is the selected Egyptian Arabic provider.
    narrator_ar: str = "gemini_tts"
    tts_rate: int = Field(default=0, ge=-10, le=10)
    kokoro_model_path: str = "models/kokoro/kokoro-v1.0.onnx"
    kokoro_voices_path: str = "models/kokoro/voices-v1.0.bin"
    kokoro_voice: str = Field(default="af_heart", min_length=1, max_length=100)
    kokoro_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    piper_model_path: str = "models/piper/en_US-ljspeech-high.onnx"
    piper_speaker: int = Field(default=0, ge=0, le=1000)
    piper_length_scale: float = Field(default=1.0, ge=0.5, le=2.0)
    edge_tts_voice_ar: str = "ar-EG-SalmaNeural"
    edge_tts_voice_en: str = "en-US-AriaNeural"
    edge_tts_rate_ar: str = "+0%"
    edge_tts_rate_en: str = "+0%"
    edge_tts_pitch_ar: str = "+0Hz"
    edge_tts_pitch_en: str = "+0Hz"
    edge_tts_chunk_pause_ms: int = Field(default=140, ge=0, le=500)
    gemini_tts_model: str = Field(
        default="gemini-3.8-flash-tts", min_length=1, max_length=200
    )
    gemini_tts_api_version: str = Field(
        default="v1beta", min_length=1, max_length=32
    )
    gemini_tts_voice_ar: str = Field(
        default="ar-eg-training-8", min_length=1, max_length=200
    )
    gemini_tts_style_ar: str = Field(
        default=(
            "warm Egyptian teacher explaining a technical concept to a "
            "student, natural conversational Egyptian Arabic, moderate pace, "
            "clear and confident delivery; keep standard English technical "
            "terms in English"
        ),
        min_length=1,
        max_length=1000,
    )
    gemini_tts_chunk_chars: int = Field(default=2200, ge=300, le=12000)
    gemini_tts_chunk_pause_ms: int = Field(default=180, ge=0, le=1000)
    gemini_tts_max_chunks: int = Field(default=8, ge=1, le=20)
    gemini_tts_request_interval_seconds: float = Field(
        default=0.0, ge=0.0, le=120.0
    )
    gemini_tts_timeout_seconds: float = Field(default=300.0, gt=0, le=1200)
    # Speech-rate multiplier: 0.95 is 5% slower (not a duration multiplier).
    narration_pace_factor: float = Field(default=0.95, ge=0.80, le=1.20)
    narration_pace_factor_ar: float | None = Field(default=None, ge=0.80, le=1.20)
    narration_pace_factor_en: float | None = Field(default=None, ge=0.80, le=1.20)
    hosted_egyptian_tts_timeout_seconds: float = Field(
        default=900.0, gt=0, le=3600
    )
    namaa_space_id: str = "kareemahmedhelmy/NAMAA-Egyptian-Voice"
    voicetut_space_id: str = "mohammedaly22/VoiceTut-TTS"
    voicetut_speaker: str = "Ahmed"
    voicetut_language: str = "arz"
    voicetut_num_step: int = Field(default=32, ge=1, le=100)
    voicetut_guidance: float = Field(default=2.5, ge=0.0, le=10.0)
    voicetut_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    pronunciation_strategy: str = "lexicon"
    pronunciation_glossary_version: str = "technical_terms_v1"
    pronunciation_pause_ms: int = Field(default=60, ge=0, le=500)
    pronunciation_target_rms_dbfs: float = Field(default=-20.0, ge=-40.0, le=-8.0)
    pronunciation_workers: int = Field(default=2, ge=1, le=8)
    azure_tts_voice_ar: str = "ar-EG-SalmaNeural"
    azure_tts_voice_en: str = "en-US-AriaNeural"
    azure_tts_multilingual_voice: str = ""

    @field_validator("narrator", "narrator_ar")
    @classmethod
    def _valid_narrator(cls, value: str) -> str:
        if value not in {
            "auto",
            "kokoro",
            "piper",
            "edge_tts",
            "azure_speech",
            "gemini_tts",
            "namaa_space",
            "voicetut_space",
            "windows_sapi",
            "ffmpeg_flite",
        }:
            raise ValueError(
                "narrator must be one of: auto, kokoro, piper, edge_tts, "
                "azure_speech, gemini_tts, namaa_space, voicetut_space, "
                "windows_sapi, ffmpeg_flite"
            )
        return value

    @field_validator("pronunciation_strategy")
    @classmethod
    def _valid_pronunciation_strategy(cls, value: str) -> str:
        if value not in {
            "single",
            "lexicon",
            "lexicon_extended",
            "phonetic",
            "phoneme",
            "segmented",
        }:
            raise ValueError(
                "pronunciation_strategy must be one of: single, lexicon, "
                "lexicon_extended, phonetic, phoneme, segmented"
            )
        return value


class ProviderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = "deterministic_whiteboard"
    gemini: GeminiSettings = Field(default_factory=GeminiSettings)
    whiteboard: WhiteboardSettings = Field(default_factory=WhiteboardSettings)
    gemini_api_key: SecretStr | None = Field(
        default=None,
        exclude=True,
        repr=False,
        description="Read only from GEMINI_API_KEY; excluded from all dumps.",
    )
    groq_api_key: SecretStr | None = Field(
        default=None,
        exclude=True,
        repr=False,
        description="Read only from GROQ_API_KEY; excluded from all dumps.",
    )
    opencode_api_key: SecretStr | None = Field(
        default=None,
        exclude=True,
        repr=False,
        description="Read only from OPENCODE_API_KEY; excluded from all dumps.",
    )

    @field_validator("id")
    @classmethod
    def _valid_provider(cls, value: str) -> str:
        if value not in {"deterministic_whiteboard", "gemini_omni"}:
            raise ValueError(
                "provider.id must be 'deterministic_whiteboard' or 'gemini_omni'"
            )
        return value


class GenerationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_attempts: int = Field(default=3, ge=1, le=10)
    backoff_base_seconds: float = Field(default=1.0, ge=0, le=60)
    backoff_max_seconds: float = Field(default=8.0, ge=0, le=300)
    backoff_jitter_seconds: float = Field(default=0.25, ge=0, le=10)
    timeout_seconds: float = Field(default=600.0, gt=0, le=3600)
    max_validation_attempts: int = Field(default=2, ge=1, le=5)
    sync_tolerance_seconds: float = Field(default=0.35, ge=0, le=5)

    @field_validator("backoff_max_seconds")
    @classmethod
    def _max_not_below_base(cls, value: float, info: Any) -> float:
        base = info.data.get("backoff_base_seconds")
        if base is not None and value < base:
            raise ValueError("backoff_max_seconds must be >= backoff_base_seconds")
        return value


class LLMSettings(BaseModel):
    """Structured-output LLM configuration for the planning agents.

    Credentials are not stored here. Providers read ``GEMINI_API_KEY``,
    ``GROQ_API_KEY``, and ``OPENCODE_API_KEY`` through ``ProviderSettings``
    secret fields. ``model`` is the Gemini model ID, ``groq_model`` is selected
    when the provider is Groq, and ``opencode_model`` is selected when the
    provider is OpenCode Go.
    """

    model_config = ConfigDict(extra="forbid")

    provider: str = "opencode_go"
    model: str = Field(default="gemini-3.8-flash", min_length=1, max_length=200)
    groq_model: str = Field(
        default="openai/gpt-oss-120b", min_length=1, max_length=200
    )
    opencode_model: str = Field(
        default="deepseek-v4.1-flash", min_length=1, max_length=200
    )
    opencode_base_url: str = Field(
        default="https://opencode.ai/inference/go/v1",
        min_length=1,
        max_length=500,
    )
    opencode_reasoning: str = Field(
        default="disabled",
        description=(
            "Reasoning mode for OpenCode Go models: disabled, low, high, or max. "
            "Structured planning defaults to disabled so hidden reasoning cannot "
            "consume the agent's JSON output budget."
        ),
    )
    ollama_model: str = Field(default="qwen2.5:3b", min_length=1, max_length=200)
    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434", min_length=1, max_length=500
    )
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_attempts: int = Field(default=3, ge=1, le=10)
    backoff_base_seconds: float = Field(default=1.0, ge=0, le=60)
    backoff_max_seconds: float = Field(default=8.0, ge=0, le=300)
    backoff_jitter_seconds: float = Field(default=0.25, ge=0, le=10)
    timeout_seconds: float = Field(default=120.0, gt=0, le=1800)
    max_output_tokens: int = Field(default=8192, ge=256, le=100_000)
    max_job_cost_usd: float = Field(default=2.0, ge=0, le=100.0)

    @field_validator("provider")
    @classmethod
    def _supported_provider(cls, value: str) -> str:
        if value not in {"opencode_go", "gemini", "groq", "ollama"}:
            raise ValueError(
                "llm.provider must be 'opencode_go', 'gemini', 'groq', or "
                "'ollama'"
            )
        return value

    @field_validator("opencode_reasoning")
    @classmethod
    def _valid_opencode_reasoning(cls, value: str) -> str:
        if value not in {"disabled", "low", "high", "max"}:
            raise ValueError(
                "llm.opencode_reasoning must be disabled, low, high, or max"
            )
        return value

    @property
    def selected_model(self) -> str:
        """Return the model ID for the currently selected provider."""
        if self.provider == "opencode_go":
            return self.opencode_model
        if self.provider == "groq":
            return self.groq_model
        if self.provider == "ollama":
            return self.ollama_model
        return self.model

    @field_validator("backoff_max_seconds")
    @classmethod
    def _llm_max_not_below_base(cls, value: float, info: Any) -> float:
        base = info.data.get("backoff_base_seconds")
        if base is not None and value < base:
            raise ValueError(
                "llm.backoff_max_seconds must be >= llm.backoff_base_seconds"
            )
        return value


class PlanningSettings(BaseModel):
    """Scene-package duration policy and whiteboard presentation defaults.

    ``DurationLimits`` are enforced deterministically by the Scene Packager
    before any media work. Runtime presentation values are applied by the
    planning-to-runtime adapter; they are not pedagogical settings.
    """

    model_config = ConfigDict(extra="forbid")

    min_scene_duration_seconds: float = Field(default=5.0, gt=0, le=600)
    max_scene_duration_seconds: float = Field(default=120.0, gt=0, le=600)
    duration_tolerance_seconds: float = Field(default=0.0, ge=0, le=60)
    whiteboard_style: str = Field(default="clean_whiteboard", min_length=1)
    show_scene_title: bool = True
    background_color: str = "#F8FAFC"
    accent_color: str = "#2563EB"
    calibrate_script_durations: bool = True
    speech_words_per_second: float | None = Field(default=None, gt=0.1, le=10.0)
    visual_storytelling: bool = False
    professional_visuals: bool = False

    @field_validator("max_scene_duration_seconds")
    @classmethod
    def _max_not_below_min(cls, value: float, info: Any) -> float:
        minimum = info.data.get("min_scene_duration_seconds")
        if minimum is not None and value < minimum:
            raise ValueError(
                "max_scene_duration_seconds must be >= "
                "min_scene_duration_seconds"
            )
        return value

    @field_validator("background_color", "accent_color")
    @classmethod
    def _valid_color(cls, value: str) -> str:
        import re

        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise ValueError("colors must use #RRGGBB format")
        return value.upper()


class AppSettings(BaseModel):
    """Fully resolved runtime settings for the integrated pipeline."""

    model_config = ConfigDict(extra="forbid")

    environment: str = "development"
    log_level: str = "INFO"
    json_logs: bool = True
    project_root: Path
    storage: StorageSettings = Field(default_factory=StorageSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)
    provider: ProviderSettings = Field(default_factory=ProviderSettings)
    generation: GenerationSettings = Field(default_factory=GenerationSettings)
    planning: PlanningSettings = Field(default_factory=PlanningSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    validation: ValidationPolicy = Field(default_factory=ValidationPolicy)
    assembly: AssemblyOptions = Field(default_factory=AssemblyOptions)

    @field_validator("environment")
    @classmethod
    def _valid_environment(cls, value: str) -> str:
        if value not in {"development", "test", "production"}:
            raise ValueError(
                "environment must be development, test, or production"
            )
        return value

    @field_validator("log_level")
    @classmethod
    def _valid_log_level(cls, value: str) -> str:
        normalized = value.upper()
        if normalized not in _SUPPORTED_LOG_LEVELS:
            raise ValueError(
                "log_level must be one of: " + ", ".join(sorted(_SUPPORTED_LOG_LEVELS))
            )
        return normalized

    @property
    def storage_root(self) -> Path:
        return Path(self.storage.root)

    @property
    def registry_path(self) -> Path:
        if self.storage.registry_path is not None:
            return Path(self.storage.registry_path)
        return self.storage_root / "artifact_registry.json"

    @property
    def temp_root(self) -> Path:
        if self.storage.temp_root is not None:
            return Path(self.storage.temp_root)
        return self.storage_root / ".work"

    def public_dict(self) -> dict[str, Any]:
        """Return settings safe for logs/CLI output (credentials excluded)."""

        return self.model_dump(mode="json")


def _default_project_root() -> Path:
    # .../<repo>/src/ai_video_generator/core/settings.py
    return Path(__file__).resolve().parents[3]


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigurationError(
            f"Configuration file does not exist: {path}",
            details={"path": str(path)},
        )
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigurationError(
            f"Configuration file could not be read: {path}",
            details={"path": str(path)},
            cause=exc,
        ) from exc
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ConfigurationError(
            f"Configuration file must contain a mapping: {path}",
            details={"path": str(path)},
        )
    return payload


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _parse_bool(value: str, *, name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in _TRUE_VALUES:
        return True
    if normalized in _FALSE_VALUES:
        return False
    raise ConfigurationError(
        f"{name} must be a boolean value",
        details={"variable": name, "value": value},
    )


def _parse_int(value: str, *, name: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ConfigurationError(
            f"{name} must be an integer",
            details={"variable": name, "value": value},
            cause=exc,
        ) from exc


def _parse_float(value: str, *, name: str) -> float:
    try:
        return float(value)
    except ValueError as exc:
        raise ConfigurationError(
            f"{name} must be a number",
            details={"variable": name, "value": value},
            cause=exc,
        ) from exc


def _set_nested(data: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    cursor = data
    for key in path[:-1]:
        child = cursor.get(key)
        if not isinstance(child, dict):
            child = {}
            cursor[key] = child
        cursor = child
    cursor[path[-1]] = value


def _apply_env_overrides(
    data: dict[str, Any], env: Mapping[str, str]
) -> dict[str, Any]:
    overrides: list[tuple[str, tuple[str, ...], str]] = [
        ("AIVG_ENVIRONMENT", ("environment",), "str"),
        ("AIVG_LOG_LEVEL", ("log_level",), "str"),
        ("AIVG_JSON_LOGS", ("json_logs",), "bool"),
        ("AIVG_STORAGE_ROOT", ("storage", "root"), "str"),
        ("AIVG_STORAGE_TEMP_ROOT", ("storage", "temp_root"), "str"),
        ("AIVG_STORAGE_REGISTRY_PATH", ("storage", "registry_path"), "str"),
        ("AIVG_MEDIA_FFMPEG_PATH", ("media", "ffmpeg_path"), "str"),
        ("AIVG_MEDIA_FFPROBE_PATH", ("media", "ffprobe_path"), "str"),
        ("AIVG_MEDIA_PROBE_TIMEOUT_SECONDS", ("media", "probe_timeout_seconds"), "float"),
        ("AIVG_MEDIA_RENDER_TIMEOUT_SECONDS", ("media", "render_timeout_seconds"), "float"),
        ("AIVG_PROVIDER", ("provider", "id"), "str"),
        ("AIVG_GEMINI_MODEL", ("provider", "gemini", "model"), "str"),
        ("AIVG_GEMINI_ASPECT_RATIO", ("provider", "gemini", "aspect_ratio"), "str"),
        ("AIVG_GEMINI_RESOLUTION", ("provider", "gemini", "resolution"), "str"),
        ("AIVG_WHITEBOARD_WIDTH", ("provider", "whiteboard", "width"), "int"),
        ("AIVG_WHITEBOARD_HEIGHT", ("provider", "whiteboard", "height"), "int"),
        ("AIVG_WHITEBOARD_FPS", ("provider", "whiteboard", "fps"), "int"),
        ("AIVG_WHITEBOARD_PRESET", ("provider", "whiteboard", "preset"), "str"),
        ("AIVG_WHITEBOARD_CRF", ("provider", "whiteboard", "crf"), "int"),
        ("AIVG_TTS_NARRATOR", ("provider", "whiteboard", "narrator"), "str"),
        (
            "AIVG_TTS_NARRATOR_AR",
            ("provider", "whiteboard", "narrator_ar"),
            "str",
        ),
        ("AIVG_TTS_RATE", ("provider", "whiteboard", "tts_rate"), "int"),
        (
            "AIVG_TTS_KOKORO_MODEL_PATH",
            ("provider", "whiteboard", "kokoro_model_path"),
            "str",
        ),
        (
            "AIVG_TTS_KOKORO_VOICES_PATH",
            ("provider", "whiteboard", "kokoro_voices_path"),
            "str",
        ),
        ("AIVG_TTS_KOKORO_VOICE", ("provider", "whiteboard", "kokoro_voice"), "str"),
        ("AIVG_TTS_KOKORO_SPEED", ("provider", "whiteboard", "kokoro_speed"), "float"),
        (
            "AIVG_TTS_PIPER_MODEL_PATH",
            ("provider", "whiteboard", "piper_model_path"),
            "str",
        ),
        ("AIVG_TTS_PIPER_SPEAKER", ("provider", "whiteboard", "piper_speaker"), "int"),
        (
            "AIVG_TTS_PIPER_LENGTH_SCALE",
            ("provider", "whiteboard", "piper_length_scale"),
            "float",
        ),
        (
            "AIVG_TTS_EDGE_VOICE_AR",
            ("provider", "whiteboard", "edge_tts_voice_ar"),
            "str",
        ),
        (
            "AIVG_TTS_EDGE_VOICE_EN",
            ("provider", "whiteboard", "edge_tts_voice_en"),
            "str",
        ),
        (
            "AIVG_TTS_EDGE_RATE_AR",
            ("provider", "whiteboard", "edge_tts_rate_ar"),
            "str",
        ),
        (
            "AIVG_TTS_EDGE_RATE_EN",
            ("provider", "whiteboard", "edge_tts_rate_en"),
            "str",
        ),
        (
            "AIVG_TTS_EDGE_PITCH_AR",
            ("provider", "whiteboard", "edge_tts_pitch_ar"),
            "str",
        ),
        (
            "AIVG_TTS_EDGE_PITCH_EN",
            ("provider", "whiteboard", "edge_tts_pitch_en"),
            "str",
        ),
        (
            "AIVG_TTS_EDGE_CHUNK_PAUSE_MS",
            ("provider", "whiteboard", "edge_tts_chunk_pause_ms"),
            "int",
        ),
        (
            "AIVG_TTS_GEMINI_MODEL",
            ("provider", "whiteboard", "gemini_tts_model"),
            "str",
        ),
        (
            "AIVG_TTS_GEMINI_API_VERSION",
            ("provider", "whiteboard", "gemini_tts_api_version"),
            "str",
        ),
        (
            "AIVG_TTS_GEMINI_VOICE_AR",
            ("provider", "whiteboard", "gemini_tts_voice_ar"),
            "str",
        ),
        (
            "AIVG_TTS_GEMINI_STYLE_AR",
            ("provider", "whiteboard", "gemini_tts_style_ar"),
            "str",
        ),
        (
            "AIVG_TTS_GEMINI_CHUNK_CHARS",
            ("provider", "whiteboard", "gemini_tts_chunk_chars"),
            "int",
        ),
        (
            "AIVG_TTS_GEMINI_CHUNK_PAUSE_MS",
            ("provider", "whiteboard", "gemini_tts_chunk_pause_ms"),
            "int",
        ),
        (
            "AIVG_TTS_GEMINI_MAX_CHUNKS",
            ("provider", "whiteboard", "gemini_tts_max_chunks"),
            "int",
        ),
        (
            "AIVG_TTS_GEMINI_REQUEST_INTERVAL_SECONDS",
            ("provider", "whiteboard", "gemini_tts_request_interval_seconds"),
            "float",
        ),
        (
            "AIVG_TTS_GEMINI_TIMEOUT_SECONDS",
            ("provider", "whiteboard", "gemini_tts_timeout_seconds"),
            "float",
        ),
        (
            "AIVG_TTS_PRONUNCIATION_STRATEGY",
            ("provider", "whiteboard", "pronunciation_strategy"),
            "str",
        ),
        (
            "AIVG_TTS_PRONUNCIATION_GLOSSARY_VERSION",
            ("provider", "whiteboard", "pronunciation_glossary_version"),
            "str",
        ),
        (
            "AIVG_TTS_PRONUNCIATION_PAUSE_MS",
            ("provider", "whiteboard", "pronunciation_pause_ms"),
            "int",
        ),
        (
            "AIVG_TTS_PRONUNCIATION_TARGET_RMS_DBFS",
            ("provider", "whiteboard", "pronunciation_target_rms_dbfs"),
            "float",
        ),
        (
            "AIVG_TTS_PRONUNCIATION_WORKERS",
            ("provider", "whiteboard", "pronunciation_workers"),
            "int",
        ),
        (
            "AIVG_TTS_AZURE_VOICE_AR",
            ("provider", "whiteboard", "azure_tts_voice_ar"),
            "str",
        ),
        (
            "AIVG_TTS_AZURE_VOICE_EN",
            ("provider", "whiteboard", "azure_tts_voice_en"),
            "str",
        ),
        (
            "AIVG_TTS_AZURE_MULTILINGUAL_VOICE",
            ("provider", "whiteboard", "azure_tts_multilingual_voice"),
            "str",
        ),
        ("AIVG_GENERATION_MAX_ATTEMPTS", ("generation", "max_attempts"), "int"),
        (
            "AIVG_GENERATION_BACKOFF_BASE_SECONDS",
            ("generation", "backoff_base_seconds"),
            "float",
        ),
        (
            "AIVG_GENERATION_BACKOFF_MAX_SECONDS",
            ("generation", "backoff_max_seconds"),
            "float",
        ),
        (
            "AIVG_GENERATION_BACKOFF_JITTER_SECONDS",
            ("generation", "backoff_jitter_seconds"),
            "float",
        ),
        ("AIVG_GENERATION_TIMEOUT_SECONDS", ("generation", "timeout_seconds"), "float"),
        (
            "AIVG_GENERATION_MAX_VALIDATION_ATTEMPTS",
            ("generation", "max_validation_attempts"),
            "int",
        ),
        (
            "AIVG_PLANNING_MIN_SCENE_DURATION_SECONDS",
            ("planning", "min_scene_duration_seconds"),
            "float",
        ),
        (
            "AIVG_PLANNING_MAX_SCENE_DURATION_SECONDS",
            ("planning", "max_scene_duration_seconds"),
            "float",
        ),
        ("AIVG_PLANNING_WHITEBOARD_STYLE", ("planning", "whiteboard_style"), "str"),
        ("AIVG_PLANNING_SHOW_SCENE_TITLE", ("planning", "show_scene_title"), "bool"),
        (
            "AIVG_PLANNING_CALIBRATE_SCRIPT_DURATIONS",
            ("planning", "calibrate_script_durations"),
            "bool",
        ),
        (
            "AIVG_PLANNING_SPEECH_WORDS_PER_SECOND",
            ("planning", "speech_words_per_second"),
            "float",
        ),
        ("AIVG_PLANNING_BACKGROUND_COLOR", ("planning", "background_color"), "str"),
        ("AIVG_PLANNING_ACCENT_COLOR", ("planning", "accent_color"), "str"),
        (
            "AIVG_PLANNING_PROFESSIONAL_VISUALS",
            ("planning", "professional_visuals"),
            "bool",
        ),
        ("AIVG_LLM_PROVIDER", ("llm", "provider"), "str"),
        ("AIVG_LLM_MODEL", ("llm", "model"), "str"),
        ("AIVG_LLM_GROQ_MODEL", ("llm", "groq_model"), "str"),
        ("AIVG_LLM_OPENCODE_MODEL", ("llm", "opencode_model"), "str"),
        ("AIVG_LLM_OPENCODE_BASE_URL", ("llm", "opencode_base_url"), "str"),
        ("AIVG_LLM_OPENCODE_REASONING", ("llm", "opencode_reasoning"), "str"),
        ("AIVG_LLM_MAX_JOB_COST_USD", ("llm", "max_job_cost_usd"), "float"),
        ("AIVG_LLM_OLLAMA_MODEL", ("llm", "ollama_model"), "str"),
        ("AIVG_LLM_OLLAMA_BASE_URL", ("llm", "ollama_base_url"), "str"),
        ("AIVG_LLM_TEMPERATURE", ("llm", "temperature"), "float"),
        ("AIVG_LLM_MAX_ATTEMPTS", ("llm", "max_attempts"), "int"),
        ("AIVG_LLM_BACKOFF_BASE_SECONDS", ("llm", "backoff_base_seconds"), "float"),
        ("AIVG_LLM_BACKOFF_MAX_SECONDS", ("llm", "backoff_max_seconds"), "float"),
        ("AIVG_LLM_BACKOFF_JITTER_SECONDS", ("llm", "backoff_jitter_seconds"), "float"),
        ("AIVG_LLM_TIMEOUT_SECONDS", ("llm", "timeout_seconds"), "float"),
        ("AIVG_LLM_MAX_OUTPUT_TOKENS", ("llm", "max_output_tokens"), "int"),
        (
            "AIVG_VALIDATION_MIN_SCENE_DURATION_SECONDS",
            ("validation", "min_scene_duration_seconds"),
            "float",
        ),
        (
            "AIVG_VALIDATION_MAX_SCENE_DURATION_SECONDS",
            ("validation", "max_scene_duration_seconds"),
            "float",
        ),
        ("AIVG_VALIDATION_REQUIRE_AUDIO", ("validation", "require_audio"), "bool"),
        ("AIVG_VALIDATION_MIN_WIDTH", ("validation", "min_width"), "int"),
        ("AIVG_VALIDATION_MIN_HEIGHT", ("validation", "min_height"), "int"),
        ("AIVG_VALIDATION_MIN_FPS", ("validation", "min_fps"), "float"),
        (
            "AIVG_TTS_NARRATION_PACE_FACTOR",
            ("provider", "whiteboard", "narration_pace_factor"),
            "float",
        ),
        (
            "AIVG_TTS_NARRATION_PACE_FACTOR_AR",
            ("provider", "whiteboard", "narration_pace_factor_ar"),
            "float",
        ),
        (
            "AIVG_TTS_NARRATION_PACE_FACTOR_EN",
            ("provider", "whiteboard", "narration_pace_factor_en"),
            "float",
        ),
        ("AIVG_ASSEMBLY_INCLUDE_INTRO", ("assembly", "include_intro"), "bool"),
        ("AIVG_ASSEMBLY_INCLUDE_OUTRO", ("assembly", "include_outro"), "bool"),
        ("AIVG_ASSEMBLY_WIDTH", ("assembly", "width"), "int"),
        ("AIVG_ASSEMBLY_HEIGHT", ("assembly", "height"), "int"),
        ("AIVG_ASSEMBLY_FPS", ("assembly", "fps"), "int"),
        ("AIVG_ASSEMBLY_TRANSITION", ("assembly", "transition"), "str"),
        (
            "AIVG_ASSEMBLY_TRANSITION_DURATION_SECONDS",
            ("assembly", "transition_duration_seconds"),
            "float",
        ),
        (
            "AIVG_ASSEMBLY_SHOW_SCENE_TITLES",
            ("assembly", "show_scene_titles"),
            "bool",
        ),
        ("AIVG_ASSEMBLY_SHOW_PROGRESS", ("assembly", "show_progress"), "bool"),
        ("AIVG_ASSEMBLY_CRF", ("assembly", "crf"), "int"),
        ("AIVG_ASSEMBLY_PRESET", ("assembly", "preset"), "str"),
    ]

    merged = _deep_merge({}, data)
    for variable, path, kind in overrides:
        raw = env.get(variable)
        if raw is None:
            continue
        if kind == "str":
            if raw == "" and path[-1] in {"temp_root", "registry_path"}:
                value: Any = None
            else:
                value = raw
        elif kind == "bool":
            value = _parse_bool(raw, name=variable)
        elif kind == "int":
            value = _parse_int(raw, name=variable)
        elif kind == "float":
            value = _parse_float(raw, name=variable)
        else:  # pragma: no cover - defensive
            raise ConfigurationError(f"Unsupported environment override type: {kind}")
        _set_nested(merged, path, value)

    api_key = env.get("GEMINI_API_KEY")
    if api_key:
        _set_nested(merged, ("provider", "gemini_api_key"), SecretStr(api_key))
    groq_api_key = env.get("GROQ_API_KEY")
    if groq_api_key:
        _set_nested(
            merged, ("provider", "groq_api_key"), SecretStr(groq_api_key)
        )
    opencode_api_key = env.get("OPENCODE_API_KEY")
    if opencode_api_key:
        _set_nested(
            merged,
            ("provider", "opencode_api_key"),
            SecretStr(opencode_api_key),
        )
    return merged


def _resolve_path(value: Path, project_root: Path) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = project_root / candidate
    return candidate.resolve()


def _resolve_paths(settings: AppSettings) -> AppSettings:
    root = _resolve_path(settings.storage.root, settings.project_root)
    temp_root = (
        _resolve_path(settings.storage.temp_root, settings.project_root)
        if settings.storage.temp_root is not None
        else root / ".work"
    )
    registry_path = (
        _resolve_path(settings.storage.registry_path, settings.project_root)
        if settings.storage.registry_path is not None
        else root / "artifact_registry.json"
    )
    return settings.model_copy(
        update={
            "storage": settings.storage.model_copy(
                update={
                    "root": root,
                    "temp_root": temp_root,
                    "registry_path": registry_path,
                }
            ),
            "project_root": _resolve_path(settings.project_root, Path.cwd()),
        }
    )


def load_settings(
    config_dir: Path | str | None = None,
    *,
    project_root: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    load_dotenv_file: bool = True,
) -> AppSettings:
    """Load and validate settings.

    ``env`` replaces the process environment when supplied (useful for tests).
    ``load_dotenv_file`` is ignored when an explicit mapping is supplied.
    """

    root = (
        Path(project_root).expanduser().resolve()
        if project_root is not None
        else _default_project_root()
    )
    config_root = (
        Path(config_dir).expanduser()
        if config_dir is not None
        else root / "config"
    )
    if not config_root.is_absolute():
        config_root = root / config_root
    config_root = config_root.resolve()

    environment: Mapping[str, str]
    if env is not None:
        environment = env
    else:
        if load_dotenv_file:
            dotenv_path = root / ".env"
            if dotenv_path.is_file():
                try:
                    from dotenv import load_dotenv

                    load_dotenv(dotenv_path, override=False)
                except ImportError:  # pragma: no cover - optional dependency
                    pass
        environment = os.environ

    settings_path = config_root / "settings.yaml"
    payload = _read_yaml(settings_path)
    video_path = config_root / "video_generation.yaml"
    if video_path.is_file():
        payload = _deep_merge(payload, _read_yaml(video_path))
    elif config_dir is not None:
        # A custom configuration directory must be complete enough to be explicit.
        raise ConfigurationError(
            f"Configuration file does not exist: {video_path}",
            details={"path": str(video_path)},
        )

    payload = _apply_env_overrides(payload, environment)
    payload.setdefault("project_root", root)
    try:
        settings = AppSettings.model_validate(payload)
    except ValidationError as exc:
        raise ConfigurationError(
            "Application settings are invalid",
            details={"errors": exc.errors(include_url=False)},
            cause=exc,
        ) from exc
    return _resolve_paths(settings)


__all__ = [
    "AppSettings",
    "GeminiSettings",
    "GenerationSettings",
    "LLMSettings",
    "MediaSettings",
    "PlanningSettings",
    "ProviderSettings",
    "StorageSettings",
    "WhiteboardSettings",
    "load_settings",
]
