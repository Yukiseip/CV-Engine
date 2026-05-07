"""
core/rate_limiter.py
====================
Rate limiting utilizando Redis para proteger endpoints intensivos.
Verifica tanto el límite por hora como el límite diario configurados en settings.
"""
from fastapi import Request

from app.core.config import settings
from app.core.exceptions import RateLimitError
from app.core.redis_client import get_redis, CacheKeys, TTL_RATE_LIMIT_HOUR, TTL_RATE_LIMIT_DAY


async def check_rate_limit(request: Request) -> None:
    """
    Dependencia de FastAPI para verificar el rate limit de una IP.
    Verifica:
     - Límite por hora: settings.max_cvs_per_hour
     - Límite diario: settings.max_cvs_per_day

    Raises:
        RateLimitError: Si se supera alguno de los límites.
    """
    client = await get_redis()

    # Usa la IP como identificador o "test_user" si no hay IP (ej. en tests)
    client_ip = request.client.host if request.client else "test_user"

    # ── Límite por hora ─────────────────────────────────────
    hour_key = CacheKeys.rate_limit_hour(client_ip)
    hour_count = await client.incr(hour_key)
    if hour_count == 1:
        await client.expire(hour_key, TTL_RATE_LIMIT_HOUR)
    if hour_count > settings.max_cvs_per_hour:
        raise RateLimitError(
            limit_type="hour",
            limit=settings.max_cvs_per_hour,
            period="hora",
        )

    # ── Límite diario ─────────────────────────────────────
    day_key = CacheKeys.rate_limit_day(client_ip)
    day_count = await client.incr(day_key)
    if day_count == 1:
        await client.expire(day_key, TTL_RATE_LIMIT_DAY)
    if day_count > settings.max_cvs_per_day:
        raise RateLimitError(
            limit_type="day",
            limit=settings.max_cvs_per_day,
            period="día",
        )
