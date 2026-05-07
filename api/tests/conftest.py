"""
tests/conftest.py
=================
Fixtures de pytest compartidas para todos los tests.
Incluye: fixtures de datos, mock de DB y Redis, y cliente de test FastAPI.
"""

import asyncio
from collections.abc import AsyncGenerator
from uuid import UUID

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.main import app
from app.models.cv_schemas import (
    CVSections,
    ContactInfo,
    ExperienceEntry,
    SkillsSection,
    ParsedCV,
    JobPosting,
)


# ─── Configuración de pytest-asyncio ─────────────────────────────────────────

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# ─── Base de datos de test (SQLite in-memory) ─────────────────────────────────

@pytest_asyncio.fixture(scope="function")
async def test_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Sesión de DB en SQLite in-memory para tests.
    Cada test tiene su propia DB limpia.
    """
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as session:
        yield session

    await engine.dispose()


# ─── Cliente HTTP de test ─────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="function")
async def client(test_db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Cliente AsyncClient para hacer requests a la API en tests."""
    app.dependency_overrides[get_db] = lambda: test_db

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


# ─── Fixtures de datos: ParsedCV ─────────────────────────────────────────────

@pytest.fixture
def cv_high_quality() -> ParsedCV:
    """CV de alta calidad: tiene métricas, skills relevantes, estructura completa."""
    return ParsedCV(
        cv_id=UUID("00000000-0000-0000-0000-000000000001"),
        raw_text="Ana García — Backend Developer con 5 años de experiencia...",
        file_type="pdf",
        parsing_confidence=0.95,
        sections=CVSections(
            contact=ContactInfo(
                name="Ana García",
                email="ana@example.com",
                phone="+52 55 1234 5678",
                location="Ciudad de México"
            ),
            summary="Backend developer con 5 años de experiencia en Python y microservicios.",
            experience=[
                ExperienceEntry(
                    company="TechCorp México",
                    role="Senior Backend Developer",
                    start_date="2021-03",
                    end_date="present",
                    description=(
                        "Desarrollé APIs REST con FastAPI que soportaron 10k req/s, "
                        "reduciendo latencia en 40% mediante optimización de queries PostgreSQL. "
                        "Migré monolito a microservicios, reduciendo tiempo de deployment en 60%."
                    ),
                    technologies=["python", "fastapi", "postgresql", "docker", "kubernetes"],
                    has_metrics=True,
                    metric_indicators=["10k req/s", "40%", "60%"],
                ),
                ExperienceEntry(
                    company="Startup XYZ",
                    role="Backend Developer",
                    start_date="2019-01",
                    end_date="2021-02",
                    description=(
                        "Implementé sistema de pagos procesando $2M mensuales con 99.9% uptime. "
                        "Reduje tiempo de carga de dashboard de 8s a 1.2s."
                    ),
                    technologies=["python", "django", "mysql", "redis"],
                    has_metrics=True,
                    metric_indicators=["$2M", "99.9%", "8s", "1.2s"],
                ),
            ],
            skills=SkillsSection(
                raw=["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes", "Redis"],
                normalized=["python", "fastapi", "postgresql", "docker", "kubernetes", "redis"],
            ),
            languages=["Español (nativo)", "Inglés (B2)"],
        ),
    )


@pytest.fixture
def cv_buggy() -> ParsedCV:
    """CV con múltiples problemas: sin métricas, lenguaje genérico, skills vacíos."""
    return ParsedCV(
        cv_id=UUID("00000000-0000-0000-0000-000000000002"),
        raw_text="Juan Pérez — Desarrollador...",
        file_type="pdf",
        parsing_confidence=0.60,
        parsing_errors=["low_confidence_sections"],
        sections=CVSections(
            contact=ContactInfo(name="Juan Pérez"),  # Sin email ni teléfono
            summary="Soy proactivo, orientado a resultados y trabajo muy bien en equipo.",
            experience=[
                ExperienceEntry(
                    company="Empresa S.A.",
                    role="Desarrollador",
                    start_date="2020-01",
                    end_date="present",
                    description=(
                        "Fui responsable de varios proyectos de desarrollo. "
                        "Participé en diferentes actividades del equipo. "
                        "Me encargué de algunas tareas de backend."
                    ),
                    technologies=[],
                    has_metrics=False,
                )
            ],
            skills=SkillsSection(raw=[], normalized=[]),
        ),
    )


@pytest.fixture
def job_posting_backend() -> JobPosting:
    """Oferta de trabajo backend mid-level para tests."""
    return JobPosting(
        job_id=UUID("00000000-0000-0000-0001-000000000001"),
        source="manual",
        role_category="backend",
        role_level="mid",
        title_raw="Backend Developer Python",
        company="Tech Company",
        location="remote",
        required_skills=["python", "fastapi", "postgresql", "docker"],
        optional_skills=["kubernetes", "redis", "aws"],
        min_years_experience=3.0,
        preferred_years=5.0,
    )
