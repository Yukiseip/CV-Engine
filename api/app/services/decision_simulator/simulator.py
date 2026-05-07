"""
api/app/services/decision_simulator/simulator.py
================================================
Fase 7: Simulación de Decisión
Mejora la explicación del reclutador simulado usando LLMs.
"""
from groq import AsyncGroq
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger
from app.models.cv_schemas import CVAssessment, SimulatedDecision

log = get_logger(__name__)

class DecisionSimulatorService:
    def __init__(self):
        self.groq_client = None
        if settings.groq_available:
            self.groq_client = AsyncGroq(
                api_key=settings.groq_api_key,
                max_retries=0, 
                timeout=settings.groq_timeout_seconds
            )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _generate_explanation_with_groq(self, assessment: CVAssessment) -> str:
        from app.core.redis_client import cache_get_json, cache_set_json, CacheKeys, TTL_ASSESSMENT
        import hashlib

        bd = assessment.ats_score.breakdown
        flags = "; ".join(assessment.quality_analysis.red_flags) or "Ninguno crítico"
        skill_gaps = ", ".join(assessment.market_match.skill_gaps[:4]) if assessment.market_match.skill_gaps else "Ninguno identificado"

        # Hash basado en sub-scores + flags para invalidar caché cuando cambien los datos
        state_str = f"{bd.keyword_match}_{bd.experience_years}_{bd.structure_quality}_{bd.readability}_{flags}"
        state_hash = int(hashlib.md5(state_str.encode()).hexdigest()[:8], 16)
        cache_key = CacheKeys.rewrite("decision", state_hash)

        cached_result = await cache_get_json(cache_key)
        if cached_result:
            return cached_result

        # Determinar cuál es el sub-score más débil para enfocar el consejo
        scores = {
            "Keywords/Habilidades técnicas": bd.keyword_match,
            "Experiencia y métricas de impacto": bd.experience_years,
            "Estructura del documento": bd.structure_quality,
            "Legibilidad y lenguaje": bd.readability,
        }
        weakest = min(scores, key=scores.get)
        weakest_score = scores[weakest]

        prompt = f"""Eres un reclutador técnico Senior evaluando un CV. Genera feedback directo y accionable en máximo 3-4 oraciones.

DATOS DEL CANDIDATO:
- Score ATS Total: {assessment.ats_score.total}/100 → Veredicto: "{assessment.simulated_decision.verdict}"
- Keywords técnicas detectadas: {bd.keyword_match}/100
- Experiencia e impacto: {bd.experience_years}/100
- Estructura del CV: {bd.structure_quality}/100
- Legibilidad y lenguaje: {bd.readability}/100
- Red Flags detectados: {flags}
- Skills gaps identificados: {skill_gaps}
- Dimensión más débil: "{weakest}" ({weakest_score}/100)

INSTRUCCIONES ESTRICTAS:
1. Menciona el score total y el veredicto de forma directa.
2. Explica en 1-2 oraciones QUÉ causó el puntaje (usando los sub-scores, no generalidades).
3. Da 1 recomendación concreta y específica basada en la dimensión más débil ("{weakest}").
4. Cierra con aliento y un próximo paso claro.

NO uses frases vacías como "tu CV es bueno", "tienes potencial", "sigue adelante". Sé preciso y técnico.
No saludes. No listes bullets. Responde en párrafo continuo."""

        response = await self.groq_client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=280,
        )
        result = response.choices[0].message.content.strip()

        await cache_set_json(cache_key, result, TTL_ASSESSMENT)
        return result


    async def simulate(self, assessment: CVAssessment) -> SimulatedDecision:
        """Toma la decisión base generada determinísticamente y mejora la explicación con LLM."""
        decision = assessment.simulated_decision

        if self.groq_client:
            try:
                new_explanation = await self._generate_explanation_with_groq(assessment)
                if new_explanation and len(new_explanation) >= 50:
                    # Copiamos la decisión para no mutar directamente si no es necesario o si pydantic v2 lo permite
                    return SimulatedDecision(
                        verdict=decision.verdict,
                        confidence=decision.confidence,
                        recruiter_explanation=new_explanation
                    )
            except Exception as e:
                log.error("groq_decision_simulation_failed", error=str(e))

        return decision
