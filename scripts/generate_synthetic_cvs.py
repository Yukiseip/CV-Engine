#!/usr/bin/env python3
"""
scripts/generate_synthetic_cvs.py
==================================
Genera CVs sintéticos usando Groq API para crear el dataset de entrenamiento.
Produce CVs en 5 categorías de calidad para validar el ATS Scorer.

Uso:
    docker compose exec api python scripts/generate_synthetic_cvs.py
    python scripts/generate_synthetic_cvs.py --role backend --level mid --count 10
    python scripts/generate_synthetic_cvs.py --all   # genera combinaciones completas
"""

import argparse
import asyncio
import json
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

ROLES    = ["backend", "frontend", "data_engineer", "data_scientist", "devops", "mobile"]
LEVELS   = ["junior", "mid", "senior"]
QUALITIES = ["high", "medium", "low", "generic_ai", "buggy"]

# Rangos esperados de ATS score por quality_label
EXPECTED_SCORE_RANGES = {
    "high":       (70, 95),
    "medium":     (45, 70),
    "low":        (25, 50),
    "generic_ai": (30, 55),
    "buggy":      (10, 35),
}

# Issues intencionales para CVs buggy
INTENTIONAL_ISSUES_BY_QUALITY = {
    "buggy": [
        {"type": "no_metrics", "severity": "high", "location": "experience[*].description"},
        {"type": "buzzword_stuffing", "severity": "medium", "location": "summary"},
        {"type": "vague_language", "severity": "medium", "location": "experience[*].description"},
        {"type": "no_contact_email", "severity": "high", "location": "contact"},
    ],
    "generic_ai": [
        {"type": "generic_phrases", "severity": "medium", "location": "summary"},
        {"type": "no_metrics", "severity": "medium", "location": "experience[*].description"},
    ],
    "low": [
        {"type": "no_metrics", "severity": "medium", "location": "experience[*].description"},
        {"type": "few_skills", "severity": "medium", "location": "skills"},
    ],
    "medium": [],
    "high": [],
}

PROMPT_TEMPLATE = """Eres un generador de CVs profesionales para desarrolladores de software latinoamericanos.

Genera un CV realista en formato JSON para un profesional de {role} con nivel {level}.
Calidad del CV: {quality}

Guías según calidad:
- high: Métricas cuantificables (%, $, tiempos), tecnologías específicas, logros medibles, impacto claro.
- medium: Buen formato, algunas métricas, lenguaje semi-específico, experiencia relevante.
- low: Sin métricas, lenguaje vago, skills básicos, experiencia poco relevante.
- generic_ai: Lenguaje genérico de IA ("apasionado por", "trabajo en equipo", "proactivo"), sin números.
- buggy: Incluye INTENCIONALMENTE: frases como "fui responsable de varios proyectos", "trabajé en diferentes áreas", sin ninguna métrica, sin email de contacto, buzzwords excesivos.

Responde ÚNICAMENTE con JSON válido, sin markdown, sin comentarios.

Esquema requerido:
{{
  "contact": {{"name": "string", "email": "string o null si buggy", "phone": "string", "location": "Ciudad MX"}},
  "summary": "string (2-3 oraciones)",
  "experience": [
    {{
      "company": "string (empresa mexicana o LATAM real)",
      "role": "string",
      "start_date": "YYYY-MM",
      "end_date": "YYYY-MM o present",
      "description": "string (2-4 oraciones con o sin métricas según calidad)",
      "technologies": ["lista", "de", "tecnologías"],
      "has_metrics": true_o_false
    }}
  ],
  "education": [{{"institution": "string", "degree": "string", "field_of_study": "string", "end_date": "YYYY-MM"}}],
  "skills": {{"raw": ["lista cruda"], "normalized": ["lista normalizada en minúsculas"]}},
  "languages": ["Español (nativo)", "Inglés (B1/B2)"],
  "certifications": []
}}

Experiencia esperada para nivel:
- junior: 0-2 años, 1 empresa máximo
- mid: 2-5 años, 2-3 empresas
- senior: 5-9 años, 3-4 empresas

Tecnologías esperadas para {role}:
- backend: Python/FastAPI/Django, PostgreSQL, Docker, Redis, REST API
- frontend: React/Vue/Angular, TypeScript, JavaScript, CSS
- data_engineer: Python, Spark, Airflow, SQL, dbt, Kafka
- data_scientist: Python, scikit-learn/PyTorch, pandas, SQL, ML
- devops: Docker, Kubernetes, Terraform, CI/CD, Linux, AWS/GCP
- mobile: Swift/Kotlin o React Native/Flutter, REST API, Git"""


async def generate_cv_with_groq(
    role: str, level: str, quality: str, groq_api_key: str, groq_model: str
) -> dict:
    """Genera un CV sintético usando Groq API."""
    from groq import Groq

    client = Groq(api_key=groq_api_key)
    prompt = PROMPT_TEMPLATE.format(role=role, level=level, quality=quality)

    response = client.chat.completions.create(
        model=groq_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.8,
        max_tokens=2000,
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content
    return json.loads(content)


async def save_cv_to_db(cv_content: dict, role: str, level: str, quality: str, database_url: str) -> str:
    """Guarda el CV sintético en PostgreSQL."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

    engine = create_async_engine(database_url, echo=False)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    cv_id = str(uuid.uuid4())
    score_range = EXPECTED_SCORE_RANGES[quality]
    issues = INTENTIONAL_ISSUES_BY_QUALITY.get(quality, [])

    async with session_factory() as session:
        await session.execute(
            text("""
                INSERT INTO synthetic_cvs (
                    cv_id, generation_method, target_role, target_level, quality_label,
                    content_json, intentional_issues, expected_ats_min, expected_ats_max,
                    validation_status, created_at
                ) VALUES (
                    :cv_id::uuid, 'groq_llm', :role, :level, :quality,
                    :content::jsonb, :issues::jsonb, :ats_min, :ats_max,
                    'pending', NOW()
                )
            """),
            {
                "cv_id": cv_id,
                "role": role,
                "level": level,
                "quality": quality,
                "content": json.dumps(cv_content),
                "issues": json.dumps(issues),
                "ats_min": score_range[0],
                "ats_max": score_range[1],
            }
        )
        await session.commit()

    await engine.dispose()
    return cv_id


async def generate_batch(
    role: str, level: str, quality: str, count: int,
    groq_api_key: str, groq_model: str, database_url: str
) -> int:
    """Genera un batch de CVs para una combinación rol/nivel/calidad."""
    generated = 0
    for i in range(count):
        try:
            cv_content = await generate_cv_with_groq(role, level, quality, groq_api_key, groq_model)
            cv_id = await save_cv_to_db(cv_content, role, level, quality, database_url)
            generated += 1
            name = cv_content.get("contact", {}).get("name", "Sin nombre")
            print(f"   [{generated}/{count}] ✅ {name} ({quality}) → {cv_id[:8]}...")
        except Exception as e:
            print(f"   [{i+1}/{count}] ❌ Error: {e}")

    return generated


async def run_generation(
    roles: list, levels: list, qualities: list, count_per_combo: int,
    groq_api_key: str, groq_model: str, database_url: str
) -> None:
    total_generated = 0
    combos = [(r, lvl, q) for r in roles for lvl in levels for q in qualities]
    total = len(combos) * count_per_combo

    print("\n📊 Plan de generación:")
    print(f"   Roles: {roles}")
    print(f"   Niveles: {levels}")
    print(f"   Calidades: {qualities}")
    print(f"   CVs por combinación: {count_per_combo}")
    print(f"   Total a generar: {total} CVs\n")

    for role, level, quality in combos:
        print(f"🔄 Generando: {role}/{level}/{quality} ({count_per_combo} CVs)...")
        generated = await generate_batch(
            role, level, quality, count_per_combo,
            groq_api_key, groq_model, database_url
        )
        total_generated += generated

    print(f"\n🎉 Generación completada: {total_generated}/{total} CVs sintéticos guardados")
    print("⚠️  Ejecuta validación manual del 20% antes de usar en entrenamiento")


def main():
    parser = argparse.ArgumentParser(description="Generar CVs sintéticos con Groq")
    parser.add_argument("--role",    choices=ROLES,    default=None, help="Rol específico")
    parser.add_argument("--level",   choices=LEVELS,   default=None, help="Nivel específico")
    parser.add_argument("--quality", choices=QUALITIES, default=None, help="Calidad específica")
    parser.add_argument("--count",   type=int, default=2, help="CVs por combinación (default: 2)")
    parser.add_argument("--all",     action="store_true", help="Generar todas las combinaciones")
    args = parser.parse_args()

    from dotenv import load_dotenv
    load_dotenv()

    groq_api_key = os.getenv("GROQ_API_KEY", "")
    groq_model   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    database_url = os.getenv("DATABASE_URL", "postgresql+asyncpg://cvuser:cvpassword@localhost:5432/cv_simulator")

    if not groq_api_key:
        print("❌ Error: GROQ_API_KEY no configurada en .env")
        sys.exit(1)

    roles    = ROLES    if args.all or not args.role    else [args.role]
    levels   = LEVELS   if args.all or not args.level   else [args.level]
    qualities = QUALITIES if args.all or not args.quality else [args.quality]

    print("🤖 CV Simulator — Synthetic CV Generator")
    print(f"   Modelo Groq: {groq_model}")
    asyncio.run(run_generation(roles, levels, qualities, args.count, groq_api_key, groq_model, database_url))


if __name__ == "__main__":
    main()
