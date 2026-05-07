"""
alembic/env.py
==============
Configuración del entorno de Alembic para migraciones async.
Usa el engine async de SQLAlchemy y carga DATABASE_URL desde env.
"""

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

# Importar todos los modelos ORM para que Alembic los detecte
from app.models.orm_models import (  # noqa: F401
    AssessmentORM,
    CVORM,
    JobPostingORM,
    SkillORM,
    SyntheticCVORM,
)
from app.core.database import Base

# Config de Alembic
config = context.config

# Logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Metadata de los modelos (para autogenerate)
target_metadata = Base.metadata

# DATABASE_URL desde env var (sobreescribe alembic.ini)
database_url = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://cvuser:cvpassword@postgres:5432/cv_simulator"
)


def run_migrations_offline() -> None:
    """Generar SQL sin conexión a DB."""
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Ejecutar migraciones con engine async."""
    engine = create_async_engine(database_url, echo=False)
    async with engine.connect() as conn:
        await conn.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
