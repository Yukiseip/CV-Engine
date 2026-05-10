"""
main.py
=======
Entry point de la aplicación FastAPI.
Configura: CORS, logging, exception handlers, routers y lifecycle.
"""

from contextlib import asynccontextmanager
import uuid as _uuid

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import settings
from app.core.database import close_db
from app.core.exceptions import (
    CVSimulatorError,
    cv_simulator_exception_handler,
    unhandled_exception_handler,
)
from app.core.logging import get_logger, setup_logging
from app.core.redis_client import close_redis
from app.routers.health_router import router as health_router
from app.routers.cv_router import router as cv_router
from app.routers.assessment_router import router as assessment_router

# Configurar logging antes de cualquier otra cosa
setup_logging()
log = get_logger(__name__)


# ─── Lifespan (startup / shutdown) ───────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gestiona el ciclo de vida de la aplicación.
    startup → yield → shutdown
    """
    # ── STARTUP ─────────────────────────────────────────────────────
    log.info(
        "cv_simulator_starting",
        env=settings.env,
        groq_configured=settings.groq_available,
        mistral_configured=settings.mistral_available,
    )

    # Pre-cargar modelo de embeddings (evita cold start en primer request)
    try:
        from sentence_transformers import SentenceTransformer
        app.state.embedding_model = SentenceTransformer(settings.embedding_model)
        log.info("embedding_model_loaded", model=settings.embedding_model)
    except Exception as e:
        log.warning("embedding_model_load_failed", error=str(e))
        app.state.embedding_model = None

    # Cargar modelo spaCy
    try:
        import spacy
        app.state.nlp_es = spacy.load("es_core_news_md")
        app.state.nlp_en = spacy.load("en_core_web_md")
        log.info("spacy_models_loaded", models=["es_core_news_md", "en_core_web_md"])
    except Exception as e:
        log.warning("spacy_models_load_failed", error=str(e))
        app.state.nlp_es = None
        app.state.nlp_en = None

    log.info("cv_simulator_ready")

    yield  # ← Aplicación en ejecución

    # ── SHUTDOWN ─────────────────────────────────────────────────────
    log.info("cv_simulator_shutting_down")
    await close_db()
    await close_redis()
    log.info("cv_simulator_stopped")


# ─── Aplicación FastAPI ───────────────────────────────────────────────────────

app = FastAPI(
    title="CV Simulator API",
    description=(
        "Sistema explicable de evaluación de CV. "
        "Simula el proceso completo: ATS → Reclutador → Mercado laboral. "
        "Cada score incluye breakdown y justificación."
    ),
    version="2.0.0",
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    openapi_url="/openapi.json" if not settings.is_production else None,
    lifespan=lifespan,
)

# ─── Middlewares ──────────────────────────────────────────────────────────────

# Request ID para trazabilidad de logs
@app.middleware("http")
async def add_request_id(request: Request, call_next) -> Response:
    """Inyecta un X-Request-ID único en cada request para correlacionar logs."""
    request_id = request.headers.get("X-Request-ID", str(_uuid.uuid4())[:8])
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# Security headers básicos
@app.middleware("http")
async def add_security_headers(request: Request, call_next) -> Response:
    """Añade headers de seguridad recomendados por OWASP."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

# Trusted hosts en producción
if settings.is_production:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["api.cvsimulator.com", "localhost"],
    )

# ─── Exception Handlers ───────────────────────────────────────────────────────

app.add_exception_handler(CVSimulatorError, cv_simulator_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

# ─── Routers ─────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "message": "CV Simulator API (Multi-Agent V2) is running!",
        "docs": "http://localhost:8000/docs",
        "health": "http://localhost:8000/api/v1/health"
    }

# Routers
app.include_router(health_router)
app.include_router(cv_router, prefix="/api/v1")
app.include_router(assessment_router, prefix="/api/v1")

log.info("routers_registered", routers=["health", "cv", "assessment"])
