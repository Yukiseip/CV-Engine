#!/usr/bin/env python3
"""
scripts/load_jobs.py
====================
Carga el dataset de ofertas laborales sintéticas en PostgreSQL.
También inicializa la colección de Qdrant con las dimensiones correctas.

Uso:
    docker compose exec api python scripts/load_jobs.py
    python scripts/load_jobs.py  (local con .env)
"""

import asyncio
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

JOBS_FILE = Path(__file__).parent.parent / "datasets" / "job_postings" / "synthetic_jobs_seed.json"


async def ensure_qdrant_collection(qdrant_url: str, collection_name: str, dimensions: int) -> None:
    """Crear colección en Qdrant si no existe."""
    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, VectorParams

    client = QdrantClient(url=qdrant_url)
    existing = [c.name for c in client.get_collections().collections]

    if collection_name not in existing:
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=dimensions, distance=Distance.COSINE),
        )
        print(f"✅ Colección Qdrant '{collection_name}' creada ({dimensions} dimensiones)")
    else:
        print(f"ℹ️  Colección Qdrant '{collection_name}' ya existe")


async def load_jobs(database_url: str, qdrant_url: str, collection_name: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

    print(f"📂 Leyendo ofertas desde: {JOBS_FILE}")
    if not JOBS_FILE.exists():
        print(f"❌ Error: No se encontró {JOBS_FILE}")
        sys.exit(1)

    with open(JOBS_FILE, encoding="utf-8") as f:
        jobs = json.load(f)

    print(f"📊 Ofertas a cargar: {len(jobs)}")

    engine = create_async_engine(database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    inserted = 0
    async with session_factory() as session:
        for job in jobs:
            job_id = str(uuid.uuid4())
            await session.execute(
                text("""
                    INSERT INTO job_postings (
                        job_id, source, role_category, role_level, title_raw, company, location,
                        required_skills, optional_skills, min_years_experience, preferred_years,
                        description_raw, is_active, qdrant_embedded, scraped_at, created_at
                    ) VALUES (
                        CAST(:job_id AS UUID), :source, :role_category, :role_level, :title_raw, :company, :location,
                        CAST(:required_skills AS JSONB), CAST(:optional_skills AS JSONB), :min_years_experience, :preferred_years,
                        :description_raw, true, false, NOW(), NOW()
                    )
                    ON CONFLICT DO NOTHING
                """),
                {
                    "job_id": job_id,
                    "source": job["source"],
                    "role_category": job["role_category"],
                    "role_level": job["role_level"],
                    "title_raw": job["title_raw"],
                    "company": job["company"],
                    "location": job.get("location", "remote"),
                    "required_skills": json.dumps(job.get("required_skills", [])),
                    "optional_skills": json.dumps(job.get("optional_skills", [])),
                    "min_years_experience": job.get("min_years_experience", 0),
                    "preferred_years": job.get("preferred_years", 0),
                    "description_raw": job.get("description_raw", ""),
                }
            )
            inserted += 1

        await session.commit()

    await engine.dispose()

    stats = {}
    for job in jobs:
        cat = job["role_category"]
        stats[cat] = stats.get(cat, 0) + 1

    print("\n✅ Dataset de Ofertas Cargado:")
    print(f"   → {inserted} ofertas insertadas en PostgreSQL")
    for cat, count in sorted(stats.items()):
        print(f"   → {cat}: {count} ofertas")
    print("\n⚠️  Ejecuta 'python scripts/embed_jobs.py' para generar embeddings en Qdrant")


def main():
    import os
    from dotenv import load_dotenv
    load_dotenv()

    database_url = os.getenv("DATABASE_URL", "postgresql+asyncpg://cvuser:cvpassword@localhost:5432/cv_simulator")
    qdrant_url   = os.getenv("QDRANT_URL", "http://localhost:6333")
    collection   = os.getenv("QDRANT_COLLECTION", "job_postings")
    dimensions   = int(os.getenv("EMBEDDING_DIMENSIONS", "384"))

    print("🚀 CV Simulator — Job Dataset Loader")
    asyncio.run(ensure_qdrant_collection(qdrant_url, collection, dimensions))
    asyncio.run(load_jobs(database_url, qdrant_url, collection))


if __name__ == "__main__":
    main()
