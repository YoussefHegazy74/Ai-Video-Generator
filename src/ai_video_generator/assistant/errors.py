"""Typed failures for the Student AI Assistant backend."""

from __future__ import annotations


class AssistantError(Exception):
    """Base class for student-assistant failures."""

    status_code = 500
    code = "assistant_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class DocumentNotFoundError(AssistantError):
    status_code = 404
    code = "document_not_found"


class DocumentNotIndexedError(AssistantError):
    status_code = 409
    code = "document_not_indexed"


class DocumentProcessingError(AssistantError):
    status_code = 422
    code = "document_processing_failed"


class UnsupportedDocumentError(AssistantError):
    status_code = 415
    code = "unsupported_document"


class InvalidStudentIdError(AssistantError):
    status_code = 400
    code = "invalid_student_id"


class UploadTooLargeError(AssistantError):
    status_code = 413
    code = "upload_too_large"


class ConversationNotFoundError(AssistantError):
    status_code = 404
    code = "conversation_not_found"


class ConversationDocumentMismatchError(AssistantError):
    status_code = 409
    code = "conversation_document_mismatch"


class VideoNotFoundError(AssistantError):
    status_code = 404
    code = "video_not_found"


class GenerationJobNotFoundError(AssistantError):
    status_code = 404
    code = "generation_job_not_found"


class GenerationConflictError(AssistantError):
    status_code = 409
    code = "generation_in_progress"


class GenerationSourceError(AssistantError):
    status_code = 422
    code = "generation_source_invalid"


class GenerationStartError(AssistantError):
    status_code = 503
    code = "generation_start_failed"


class IndexingError(AssistantError):
    status_code = 500
    code = "indexing_failed"


class RetrievalError(AssistantError):
    status_code = 502
    code = "retrieval_failed"


class AnswerGenerationError(AssistantError):
    status_code = 502
    code = "answer_generation_failed"


class GroundingValidationError(AssistantError):
    status_code = 502
    code = "grounding_validation_failed"


__all__ = [
    "AnswerGenerationError",
    "AssistantError",
    "ConversationDocumentMismatchError",
    "ConversationNotFoundError",
    "DocumentNotFoundError",
    "DocumentNotIndexedError",
    "DocumentProcessingError",
    "GenerationConflictError",
    "GenerationJobNotFoundError",
    "GenerationSourceError",
    "GenerationStartError",
    "GroundingValidationError",
    "IndexingError",
    "InvalidStudentIdError",
    "RetrievalError",
    "UnsupportedDocumentError",
    "UploadTooLargeError",
    "VideoNotFoundError",
]
