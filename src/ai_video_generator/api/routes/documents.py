"""Document, indexing-status, video, and safe media routes."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import FileResponse

from ...assistant.errors import DocumentNotFoundError, UploadTooLargeError
from ...assistant.service import AssistantServices
from ..dependencies import get_services
from ..schemas.assistant import (
    DocumentDetail,
    DocumentStatus,
    DocumentSummary,
    UploadResponse,
    VideoMetadata,
)
from ..serializers import document_detail, document_summary, video_metadata

router = APIRouter(prefix="/api/v1", tags=["documents"])


@router.get("/documents", response_model=list[DocumentSummary])
def list_documents(
    services: AssistantServices = Depends(get_services),
) -> list[DocumentSummary]:
    services.refresh_catalog()
    documents = services.document_service.list_documents()
    return [
        document_summary(
            document,
            services.repository.list_videos(document.document_id),
        )
        for document in documents
    ]


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: str,
    services: AssistantServices = Depends(get_services),
) -> DocumentDetail:
    services.refresh_catalog()
    document = services.repository.get_document(document_id)
    if document is None:
        raise DocumentNotFoundError("Document not found.")
    videos = services.repository.list_videos(document_id)
    return document_detail(document, videos)


@router.get("/documents/{document_id}/status", response_model=DocumentStatus)
def get_document_status(
    document_id: str,
    services: AssistantServices = Depends(get_services),
) -> DocumentStatus:
    document = services.repository.get_document(document_id)
    if document is None:
        raise DocumentNotFoundError("Document not found.")
    ready = document.index_status == "ready"
    if ready:
        message = "Document is indexed and ready for chat."
    elif document.index_status == "failed":
        message = "Document indexing failed. Re-upload or retry indexing."
    else:
        message = "Document is uploaded but not indexed for chat yet."
    return DocumentStatus(
        document_id=document.document_id,
        status=document.status,
        index_status=document.index_status,
        chunk_count=document.chunk_count,
        chat_ready=ready,
        message=message,
    )


@router.get("/documents/{document_id}/videos", response_model=list[VideoMetadata])
def list_document_videos(
    document_id: str,
    services: AssistantServices = Depends(get_services),
) -> list[VideoMetadata]:
    services.refresh_catalog()
    videos = services.video_service.list_for_document(document_id)
    return [video_metadata(video) for video in videos]


@router.post(
    "/documents",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload, extract, and index a PDF or DOCX document",
)
async def upload_document(
    file: UploadFile = File(...),
    services: AssistantServices = Depends(get_services),
) -> UploadResponse:
    max_bytes = services.config.max_upload_bytes
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise UploadTooLargeError(
            f"Upload exceeds the {max_bytes} byte limit."
        )
    result = services.document_service.create_from_bytes(
        filename=file.filename or "document.pdf",
        content=content,
    )
    videos = services.repository.list_videos(result.document.document_id)
    return UploadResponse(
        document=document_summary(result.document, videos),
        duplicate=result.duplicate,
        indexed_chunks=result.index.chunk_count,
        index_reused=result.index.reused,
    )


@router.get("/media/{video_id}", response_class=FileResponse)
def get_video_media(
    video_id: str,
    services: AssistantServices = Depends(get_services),
) -> FileResponse:
    video = services.video_service.get(video_id)
    path: Path = services.video_service.resolve_media_path(video)
    return FileResponse(
        path,
        media_type="video/mp4",
        filename=path.name,
        headers={"Cache-Control": "private, no-cache"},
    )
