#!/usr/bin/env python3
"""
scripts/embed_jobs.py
=====================
Genera embeddings para todas las ofertas laborales en PostgreSQL
y los indexa en Qdrant para búsqueda semántica.

Uso:
    docker compose exec api python scripts/embed_jobs.py
    python scripts/embed_jobs.py --batch-size 50
"""

import asyncio
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "api"))


async def embed_jobs(database_url: str, qdrant_url: str, collection: str,
                     model_name: str, batch_size: int) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from sentence_transformers import SentenceTransformer
    from qdrant_client import QdrantClient
    from qdrant_client.models import PointStruct

    print(f"⏳ Cargando modelo de embeddings: {model_name}")
    model = SentenceTransformer(model_name)
    print(f"✅ Modelo cargado ({model.get_sentence_embedding_dimension()} dimensiones)")

    qdrant_client = QdrantClient(url=qdrant_url)
    engine = create_async_engine(database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    # Obtener ofertas sin embedding
    async with session_factory() as session:
        result = await session.execute(
            text("""
                SELECT job_id, title_raw, company, role_category, role_level,
                       required_skills, optional_skills, description_raw, is_active
                FROM job_postings
                WHERE qdrant_embedded = false AND is_active = true
                ORDER BY created_at
            """)
        )
        jobs = result.fetchall()

    if not jobs:
        print("ℹ️  Todas las ofertas ya tienen embedding en Qdrant.")
        await engine.dispose()
        return

    print(f"📊 Ofertas sin embedding: {len(jobs)}")

    total_embedded = 0
    for i in range(0, len(jobs), batch_size):
        batch = jobs[i:i + batch_size]
        print(f"⚡ Procesando batch {i // batch_size + 1} ({len(batch)} ofertas)...")

        # Construir textos para embedding
        texts = []
        for job in batch:
            required = ", ".join(job.required_skills) if job.required_skills else ""
            optional = ", ".join(job.optional_skills) if job.optional_skills else ""
            desc = job.description_raw or ""
            text_for_embed = (
                f"{job.title_raw} at {job.company}. "
                f"Role: {job.role_category} {job.role_level}. "
                f"Required: {required}. Optional: {optional}. "
                f"{desc[:300]}"
            )
            texts.append(text_for_embed)

        # Generar embeddings en batch
        vectors = model.encode(texts, batch_size=batch_size, show_progress_bar=False).tolist()

        # Indexar en Qdrant
        points = [
            PointStruct(
                id=str(job.job_id),
                vector=vector,
                payload={
                    "job_id": str(job.job_id),
                    "title": job.title_raw,
                    "company": job.company,
                    "role_category": job.role_category,
                    "role_level": job.role_level,
                    "required_skills": job.required_skills or [],
                    "optional_skills": job.optional_skills or [],
                    "is_active": job.is_active,
                }
            )
            for job, vector in zip(batch, vectors)
        ]
        qdrant_client.upsert(collection_name=collection, points=points)

        # Marcar como embebidos en PostgreSQL
        job_ids = [str(job.job_id) for job in batch]
        async with session_factory() as session:
            await session.execute(
                text(f"""
                    UPDATE job_postings
                    SET qdrant_embedded = true
                    WHERE job_id = ANY(ARRAY[{', '.join(f"'{jid}'::uuid" for jid in job_ids)}])
                """)
            )
            await session.commit()

        total_embedded += len(batch)
        print(f"   ✅ {total_embedded}/{len(jobs)} embeddings generados e indexados")

    await engine.dispose()
    print(f"\n🎉 Completado: {total_embedded} embeddings en Qdrant (colección: '{collection}')")


def main():
    parser = argparse.ArgumentParser(description="Generar embeddings de ofertas laborales")
    parser.add_argument("--batch-size", type=int, default=32, help="Tamaño de batch (default: 32)")
    args = parser.parse_args()

    import os
    from dotenv import load_dotenv
    load_dotenv()

    database_url = os.getenv("DATABASE_URL", "postgresql+asyncpg://cvuser:cvpassword@localhost:5432/cv_simulator")
    qdrant_url   = os.getenv("QDRANT_URL", "http://localhost:6333")
    collection   = os.getenv("QDRANT_COLLECTION", "job_postings")
    model_name   = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

    print("🚀 CV Simulator — Job Embedder")
    print(f"   Modelo: {model_name}")
    print(f"   Qdrant: {qdrant_url} / {collection}")
    asyncio.run(embed_jobs(database_url, qdrant_url, collection, model_name, args.batch_size))


if __name__ == "__main__":
    main()
