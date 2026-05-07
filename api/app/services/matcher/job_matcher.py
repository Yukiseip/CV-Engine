"""
api/app/services/matcher/job_matcher.py
=======================================
Job Matching Engine — Fase 4
Calcula el match semántico entre un CV y el dataset de ofertas laborales en Qdrant.
"""

import re
from uuid import UUID

from qdrant_client import AsyncQdrantClient
from sentence_transformers import SentenceTransformer

from app.core.config import settings
from app.core.logging import get_logger
from app.models.cv_schemas import MarketMatch, MarketMatchRole, ParsedCV

log = get_logger(__name__)


class JobMatcherService:
    """
    Servicio de emparejamiento entre CV y mercado laboral.
    Usa Qdrant para búsqueda vectorial y SentenceTransformers para embedding.
    """

    def __init__(self, embedding_model: SentenceTransformer):
        self.qdrant = AsyncQdrantClient(url=str(settings.qdrant_url))
        self.model = embedding_model

    def _normalize_skill(self, skill: str) -> str:
        return re.sub(r"[.\-_\s]+", " ", skill.lower().strip())

    async def match(self, parsed_cv: ParsedCV, limit: int = 5) -> MarketMatch:
        """
        Calcula el MarketMatch: Top roles similares y skill gaps.
        """
        log.info("job_matcher_start", cv_id=str(parsed_cv.cv_id))

        # 1. Construir texto del CV para embedding
        skills_text = ", ".join(parsed_cv.sections.skills.normalized)
        exp_text = " ".join([e.description for e in parsed_cv.sections.experience if e.description])
        summary = parsed_cv.sections.summary or ""

        cv_text = f"{summary} {exp_text} {skills_text}".strip()
        if not cv_text:
            log.warning("empty_cv_text_for_embedding", cv_id=str(parsed_cv.cv_id))
            return MarketMatch()

        # 2. Generar embedding (síncrono pero rápido en CPU para 1 doc)
        vector = self.model.encode(cv_text).tolist()

        # 3. Búsqueda en Qdrant
        try:
            response = await self.qdrant.query_points(
                collection_name=settings.qdrant_collection,
                query=vector,
                limit=limit,
                with_payload=True
            )
            results = response.points
        except Exception as e:
            log.error("qdrant_search_failed", error=str(e), cv_id=str(parsed_cv.cv_id))
            return MarketMatch()

        # 4. Construir top roles
        top_roles = []
        for r in results:
            payload = r.payload or {}
            # Score en Qdrant (similaridad coseno) suele estar entre 0 y 1.
            # Convertimos a porcentaje.
            match_percent = min(max(r.score * 100, 0.0), 100.0)
            
            top_roles.append(MarketMatchRole(
                role_category=payload.get("role_category", "unknown"),
                role_level=payload.get("role_level", "unknown"),
                match_percent=round(match_percent, 1),
                job_id=UUID(payload["job_id"]) if "job_id" in payload else None,
                job_title=payload.get("title")
            ))

        # 5. Skill Gaps basado en el rol con mayor match (si existe)
        skill_gaps = []
        fulfilled_skills = []
        overskilled_in = []
        
        if results:
            best_match_payload = results[0].payload or {}
            required = best_match_payload.get("required_skills", [])
            optional = best_match_payload.get("optional_skills", [])
            
            cv_skills = {self._normalize_skill(s) for s in parsed_cv.sections.skills.normalized}
            
            # Gaps vs Fulfilled
            for req in required:
                if self._normalize_skill(req) not in cv_skills:
                    skill_gaps.append(req)
                else:
                    fulfilled_skills.append(req)
                    
            # Overskilled: skills en CV que no son requeridos ni opcionales
            req_opt_norm = {self._normalize_skill(s) for s in required + optional}
            overskilled_in = [
                s for s in parsed_cv.sections.skills.normalized 
                if self._normalize_skill(s) not in req_opt_norm
            ][:5]

        log.info(
            "job_matcher_complete", 
            cv_id=str(parsed_cv.cv_id), 
            matches=len(top_roles),
            top_gap=skill_gaps[0] if skill_gaps else None
        )

        return MarketMatch(
            top_matching_roles=top_roles,
            fulfilled_skills=fulfilled_skills[:8],
            skill_gaps=skill_gaps[:5],
            overskilled_in=overskilled_in
        )
