"""Student AI Assistant backend: document chat, retrieval, and grounding."""

from .chat import StudentChatService
from .config import AssistantConfig
from .documents import DocumentService, LegacyCatalog
from .errors import AssistantError
from .indexer import DocumentIndexer
from .repository import AssistantRepository
from .retrieval import StudentRetriever
from .service import AssistantServices
from .videos import VideoService

__all__ = [
    "AssistantConfig",
    "AssistantError",
    "AssistantRepository",
    "AssistantServices",
    "DocumentIndexer",
    "DocumentService",
    "LegacyCatalog",
    "StudentChatService",
    "StudentRetriever",
    "VideoService",
]
