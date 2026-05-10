"""
api/app/routers/assessment_router.py
=====================================
Assessment Router — Fase 3
Endpoint unificado: recibe CV + job_id, parsea, puntúa y devuelve CVAssessment.

POST /api/v1/assess          → Parse + ATS Score contra job posting
POST /api/v1/assess/quick    → Parse + ATS Score sin job (score genérico)
"""

from __future__ import annotations

import uuid
from typing import Annotated, Optional, Dict, Any

import magic
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status, Depends

from app.core.config import settings
from app.core.logging import get_logger
from app.core.rate_limiter import check_rate_limit
from app.core.security import sanitize_filename, validate_mime_type
from app.models.cv_schemas import AssessmentResponse, ParsedProfile
from app.services.parser import CVParser
from app.services.scorer import ATSScorerService

log = get_logger(__name__)
router = APIRouter(prefix="/assess", tags=["Assessment"])

# Singletons compartidos entre requests
_parser = CVParser(spacy_model="es_core_news_md")
_scorer = ATSScorerService()


@router.post(
    "",
    response_model=AssessmentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_rate_limit)],
    summary="Evaluar CV contra una oferta laboral",
    description=(
        "Recibe un CV (PDF/DOCX) y los datos de la oferta laboral. "
        "Ejecuta el pipeline completo: parseo → ATS scoring → análisis de calidad → recomendaciones. "
        "Devuelve un CVAssessment con score total, breakdown y veredicto del reclutador simulado."
    ),
)
async def assess_cv(
    request: Request,
    file: Annotated[UploadFile, File(description="CV en PDF o DOCX")],
    required_skills: Annotated[str, Form(description="Skills requeridos separados por comas")] = "",
    optional_skills: Annotated[str, Form(description="Skills opcionales separados por comas")] = "",
    min_years_experience: Annotated[float, Form(ge=0, le=30)] = 0.0,
    preferred_years: Annotated[float, Form(ge=0, le=30)] = 0.0,
    job_id: Annotated[Optional[str], Form(description="UUID del puesto (opcional)")] = None,
) -> AssessmentResponse:
    """Pipeline completo: CV + descripción del puesto → CVAssessment."""

    content  = await file.read()
    try:
        raw_name = file.filename or f"cv_{uuid.uuid4()}.pdf"
        filename = sanitize_filename(raw_name)
    except ValueError:
        filename = f"cv_{uuid.uuid4()}.pdf"

    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.max_cv_size_mb:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Archivo supera {settings.max_cv_size_mb} MB (recibido: {size_mb:.1f} MB)",
        )
    try:
        detected_mime = magic.from_buffer(content[:2048], mime=True)
    except Exception:
        detected_mime = "application/pdf"
    try:
        validate_mime_type(detected_mime)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(e))
    mime = detected_mime

    # Parse
    try:
        parsed = _parser.parse(content=content, mime_type=mime, filename=filename)
    except Exception as e:
        log.error("parse_error_in_assess", error=str(e))
        raise HTTPException(status_code=422, detail=f"Error al parsear el CV: {e}")

    # Preparar listas de skills
    req  = [s.strip() for s in required_skills.split(",") if s.strip()]
    opt  = [s.strip() for s in optional_skills.split(",") if s.strip()]
    pref = max(preferred_years, min_years_experience)  # invariante

    # Market Match (Phase 4)
    market_match = None
    if getattr(request.app.state, "embedding_model", None):
        from app.services.matcher.job_matcher import JobMatcherService
        matcher = JobMatcherService(embedding_model=request.app.state.embedding_model)
        market_match = await matcher.match(parsed_cv=parsed, limit=3)

    # Score (Phase 3 + 5)
    assessment = _scorer.score(
        parsed_cv=parsed,
        job_required_skills=req,
        job_optional_skills=opt,
        job_min_years=min_years_experience,
        job_preferred_years=pref,
        job_id=job_id,
        market_match=market_match,
    )

    # Phase 6: Recommendations
    from app.services.recommender.llm_recommender import RecommenderService
    recommender = RecommenderService()
    assessment.recommendations = await recommender.enrich(assessment.recommendations, parsed)

    # Phase 7: Decision Simulator
    from app.services.decision_simulator.simulator import DecisionSimulatorService
    decision_simulator = DecisionSimulatorService()
    assessment.simulated_decision = await decision_simulator.simulate(assessment, parsed)

    log.info(
        "assessment_complete",
        total=assessment.ats_score.total,
        verdict=assessment.simulated_decision.verdict,
    )
    return AssessmentResponse(
        assessment=assessment,
        parsed_profile=ParsedProfile.from_parsed_cv(parsed, assessment)
    )


@router.post(
    "/quick",
    response_model=AssessmentResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_rate_limit)],
    summary="Evaluación rápida sin oferta específica",
    description=(
        "Evalúa el CV con skills y años de experiencia genéricos. "
        "Útil para una primera revisión sin tener una oferta laboral específica."
    ),
)
async def assess_cv_quick(
    request: Request,
    file: Annotated[UploadFile, File(description="CV en PDF o DOCX")],
    role_category: Annotated[
        str, Form(description="Categoría de rol: backend, frontend, data_engineer, etc.")
    ] = "backend",
) -> AssessmentResponse:
    """Evaluación rápida con skills genéricos según la categoría de rol."""

    DEFAULT_SKILLS_BY_ROLE = {
        "backend":        ["Python", "SQL", "Docker", "REST API", "Git"],
        "frontend":       ["JavaScript", "React", "TypeScript", "CSS", "Git"],
        "data_engineer":  ["Python", "SQL", "Spark", "Airflow", "dbt"],
        "data_scientist": ["Python", "Machine Learning", "pandas", "SQL", "scikit-learn"],
        "devops":         ["Docker", "Kubernetes", "CI/CD", "Terraform", "Linux"],
        "mobile":         ["Swift", "Kotlin", "Git", "REST API", "Testing"],
    }

    content  = await file.read()
    try:
        raw_name = file.filename or "cv.pdf"
        filename = sanitize_filename(raw_name)
    except ValueError:
        filename = f"cv_{uuid.uuid4()}.pdf"

    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.max_cv_size_mb:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Archivo supera {settings.max_cv_size_mb} MB (recibido: {size_mb:.1f} MB)",
        )
    try:
        detected_mime = magic.from_buffer(content[:2048], mime=True)
    except Exception:
        detected_mime = "application/pdf"
    try:
        validate_mime_type(detected_mime)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(e))
    mime = detected_mime

    try:
        parsed = _parser.parse(content=content, mime_type=mime, filename=filename)
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e))

    role_skills = DEFAULT_SKILLS_BY_ROLE.get(role_category, DEFAULT_SKILLS_BY_ROLE["backend"])

    # Market Match (Phase 4)
    market_match = None
    if getattr(request.app.state, "embedding_model", None):
        from app.services.matcher.job_matcher import JobMatcherService
        matcher = JobMatcherService(embedding_model=request.app.state.embedding_model)
        market_match = await matcher.match(parsed_cv=parsed, limit=3)

    assessment = _scorer.score(
        parsed_cv=parsed,
        job_required_skills=role_skills,
        job_optional_skills=[],
        job_min_years=1.0,
        job_preferred_years=3.0,
        market_match=market_match,
        role_category=role_category,
    )

    # Phase 6: Recommendations
    from app.services.recommender.llm_recommender import RecommenderService
    recommender = RecommenderService()
    assessment.recommendations = await recommender.enrich(assessment.recommendations, parsed)

    # Phase 7: Decision Simulator
    from app.services.decision_simulator.simulator import DecisionSimulatorService
    decision_simulator = DecisionSimulatorService()
    assessment.simulated_decision = await decision_simulator.simulate(assessment, parsed)

    return AssessmentResponse(
        assessment=assessment,
        parsed_profile=ParsedProfile.from_parsed_cv(parsed, assessment)
    )


@router.post(
    "/multi-agent",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(check_rate_limit)],
    summary="Evaluación V2 (Arquitectura Multi-Agente)",
    description=(
        "Ejecuta el pipeline de agentes de la FASE 1-8. "
        "Recibe un PDF/DOCX, extrae el texto bruto, y delega a la orquesta de agentes "
        "(Parser -> ATS -> RAG -> Recruiter -> Critic) para su análisis."
    ),
)
async def assess_multi_agent(
    request: Request,
    file: Annotated[UploadFile, File(description="CV en PDF o DOCX")],
    job_description: Annotated[str, Form(description="Descripción de la vacante")] = "",
) -> Dict[str, Any]:
    """Endpoint expuesto para el Frontend que ejecuta la arquitectura Multi-Agente."""
    
    content = await file.read()
    try:
        raw_name = file.filename or f"cv_{uuid.uuid4()}.pdf"
        filename = sanitize_filename(raw_name)
    except ValueError:
        filename = f"cv_{uuid.uuid4()}.pdf"

    try:
        detected_mime = magic.from_buffer(content[:2048], mime=True)
    except Exception:
        detected_mime = "application/pdf"
        
    try:
        validate_mime_type(detected_mime)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(e))
        
    # Extracción de texto crudo usando el parser original (fase 2)
    try:
        parsed = _parser.parse(content=content, mime_type=detected_mime, filename=filename)
        raw_cv_text = parsed.raw_text
    except Exception as e:
        log.error("parse_error_in_multi_agent", error=str(e))
        raise HTTPException(status_code=422, detail=f"Error extrayendo texto: {e}")

    # ─── Ejecución del Pipeline Multi-Agente ─────────────────────────
    from app.services.inference.llm_client import LLMClient
    from app.core.rag.retriever import ContextRetriever
    from app.services.agents.parser_agent import ParserAgent
    from app.services.agents.ats_agent import ATSAgent
    from app.services.agents.rag_agent import RAGAgent
    from app.services.agents.recruiter_agent import RecruiterAgent
    from app.services.agents.critic_agent import CriticAgent
    from app.services.orchestrator.orchestrator import AssessmentOrchestrator

    llm_client = LLMClient()
    retriever = ContextRetriever()
    
    orchestrator = AssessmentOrchestrator(agents=[
        ParserAgent(llm_client),
        ATSAgent(llm_client),
        RAGAgent(llm_client, retriever),
        RecruiterAgent(llm_client),
        CriticAgent(llm_client)
    ])
    
    try:
        log.info("multi_agent_pipeline_start", filename=filename)
        result = await orchestrator.run(raw_cv_text, job_description)
        return result
    except Exception as e:
        log.error("multi_agent_pipeline_failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Fallo en pipeline de agentes: {str(e)}")

