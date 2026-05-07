"""
api/tests/test_ats_scorer.py
=============================
Tests unitarios del ATS Scorer Service.

Cubre:
- Keyword match (exact, jaccard, empty sets)
- Experience score (distintos niveles de años)
- Structure score desde ParsedCV
- Readability metrics
- Score total y pesos
- Veredictos y thresholds
- Recomendaciones generadas
- Invariante: total = suma ponderada del breakdown
"""

from __future__ import annotations


import pytest

from app.models.cv_schemas import (
    ContactInfo,
    CVSections,
    EducationEntry,
    ExperienceEntry,
    ParsedCV,
    SkillsSection,
)
from app.services.scorer.ats_scorer import (
    ATSScorerService,
    _experience_score,
    _jaccard_similarity,
    _keyword_match_score,
    _build_verdict,
    _normalize_skill,
)
from app.services.scorer.readability import compute_readability


# ──────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────

def _make_parsed_cv(
    skills: list[str] | None = None,
    experience_entries: int = 2,
    has_metrics: bool = True,
    has_email: bool = True,
    has_summary: bool = True,
    has_education: bool = True,
) -> ParsedCV:
    """Construye un ParsedCV sintético para tests."""
    skills = skills or ["Python", "FastAPI", "PostgreSQL", "Docker", "Redis"]

    exp = []
    for i in range(experience_entries):
        exp.append(
            ExperienceEntry(
                company=f"Company {i}",
                role="Backend Engineer",
                start_date=f"{2020 + i}-01",
                end_date="present" if i == experience_entries - 1 else f"{2021 + i}-12",
                description="Reduje latencia en 40% implementando caché con Redis." if has_metrics else "Trabajé en el equipo de backend.",
                technologies=["Python", "FastAPI", "Redis"],
                has_metrics=has_metrics,
            )
        )

    edu = []
    if has_education:
        edu.append(EducationEntry(institution="ITESM", degree="Ingeniería en Sistemas"))

    contact = ContactInfo(
        name="Juan Pérez",
        email="juan@test.com" if has_email else None,
        phone="+52 55 0000 0000",
        location="Monterrey",
    )

    sections = CVSections(
        contact=contact,
        summary="Ingeniero backend con 4 años de experiencia en Python." if has_summary else None,
        experience=exp,
        education=edu,
        skills=SkillsSection(
            raw=skills,
            normalized=[s.lower() for s in skills],
        ),
        languages=["Español (Nativo)", "Inglés (B2)"],
    )

    return ParsedCV(
        raw_text="Juan Pérez\njuan@test.com\n" + "\n".join(
            f"{e.role} at {e.company}\n{e.description}" for e in exp
        ),
        file_type="pdf",
        sections=sections,
        parsing_confidence=0.9,
    )


@pytest.fixture
def scorer() -> ATSScorerService:
    return ATSScorerService()


@pytest.fixture
def strong_cv() -> ParsedCV:
    return _make_parsed_cv(
        skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Redis", "Kubernetes", "AWS"],
        experience_entries=3,
        has_metrics=True,
        has_email=True,
        has_summary=True,
    )


@pytest.fixture
def weak_cv() -> ParsedCV:
    return _make_parsed_cv(
        skills=["Excel", "Word"],
        experience_entries=0,
        has_metrics=False,
        has_email=False,
        has_summary=False,
        has_education=False,
    )


# ──────────────────────────────────────────────────────────────────
# Tests de helpers internos
# ──────────────────────────────────────────────────────────────────

class TestNormalizeSkill:
    def test_lowercase(self):
        assert _normalize_skill("Python") == "python"

    def test_removes_dots(self):
        assert _normalize_skill("Node.js") == "node js"

    def test_strips_whitespace(self):
        assert _normalize_skill("  Docker ") == "docker"


class TestJaccardSimilarity:
    def test_identical_sets(self):
        s = {"a", "b", "c"}
        assert _jaccard_similarity(s, s) == 1.0

    def test_no_overlap(self):
        assert _jaccard_similarity({"a", "b"}, {"c", "d"}) == 0.0

    def test_partial_overlap(self):
        result = _jaccard_similarity({"a", "b", "c"}, {"b", "c", "d"})
        assert 0 < result < 1

    def test_empty_set_returns_zero(self):
        assert _jaccard_similarity(set(), {"a"}) == 0.0


class TestKeywordMatchScore:
    def test_perfect_match(self):
        score = _keyword_match_score(
            cv_skills=["Python", "FastAPI", "Docker"],
            required=["Python", "FastAPI", "Docker"],
            optional=[],
        )
        assert score >= 90.0

    def test_no_match(self):
        score = _keyword_match_score(
            cv_skills=["Excel", "Word"],
            required=["Python", "Kubernetes", "Terraform"],
            optional=[],
        )
        assert score < 15.0

    def test_empty_required_returns_50(self):
        score = _keyword_match_score(
            cv_skills=["Python"],
            required=[],
            optional=[],
        )
        assert score == 50.0

    def test_case_insensitive_match(self):
        score = _keyword_match_score(
            cv_skills=["python", "docker"],
            required=["Python", "Docker"],
            optional=[],
        )
        assert score >= 80.0

    def test_optional_bonus(self):
        score_with_opt = _keyword_match_score(
            cv_skills=["Python", "Redis"],
            required=["Python"],
            optional=["Redis", "Docker"],
        )
        score_without_opt = _keyword_match_score(
            cv_skills=["Python"],
            required=["Python"],
            optional=["Redis", "Docker"],
        )
        assert score_with_opt > score_without_opt


class TestExperienceScore:
    def test_senior_profile_scores_high(self):
        score = _experience_score(
            cv_experience_entries=4,
            cv_has_metrics=True,
            job_min_years=3.0,
            job_preferred_years=5.0,
        )
        assert score >= 80.0

    def test_junior_below_minimum_scores_low(self):
        score = _experience_score(
            cv_experience_entries=0,
            cv_has_metrics=False,
            job_min_years=3.0,
            job_preferred_years=5.0,
        )
        assert score < 30.0

    def test_metrics_give_bonus(self):
        with_metrics    = _experience_score(2, True, 2.0, 4.0)
        without_metrics = _experience_score(2, False, 2.0, 4.0)
        assert with_metrics > without_metrics

    def test_score_never_exceeds_100(self):
        score = _experience_score(10, True, 1.0, 2.0)
        assert score <= 100.0

    def test_score_never_below_0(self):
        score = _experience_score(0, False, 10.0, 15.0)
        assert score >= 0.0


class TestBuildVerdict:
    def test_high_score_is_strong_candidate(self):
        verdict, conf = _build_verdict(80.0)
        assert verdict == "strong_candidate"
        assert conf > 0.6

    def test_mid_score_is_potential(self):
        verdict, conf = _build_verdict(57.0)
        assert verdict == "potential"

    def test_low_score_is_rejected(self):
        verdict, conf = _build_verdict(25.0)
        assert verdict == "rejected"
        assert conf > 0.5

    def test_boundary_rejected(self):
        # Exactamente en el threshold: ≥40 es potential
        verdict, _ = _build_verdict(40.0)
        assert verdict == "potential"

    def test_boundary_strong(self):
        verdict, _ = _build_verdict(75.0)
        assert verdict == "strong_candidate"


# ──────────────────────────────────────────────────────────────────
# Tests de Readability
# ──────────────────────────────────────────────────────────────────

class TestReadability:
    def test_empty_text_returns_zero(self):
        metrics = compute_readability("")
        assert metrics.readability_score == 0.0

    def test_action_verbs_increase_score(self):
        good = compute_readability("Desarrollé una API que redujo latencia en 40%.")
        bad  = compute_readability("Fui responsable de varias tareas en el equipo.")
        assert good.readability_score >= bad.readability_score

    def test_generic_phrases_penalize(self):
        with_generic = compute_readability("Soy una persona proactiva con trabajo en equipo.")
        without      = compute_readability("Implementé sistema de caché reduciendo latencia 3x.")
        assert without.readability_score > with_generic.readability_score

    def test_score_in_valid_range(self):
        texts = [
            "Desarrollé APIs REST con FastAPI.",
            "Apasionado por la tecnología y orientado a resultados.",
            "",
            "Fui responsable de múltiples proyectos en diferentes áreas de la empresa.",
        ]
        for text in texts:
            score = compute_readability(text).readability_score
            assert 0.0 <= score <= 100.0


# ──────────────────────────────────────────────────────────────────
# Tests de integración del scorer completo
# ──────────────────────────────────────────────────────────────────

class TestATSScorerIntegration:
    JOB_SKILLS = ["Python", "FastAPI", "PostgreSQL", "Docker"]

    def test_strong_cv_scores_above_threshold(self, scorer, strong_cv):
        assessment = scorer.score(
            parsed_cv=strong_cv,
            job_required_skills=self.JOB_SKILLS,
            job_optional_skills=["Redis", "Kubernetes"],
            job_min_years=2.0,
            job_preferred_years=4.0,
        )
        assert assessment.ats_score.total >= 60.0
        assert assessment.simulated_decision.verdict in ("potential", "strong_candidate")

    def test_weak_cv_scores_low(self, scorer, weak_cv):
        assessment = scorer.score(
            parsed_cv=weak_cv,
            job_required_skills=self.JOB_SKILLS,
            job_optional_skills=[],
            job_min_years=2.0,
            job_preferred_years=4.0,
        )
        assert assessment.ats_score.total < 50.0

    def test_total_matches_weighted_breakdown(self, scorer, strong_cv):
        """Invariante: total debe coincidir con la suma ponderada."""
        from app.core.config import settings

        assessment = scorer.score(
            parsed_cv=strong_cv,
            job_required_skills=self.JOB_SKILLS,
            job_optional_skills=[],
            job_min_years=2.0,
            job_preferred_years=4.0,
        )
        b = assessment.ats_score.breakdown
        expected = (
            b.keyword_match    * settings.ats_keyword_weight
            + b.experience_years  * settings.ats_experience_weight
            + b.structure_quality * settings.ats_structure_weight
            + b.readability       * settings.ats_readability_weight
        )
        assert abs(assessment.ats_score.total - expected) <= 0.2

    def test_recommendations_generated(self, scorer, weak_cv):
        assessment = scorer.score(
            parsed_cv=weak_cv,
            job_required_skills=self.JOB_SKILLS,
            job_optional_skills=[],
            job_min_years=1.0,
            job_preferred_years=2.0,
        )
        assert len(assessment.recommendations) > 0
        # Cada recomendación debe tener texto diferente
        for rec in assessment.recommendations:
            assert rec.original_text != rec.proposed_text

    def test_assessment_has_required_fields(self, scorer, strong_cv):
        assessment = scorer.score(
            parsed_cv=strong_cv,
            job_required_skills=self.JOB_SKILLS,
            job_optional_skills=[],
            job_min_years=1.0,
            job_preferred_years=3.0,
        )
        assert assessment.assessment_id is not None
        assert assessment.cv_id == strong_cv.cv_id
        assert len(assessment.simulated_decision.recruiter_explanation) >= 50

    def test_score_always_in_valid_range(self, scorer):
        """Property-based: cualquier CV debe producir score 0–100."""
        for entries in [0, 1, 3, 6]:
            for metrics in [True, False]:
                cv = _make_parsed_cv(experience_entries=entries, has_metrics=metrics)
                result = scorer.score(
                    parsed_cv=cv,
                    job_required_skills=self.JOB_SKILLS,
                    job_optional_skills=[],
                    job_min_years=2.0,
                    job_preferred_years=4.0,
                )
                assert 0.0 <= result.ats_score.total <= 100.0
