"""
core/database.py
================
Configuración de SQLAlchemy async + sesión de base de datos.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger(__name__)


# ─── Engine Async ─────────────────────────────────────────────────────────────

engine = create_async_engine(
    str(settings.database_url),
    echo=not settings.is_production,   # SQL logging solo en desarrollo
    pool_pre_ping=True,                # Verificar conexión antes de usar
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
)

# ─── Session Factory ──────────────────────────────────────────────────────────

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


# ─── Base declarativa para modelos ORM ───────────────────────────────────────

class Base(DeclarativeBase):
    """Base class para todos los modelos SQLAlchemy del proyecto."""
    pass


# ─── Dependency para FastAPI ──────────────────────────────────────────────────

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency de FastAPI para inyectar sesión de DB.
    
    Uso en router:
        async def my_endpoint(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# ─── Helpers de ciclo de vida ─────────────────────────────────────────────────

async def init_db() -> None:
    """
    Crear todas las tablas si no existen.
    SOLO usar en desarrollo/testing. En producción usar Alembic.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    log.info("database_initialized", tables=list(Base.metadata.tables.keys()))


async def close_db() -> None:
    """Cerrar el engine al apagar la aplicación."""
    await engine.dispose()
    log.info("database_connection_closed")
