#!/usr/bin/env python3
"""
scripts/seed_skills.py
======================
Carga el diccionario maestro de skills en PostgreSQL.
Ejecutar después de las migraciones de Alembic.

Uso:
    docker compose exec api python scripts/seed_skills.py
    python scripts/seed_skills.py  (local con .env configurado)
"""

import asyncio
import json
import sys
from pathlib import Path

# Agregar el directorio api al path para importar app
sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

SKILLS_FILE = Path(__file__).parent.parent / "datasets" / "skill_dictionary" / "skills_seed.json"


async def seed_skills(database_url: str) -> None:
    """Carga skills del JSON seed en la base de datos."""
    print(f"📂 Leyendo skills desde: {SKILLS_FILE}")
    
    if not SKILLS_FILE.exists():
        print(f"❌ Error: No se encontró el archivo {SKILLS_FILE}")
        sys.exit(1)

    with open(SKILLS_FILE, encoding="utf-8") as f:
        skills = json.load(f)

    print(f"📊 Skills a cargar: {len(skills)}")

    engine = create_async_engine(database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as session:
        inserted = 0
        updated = 0
        
        for skill in skills:
            # Verificar si ya existe
            result = await session.execute(
                text("SELECT skill_id FROM skills WHERE skill_id = :skill_id"),
                {"skill_id": skill["skill_id"]}
            )
            existing = result.fetchone()
            
            if existing:
                # Actualizar
                await session.execute(
                    text("""
                        UPDATE skills SET
                            display_name = :display_name,
                            aliases = :aliases,
                            category = :category,
                            related_to = :related_to,
                            market_demand_score = :market_demand_score,
                            is_active = true
                        WHERE skill_id = :skill_id
                    """),
                    {
                        "skill_id": skill["skill_id"],
                        "display_name": skill["display_name"],
                        "aliases": json.dumps(skill.get("aliases", [])),
                        "category": skill["category"],
                        "related_to": json.dumps(skill.get("related_to", [])),
                        "market_demand_score": skill.get("market_demand_score", 50),
                    }
                )
                updated += 1
            else:
                # Insertar
                await session.execute(
                    text("""
                        INSERT INTO skills
                            (skill_id, display_name, aliases, category, related_to, market_demand_score, is_active)
                        VALUES
                            (:skill_id, :display_name, CAST(:aliases AS JSONB), :category, CAST(:related_to AS JSONB), :market_demand_score, true)
                    """),
                    {
                        "skill_id": skill["skill_id"],
                        "display_name": skill["display_name"],
                        "aliases": json.dumps(skill.get("aliases", [])),
                        "category": skill["category"],
                        "related_to": json.dumps(skill.get("related_to", [])),
                        "market_demand_score": skill.get("market_demand_score", 50),
                    }
                )
                inserted += 1

        await session.commit()

    await engine.dispose()

    print("✅ Skill Dictionary cargado:")
    print(f"   → {inserted} skills nuevos insertados")
    print(f"   → {updated} skills actualizados")
    print(f"   → {len(skills)} skills totales en diccionario")


def main():
    import os
    from dotenv import load_dotenv

    load_dotenv()
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://cvuser:cvpassword@localhost:5432/cv_simulator"
    )

    print("🚀 CV Simulator — Skill Dictionary Seeder")
    print(f"🔗 Conectando a: {database_url.split('@')[1] if '@' in database_url else database_url}")
    
    asyncio.run(seed_skills(database_url))


if __name__ == "__main__":
    main()
