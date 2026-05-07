"""
core/logging.py
===============
Configuración de logging estructurado con structlog.
- Desarrollo: formato colorido y legible para humanos.
- Producción: JSON para sistemas de aggregation (Datadog, Loki, etc.)
"""

import logging
import sys

import structlog

from app.core.config import settings


def setup_logging() -> None:
    """
    Configura structlog como logger principal.
    También engancha el logging estándar de Python para compatibilidad
    con librerías como SQLAlchemy, uvicorn, asyncpg.
    """
    log_level = getattr(logging, settings.log_level, logging.INFO)

    # Procesadores compartidos pre-cadena
    shared_processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    if settings.is_production:
        final_processor = structlog.processors.JSONRenderer()
    else:
        final_processor = structlog.dev.ConsoleRenderer(colors=True)

    # Configurar structlog usando stdlib como backend
    # Esto permite usar structlog.get_logger(__name__) con nombre correcto
    structlog.configure(
        processors=shared_processors + [
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        cache_logger_on_first_use=True,
    )

    # Formatter de stdlib que aplica la cadena de structlog
    formatter = structlog.stdlib.ProcessorFormatter(
        processor=final_processor,
        foreign_pre_chain=shared_processors,
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(log_level)

    # Silenciar loggers ruidosos en desarrollo
    if not settings.is_production:
        for noisy in ("sqlalchemy.engine", "asyncpg", "sentence_transformers", "httpx"):
            logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.BoundLogger:
    """
    Obtener un logger estructurado para un módulo.

    Uso:
        from app.core.logging import get_logger
        log = get_logger(__name__)
        log.info("cv_parsed", cv_id=cv_id, confidence=0.92, duration_ms=1240)
    """
    return structlog.get_logger(name)
