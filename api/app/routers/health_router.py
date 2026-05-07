"""
routers/health.py
=================
Endpoints de health check y estado del sistema.
Verifican conectividad con todos los servicios dependientes.
"""

import time

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.redis_client import get_redis

log = get_logger(__name__)
router = APIRouter(prefix="/api/v1", tags=["health"])


class ServiceStatus(BaseModel):
    status: str             # "ok" | "degraded" | "down"
    latency_ms: float | None = None
    detail: str | None = None


class HealthResponse(BaseModel):
    status: str             # "healthy" | "degraded" | "unhealthy"
    version: str = "2.0.0"
    env: str
    services: dict[str, ServiceStatus]
    groq_configured: bool
    mistral_configured: bool


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check completo",
    description="Verifica el estado de todos los servicios dependientes."
)
async def health_check(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    services: dict[str, ServiceStatus] = {}
    overall_status = "healthy"

    # ── PostgreSQL ──────────────────────────────────────────────────
    try:
        t0 = time.monotonic()
        await db.execute(text("SELECT 1"))
        latency = (time.monotonic() - t0) * 1000
        services["postgres"] = ServiceStatus(status="ok", latency_ms=round(latency, 2))
    except Exception as e:
        services["postgres"] = ServiceStatus(status="down", detail=str(e))
        overall_status = "unhealthy"

    # ── Redis ───────────────────────────────────────────────────────
    try:
        t0 = time.monotonic()
        redis = await get_redis()
        await redis.ping()
        latency = (time.monotonic() - t0) * 1000
        services["redis"] = ServiceStatus(status="ok", latency_ms=round(latency, 2))
    except Exception as e:
        services["redis"] = ServiceStatus(status="down", detail=str(e))
        overall_status = "unhealthy"

    # ── Qdrant ──────────────────────────────────────────────────────
    try:
        import httpx
        t0 = time.monotonic()
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.qdrant_url}/healthz")
        latency = (time.monotonic() - t0) * 1000
        if resp.status_code < 400:
            services["qdrant"] = ServiceStatus(status="ok", latency_ms=round(latency, 2))
        else:
            services["qdrant"] = ServiceStatus(
                status="degraded", detail=f"HTTP {resp.status_code}"
            )
            if overall_status == "healthy":
                overall_status = "degraded"
    except Exception as e:
        services["qdrant"] = ServiceStatus(status="down", detail=str(e))
        if overall_status == "healthy":
            overall_status = "degraded"

    log.info(
        "health_check_executed",
        overall_status=overall_status,
        postgres=services["postgres"].status if "postgres" in services else "unknown",
        redis=services["redis"].status if "redis" in services else "unknown",
    )

    return HealthResponse(
        status=overall_status,
        env=settings.env,
        services=services,
        groq_configured=settings.groq_available,
        mistral_configured=settings.mistral_available,
    )


@router.get(
    "/health/live",
    summary="Liveness probe (Kubernetes)",
    description="Retorna 200 si el proceso está vivo. Sin dependencias externas."
)
async def liveness() -> dict:
    """Liveness probe — no verifica dependencias, solo que el proceso responde."""
    return {"status": "alive"}


@router.get(
    "/health/ready",
    summary="Readiness probe (Kubernetes)",
    description="Retorna 200 solo cuando el sistema está listo para recibir tráfico."
)
async def readiness(db: AsyncSession = Depends(get_db)) -> dict:
    """Readiness probe — verifica que las dependencias críticas estén disponibles."""
    try:
        await db.execute(text("SELECT 1"))
        redis = await get_redis()
        await redis.ping()
        return {"status": "ready"}
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail=f"Service not ready: {str(e)}")
