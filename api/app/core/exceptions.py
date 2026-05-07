"""
core/exceptions.py
==================
Jerarquía de excepciones del dominio y schema de error estándar.
TODAS las respuestas de error deben usar ErrorResponse.
"""

from enum import StrEnum
from typing import Any

from fastapi import Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.logging import get_logger

# ─── Códigos de error del sistema ────────────────────────────────────────────

class ErrorCode(StrEnum):
    # Parser
    PARSE_OCR_REQUIRED      = "PARSE_OCR_REQUIRED"
    PARSE_CORRUPTED_FILE    = "PARSE_CORRUPTED_FILE"
    PARSE_SIZE_EXCEEDED     = "PARSE_SIZE_EXCEEDED"
    PARSE_INVALID_MIME_TYPE = "PARSE_INVALID_MIME_TYPE"
    PARSE_NO_TEXT_FOUND     = "PARSE_NO_TEXT_FOUND"
    PARSE_SECTIONS_MISSING  = "PARSE_SECTIONS_MISSING"

    # ATS Scorer
    ATS_NO_SKILLS_FOUND     = "ATS_NO_SKILLS_FOUND"
    ATS_INVALID_JOB_ID      = "ATS_INVALID_JOB_ID"

    # Matching
    MATCH_NO_JOBS_IN_DB     = "MATCH_NO_JOBS_IN_DB"
    MATCH_QDRANT_ERROR      = "MATCH_QDRANT_ERROR"

    # IA Generativa
    GROQ_RATE_LIMITED       = "GROQ_RATE_LIMITED"
    GROQ_TIMEOUT            = "GROQ_TIMEOUT"
    GROQ_UNAVAILABLE        = "GROQ_UNAVAILABLE"
    MISTRAL_UNAVAILABLE     = "MISTRAL_UNAVAILABLE"
    AI_ALL_PROVIDERS_FAILED = "AI_ALL_PROVIDERS_FAILED"

    # Base de datos
    DB_CONNECTION_ERROR     = "DB_CONNECTION_ERROR"
    DB_RECORD_NOT_FOUND     = "DB_RECORD_NOT_FOUND"
    DB_DUPLICATE_ENTRY      = "DB_DUPLICATE_ENTRY"

    # Rate limiting
    RATE_LIMIT_EXCEEDED     = "RATE_LIMIT_EXCEEDED"

    # General
    VALIDATION_ERROR        = "VALIDATION_ERROR"
    INTERNAL_ERROR          = "INTERNAL_ERROR"


# ─── Schema de respuesta de error (contrato de API) ──────────────────────────

class ErrorResponse(BaseModel):
    """
    Schema estándar para TODAS las respuestas de error.
    Ningún endpoint debe retornar un error fuera de este formato.
    """
    error_code: ErrorCode
    message: str
    suggestion: str
    details: dict[str, Any] = {}

    model_config = {"json_schema_extra": {
        "example": {
            "error_code": "PARSE_OCR_REQUIRED",
            "message": "El PDF es una imagen escaneada y no puede procesarse en esta versión.",
            "suggestion": "Exporta el CV como PDF de texto desde Microsoft Word o Google Docs.",
            "details": {"file_name": "mi_cv.pdf", "detected_text_length": 12}
        }
    }}


# ─── Excepciones del dominio ─────────────────────────────────────────────────

class CVSimulatorError(Exception):
    """Base exception del sistema. Nunca lanzar directamente."""
    error_code: ErrorCode = ErrorCode.INTERNAL_ERROR
    http_status: int = status.HTTP_500_INTERNAL_SERVER_ERROR

    def __init__(
        self,
        message: str,
        suggestion: str = "Contacta al soporte técnico si el problema persiste.",
        details: dict[str, Any] | None = None
    ):
        self.message = message
        self.suggestion = suggestion
        self.details = details or {}
        super().__init__(message)

    def to_response(self) -> ErrorResponse:
        return ErrorResponse(
            error_code=self.error_code,
            message=self.message,
            suggestion=self.suggestion,
            details=self.details,
        )


class ParseError(CVSimulatorError):
    error_code = ErrorCode.PARSE_CORRUPTED_FILE
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY


class OCRRequiredError(ParseError):
    error_code = ErrorCode.PARSE_OCR_REQUIRED

    def __init__(self, details: dict | None = None):
        super().__init__(
            message="El PDF es una imagen escaneada y no puede procesarse en esta versión.",
            suggestion="Exporta tu CV como PDF de texto desde Microsoft Word, Google Docs, o LibreOffice.",
            details=details,
        )


class FileSizeExceededError(ParseError):
    error_code = ErrorCode.PARSE_SIZE_EXCEEDED

    def __init__(self, file_size_mb: float, max_size_mb: int):
        super().__init__(
            message=f"El archivo supera el límite de {max_size_mb}MB (tamaño actual: {file_size_mb:.1f}MB).",
            suggestion=f"Comprime el PDF o elimina imágenes innecesarias para reducir el tamaño a menos de {max_size_mb}MB.",
            details={"file_size_mb": file_size_mb, "max_size_mb": max_size_mb},
        )


class InvalidMimeTypeError(ParseError):
    error_code = ErrorCode.PARSE_INVALID_MIME_TYPE

    def __init__(self, detected_mime: str):
        super().__init__(
            message=f"El archivo no es un PDF ni DOCX válido (tipo detectado: {detected_mime}).",
            suggestion="Asegúrate de subir un archivo .pdf o .docx generado desde un procesador de textos.",
            details={"detected_mime": detected_mime},
        )


class ATSError(CVSimulatorError):
    error_code = ErrorCode.ATS_NO_SKILLS_FOUND
    http_status = status.HTTP_422_UNPROCESSABLE_ENTITY


class MatchingError(CVSimulatorError):
    error_code = ErrorCode.MATCH_QDRANT_ERROR
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE


class AIProviderError(CVSimulatorError):
    error_code = ErrorCode.AI_ALL_PROVIDERS_FAILED
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE


class DatabaseError(CVSimulatorError):
    error_code = ErrorCode.DB_CONNECTION_ERROR
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE


class RecordNotFoundError(DatabaseError):
    error_code = ErrorCode.DB_RECORD_NOT_FOUND
    http_status = status.HTTP_404_NOT_FOUND

    def __init__(self, resource: str, resource_id: str):
        super().__init__(
            message=f"{resource} con ID '{resource_id}' no encontrado.",
            suggestion="Verifica que el ID sea correcto y que el recurso exista.",
            details={"resource": resource, "id": resource_id},
        )


class RateLimitError(CVSimulatorError):
    error_code = ErrorCode.RATE_LIMIT_EXCEEDED
    http_status = status.HTTP_429_TOO_MANY_REQUESTS

    def __init__(self, limit_type: str, limit: int, period: str):
        super().__init__(
            message=f"Has alcanzado el límite de {limit} evaluaciones por {period}.",
            suggestion="Espera un momento antes de enviar otro CV, o contacta soporte para aumentar tu límite.",
            details={"limit_type": limit_type, "limit": limit, "period": period},
        )


# ─── Handlers de FastAPI ──────────────────────────────────────────────────────

async def cv_simulator_exception_handler(
    request: Request, exc: CVSimulatorError
) -> JSONResponse:
    """Handler global para todas las excepciones del dominio."""
    return JSONResponse(
        status_code=exc.http_status,
        content=exc.to_response().model_dump(),
    )


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Handler de último recurso para excepciones no controladas."""
    log = get_logger(__name__)
    log.error(
        "unhandled_exception",
        path=str(request.url),
        method=request.method,
        error=str(exc),
        exc_info=True,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error_code=ErrorCode.INTERNAL_ERROR,
            message="Error interno inesperado. El equipo técnico ha sido notificado.",
            suggestion="Intenta de nuevo en unos minutos. Si persiste, contacta soporte.",
        ).model_dump(),
    )
