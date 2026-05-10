"""
api/app/services/scorer/ats_scorer.py
=======================================
ATS Scorer Service — Fase 3
Implementa el algoritmo de scoring determinístico definido en CV_SIMULATOR.md.

Fórmula (pesos configurables vía settings):
    total = keyword_match  * 0.35
          + experience     * 0.25
          + structure      * 0.20
          + readability    * 0.20

Cada sub-score está en [0, 100].
El total está en [0, 100] y se redondea a 1 decimal.

Reglas de negocio críticas:
- score < 40  → "rejected"
- score ≥ 75  → "strong_candidate"
- en medio     → "potential"
"""

from __future__ import annotations

import json
import os as _os
import re
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger
from app.models.cv_schemas import (
    ATSScore,
    ATSScoreBreakdown,
    CVAssessment,
    MarketMatch,
    ParsedCV,
    QualityAnalysis,
    Recommendation,
    SimulatedDecision,
)
from app.services.scorer.readability import compute_readability, GENERIC_PHRASES

log = get_logger(__name__)

# ──────────────────────────────────────────────────────────────────
# Helpers internos — deben definirse ANTES del Skill Dictionary
# ──────────────────────────────────────────────────────────────────

def _normalize_skill(s: str) -> str:
    """Normaliza un skill para comparación: lowercase, sin puntuación extra."""
    return re.sub(r"[.\-_\s]+", " ", s.lower().strip())


def _normalize_skill_fuzzy(s: str) -> str:
    """
    Normalización agresiva para búsqueda difusa:
    Elimina sufijos entre paréntesis como '(EKS)', '(TypeScript)', '(Lead)'.
    Ej: 'Kubernetes (EKS)' -> 'kubernetes', 'Node.js (TypeScript)' -> 'node js'
    """
    # Eliminar contenido entre paréntesis
    s = re.sub(r"\s*\([^)]*\)", "", s)
    # Eliminar sufijos comunes de versión: v2, 3.x, etc.
    s = re.sub(r"\s+v?\d+(\.\d+)*\s*$", "", s)
    return re.sub(r"[.\-_\s]+", " ", s.lower().strip())


# ──────────────────────────────────────────────────────────────────
# Skill Dictionary — cargado una vez en memoria al importar
# ──────────────────────────────────────────────────────────────────

def _find_seed_path() -> str:
    """
    Localiza skills_seed.json con múltiples estrategias de path.
    Funciona tanto en desarrollo local (api/app/services/scorer/)
    como en Docker (/app/app/services/scorer/ → /app/datasets/).
    """
    base = _os.path.dirname(__file__)
    candidates = [
        # Docker: /app/app/services/scorer/ → /app/datasets/ (3 niveles)
        _os.path.join(base, "..", "..", "..", "datasets", "skill_dictionary", "skills_seed.json"),
        # Local dev: api/app/services/scorer/ → datasets/ (4 niveles)
        _os.path.join(base, "..", "..", "..", "..", "datasets", "skill_dictionary", "skills_seed.json"),
        # Absolute fallback para Docker
        "/app/datasets/skill_dictionary/skills_seed.json",
    ]
    for p in candidates:
        resolved = _os.path.abspath(p)
        if _os.path.exists(resolved):
            return resolved
    # Devuelve el último candidato aunque no exista (generará error descriptivo al abrir)
    return candidates[-1]


def _load_skill_dictionary() -> dict[str, str]:
    """
    Carga el diccionario de skills desde skills_seed.json.
    Devuelve un mapeo: alias_normalizado → skill_id.
    """
    seed_path = _find_seed_path()
    alias_map: dict[str, str] = {}
    try:
        with open(seed_path, encoding="utf-8") as f:
            skills = json.load(f)
        for entry in skills:
            sid = entry["skill_id"]
            alias_map[_normalize_skill(entry["display_name"])] = sid
            for alias in entry.get("aliases", []):
                alias_map[_normalize_skill(alias)] = sid
        import logging
        logging.getLogger(__name__).info(
            "skill_dictionary_loaded", extra={"path": seed_path, "entries": len(alias_map)}
        )
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            f"skills_seed_load_failed — path={seed_path!r}, error={exc!r}. "
            "Alias map estará vacío; los scores de keyword serán inexactos."
        )
    return alias_map


def _load_core_skills_by_role() -> dict[str, set[str]]:
    """Devuelve qué skill_ids son 'core' para cada rol."""
    seed_path = _find_seed_path()
    role_core: dict[str, set[str]] = {}
    try:
        with open(seed_path, encoding="utf-8") as f:
            skills = json.load(f)
        for entry in skills:
            for role in entry.get("core_for_roles", []):
                role_core.setdefault(role, set()).add(entry["skill_id"])
    except Exception:
        pass
    return role_core


# Singletons — se construyen al importar el módulo
_ALIAS_MAP: dict[str, str] = _load_skill_dictionary()
_CORE_BY_ROLE: dict[str, set[str]] = _load_core_skills_by_role()



def _resolve_skill_id(skill_raw: str) -> str:
    """
    Resuelve un string libre a su skill_id canónico usando el alias map.
    Intenta 3 estrategias en cascada:
    1. Match exacto normalizado: 'express.js' → 'express'
    2. Match fuzzy (sin paréntesis): 'Kubernetes (EKS)' → 'kubernetes'
    3. Match por primera palabra: 'Spring Boot' → si 'spring' está en alias
    Si ninguna estrategia da match, devuelve el string normalizado.
    """
    # Estrategia 1: match exacto normalizado
    key = _normalize_skill(skill_raw)
    if key in _ALIAS_MAP:
        return _ALIAS_MAP[key]

    # Estrategia 2: match fuzzy (elimina paréntesis y versiones)
    key_fuzzy = _normalize_skill_fuzzy(skill_raw)
    if key_fuzzy in _ALIAS_MAP:
        return _ALIAS_MAP[key_fuzzy]

    # Estrategia 3: match por primera palabra (para 'Spring Boot' → 'spring boot' que ya está en alias)
    # Si el fuzzy tiene múltiples palabras, probar la combinación de las 2 primeras
    words = key_fuzzy.split()
    if len(words) >= 2:
        two_words = " ".join(words[:2])
        if two_words in _ALIAS_MAP:
            return _ALIAS_MAP[two_words]
        # Solo primera palabra como último recurso
        first_word = words[0]
        if first_word in _ALIAS_MAP:
            return _ALIAS_MAP[first_word]

    # Sin match: devolver forma normalizada (no pierde información)
    return key_fuzzy if key_fuzzy else key


def _keyword_match_score(
    cv_skills: list[str],
    required: list[str],
    optional: list[str],
    role_category: str = "",
) -> float:
    """
    Calcula el score de keyword match entre CV y oferta.

    Mejoras sobre versión anterior:
      - Usa alias_map para resolver sinónimos (GitHub → git, RESTful → rest_api).
      - Herramientas de Infra/Cloud son marcadas como core para roles Backend/DevOps.
      - Skills requeridos: peso 0.75 del subtotal.
      - Skills opcionales: peso 0.25 del subtotal.
      - Bonus por skills core del rol no pedidos explícitamente (+0.05 cada uno).

    Returns:
        Score 0–100
    """
    # Resolver alias en CV y en requerimientos
    cv_ids    = {_resolve_skill_id(s) for s in cv_skills}
    req_ids   = {_resolve_skill_id(s) for s in required}
    opt_ids   = {_resolve_skill_id(s) for s in optional}

    if not req_ids:
        return 50.0

    # Match en requeridos (con alias resueltos)
    req_matched = cv_ids & req_ids
    req_score   = len(req_matched) / len(req_ids)

    # Match en opcionales
    opt_matched = cv_ids & opt_ids
    opt_score   = (len(opt_matched) / len(opt_ids)) if opt_ids else 0.5

    # Bonus: skills core del rol presentes en el CV aunque no sean explícitamente pedidas
    core_ids  = _CORE_BY_ROLE.get(role_category, set())
    core_bonus_count = len(cv_ids & core_ids - req_ids)  # no contar doble
    core_bonus = min(core_bonus_count * 0.03, 0.15)  # máx +15 puntos

    raw = (req_score * 0.75 + opt_score * 0.25) + core_bonus
    return round(min(raw * 100, 100.0), 1)



def _experience_score(
    cv_experience_entries: int,
    cv_has_metrics: bool,
    job_min_years: float,
    job_preferred_years: float,
) -> float:
    """
    Estima score de experiencia (0–100) basado en:
    - Número de entradas de experiencia (proxy de años)
    - Presencia de métricas cuantificables
    - Años mínimos / preferidos del puesto

    Nota: sin un campo `total_years` explícito en ParsedCV,
    usamos número de empresas como proxy (1 entrada ≈ 1.5 años).
    """
    estimated_years = cv_experience_entries * 1.5

    # Cumple mínimo
    if estimated_years >= job_preferred_years:
        years_score = 100.0
    elif estimated_years >= job_min_years:
        # Proporcional entre mín y preferido
        if job_preferred_years > job_min_years:
            ratio = (estimated_years - job_min_years) / (job_preferred_years - job_min_years)
        else:
            ratio = 1.0
        years_score = 60.0 + ratio * 40.0
    elif estimated_years > 0:
        # Por debajo del mínimo
        ratio = estimated_years / max(job_min_years, 1)
        years_score = ratio * 60.0
    else:
        years_score = 0.0

    # Bonus por métricas (demuestra impacto real)
    metrics_bonus = 15.0 if cv_has_metrics else 0.0

    return round(min(years_score + metrics_bonus, 100.0), 1)


def _structure_score_from_sections(parsed_cv: ParsedCV) -> float:
    """Extrae/recalcula el score de estructura desde el ParsedCV."""
    sections = parsed_cv.sections
    has_email    = bool(sections.contact.email)
    has_exp      = bool(sections.experience)
    has_edu      = bool(sections.education)
    has_skills   = bool(sections.skills.raw)
    has_summary  = bool(sections.summary)
    has_metrics  = any(e.has_metrics for e in sections.experience)
    has_links    = bool(sections.contact.linkedin or "github.com" in (parsed_cv.raw_text or "").lower() or "http" in (parsed_cv.raw_text or "").lower())

    score = 0.0
    score += 20.0 if has_email   else 0.0
    score += 20.0 if has_exp     else 0.0
    score += 15.0 if has_skills  else 0.0
    score += 15.0 if has_edu     else 0.0
    score += 10.0 if has_summary else 0.0
    score += 10.0 if has_metrics else 0.0
    score += 10.0 if has_links   else 0.0
    return round(score, 1)


def _build_verdict(total_score: float) -> tuple[str, float]:
    """
    Determina veredicto y confianza según los nuevos thresholds.
    """
    if total_score >= 90.0:
        verdict = "elite"
        confidence = 0.95
    elif total_score >= 80.0:
        verdict = "strong"
        confidence = 0.85
    elif total_score >= 60.0:
        verdict = "mid"
        confidence = 0.65
    else:
        verdict = "weak"
        confidence = 0.95

    return verdict, round(confidence, 2)


def _build_explanation(breakdown: ATSScoreBreakdown, total: float) -> str:
    """
    Genera una explicación estructurada y accionable del score total.
    Incluye valores exactos de sub-scores para diagnóstico preciso.
    """
    # Sub-score con evaluación cualitativa
    def rate(score: float) -> str:
        if score >= 80:
            return "✓ excelente"
        if score >= 60:
            return "~ aceptable"
        if score >= 40:
            return "↓ bajo"
        return "✗ crítico"

    kw   = f"Keywords técnicas: {breakdown.keyword_match}/100 ({rate(breakdown.keyword_match)})"
    exp  = f"Experiencia/Impacto: {breakdown.experience_years}/100 ({rate(breakdown.experience_years)})"
    stru = f"Estructura: {breakdown.structure_quality}/100 ({rate(breakdown.structure_quality)})"
    read = f"Legibilidad: {breakdown.readability}/100 ({rate(breakdown.readability)})"

    # Identificar dimensiones críticas (<40)
    weak_dims = []
    if breakdown.keyword_match < 40:
        weak_dims.append("keywords técnicas")
    if breakdown.experience_years < 40:
        weak_dims.append("evidencia de impacto")
    if breakdown.structure_quality < 50:
        weak_dims.append("estructura del documento")
    if breakdown.readability < 40:
        weak_dims.append("legibilidad y lenguaje")

    base = f"Score {total}/100 — {kw} | {exp} | {stru} | {read}."
    if weak_dims:
        base += f" Áreas críticas: {', '.join(weak_dims)}."
    return base


def _detect_positioning(cv_skills: list[str], exp_entries: list) -> tuple[str | None, bool]:
    """Detecta el enfoque del perfil y si es todólogo (generalista disperso) o Fullstack."""
    cv_ids = {_resolve_skill_id(s) for s in cv_skills}
    role_scores = {}
    for role, core_skills in _CORE_BY_ROLE.items():
        if core_skills:
            match = len(cv_ids & core_skills) / len(core_skills)
            role_scores[role] = match
    
    if not role_scores:
        return None, False
        
    top_role = max(role_scores, key=role_scores.get)
    top_score = role_scores[top_role]
    
    high_match_roles = [r for r, s in role_scores.items() if s > 0.35]
    
    is_fullstack = False
    if "backend" in high_match_roles and "frontend" in high_match_roles:
        # Analizar si las tecnologías están conectadas en las mismas entradas de experiencia
        connected_techs_count = 0
        for exp in exp_entries:
            exp_techs = {t.lower() for t in exp.technologies}
            # Un verdadero fullstack menciona front y back en el mismo proyecto/bullet
            has_front = bool(exp_techs & _CORE_BY_ROLE.get("frontend", set()))
            has_back = bool(exp_techs & _CORE_BY_ROLE.get("backend", set()))
            if has_front and has_back:
                connected_techs_count += 1
                
        # Si al menos un proyecto conecta ambas áreas, es fullstack
        if connected_techs_count >= 1:
            is_fullstack = True

    is_todologo = False
    if not is_fullstack:
        backend_cluster = {"backend", "devops", "data_engineer"}
        high_roles_set = set(high_match_roles)
        
        # Si domina su rol principal fuertemente, no es todólogo
        if top_score >= 0.5:
            is_todologo = False
        # Si sus áreas fuertes son un ecosistema coherente (ej. Backend + Infra + DBs)
        elif high_roles_set and high_roles_set.issubset(backend_cluster):
            is_todologo = False
        else:
            # Mezcla de áreas no relacionadas (ej. Mobile + Backend + IA)
            is_todologo = len(high_match_roles) >= 3 or (top_score < 0.35 and len(cv_ids) > 15)
    
    if is_fullstack:
        positioning = "Fullstack Engineer"
    elif top_score > 0.3:
        positioning = top_role.replace("_", " ").title()
    else:
        positioning = "Perfil Generalista sin foco claro"
        
    return positioning, is_todologo


def _detect_quality_issues(parsed_cv: ParsedCV, readability_score: float) -> QualityAnalysis:
    """Analiza la calidad del contenido del CV."""
    text_lower = (parsed_cv.raw_text or "").lower()

    has_metrics = any(e.has_metrics for e in parsed_cv.sections.experience)

    # Frases genéricas detectadas
    generic_hits = [p for p in GENERIC_PHRASES if p in text_lower]
    generic_score = max(0.0, 100.0 - len(generic_hits) * 15)

    # Score de métricas (ratio de entradas con métricas)
    exp_entries = parsed_cv.sections.experience
    if exp_entries:
        metric_ratio = sum(1 for e in exp_entries if e.has_metrics) / len(exp_entries)
        metric_score = metric_ratio * 100.0
    else:
        metric_score = 0.0

    # Score de especificidad (tecnologías mencionadas / total entradas)
    total_techs = sum(len(e.technologies) for e in exp_entries)
    specificity_score = min(total_techs * 10, 100.0)

    # Coherencia: ¿las skills del CV aparecen en la experiencia?
    cv_skills_set = {s.lower() for s in parsed_cv.sections.skills.normalized}
    exp_techs_set = {t.lower() for e in exp_entries for t in e.technologies}
    if cv_skills_set and exp_techs_set:
        overlap = len(cv_skills_set & exp_techs_set) / max(len(cv_skills_set), 1)
        coherence_score = min(overlap * 150, 100.0)  # 67% overlap → 100
    else:
        coherence_score = 50.0

    positioning, is_todologo = _detect_positioning(parsed_cv.sections.skills.normalized, exp_entries)
    
    red_flags = []
    
    if is_todologo:
        coherence_score = max(0.0, coherence_score - 25.0)
        red_flags.append("Perfil 'Todólogo': falta de especialización clara. Mezcla herramientas de disciplinas muy dispares sin contexto unificador.")

    if not has_metrics:
        red_flags.append("Sin métricas cuantificables en experiencia")
    if len(generic_hits) >= 3:
        red_flags.append(f"Lenguaje genérico detectado: {', '.join(generic_hits[:3])}")
    if not parsed_cv.sections.contact.email:
        red_flags.append("Email de contacto no encontrado")
    if len(parsed_cv.sections.skills.raw) < 5:
        red_flags.append("Menos de 5 skills listados")
    if not parsed_cv.sections.summary:
        red_flags.append("Sin sección de perfil/resumen profesional")

    # Errores ortográficos
    spelling_mistakes = {"travajo", "hambiente", "precion", "conociemientos", "excellente", "dessarrollo", "experiencia lavoral", "desicion"}
    detected_spelling = [mistake for mistake in spelling_mistakes if mistake in text_lower]
    if detected_spelling:
        red_flags.append(f"Errores ortográficos graves detectados: {', '.join(detected_spelling)}. Esto proyecta falta de atención al detalle.")

    # Habilidades de relleno
    filler_skills = {"word", "powerpoint", "internet", "computación", "computacion", "puntualidad", "responsabilidad", "manejo de personal", "trabajo en equipo", "trabajo bajo presion", "trabajo bajo precion"}
    detected_fillers = [s for s in parsed_cv.sections.skills.normalized if s in filler_skills]
    if len(detected_fillers) >= 2:
        red_flags.append(f"Habilidades de relleno detectadas: {', '.join(detected_fillers[:3])}. Un perfil de ingeniería no debe listar ofimática básica ni soft-skills genéricas.")

    return QualityAnalysis(
        has_metrics=has_metrics,
        metric_score=round(metric_score, 1),
        specificity_score=round(specificity_score, 1),
        coherence_score=round(coherence_score, 1),
        generic_language_score=round(generic_score, 1),
        brevity_score=100.0 if len(parsed_cv.raw_text) < 4000 else 70.0,
        positioning=positioning,
        is_todologo=is_todologo,
        red_flags=red_flags,
    )


def _build_recommendations(
    parsed_cv: ParsedCV,
    quality: QualityAnalysis,
    keyword_score: float,
    exp_score: float,
    structure_score: float,
    readability_score: float,
    job_required_skills: list[str],
    total_score: float,
    role_category: str,
    enriched_skills: set[str] | None = None,  # Skills inferidas del texto completo
) -> list[Recommendation]:
    """
    Genera recomendaciones priorizadas (máximo 5).
    Solo usa templates determinísticos en Fase 3 — LLM en Fase 4.
    """
    recs: list[Recommendation] = []
    
    exp_entries_all = parsed_cv.sections.experience

    # Detección de bullet fuerte vs medio vs débil
    weak_bullets = []
    mid_bullets = []
    for exp in exp_entries_all:
        if not exp.description:
            continue
        bullets = [b.strip() for b in exp.description.split("\n") if len(b.strip()) > 10]
        for b in bullets:
            b_lower = b.lower()
            # Heurística simple para métricas (números o palabras clave)
            has_metric_bullet = any(char.isdigit() for char in b) or any(m in b_lower for m in ["%", "$", "reduc", "aument", "k ", "m ", "tiempo", "ahorr"])
            # Heurística para tecnologías (si se menciona alguna tecnología del CV o si la entrada tiene tecnologías)
            has_tech_bullet = any(t in b_lower for t in exp.technologies) if exp.technologies else False
            
            if not has_metric_bullet and not has_tech_bullet:
                weak_bullets.append(b)
            elif not has_metric_bullet and has_tech_bullet:
                mid_bullets.append(b)

    if weak_bullets:
        recs.append(Recommendation(
            category="metrics",
            priority="critical",
            original_text=weak_bullets[0][:150],
            proposed_text="Reescribir bullet añadiendo el QUÉ, el CÓMO (herramientas) y el RESULTADO (métricas).",
            rationale="Detectamos bullets débiles (sin herramientas ni métricas). Ejemplo: en lugar de 'Desarrollo web', usa 'Desarrollé app con React reduciendo carga en 35%'.",
            generated_by="template",
        ))
    elif mid_bullets:
        recs.append(Recommendation(
            category="metrics",
            priority="high",
            original_text=mid_bullets[0][:150],
            proposed_text="Reescribir bullet añadiendo el impacto logrado (métricas, %, tiempo).",
            rationale="Tienes bullets medios: mencionan herramientas pero no cuantifican el impacto. El impacto y las métricas son el factor MÁS importante para un rol Senior.",
            generated_by="template",
        ))

    # Keywords faltantes — usar enriched_skills (incluye inferencias del texto completo)
    # Esto evita falsos positivos como "microservices" cuando aparece en el resumen
    cv_ids_set = enriched_skills if enriched_skills else {_resolve_skill_id(s) for s in parsed_cv.sections.skills.normalized}

    # Sustitutos tecnológicos: si el CV tiene una herramienta de mayor complejidad
    # en el mismo dominio, el gap no debe marcarse como crítico
    TECH_SUBSTITUTES: dict[str, set[str]] = {
        "celery":     {"kafka", "rabbitmq", "redis"},        # mensajería/colas
        "rabbitmq":   {"kafka"},                             # mensajería
        "sqlite":     {"postgresql", "mysql", "mongodb"},   # base de datos
        "jenkins":    {"github_actions", "gitlab_ci", "circleci"},  # ci_cd
        "pandas":     {"apache_spark", "dbt"},              # procesamiento datos
        "sklearn":    {"pytorch", "tensorflow", "xgboost"}, # ml
        "scikit_learn": {"pytorch", "tensorflow"},
    }

    real_missing: list[str] = []
    for skill in job_required_skills:
        skill_id = _resolve_skill_id(skill)
        if skill_id in cv_ids_set:
            continue  # Ya lo tiene (con alias)
        # Verificar sustituto tecnológico
        substitutes = TECH_SUBSTITUTES.get(skill_id, set())
        if substitutes & cv_ids_set:
            continue  # Tiene un equivalente de mayor nivel, no es un gap real
        real_missing.append(skill)

    missing_skills = real_missing[:3]
    total_detected  = len(cv_ids_set)

    # relevant_count: skills del CV que son core para el ROL (no solo para el job específico)
    # Esto evita el falso positivo de "21 skills pero solo 3 relevantes" cuando
    # el job posting lista solo 4-5 requeridas
    role_core_ids   = _CORE_BY_ROLE.get(role_category, set())
    core_cv_match   = cv_ids_set & role_core_ids
    relevant_count  = len(core_cv_match)

    # Ratio de relevancia basado en core del ROL (no del job)
    relevance_ratio = relevant_count / max(total_detected, 1)

    # ── Skill gaps: solo mostrar si el score es bajo Y hay gaps reales
    if missing_skills and keyword_score < 60:
        first_missing = missing_skills[0]
        recs.append(Recommendation(
            category="skills",
            priority="high",
            original_text=(
                f"Detectamos {total_detected} habilidades ({relevant_count} son core para {role_category}). "
                f"Faltan: {', '.join(missing_skills)}."
            ),
            proposed_text=f"Agrega experiencia con: {', '.join(missing_skills)}",
            rationale=(
                f"Para el área de {role_category}, '{first_missing}' es parte del stack estándar de la industria. "
                f"Mencionarínlo en tus bullets de experiencia (no solo en la lista de skills) "
                f"aumenta el keyword match en los ATS."
            ),
            generated_by="template",
        ))

    # ── Penalización por ruido: solo si MENOS del 30% son core del rol
    # Y el candidato tiene poca experiencia en el área (no aplica a perfiles Senior con 10+ core skills)
    noise_threshold = relevance_ratio < 0.30
    not_senior_specialist = relevant_count < 10  # Senior specialist no diluye por tener muchas skills
    if noise_threshold and not_senior_specialist and total_score < 80:
        recs.append(Recommendation(
            category="skills",
            priority="medium",
            original_text=(
                f"{relevant_count} de tus {total_detected} skills son core para {role_category} "
                f"({int(relevance_ratio*100)}% de relevancia directa)."
            ),
            proposed_text=(
                "Reorganiza la sección de Skills: pon primero las herramientas core del área, "
                "luego las secundarias. Los ATS leen de arriba hacia abajo."
            ),
            rationale=(
                f"Para {role_category}, las herramientas core deben tener mayor visibilidad. "
                f"Un perfil con alta densidad de keywords relevantes clasifica hasta un 35% mejor en ATS."
            ),
            generated_by="template",
        ))

    # Lenguaje genérico
    if quality.generic_language_score < 50:
        recs.append(Recommendation(
            category="specificity",
            priority="high",
            original_text="Soy una persona proactiva con excelentes habilidades de comunicación",
            proposed_text="Lideré equipo de 4 devs en migración a microservicios completada en 3 sprints",
            rationale="Frases genéricas son filtradas por ATS. Reemplaza con logros concretos.",
            generated_by="template",
        ))

    # Sin resumen
    if not parsed_cv.sections.summary:
        recs.append(Recommendation(
            category="structure",
            priority="medium",
            original_text="(sin sección de perfil profesional)",
            proposed_text="Ingeniero backend con 4 años en Python/FastAPI, especializado en APIs de alto rendimiento",
            rationale="Un resumen de 2-3 líneas aumenta el keyword match y da contexto al ATS.",
            generated_by="template",
        ))

    # 1. Diferenciador Estratégico (Idiomas)
    languages_lower = [lang.lower() for lang in parsed_cv.sections.languages]
    has_wow_language = any(lang in "".join(languages_lower) for lang in ["japonés", "japanese", "mandarín", "alemán", "n3", "n2", "n1", "b2", "c1", "c2"])
    if has_wow_language:
        recs.append(Recommendation(
            category="structure",
            priority="medium",
            original_text="Idiomas listados de forma estándar",
            proposed_text="Crea una sección de 'Puntos de Poder (Diferenciadores)' al inicio del CV.",
            rationale="Tu nivel de idiomas (ej. Japonés/Inglés avanzado) te posiciona en el top 5% para equipos globales. Es un diferenciador de alta demanda que no está siendo resaltado.",
            generated_by="template",
        ))

    # 2. Ruido de Plantilla (Sanitización)
    if "enhancv" in (parsed_cv.raw_text or "").lower():
        recs.append(Recommendation(
            category="structure",
            priority="high",
            original_text="www.enhancv.com",
            proposed_text="Limpia el pie de página de tu documento.",
            rationale="Se detectó ruido técnico de la plantilla (Enhancv). Esto confunde a los sistemas ATS y reduce tu densidad de keywords reales.",
            generated_by="template",
        ))

    # Ownership (Verbos de acción adaptados por 3 niveles de Seniority)
    exp_entries = parsed_cv.sections.experience
    exp_text_lower = " ".join(e.description for e in exp_entries).lower()
    weak_verbs = ["soporte", "identificación", "ayuda", "mantenimiento", "participación", "tareas"]

    # Clasificador de Seniority en 3 niveles (proxy por entradas de experiencia)
    estimated_years = len(exp_entries) * 1.5
    if estimated_years < 2:
        seniority_level = "junior"
    elif estimated_years < 5:
        seniority_level = "mid"
    else:
        seniority_level = "senior"

    SENIORITY_GUIDANCE = {
        "junior": (
            "Resolución autónoma de bugs y optimización de módulos, mejorando la estabilidad del sistema.",
            "Tu experiencia se lee como ejecución guiada. Para tu nivel Junior, usa verbos de autonomía: 'Implementé', 'Resolví', 'Optimicé'."
        ),
        "mid": (
            "Diseñé e implementé módulo X reduciendo latencia en 30%; coordiné con equipo de 3 personas.",
            "Como perfil Mid, el sistema espera verbos de ownership y colaboración: 'Diseñé', 'Coordiné', 'Migré', 'Refactorizé'."
        ),
        "senior": (
            "Arquitecté sistema distribuido de X con SLA 99.9%; lideré equipo de 5 ingenieros.",
            "Para tu nivel Senior, el sistema espera liderazgo y arquitectura: 'Arquitecté', 'Lideré', 'Diseñé la estrategia de...'"
        ),
    }

    found_weak_verb = next((v for v in weak_verbs if v in exp_text_lower), None)
    if found_weak_verb:
        weak_bullet = next(
            (e.description[:100] for e in exp_entries if found_weak_verb in e.description.lower()),
            f"Texto con verbo débil: '{found_weak_verb}'"
        )
        proposed, rationale = SENIORITY_GUIDANCE[seniority_level]
        recs.append(Recommendation(
            category="specificity",
            priority="high",
            original_text=weak_bullet,
            proposed_text=proposed,
            rationale=rationale,
            generated_by="template",
        ))

    # 5. Proyectos Huérfanos
    has_links = "http" in (parsed_cv.raw_text or "").lower() or "www" in (parsed_cv.raw_text or "").lower()
    has_projects_section = "proyectos" in (parsed_cv.raw_text or "").lower() or "projects" in (parsed_cv.raw_text or "").lower()
    if has_links and not has_projects_section:
        recs.append(Recommendation(
            category="structure",
            priority="high",
            original_text="Enlace a portafolio sin sección explicativa",
            proposed_text="Añade una sección de 'Proyectos' y explica tus logros (ej. IA Generativa o RAG).",
            rationale="Detectamos enlaces a portafolios, pero no tienes sección de Proyectos. Los ATS no siempre siguen enlaces externos; debes traer tus éxitos al cuerpo del documento.",
            generated_by="template",
        ))

    # Sin email
    if not parsed_cv.sections.contact.email:
        recs.append(Recommendation(
            category="structure",
            priority="critical",
            original_text="(email no detectado)",
            proposed_text="Agrega tu email profesional al encabezado del CV",
            rationale="El email es el campo de contacto más crítico. Su ausencia bloquea el seguimiento.",
            generated_by="template",
        ))

    # ── Context-aware additional recommendations (not generic fallbacks) ──

    # Experience Depth: only fire if candidate has ZERO quantified bullets across ALL jobs
    no_metrics_in_any_job = not any(e.has_metrics for e in exp_entries_all)
    if no_metrics_in_any_job and exp_score < 90.0 and not any(r.category == "metrics" for r in recs):
        recs.append(Recommendation(
            category="coherence",
            priority="high",
            original_text="Bullets de experiencia sin métricas detectadas",
            proposed_text="Añade resultados medibles (%, tiempo, escala) a al menos 2 bullets por rol.",
            rationale=f"Ninguna entrada de experiencia tiene métricas cuantificables. Para un rol de {role_category}, los ATS y reclutadores priorizan evidencia de impacto real.",
            generated_by="template"
        ))

    # GitHub / Projects visibility: fires ONLY when github not detected OR no projects section
    has_projects_section = "proyectos" in (parsed_cv.raw_text or "").lower() or "projects" in (parsed_cv.raw_text or "").lower()
    has_github_in_cv = "github.com" in (parsed_cv.raw_text or "").lower()
    if has_github_in_cv and not has_projects_section and not any(r.category == "structure" and "proyectos" in r.proposed_text.lower() for r in recs):
        recs.append(Recommendation(
            category="structure",
            priority="medium",
            original_text="Enlace a GitHub sin sección de Proyectos en el CV",
            proposed_text="Añade una sección 'Proyectos' con 2-3 pines destacados de tu GitHub (nombre, stack, impacto).",
            rationale="Tienes un perfil GitHub vinculado, pero los ATS no siguen enlaces externos. Traer tus proyectos más relevantes al cuerpo del CV puede aumentar tu keyword density significativamente.",
            generated_by="template"
        ))

    # Structure gap: only fire for missing Certifications or Education when they're truly absent
    if structure_score < 90.0 and parsed_cv.sections.summary and parsed_cv.sections.contact.email:
        has_certs = bool(parsed_cv.sections.certifications)
        if not has_certs and not any(r.category == "structure" and "certificaci" in r.proposed_text.lower() for r in recs):
            recs.append(Recommendation(
                category="structure",
                priority="low",
                original_text="No se detectó sección de Certificaciones",
                proposed_text="Añade certificaciones relevantes (ej. AWS Certified, Google Cloud, dbt, Coursera AI).",
                rationale=f"Tu puntaje de Estructura es {structure_score}/100. Las certificaciones aumentan la credibilidad y el keyword match en un 10-15% adicional para roles de {role_category}.",
                generated_by="template"
            ))

    return recs[:5]  # máximo 5 recomendaciones


def _build_strengths(
    parsed_cv: ParsedCV,
    quality: QualityAnalysis,
    keyword_score: float,
    exp_score: float,
    structure_score: float,
    relevant_count: int,
    role_category: str
) -> list[str]:
    """Extrae los puntos fuertes del CV basándose en el análisis."""
    strengths: list[str] = []

    # 1. Keywords y Stack Tecnológico
    if keyword_score >= 85.0:
        if relevant_count > 10:
            strengths.append(f"Excelente densidad técnica: el perfil domina más de {relevant_count} habilidades clave para {role_category}.")
        else:
            strengths.append("Alta alineación técnica con las necesidades de la industria y la oferta objetivo.")

    # 2. Experiencia y Métricas
    if exp_score >= 80.0:
        if quality.has_metrics and quality.metric_score >= 70.0:
            strengths.append("Impacto cuantificado: el CV demuestra claramente los logros con métricas medibles (%), muy valorado por los ATS.")
        else:
            strengths.append("Experiencia sólida y relevante para el nivel de seniority requerido.")

    # 3. Estructura y Limpieza
    if structure_score >= 90.0:
        strengths.append("Buena estructura: formato ATS-friendly con todas las secciones clave delimitadas (Perfil, Experiencia, Skills).")

    # 4. Lenguaje de Acción
    if quality.generic_language_score < 20.0 and quality.specificity_score > 75.0:
        strengths.append("Lenguaje de alto impacto: excelente uso de verbos de acción y baja dependencia de frases cliché o palabras de relleno.")

    # Fallback si no hay strengths evidentes
    if not strengths:
        if parsed_cv.total_experience_entries > 0:
            strengths.append("Perfil estructurado con historial de experiencia trazable.")
        else:
            strengths.append("Estructura base correcta, ideal para un perfil entry-level que puede crecer con ajustes.")

    return strengths


def _build_recruiter_explanation(verdict: str, total: float, quality: QualityAnalysis) -> str:
    """Genera la explicación inicial simulada (la reescribe luego el LLM)."""
    if verdict == "elite":
        return f"Perfil Elite (Score: {total}/100). Alta alineación técnica e impacto cuantificado demostrable."
    elif verdict == "strong":
        return f"Perfil Fuerte (Score: {total}/100). Sólida base técnica, se sugiere validar experiencia detallada."
    elif verdict == "mid":
        return f"Perfil Mid (Score: {total}/100). Cumple los requisitos base pero requiere mayor claridad y métricas de impacto."
    else:
        return f"Perfil Débil (Score: {total}/100). No supera el umbral ATS mínimo. Problemas críticos detectados en formato o carencia de impacto."


# ──────────────────────────────────────────────────────────────────
# Clase principal
# ──────────────────────────────────────────────────────────────────

class ATSScorerService:
    """
    Servicio de scoring ATS determinístico.

    Implementa el algoritmo de CV_SIMULATOR.md § 3.2.
    No tiene estado — puede instanciarse como singleton o por request.

    Uso:
        scorer = ATSScorerService()
        assessment = scorer.score(parsed_cv, job_posting)
    """

    def score(
        self,
        parsed_cv: ParsedCV,
        job_required_skills: list[str],
        job_optional_skills: list[str],
        job_min_years: float,
        job_preferred_years: float,
        job_id: Optional[str] = None,
        market_match: Optional[MarketMatch] = None,
        role_category: str = "el área técnica",
    ) -> CVAssessment:
        """
        Evalúa un ParsedCV contra una oferta laboral.
        
        Args:
            parsed_cv:            CV parseado y validado
            job_required_skills:  Skills obligatorios del puesto
            job_optional_skills:  Skills deseables del puesto
            job_min_years:        Años mínimos de experiencia requeridos
            job_preferred_years:  Años preferidos de experiencia
            job_id:               UUID del puesto (opcional, para trazabilidad)
            market_match:         Resultado de JobMatcherService (opcional)
            role_category:        Categoría del rol para recomendaciones dinámicas.

        Returns:
            CVAssessment con score, análisis y recomendaciones
        """
        import uuid

        log.info("ats_scoring_start", cv_id=str(parsed_cv.cv_id), job_id=job_id)

        # ── 1. Sub-score: Keyword Match (35%) ─────────────────────
        # Enriquecer cv_skills con tecnologías detectadas en experiencia y texto completo
        # Esto asegura que "RESTful services" en bullets → "rest_api", "GitHub" en contacto → "git"
        full_cv_text = (
            " ".join(e.description for e in parsed_cv.sections.experience if e.description)
            + " " + (parsed_cv.sections.summary or "")
            + " " + (parsed_cv.raw_text or "")
        ).lower()

        # Buscar aliases del diccionario en el texto completo
        inferred_skills: set[str] = set(parsed_cv.sections.skills.normalized)
        for alias_key, canonical_id in _ALIAS_MAP.items():
            if alias_key in full_cv_text and canonical_id not in inferred_skills:
                # Evitar falsos positivos: el alias debe tener al menos 4 chars
                if len(alias_key) >= 4:
                    inferred_skills.add(canonical_id)

        keyword_score = _keyword_match_score(
            cv_skills=list(inferred_skills),
            required=job_required_skills,
            optional=job_optional_skills,
            role_category=role_category,
        )


        # ── 2. Sub-score: Experiencia (25%) ───────────────────────
        has_any_metrics = any(e.has_metrics for e in parsed_cv.sections.experience)
        exp_score = _experience_score(
            cv_experience_entries=len(parsed_cv.sections.experience),
            cv_has_metrics=has_any_metrics,
            job_min_years=job_min_years,
            job_preferred_years=job_preferred_years,
        )

        # ── 3. Sub-score: Estructura (20%) ────────────────────────
        structure_score = _structure_score_from_sections(parsed_cv)

        # ── 4. Sub-score: Legibilidad (20%) ───────────────────────
        # Analizar texto de experiencia y summary
        exp_text = " ".join(
            e.description for e in parsed_cv.sections.experience if e.description
        )
        analysis_text = f"{parsed_cv.sections.summary or ''} {exp_text}"
        readability   = compute_readability(analysis_text)
        readability_score = readability.readability_score

        # ── 5. Score total ponderado ───────────────────────────────
        w = settings  # alias
        total = round(
            keyword_score     * w.ats_keyword_weight
            + exp_score       * w.ats_experience_weight
            + structure_score * w.ats_structure_weight
            + readability_score * w.ats_readability_weight,
            1,
        )
        total = max(0.0, min(total, 100.0))

        # ── 6. Construir breakdown y veredicto ────────────────────
        breakdown = ATSScoreBreakdown(
            keyword_match=keyword_score,
            experience_years=exp_score,
            structure_quality=structure_score,
            readability=readability_score,
        )

        ats_score = ATSScore(
            total=total,
            breakdown=breakdown,
            explanation=_build_explanation(breakdown, total),
        )

        # ── 7. Análisis de calidad ────────────────────────────────
        quality = _detect_quality_issues(parsed_cv, readability_score)

        # ── 8. Recomendaciones ────────────────────────────────────
        recommendations = _build_recommendations(
            parsed_cv=parsed_cv,
            quality=quality,
            keyword_score=keyword_score,
            exp_score=exp_score,
            structure_score=structure_score,
            readability_score=readability_score,
            job_required_skills=job_required_skills,
            total_score=total,
            role_category=role_category,
            enriched_skills=inferred_skills,
        )

        # ── 9. Puntos Fuertes ─────────────────────────────────────
        role_core_ids = _CORE_BY_ROLE.get(role_category, set())
        relevant_count = len(inferred_skills & role_core_ids)
        
        strengths = _build_strengths(
            parsed_cv=parsed_cv,
            quality=quality,
            keyword_score=keyword_score,
            exp_score=exp_score,
            structure_score=structure_score,
            relevant_count=relevant_count,
            role_category=role_category,
        )

        # ── 10. Veredicto del reclutador simulado ──────────────────
        verdict, confidence = _build_verdict(total)
        simulated_decision = SimulatedDecision(
            verdict=verdict,
            confidence=confidence,
            recruiter_explanation=_build_recruiter_explanation(verdict, total, quality),
        )

        # ── 11. Market match (básico en Fase 3, Qdrant en Fase 4) ─
        if market_match is None:
            cv_skills_norm = {_resolve_skill_id(x) for x in parsed_cv.sections.skills.normalized}
            fulfilled_skills = []
            skill_gaps = []
            for s in job_required_skills:
                if _resolve_skill_id(s) in cv_skills_norm:
                    fulfilled_skills.append(s)
                else:
                    skill_gaps.append(s)
                    
            market_match = MarketMatch(
                top_matching_roles=[],
                fulfilled_skills=fulfilled_skills[:8],
                skill_gaps=skill_gaps[:5],
                overskilled_in=[],
            )

        log.info(
            "ats_scoring_complete",
            cv_id=str(parsed_cv.cv_id),
            total=total,
            verdict=verdict,
            keyword=keyword_score,
            experience=exp_score,
            structure=structure_score,
            readability=readability_score,
        )

        return CVAssessment(
            cv_id=parsed_cv.cv_id,
            job_id=uuid.UUID(job_id) if job_id else None,
            ats_score=ats_score,
            market_match=market_match,
            quality_analysis=quality,
            strengths=strengths,
            recommendations=recommendations,
            simulated_decision=simulated_decision,
        )
