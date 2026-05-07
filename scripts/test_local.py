"""
scripts/test_local.py
======================
Script de verificación local — ejecutar fuera de Docker para
validar que el scorer funciona correctamente antes de rebuild.

Uso:
    cd api
    pip install -r requirements.txt
    python ../scripts/test_local.py
"""
import sys
sys.path.insert(0, ".")

from app.models.cv_schemas import (
    ContactInfo, CVSections, EducationEntry,
    ExperienceEntry, ParsedCV, SkillsSection
)
from app.services.scorer.ats_scorer import ATSScorerService
from app.services.scorer.readability import compute_readability

print("=" * 60)
print("CV Simulator — ATS Scorer Verification")
print("=" * 60)

# ── Test 1: Readability ──────────────────────────────────────────
print("\n[1] Readability Metrics")
good_text = "Desarrollé una API REST con FastAPI que redujo la latencia en 40%. Implementé caché con Redis mejorando el rendimiento en 3x."
bad_text  = "Soy una persona proactiva y apasionada por la tecnología con excelentes habilidades de comunicación."

good = compute_readability(good_text)
bad  = compute_readability(bad_text)
print(f"  Good text score: {good.readability_score}/100 (action verbs: {good.action_verb_density:.3f})")
print(f"  Bad  text score: {bad.readability_score}/100  (generic phrases: {bad.generic_phrase_count})")
assert good.readability_score > bad.readability_score, "Good text should score higher!"
print("  ✅ PASS")

# ── Test 2: Full ATS Score ────────────────────────────────────────
print("\n[2] ATS Scorer — Strong CV")
scorer = ATSScorerService()

exp = [
    ExperienceEntry(
        company="Kueski", role="Backend Engineer",
        start_date="2022-01", end_date="present",
        description="Reduje latencia en 40% implementando caché con Redis. Procesé 2M transacciones diarias.",
        technologies=["python", "fastapi", "redis", "postgresql"],
        has_metrics=True,
    ),
    ExperienceEntry(
        company="Clip", role="Software Developer",
        start_date="2020-06", end_date="2021-12",
        description="Desarrollé integraciones con pasarelas de pago procesando $500K mensuales.",
        technologies=["python", "django", "mysql"],
        has_metrics=True,
    ),
]

sections = CVSections(
    contact=ContactInfo(name="Juan Pérez", email="juan@test.com", phone="+52 55 1234 5678", location="Monterrey"),
    summary="Ingeniero backend con 4 años de experiencia en Python y FastAPI.",
    experience=exp,
    education=[EducationEntry(institution="ITESM", degree="Ingeniería en Sistemas")],
    skills=SkillsSection(
        raw=["Python", "FastAPI", "PostgreSQL", "Docker", "Redis", "AWS"],
        normalized=["python", "fastapi", "postgresql", "docker", "redis", "aws"],
    ),
    languages=["Español (Nativo)", "Inglés (B2)"],
)

cv = ParsedCV(
    raw_text="Juan Pérez\njuan@test.com\n+52 55 1234 5678",
    file_type="pdf",
    sections=sections,
    parsing_confidence=0.92,
)

assessment = scorer.score(
    parsed_cv=cv,
    job_required_skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
    job_optional_skills=["Redis", "Kubernetes", "AWS"],
    job_min_years=2.0,
    job_preferred_years=4.0,
)

b = assessment.ats_score.breakdown
print(f"  Keyword Match:    {b.keyword_match}/100")
print(f"  Experience Score: {b.experience_years}/100")
print(f"  Structure Score:  {b.structure_quality}/100")
print(f"  Readability:      {b.readability}/100")
print("  ─────────────────────────")
print(f"  TOTAL:            {assessment.ats_score.total}/100")
print(f"  Verdict:          {assessment.simulated_decision.verdict}")
print(f"  Confidence:       {assessment.simulated_decision.confidence}")
print(f"  Recommendations:  {len(assessment.recommendations)}")

assert assessment.ats_score.total >= 60, f"Strong CV should score ≥60, got {assessment.ats_score.total}"
assert assessment.simulated_decision.verdict in ("potential", "strong_candidate")
print("  ✅ PASS")

print("\n" + "=" * 60)
print("All checks passed! ✅")
print("=" * 60)
