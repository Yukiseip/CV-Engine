"""
tests/test_health.py
====================
Tests del endpoint /api/v1/health.
Verifican que la respuesta cumple con el contrato de API.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.unit
async def test_health_liveness(client: AsyncClient) -> None:
    """El liveness probe siempre retorna 200 mientras el proceso esté vivo."""
    response = await client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "alive"


@pytest.mark.unit
async def test_health_response_schema(client: AsyncClient) -> None:
    """La respuesta de /health debe incluir todos los campos del schema."""
    response = await client.get("/api/v1/health")
    # En tests con mock de DB puede retornar degraded, pero siempre debe responder
    assert response.status_code in [200, 503]
    data = response.json()

    assert "status" in data
    assert "version" in data
    assert "env" in data
    assert "services" in data
    assert "groq_configured" in data
    assert "mistral_configured" in data

    assert data["status"] in ["healthy", "degraded", "unhealthy"]
