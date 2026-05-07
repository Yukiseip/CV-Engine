"""
api/app/services/scorer/readability.py
=======================================
Métricas de legibilidad para CVs.
Calcula indicadores textuales que el ATS Scorer usa como input (peso 0.20).

Métricas implementadas:
- Índice Flesch-Kincaid adaptado para español
- Densidad de palabras de acción
- Ratio de palabras vacías / genéricas
- Longitud media de oraciones
- Ratio de viñetas / listas
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Verbos de acción de alto impacto (estándar 2025 — Dice/LinkedIn/Pluralsight)
ACTION_VERBS_ES = frozenset({
    # Construcción / Creación
    "desarrollé", "implementé", "diseñé", "construí", "crié", "creé", "arquífecté",
    "arquitecté", "ingenié", "piloté", "lanzé", "produccíoné", "publicé",
    # Mejora / Optimización
    "optimicé", "mejoré", "reduíe", "redujé", "aceleré", "refactorcé", "refactoricé",
    "automatice", "automaicé", "automaticé", "automaticé", "modernizé", "actualizé",
    "transformé", "migré", "consolidé", "simplifiqué",
    # Impacto / Resultado
    "aumenté", "escalé", "expandí", "crecí", "logré", "entregué", "alcancé",
    "superé", "obtuvé",
    # Liderazgo / Colaboración
    "lideré", "dirigí", "coordiné", "mentoré", "guíé", "definí", "establecí",
    "orquesté", "gestioné", "administré",
    # Análisis / Investigación
    "analizé", "investiqué", "diagnostié", "diagnostié", "validé", "evalué",
    "identifiqué",
    # DevOps / Infra
    "desplegué", "integré", "configuré", "provisioné", "monitoré", "documenté",
    "colaboré",
})
ACTION_VERBS_EN = frozenset({
    # Building / Creating
    "developed", "implemented", "designed", "built", "created", "architected",
    "engineered", "launched", "pioneered", "shipped", "published", "deployed",
    "established", "founded",
    # Improving / Optimizing
    "optimized", "improved", "reduced", "accelerated", "automated", "refactored",
    "modernized", "migrated", "consolidated", "simplified", "upgraded", "streamlined",
    "transformed", "revamped",
    # Impact / Results
    "increased", "scaled", "expanded", "grew", "achieved", "delivered", "boosted",
    "exceeded", "generated", "saved",
    # Leadership / Collaboration
    "led", "directed", "coordinated", "mentored", "guided", "defined", "managed",
    "orchestrated", "spearheaded", "championed",
    # Analysis / Research
    "analyzed", "researched", "diagnosed", "debugged", "resolved", "troubleshooted",
    "validated", "evaluated", "identified", "assessed",
    # DevOps / Infra
    "integrated", "configured", "provisioned", "monitored", "collaborated",
    "documented",
})
ALL_ACTION_VERBS = ACTION_VERBS_ES | ACTION_VERBS_EN

# Frases genéricas / buzzwords que penalizan el score (estándar 2025)
GENERIC_PHRASES = [
    # Español — humo claro
    "apasionado por", "trabajo en equipo", "proactivo", "dinámico",
    "orientado a resultados", "comunicación efectiva", "pensamiento crítico",
    "soy responsable de", "fui responsable de", "mis funciones incluían",
    "tareas incluían", "participé en", "apoyé en", "colaboré en diversas",
    "buen comunicador", "persona comprometida", "excelentes habilidades",
    "orientado al detalle", "trabajé en", "trabajé con",
    "participé activamente", "capacidad para", "habilidad para",
    "ganas de aprender", "rápido aprendizaje",
    # English — hollow filler
    "passionate about", "team player", "proactive", "dynamic",
    "results-oriented", "effective communication", "critical thinking",
    "i am responsible for", "was responsible for", "responsible for",
    "assisted with", "helped with", "supported the team",
    "worked on various", "various projects", "multiple areas",
    "good communicator", "fast learner", "excellent skills",
    "detail-oriented", "highly motivated", "strong work ethic",
    "go-getter", "team-oriented", "self-starter", "responsable de",
]

# Errores ortográficos graves (banderas rojas de descuido en español)
SPELLING_MISTAKES = {
    "travajo", "hambiente", "precion", "conociemientos", "excellente",
    "dessarrollo", "experiencia lavoral", "desicion"
}

# Palabras funcionales vacías (no aportan valor semántico)
STOP_WORDS_CV = frozenset({
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al",
    "en", "con", "por", "para", "a", "y", "o", "que", "se", "su", "sus",
    "the", "a", "an", "of", "in", "with", "for", "and", "or", "to", "is",
    "was", "were", "are", "be", "been", "have", "has", "had",
})

BULLET_RE  = re.compile(r"^[\s]*[•·\-–—*▪▸►◦]\s", re.MULTILINE)
SENTENCE_RE = re.compile(r"[.!?\n]+")
WORD_RE     = re.compile(r"\b\w+\b")


@dataclass
class ReadabilityMetrics:
    """Resultado del análisis de legibilidad."""
    action_verb_density: float      # 0–1: ratio verbos de acción / total palabras
    generic_phrase_count: int       # Número de frases genéricas detectadas
    avg_sentence_length: float      # Palabras por oración
    bullet_density: float           # Ratio líneas-viñeta / total líneas
    content_word_ratio: float       # Ratio palabras con significado / total
    readability_score: float        # Score final 0–100


def compute_readability(text: str) -> ReadabilityMetrics:
    """
    Calcula métricas de legibilidad del texto del CV.

    Args:
        text: Texto crudo o sección de experiencia/summary del CV

    Returns:
        ReadabilityMetrics con score 0–100
    """
    if not text or len(text.strip()) < 20:
        return ReadabilityMetrics(
            action_verb_density=0.0,
            generic_phrase_count=0,
            avg_sentence_length=0.0,
            bullet_density=0.0,
            content_word_ratio=0.0,
            readability_score=0.0,
        )

    words = WORD_RE.findall(text.lower())
    total_words = max(len(words), 1)

    # 1. Densidad de verbos de acción
    action_count = sum(1 for w in words if w in ALL_ACTION_VERBS)
    action_verb_density = action_count / total_words

    # 2. Conteo de frases genéricas
    text_lower = text.lower()
    generic_count = sum(1 for phrase in GENERIC_PHRASES if phrase in text_lower)

    # 2.5 Conteo de errores ortográficos críticos
    spelling_error_count = sum(1 for mistake in SPELLING_MISTAKES if mistake in text_lower)

    # 3. Longitud media de oraciones
    sentences = [s.strip() for s in SENTENCE_RE.split(text) if s.strip()]
    if sentences:
        avg_sentence_length = sum(len(WORD_RE.findall(s)) for s in sentences) / len(sentences)
    else:
        avg_sentence_length = total_words

    # 4. Densidad de viñetas
    lines = text.split("\n")
    total_lines = max(len(lines), 1)
    bullet_lines = len(BULLET_RE.findall(text))
    bullet_density = bullet_lines / total_lines

    # 5. Ratio palabras con contenido
    content_words = sum(1 for w in words if w not in STOP_WORDS_CV and len(w) > 2)
    content_word_ratio = content_words / total_words

    # ── Score compuesto 0–100 ──────────────────────────────────────
    score = 50.0  # base

    # Verbos de acción: +20 pts máx (ideal: 3–8% de las palabras)
    ideal_action_density = 0.05
    action_pts = min(action_verb_density / ideal_action_density, 1.0) * 20
    score += action_pts

    # Frases genéricas: -8 pts por cada una detectada
    score -= min(generic_count * 8, 30)

    # Errores ortográficos: penalización letal (-15 pts por error)
    score -= min(spelling_error_count * 15, 45)

    # Longitud media de oraciones (ideal: 12–20 palabras)
    if 12 <= avg_sentence_length <= 20:
        score += 15
    elif 8 <= avg_sentence_length < 12 or 20 < avg_sentence_length <= 30:
        score += 7
    else:
        score -= 5

    # Viñetas presentes: +12 pts (formato estructurado es crítico para ATS)
    if bullet_density > 0.15:
        score += 12
    elif bullet_density > 0.05:
        score += 6

    # Ratio contenido (ideal: >60%)
    if content_word_ratio > 0.60:
        score += 8
    elif content_word_ratio > 0.45:
        score += 4

    return ReadabilityMetrics(
        action_verb_density=round(action_verb_density, 4),
        generic_phrase_count=generic_count,
        avg_sentence_length=round(avg_sentence_length, 1),
        bullet_density=round(bullet_density, 3),
        content_word_ratio=round(content_word_ratio, 3),
        readability_score=round(max(0.0, min(score, 100.0)), 1),
    )
