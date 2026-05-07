"""
api/app/routers/cv_router.py
============================
Router de CVs — Fase 2
Endpoints para subir, parsear y consultar CVs.

POST /api/v1/cv/parse    → Parsea PDF/DOCX y devuelve ParsedCV
GET  /api/v1/cv/{cv_id}  → Retorna ParsedCV almacenado
"""

from __future__ import annotations

import uuid
from typing import Annotated

import magic
from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import (
    hash_file_content,
    sanitize_filename,
    validate_mime_type,
)
from app.models.cv_schemas import ParsedCV
from app.services.parser import CVParser

log = get_logger(__name__)
router = APIRouter(prefix="/cv", tags=["CV"])

# Singleton del parser — se reutiliza entre requests
_parser = CVParser(spacy_model="es_core_news_md")


@router.post(
    "/parse",
    response_model=ParsedCV,
    status_code=status.HTTP_200_OK,
    summary="Parsear un CV (PDF o DOCX)",
    description=(
        "Recibe un archivo PDF o DOCX, extrae la estructura semántica "
        "(contacto, experiencia, educación, skills) y devuelve un ParsedCV "
        "validado. Máximo 10 MB."
    ),
)
async def parse_cv(
    file: Annotated[UploadFile, File(description="Archivo PDF o DOCX del CV")],
) -> ParsedCV:
    """
    Parsea un CV subido por el usuario.
    """
    # 1. Leer bytes
    content = await file.read()

    # 2. Validar tamaño (usa settings centralizado)
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.max_cv_size_mb:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"El archivo supera el límite de {settings.max_cv_size_mb} MB (recibido: {size_mb:.1f} MB)",
        )

    # 3. Validar tipo MIME con python-magic (no confiar en Content-Type del cliente)
    try:
        detected_mime = magic.from_buffer(content[:2048], mime=True)
    except Exception:
        detected_mime = file.content_type or "application/octet-stream"

    try:
        validate_mime_type(detected_mime)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=str(e),
        )

    # 4. Sanitizar nombre de archivo
    try:
        filename = sanitize_filename(file.filename or f"cv_{uuid.uuid4()}.pdf")
    except ValueError:
        filename = f"cv_{uuid.uuid4()}.pdf"

    # 5. Hash del contenido para caché/deduplicación
    content_hash = hash_file_content(content)

    log.info(
        "cv_upload_received",
        filename=filename,
        mime=detected_mime,
        size_mb=round(size_mb, 2),
        content_hash=content_hash[:8],  # Solo prefijo para no exponer el hash completo
    )

    # 6. Parsear
    try:
        parsed = _parser.parse(
            content=content,
            mime_type=detected_mime,
            filename=filename,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )
    except Exception as e:
        log.error("cv_parse_error", error=str(e), filename=filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error interno al procesar el CV. Por favor intenta de nuevo.",
        )

    return parsed


@router.get(
    "/health",
    summary="Health del parser",
    include_in_schema=False,
)
async def parser_health() -> JSONResponse:
    """Verifica que el parser esté operativo."""
    return JSONResponse({"parser": "ok", "spacy_model": _parser._model_name})
