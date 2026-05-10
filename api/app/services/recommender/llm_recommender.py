"""
api/app/services/recommender/llm_recommender.py
===============================================
Fase 6: Motor de Recomendaciones (IA API - Groq)
Enriquece las recomendaciones base con el TEXTO REAL del CV.
"""
from typing import List
from groq import AsyncGroq
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger
from app.models.cv_schemas import Recommendation, ParsedCV

log = get_logger(__name__)


class RecommenderService:
    def __init__(self):
        self.groq_client = None
        if settings.groq_available:
            self.groq_client = AsyncGroq(
                api_key=settings.groq_api_key,
                max_retries=0,
                timeout=settings.groq_timeout_seconds,
            )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _rewrite_bullet_with_groq(
        self,
        original_text: str,
        role: str,
        tech: str,
        issue: str,
        cv_context: str = "",
    ) -> str:
        from app.core.redis_client import cache_get_json, cache_set_json, CacheKeys, TTL_REWRITE_CACHE
        import hashlib

        text_hash = int(hashlib.md5(original_text.encode()).hexdigest()[:8], 16)
        cache_key = CacheKeys.rewrite(issue, text_hash)

        cached_result = await cache_get_json(cache_key)
        if cached_result:
            return cached_result

        prompt = f"""Eres un experto en redacción de CVs técnicos. Reescribe el siguiente bullet point para que sea más impactante y supere filtros ATS.

BULLET ORIGINAL (texto real del CV):
"{original_text}"

CONTEXTO DEL PERFIL:
- Rol del candidato: {role}
- Stack tecnológico real del candidato: {tech}
- Problema detectado: {issue}
{cv_context}

REGLAS ESTRICTAS:
1. Comienza con un verbo de acción fuerte conjugado en primera persona pasado (Implementé, Optimicé, Automaticé, Diseñé, Lideré, Construí, Migré).
2. Incluye UNA métrica cuantificable con marcador de posición que el candidato DEBE rellenar: [X]%, [N] registros, [Y]ms, [Z] horas. NUNCA inventes cifras reales.
3. Menciona al menos 1 tecnología concreta del stack del candidato ({tech.split(',')[0].strip() if tech else 'Python'}).
4. Máximo 25 palabras en total.
5. Conserva la esencia del logro original — no inventes nuevas responsabilidades.
6. Responde ÚNICAMENTE con el texto del bullet reescrito, sin comillas, sin explicaciones, sin guiones."""

        response = await self.groq_client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=80,
        )
        result = response.choices[0].message.content.strip().strip('"').strip("'")

        await cache_set_json(cache_key, result, TTL_REWRITE_CACHE)
        return result

    async def enrich(self, base_recs: List[Recommendation], parsed_cv: ParsedCV) -> List[Recommendation]:
        """Toma las recomendaciones base y las mejora con Groq usando el contexto real del CV."""
        if not self.groq_client:
            log.info("recommender_groq_disabled", reason="No API key")
            return base_recs

        # Construir contexto del CV para el modelo
        exp_entries = parsed_cv.sections.experience
        tech_stack = ", ".join(parsed_cv.sections.skills.normalized[:10])
        roles_history = "; ".join(f"{e.role} @ {e.company}" for e in exp_entries[:3])
        has_metrics_entries = [e for e in exp_entries if e.has_metrics]
        languages = ", ".join(parsed_cv.sections.languages[:3])

        cv_context = f"""
HISTORIAL PROFESIONAL REAL:
{roles_history}

IDIOMAS: {languages}
TIENE MÉTRICAS EN: {len(has_metrics_entries)} de {len(exp_entries)} roles"""

        # Detectar el rol principal del candidato
        positioning = "profesional de tecnología"
        if parsed_cv.sections.skills.normalized:
            from app.services.scorer.ats_scorer import _detect_positioning
            pos, _ = _detect_positioning(parsed_cv.sections.skills.normalized, exp_entries)
            if pos:
                positioning = pos

        import asyncio

        async def enrich_rec(rec: Recommendation):
            if rec.category in ("metrics", "specificity") and rec.priority in ("critical", "high"):
                try:
                    new_text = await self._rewrite_bullet_with_groq(
                        original_text=rec.original_text,
                        role=positioning,
                        tech=tech_stack,
                        issue=rec.rationale[:120],
                        cv_context=cv_context,
                    )

                    words = len(new_text.split())
                    if 0 < words <= 35 and new_text.strip() != rec.original_text.strip():
                        clean_new_text = new_text.replace('"', "")
                        return Recommendation(
                            category=rec.category,
                            priority=rec.priority,
                            original_text=rec.original_text,
                            proposed_text=clean_new_text,
                            rationale=rec.rationale,
                            generated_by="groq",
                        )
                except Exception as e:
                    log.error("groq_rewrite_failed", error=str(e))
            return rec

        enriched_recs = await asyncio.gather(*(enrich_rec(r) for r in base_recs))
        return list(enriched_recs)
