"""
api/app/services/decision_simulator/simulator.py
================================================
Fase 7: Simulación de Decisión
Genera el veredicto ejecutivo usando el TEXTO REAL del CV + scores.
"""
from groq import AsyncGroq
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger
from app.models.cv_schemas import CVAssessment, ParsedCV, SimulatedDecision

log = get_logger(__name__)


class DecisionSimulatorService:
    def __init__(self):
        self.groq_client = None
        if settings.groq_available:
            self.groq_client = AsyncGroq(
                api_key=settings.groq_api_key,
                max_retries=0,
                timeout=settings.groq_timeout_seconds,
            )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _generate_explanation_with_groq(
        self, assessment: CVAssessment, parsed_cv: ParsedCV | None = None
    ) -> str:
        from app.core.redis_client import cache_get_json, cache_set_json, CacheKeys, TTL_ASSESSMENT
        import hashlib

        bd = assessment.ats_score.breakdown
        flags = "; ".join(assessment.quality_analysis.red_flags) or "Ninguno crítico"
        skill_gaps = ", ".join(assessment.market_match.skill_gaps[:3]) if assessment.market_match.skill_gaps else "Ninguno identificado"
        top_role = assessment.market_match.top_matching_roles[0].job_title if assessment.market_match.top_matching_roles else "rol objetivo no determinado"
        positioning = assessment.quality_analysis.positioning or "Perfil generalista"

        state_str = f"{bd.keyword_match}_{bd.experience_years}_{bd.structure_quality}_{bd.readability}_{flags}"
        state_hash = int(hashlib.md5(state_str.encode()).hexdigest()[:8], 16)
        cache_key = CacheKeys.rewrite("decision_v2", state_hash)

        cached_result = await cache_get_json(cache_key)
        if cached_result:
            return cached_result

        scores = {
            "Keywords/Habilidades técnicas": bd.keyword_match,
            "Experiencia e impacto cuantificable": bd.experience_years,
            "Estructura del documento": bd.structure_quality,
            "Legibilidad y lenguaje": bd.readability,
        }
        weakest = min(scores, key=scores.get)
        weakest_score = scores[weakest]
        strongest = max(scores, key=scores.get)
        strongest_score = scores[strongest]

        # Extraer datos reales del CV para contexto específico
        cv_context = ""
        if parsed_cv:
            exp_entries = parsed_cv.sections.experience
            roles_and_companies = "; ".join(
                f"{e.role} @ {e.company} ({e.start_date}–{e.end_date})"
                for e in exp_entries[:3]
            )
            skills_sample = ", ".join(parsed_cv.sections.skills.normalized[:12])
            languages = ", ".join(parsed_cv.sections.languages[:3])
            cv_context = f"""
DATOS REALES DEL CV:
- Nombre: {parsed_cv.sections.contact.name or 'No detectado'}
- Experiencia detectada: {roles_and_companies or 'Sin entradas'}
- Skills principales: {skills_sample or 'Sin skills'}
- Idiomas: {languages or 'No especificados'}
- GitHub: {'✓ detectado' if parsed_cv.sections.contact.github else '✗ no listado'}
- Portfolio: {'✓ detectado' if parsed_cv.sections.contact.portfolio else '✗ no listado'}
- Sección Proyectos: {'✓ presente' if any('proyecto' in (e.role + e.company).lower() or 'project' in (e.role + e.company).lower() for e in exp_entries) else '✗ ausente'}
"""

        prompt = f"""Eres un reclutador técnico Senior con 10 años de experiencia evaluando perfiles de ingeniería de software. Tu tarea es generar un veredicto ejecutivo ESPECÍFICO, honesto y accionable basado en datos reales.

SCORES ATS:
- Total: {assessment.ats_score.total}/100 → Veredicto: {assessment.simulated_decision.verdict.upper()}
- {strongest} (más fuerte): {strongest_score}/100
- {weakest} (más débil): {weakest_score}/100
- Keywords: {bd.keyword_match}/100 | Experiencia/Impacto: {bd.experience_years}/100 | Estructura: {bd.structure_quality}/100 | Legibilidad: {bd.readability}/100
- Posicionamiento detectado: {positioning}
- Mejor match de mercado: {top_role}
- Red flags detectados: {flags}
- Gaps de habilidades: {skill_gaps}
{cv_context}

INSTRUCCIONES PARA EL VEREDICTO:
1. Oración 1: Menciona el score ({assessment.ats_score.total}/100), el veredicto, y el posicionamiento real del candidato (qué tipo de ingeniero es según el CV).
2. Oración 2: Explica LOS DOS factores más importantes que determinaron ese score. Usa los números reales. Menciona algo ESPECÍFICO del CV (un rol, una empresa, una tecnología mencionada).
3. Oración 3: Señala LA UNA cosa más crítica que debe mejorar, siendo concreto sobre QUÉ exactamente cambiar (no digas "mejora tu lenguaje", di qué línea o sección específica).
4. Oración 4: Indica el siguiente paso claro (ej: "está listo para entrevista técnica en roles de Data Engineering", "necesita 2-3 meses de proyectos documentados antes de aplicar a Senior").

REGLAS INQUEBRANTABLES:
- Responde SIEMPRE en español (el CV está en español).
- NUNCA uses frases vacías: "tienes potencial", "sigue así", "no te desanimes", "excelente perfil".
- NUNCA inventes datos que no estén en los inputs.
- Si el score es strong/elite y hay algo específico para mejorar, sé honesto sobre ello.
- Máximo 4 oraciones. Párrafo continuo, sin bullets, sin saludo."""

        response = await self.groq_client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.15,
            max_tokens=350,
        )
        result = response.choices[0].message.content.strip()

        await cache_set_json(cache_key, result, TTL_ASSESSMENT)
        return result

    async def simulate(
        self, assessment: CVAssessment, parsed_cv: ParsedCV | None = None
    ) -> SimulatedDecision:
        """Genera el veredicto ejecutivo enriquecido con el texto real del CV."""
        decision = assessment.simulated_decision

        if self.groq_client:
            try:
                new_explanation = await self._generate_explanation_with_groq(assessment, parsed_cv)
                if new_explanation and len(new_explanation) >= 50:
                    return SimulatedDecision(
                        verdict=decision.verdict,
                        confidence=decision.confidence,
                        recruiter_explanation=new_explanation,
                    )
            except Exception as e:
                log.error("groq_decision_simulation_failed", error=str(e))

        return decision
