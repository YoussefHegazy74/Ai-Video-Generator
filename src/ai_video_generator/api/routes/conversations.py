"""Student chat conversation routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from ...assistant.service import AssistantServices
from ..dependencies import get_owner_id, get_services
from ..schemas.assistant import (
    ChatResponse,
    ConversationCreateRequest,
    ConversationHistory,
    ConversationSummary,
    MessageRequest,
)
from ..serializers import (
    chat_message,
    chat_response,
    conversation_summary,
)

router = APIRouter(prefix="/api/v1", tags=["chat"])


@router.post(
    "/documents/{document_id}/conversations",
    response_model=ConversationSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    document_id: str,
    payload: ConversationCreateRequest | None = None,
    owner_id: str = Depends(get_owner_id),
    services: AssistantServices = Depends(get_services),
) -> ConversationSummary:
    conversation = services.chat_service.create_conversation(
        document_id=document_id,
        owner_id=owner_id,
        language=payload.language if payload else None,
        title=payload.title if payload else None,
    )
    return conversation_summary(conversation)


@router.get(
    "/documents/{document_id}/conversations",
    response_model=list[ConversationSummary],
)
def list_conversations(
    document_id: str,
    owner_id: str = Depends(get_owner_id),
    services: AssistantServices = Depends(get_services),
) -> list[ConversationSummary]:
    conversations = services.chat_service.list_conversations(
        document_id, owner_id=owner_id
    )
    return [conversation_summary(item) for item in conversations]


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationSummary,
)
def get_conversation(
    conversation_id: str,
    owner_id: str = Depends(get_owner_id),
    services: AssistantServices = Depends(get_services),
) -> ConversationSummary:
    conversation = services.chat_service.get_conversation(
        conversation_id, owner_id=owner_id
    )
    return conversation_summary(conversation)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationHistory,
)
def get_messages(
    conversation_id: str,
    owner_id: str = Depends(get_owner_id),
    services: AssistantServices = Depends(get_services),
) -> ConversationHistory:
    conversation = services.chat_service.get_conversation(
        conversation_id, owner_id=owner_id
    )
    messages = services.chat_service.get_messages(
        conversation_id, owner_id=owner_id
    )
    return ConversationHistory(
        conversation=conversation_summary(conversation),
        messages=[chat_message(message) for message in messages],
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
)
def send_message(
    conversation_id: str,
    payload: MessageRequest,
    owner_id: str = Depends(get_owner_id),
    services: AssistantServices = Depends(get_services),
) -> ChatResponse:
    result = services.chat_service.send_message(
        conversation_id=conversation_id,
        owner_id=owner_id,
        content=payload.content,
        language=payload.language,
    )
    return chat_response(result)
