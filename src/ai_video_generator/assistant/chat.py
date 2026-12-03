"""Conversational RAG service for the Student AI Assistant."""

from __future__ import annotations

import re
from typing import Any, Callable

from ..agents.scene_planning.llm import LLMClient
from ..rag.embeddings import EmbeddingService
from ..rag.vector_store import ChromaKnowledgeStore
from .answering import GroundedAnswerGenerator
from .config import AssistantConfig
from .errors import (
    ConversationNotFoundError,
    DocumentNotFoundError,
    DocumentNotIndexedError,
)
from .language import normalize_language
from .models import ConversationRecord, StoredMessage
from .repository import AssistantRepository
from .retrieval import StudentRetriever

_FOLLOW_UP_RE = re.compile(
    r"(?:that|this|it|they|them|those|again|explain more|another way|"
    r"ده|دي|كده|تاني|تاني مرة|وضح أكتر|وضح اكتر|اشرح تاني|اشرح تاني)",
    re.IGNORECASE,
)


class StudentChatService:
    """Create isolated conversations and answer document-grounded questions."""

    def __init__(
        self,
        *,
        repository: AssistantRepository,
        config: AssistantConfig,
        embeddings: EmbeddingService,
        llm: LLMClient,
        store_factory: Callable[..., ChromaKnowledgeStore] | None = None,
        answer_generator: GroundedAnswerGenerator | None = None,
    ) -> None:
        self._repository = repository
        self._config = config
        self._embeddings = embeddings
        self._llm = llm
        self._store_factory = store_factory or ChromaKnowledgeStore
        self._answer_generator = answer_generator or GroundedAnswerGenerator(
            llm, config
        )

    def create_conversation(
        self,
        *,
        document_id: str,
        owner_id: str,
        language: str | None = None,
        title: str | None = None,
    ) -> ConversationRecord:
        document = self._repository.get_document(document_id)
        if document is None:
            raise DocumentNotFoundError("Document not found.")
        if document.index_status != "ready":
            raise DocumentNotIndexedError(
                "The document is not indexed for chat yet."
            )
        target = normalize_language(language, "")
        safe_title = (title or f"Chat about {document.title}").strip()[:200]
        return self._repository.create_conversation(
            document_id=document_id,
            owner_id=owner_id,
            title=safe_title or "Document chat",
            language=target,
        )

    def list_conversations(
        self, document_id: str, *, owner_id: str
    ) -> list[ConversationRecord]:
        if self._repository.get_document(document_id) is None:
            raise DocumentNotFoundError("Document not found.")
        return self._repository.list_conversations(document_id, owner_id=owner_id)

    def get_conversation(
        self, conversation_id: str, *, owner_id: str
    ) -> ConversationRecord:
        conversation = self._repository.get_conversation(
            conversation_id, owner_id=owner_id
        )
        if conversation is None:
            raise ConversationNotFoundError("Conversation not found.")
        return conversation

    def get_messages(
        self, conversation_id: str, *, owner_id: str
    ) -> list[StoredMessage]:
        self.get_conversation(conversation_id, owner_id=owner_id)
        return self._repository.list_messages(conversation_id)

    def send_message(
        self,
        *,
        conversation_id: str,
        owner_id: str,
        content: str,
        language: str | None = None,
    ) -> dict[str, Any]:
        clean = " ".join(content.split()).strip()
        if not clean:
            raise ValueError("Message must not be empty.")
        if len(clean) > self._config.max_message_chars:
            raise ValueError(
                f"Message exceeds the {self._config.max_message_chars} character limit."
            )
        conversation = self.get_conversation(conversation_id, owner_id=owner_id)
        document = self._repository.get_document(conversation.document_id)
        if document is None:
            raise DocumentNotFoundError("Document not found.")
        if document.index_status != "ready":
            raise DocumentNotIndexedError(
                "The document is not indexed for chat yet."
            )

        history = self._repository.list_messages(
            conversation_id,
            limit=self._config.max_history_messages,
        )
        history_payload = [
            {"role": message.role, "content": message.content}
            for message in history
        ]
        target_language = normalize_language(language, clean)
        user_message = self._repository.add_message(
            conversation_id=conversation_id,
            role="user",
            content=clean,
            language=target_language,
        )

        retrieval_query = self._retrieval_query(clean, history)
        retriever = StudentRetriever(
            self._store_factory(
                self._config.chroma_dir,
                document_id=conversation.document_id,
            ),
            self._embeddings,
            self._config,
        )
        retrieval = retriever.retrieve(conversation.document_id, retrieval_query)
        answer = self._answer_generator.generate(
            question=clean,
            retrieval=retrieval,
            target_language=target_language,
            history=history_payload,
        )
        metadata = dict(answer.retrieval_metadata)
        metadata.update(
            {
                "grounding_status": answer.supported,
                "llm_used": answer.llm_used,
                "retrieval_query": retrieval_query,
            }
        )
        assistant_message = self._repository.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=answer.answer,
            language=answer.language,
            citations=list(answer.citations),
            retrieval_metadata=metadata,
        )
        return {
            "conversation_id": conversation_id,
            "document_id": conversation.document_id,
            "user_message": user_message.to_dict(),
            "message": assistant_message.to_dict(),
            "citations": list(answer.citations),
            "retrieval_metadata": metadata,
            "grounding_status": answer.supported,
            "additional_information": answer.additional_information,
        }

    @staticmethod
    def _retrieval_query(question: str, history: list[StoredMessage]) -> str:
        if not history:
            return question
        previous_user = next(
            (message.content for message in reversed(history) if message.role == "user"),
            "",
        )
        if not previous_user:
            return question
        if len(question.split()) <= 7 or _FOLLOW_UP_RE.search(question):
            return f"{previous_user}\nFollow-up: {question}"
        return question


__all__ = ["StudentChatService"]
