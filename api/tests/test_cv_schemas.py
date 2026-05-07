"""
tests/test_cv_schemas.py
========================
Tests unitarios de los schemas Pydantic del dominio CV.
Verifica invariantes de negocio: pesos ATS, scores en rango, etc.
"""

import pytest
from pydantic import ValidationError

from app.models.cv_schemas import (
    ATSScore,
    ATSScoreBreakdown,
    ExperienceEntry,
    JobPosting,
    Recommendation,
)


# ─── ExperienceEntry ─────────────────────────────────────────────────────────

@pytest.mark.unit
class TestExperienceEntry:
    def test_technologies_deduplicated(self):
        """Los skills duplicados deben eliminarse."""
        entry = ExperienceEntry(
            company="Acme",
            role="Dev",
            start_date="2020-01",
            end_date="present",
            technologies=["Python", "python", "PYTHON", "django"],
        )
        assert entry.technologies == ["python", "django"]

    def test_technologies_normalized_to_lowercase(self):
        """Los skills deben normalizarse a minúsculas."""
        entry = ExperienceEntry(
            company="Acme",
            role="Dev",
            start_date="2020-01",
            end_date="present",
            technologies=["FastAPI", "PostgreSQL"],
        )
        assert "fastapi" in entry.technologies
        assert "postgresql" in entry.technologies

    def test_invalid_start_date_format(self):
        """Fechas con formato incorrecto deben fallar validación."""
        with pytest.raises(ValidationError) as exc_info:
            ExperienceEntry(
                company="Acme",
                role="Dev",
                start_date="2020/01",   # Formato incorrecto
                end_date="present",
            )
        assert "start_date" in str(exc_info.value)

    def test_end_date_present_is_valid(self):
        """'present' es un end_date válido."""
        entry = ExperienceEntry(
            company="Acme",
            role="Dev",
            start_date="2020-01",
            end_date="present",
        )
        assert entry.end_date == "present"


# ─── ATSScore ────────────────────────────────────────────────────────────────

@pytest.mark.unit
class TestATSScore:
    def _make_score(self, kw=75.0, exp=60.0, struct=85.0, read=52.0, total=None):
        """Helper: crea un ATSScore con el total calculado si no se especifica."""
        from app.core.config import settings
        expected_total = (
            kw    * settings.ats_keyword_weight
            + exp   * settings.ats_experience_weight
            + struct * settings.ats_structure_weight
            + read  * settings.ats_readability_weight
        )
        return ATSScore(
            total=total if total is not None else round(expected_total, 2),
            breakdown=ATSScoreBreakdown(
                keyword_match=kw,
                experience_years=exp,
                structure_quality=struct,
                readability=read,
            ),
            explanation="El CV cumple parcialmente con los requisitos del rol.",
        )

    def test_valid_ats_score(self):
        """Score válido con total correcto debe crearse sin errores."""
        score = self._make_score()
        assert 0 <= score.total <= 100

    def test_total_must_match_weighted_sum(self):
        """Un total incorrecto debe fallar la validación."""
        with pytest.raises(ValidationError) as exc_info:
            ATSScore(
                total=99.9,   # Total incorrecto
                breakdown=ATSScoreBreakdown(
                    keyword_match=75.0,
                    experience_years=60.0,
                    structure_quality=85.0,
                    readability=52.0,
                ),
                explanation="Explicación de prueba para este score.",
            )
        assert "no coincide" in str(exc_info.value)

    def test_subscores_must_be_0_to_100(self):
        """Sub-scores fuera de rango deben fallar."""
        with pytest.raises(ValidationError):
            ATSScoreBreakdown(
                keyword_match=150.0,   # > 100
                experience_years=60.0,
                structure_quality=85.0,
                readability=52.0,
            )

    def test_explanation_cannot_be_empty(self):
        """La explicación es obligatoria (min 10 caracteres)."""
        with pytest.raises(ValidationError):
            self._make_score().__class__(
                total=68.0,
                breakdown=ATSScoreBreakdown(
                    keyword_match=75.0,
                    experience_years=60.0,
                    structure_quality=85.0,
                    readability=52.0,
                ),
                explanation="Corto",  # < 10 chars
            )


# ─── Recommendation ──────────────────────────────────────────────────────────

@pytest.mark.unit
class TestRecommendation:
    def test_proposed_text_cannot_equal_original(self):
        """Una recomendación que no cambia nada debe fallar."""
        with pytest.raises(ValidationError) as exc_info:
            Recommendation(
                category="metrics",
                priority="high",
                original_text="Desarrollé software",
                proposed_text="Desarrollé software",   # Igual al original
                rationale="Justificación de prueba para esta recomendación.",
            )
        assert "igual a original_text" in str(exc_info.value)

    def test_proposed_text_max_words(self):
        """Textos propuestos de más de 35 palabras deben fallar."""
        long_text = " ".join(["palabra"] * 40)
        with pytest.raises(ValidationError) as exc_info:
            Recommendation(
                category="metrics",
                priority="high",
                original_text="Texto original de prueba",
                proposed_text=long_text,
                rationale="Justificación de prueba para esta recomendación.",
            )
        assert "35 palabras" in str(exc_info.value)

    def test_valid_recommendation(self):
        """Recomendación válida debe crearse correctamente."""
        rec = Recommendation(
            category="metrics",
            priority="critical",
            original_text="Fui responsable del desarrollo backend",
            proposed_text="Desarrollé APIs REST que procesaron 1M req/día, reduciendo latencia en 40%.",
            rationale="El texto original es genérico. Las métricas aumentan la probabilidad de pasar ATS en un 35%.",
        )
        assert rec.generated_by == "template"  # Default
        assert rec.priority == "critical"


# ─── JobPosting ──────────────────────────────────────────────────────────────

@pytest.mark.unit
class TestJobPosting:
    def test_preferred_years_must_be_gte_min_years(self):
        """preferred_years < min_years debe fallar."""
        with pytest.raises(ValidationError) as exc_info:
            JobPosting(
                source="manual",
                role_category="backend",
                role_level="mid",
                title_raw="Backend Developer",
                company="Acme",
                required_skills=["python"],
                min_years_experience=5.0,
                preferred_years=3.0,   # < min_years — inválido
            )
        assert "preferred_years" in str(exc_info.value)
