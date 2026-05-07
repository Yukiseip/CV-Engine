"""
api/app/services/recommender/llm_recommender.py
===============================================
Fase 6: Motor de Recomendaciones (IA API - Groq)
Enriquece las recomendaciones base usando LLMs.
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
                max_retries=0, # Manejamos retries con tenacity
                timeout=settings.groq_timeout_seconds
            )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def _rewrite_bullet_with_groq(self, original_text: str, role: str, tech: str, issue: str) -> str:
        # Cache check
        from app.core.redis_client import cache_get_json, cache_set_json, CacheKeys, TTL_REWRITE_CACHE
        import hashlib
        text_hash = int(hashlib.md5(original_text.encode()).hexdigest()[:8], 16)
        cache_key = CacheKeys.rewrite(issue, text_hash)
        
        cached_result = await cache_get_json(cache_key)
        if cached_result:
            return cached_result

        prompt = f"""Mejora el siguiente bullet point de un CV de {role}.
Original: "{original_text}"
Tecnologías relevantes: {tech}
Problema detectado: {issue}

Instrucciones:
1. Usa un verbo de acción fuerte al inicio.
2. Incluye una métrica cuantificable usando marcadores de posición como [X]% o [Y] horas (NUNCA inventes números reales, deja el marcador para que el candidato lo llene con su realidad).
3. Menciona tecnologías específicas si aplica.
4. Máximo 25 palabras.
5. Mantén la verosimilitud profesional.

Responde SOLO con el texto mejorado, sin comillas ni explicaciones."""

        response = await self.groq_client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=100
        )
        result = response.choices[0].message.content.strip()
        
        # Save to cache
        await cache_set_json(cache_key, result, TTL_REWRITE_CACHE)
        
        return result

    async def enrich(self, base_recs: List[Recommendation], parsed_cv: ParsedCV) -> List[Recommendation]:
        """Toma las recomendaciones base generadas por el ATS Scorer y las mejora con Groq."""
        if not self.groq_client:
            log.info("recommender_groq_disabled", reason="No API key")
            return base_recs
            
        import asyncio
        async def enrich_rec(rec: Recommendation):
            if rec.category in ("metrics", "specificity") and rec.priority in ("critical", "high"):
                try:
                    role = "profesional de tecnología" 
                    tech = ", ".join(parsed_cv.sections.skills.normalized[:5])
                    issue = "Falta de métricas y cuantificación" if rec.category == "metrics" else "Lenguaje genérico"
                    
                    new_text = await self._rewrite_bullet_with_groq(
                        rec.original_text, role, tech, issue
                    )
                    
                    # Validar si el texto cumple las reglas de la clase Recommendation
                    words = len(new_text.split())
                    if 0 < words <= 35 and new_text != rec.original_text:
                        clean_new_text = new_text.replace('"', '')
                        return Recommendation(
                            category=rec.category,
                            priority=rec.priority,
                            original_text=rec.original_text,
                            proposed_text=clean_new_text,
                            rationale=f"Convierte este bullet:\n'{rec.original_text}'\nen:\n'{clean_new_text}'",
                            generated_by="groq"
                        )
                except Exception as e:
                    log.error("groq_rewrite_failed", error=str(e))
            return rec

        enriched_recs = await asyncio.gather(*(enrich_rec(r) for r in base_recs))
        return list(enriched_recs)
