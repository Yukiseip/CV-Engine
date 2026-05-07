"""
core/redis_client.py
====================
Cliente Redis singleton para caching de embeddings y rate limiting.
"""

import json
from typing import Any

import redis.asyncio as aioredis

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)

# ─── TTLs estándar (en segundos) ─────────────────────────────────────────────
TTL_CV_EMBEDDING    = 86_400       # 24 horas
TTL_JOB_EMBEDDING   = 604_800      # 7 días
TTL_REWRITE_CACHE   = 3_600        # 1 hora
TTL_ASSESSMENT      = 3_600        # 1 hora
TTL_RATE_LIMIT_HOUR = 3_600        # 1 hora
TTL_RATE_LIMIT_DAY  = 86_400       # 24 horas


# ─── Instancia global ─────────────────────────────────────────────────────────

_redis_client: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    """Retorna el cliente Redis singleton."""
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            str(settings.redis_url),
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
    return _redis_client


async def close_redis() -> None:
    """Cerrar conexión Redis al apagar la aplicación."""
    global _redis_client
    if _redis_client:
        await _redis_client.aclose()
        _redis_client = None
        log.info("redis_connection_closed")


# ─── Helpers tipados ──────────────────────────────────────────────────────────

class CacheKeys:
    """Generadores de claves de cache con patrones estándar."""

    @staticmethod
    def cv_embedding(cv_id: str) -> str:
        return f"embed:cv:{cv_id}"

    @staticmethod
    def job_embedding(job_id: str) -> str:
        return f"embed:job:{job_id}"

    @staticmethod
    def rewrite(issue_type: str, text_hash: int) -> str:
        return f"rewrite:{issue_type}:{text_hash}"

    @staticmethod
    def assessment(cv_id: str, job_id: str | None) -> str:
        return f"assessment:{cv_id}:{job_id or 'generic'}"

    @staticmethod
    def rate_limit_hour(user_id: str) -> str:
        return f"ratelimit:hour:{user_id}"

    @staticmethod
    def rate_limit_day(user_id: str) -> str:
        return f"ratelimit:day:{user_id}"


async def cache_get_json(key: str) -> Any | None:
    """Obtener un valor JSON de Redis. Retorna None si no existe."""
    client = await get_redis()
    value = await client.get(key)
    if value is None:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        log.warning("cache_json_decode_error", key=key)
        return None


async def cache_set_json(key: str, value: Any, ttl: int) -> None:
    """Guardar un valor JSON en Redis con TTL."""
    client = await get_redis()
    await client.setex(key, ttl, json.dumps(value))


async def cache_get_vector(key: str) -> list[float] | None:
    """Obtener un vector (embedding) de Redis."""
    return await cache_get_json(key)


async def cache_set_vector(key: str, vector: list[float], ttl: int) -> None:
    """Guardar un vector (embedding) en Redis."""
    await cache_set_json(key, vector, ttl)
