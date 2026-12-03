"""Composition root for the Student AI Assistant."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from ..core.settings import Settings
from ..integrations.llm_provider import OpenCodeGoClient
from ..rag.embeddings import EmbeddingService
from .chat import StudentChatService
from .config import AssistantConfig
from .documents import DocumentService, LegacyCatalog
from .generation import GenerationService, WorkerLauncher
from .indexer import DocumentIndexer
from .repository import AssistantRepository
from .videos import VideoService


LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class AssistantServices:
    settings: Settings
    config: AssistantConfig
    repository: AssistantRepository
    document_service: DocumentService
    chat_service: StudentChatService
    video_service: VideoService
    generation_service: GenerationService
    catalog: LegacyCatalog | None = None
    llm: Any = None

    @classmethod
    def build(
        cls,
        *,
        settings: Settings,
        config: AssistantConfig | None = None,
        llm: Any | None = None,
        embeddings: EmbeddingService | None = None,
        bootstrap_legacy: bool = True,
        generation_worker: WorkerLauncher | None = None,
    ) -> "AssistantServices":
        config = config or AssistantConfig.from_settings(settings)
        config.ensure_directories()
        repository = AssistantRepository(config.db_path)
        repository.initialize()
        llm = llm or OpenCodeGoClient(settings)
        embeddings = embeddings or EmbeddingService(llm)
        indexer = DocumentIndexer(settings, config, repository, embeddings)
        document_service = DocumentService(settings, config, repository, indexer)
        chat_service = StudentChatService(
            repository=repository,
            config=config,
            embeddings=embeddings,
            llm=llm,
        )
        video_service = VideoService(repository, config)
        generation_service = GenerationService(
            settings,
            config,
            repository,
            spawn_worker=generation_worker,
        )
        catalog = LegacyCatalog(settings, repository, indexer)
        if bootstrap_legacy:
            catalog.bootstrap()
        return cls(
            settings=settings,
            config=config,
            repository=repository,
            document_service=document_service,
            chat_service=chat_service,
            video_service=video_service,
            generation_service=generation_service,
            catalog=catalog,
            llm=llm,
        )

    def refresh_catalog(self) -> None:
        if self.catalog is None:
            return
        try:
            self.catalog.bootstrap()
        except Exception:
            # Catalog refresh is best-effort; it must not make existing
            # document/video listings unavailable.
            LOGGER.exception("Student assistant catalog refresh failed")

    def close(self) -> None:
        close = getattr(self.llm, "close", None)
        if callable(close):
            close()


__all__ = ["AssistantServices"]
