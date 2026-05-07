"""
core/security.py
================
Capa de seguridad básica: sanitización de entradas, validación de archivos
y utilidades de hashing para evitar vectores de ataque comunes.
"""

import hashlib
import re
import unicodedata
from pathlib import Path

from app.core.logging import get_logger

log = get_logger(__name__)

# Tipos MIME permitidos (allowlist, no blocklist)
ALLOWED_MIME_TYPES: frozenset[str] = frozenset({
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
})

# Extensiones permitidas
ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".docx", ".doc"})

# Regex para sanitizar nombres de archivo
_UNSAFE_FILENAME_CHARS = re.compile(r"[^\w\s\-.]")
_PATH_TRAVERSAL = re.compile(r"\.\.[/\\]")


def sanitize_filename(filename: str) -> str:
    """
    Sanitiza un nombre de archivo para prevenir path traversal y caracteres peligrosos.

    - Elimina caracteres no alfanuméricos (excepto guiones, puntos y espacios).
    - Previene directory traversal (../../../etc/passwd).
    - Limita a 255 caracteres.
    - Normaliza caracteres Unicode.

    Raises:
        ValueError: Si el nombre resulta vacío o contiene path traversal.
    """
    if _PATH_TRAVERSAL.search(filename):
        raise ValueError(f"Nombre de archivo con path traversal detectado: {filename!r}")

    # Normalizar unicode (NFD → quitar acentos extremos)
    normalized = unicodedata.normalize("NFKD", filename)

    # Tomar solo el basename para evitar rutas absolutas embebidas
    safe_name = Path(normalized).name

    # Eliminar caracteres peligrosos
    safe_name = _UNSAFE_FILENAME_CHARS.sub("_", safe_name)

    # Truncar a 255 chars (límite POSIX)
    safe_name = safe_name[:255]

    if not safe_name:
        raise ValueError("El nombre de archivo resultó vacío después de sanitizar.")

    return safe_name


def validate_file_extension(filename: str) -> str:
    """
    Valida que la extensión del archivo sea permitida.

    Returns:
        La extensión en minúsculas.

    Raises:
        ValueError: Si la extensión no está en la allowlist.
    """
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Extensión '{ext}' no permitida. Se aceptan: {', '.join(ALLOWED_EXTENSIONS)}"
        )
    return ext


def validate_mime_type(detected_mime: str) -> None:
    """
    Valida el tipo MIME detectado por python-magic (no el Content-Type del cliente).

    Raises:
        ValueError: Si el MIME no está en la allowlist.
    """
    if detected_mime not in ALLOWED_MIME_TYPES:
        raise ValueError(
            f"Tipo MIME '{detected_mime}' no permitido. Se aceptan PDF y DOCX."
        )


def hash_file_content(content: bytes) -> str:
    """
    Genera un SHA-256 del contenido del archivo.
    Usado como clave de caché y para deduplicación.
    """
    return hashlib.sha256(content).hexdigest()


def truncate_text(text: str, max_chars: int = 5000) -> str:
    """
    Trunca texto a un máximo de caracteres para prevenir ataques de payload gigante
    en el procesamiento de NLP.
    """
    if len(text) > max_chars:
        log.warning("text_truncated", original_len=len(text), max_chars=max_chars)
        return text[:max_chars]
    return text


def mask_sensitive_data(value: str, visible_chars: int = 4) -> str:
    """
    Enmascara datos sensibles para logs (ej: API keys, emails).

    Ejemplo:
        mask_sensitive_data("gsk_abc123XYZ") → "gsk_****"
    """
    if len(value) <= visible_chars:
        return "*" * len(value)
    return value[:visible_chars] + "*" * (len(value) - visible_chars)
