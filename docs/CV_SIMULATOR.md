# 📋 ESPECIFICACIÓN TÉCNICA: SIMULADOR EXPLICABLE DE EVALUACIÓN DE CV
**Versión:** 2.0  
**Tipo:** PRD-Tech para IA Agent  
**Idioma:** Español (es-MX)  
**Fecha:** 2026-05-02

---

## 1. VISIÓN Y OBJETIVO DE NEGOCIO

**Producto:** Sistema determinista + IA híbrida que simula el proceso completo de evaluación de un CV por una empresa real (ATS + Reclutador + Mercado).

**Valor diferencial:** No es un "score mágico". Es un simulador **explicable** que justifica cada decisión con datos estructurados del mercado real.

**Usuario final:** Personas que buscan empleo tech (backend, frontend, data) que quieren saber *por qué* su CV falla y *qué* cambiar con datos, no opiniones.

**KPIs de éxito del sistema:**
- Precisión de parsing de CV (PDF/DOCX) a JSON estructurado: > 90% de campos clave extraídos.
- Correlación entre `ATS Score` del sistema y filtros reales (validado contra dataset): > 0.75.
- Tiempo de procesamiento end-to-end por CV: < 15 segundos.
- Tasa de accionabilidad de recomendaciones: 100% de sugerencias deben incluir texto original + texto propuesto + justificación.

---

## 2. ARQUITECTURA DE SISTEMA (VISTA DE ALTO NIVEL)

El sistema sigue una arquitectura de **microservicios lógicos** con separación estricta entre componentes deterministas (sin IA) y generativos (con IA).

```
┌─────────────────────────────────────────────────────────────────────┐
│                         CAPA DE PRESENTACIÓN                         │
│  Dashboard Web (React/Vue) | Radar de Skills | Comparador de Roles  │
└─────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      CAPA DE ORQUESTACIÓN (API)                      │
│  FastAPI / Node.js  →  Router de Fases  →  Cache (Redis)            │
│  Gestiona: colas, fallback de IA, rate limiting                     │
└─────────────────────────────────────────────────────────────────────┘
                                    │
        ┌───────────────────────────┼───────────────────────────┐
        ▼                           ▼                           ▼
┌──────────────┐         ┌──────────────────┐        ┌─────────────────┐
│   MOTOR DE   │         │   MOTOR DE IA    │        │   CAPA DE       │
│   REGLAS     │         │   HÍBRIDA        │        │   DATOS         │
│ (Determinista│         │ (Local + API)    │        │                 │
│              │         │                  │        │  PostgreSQL     │
│ • Parser     │         │ • Embeddings     │        │  (estructurado) │
│ • ATS Score  │         │ • Matching       │        │  Qdrant/Milvus  │
│ • Quality    │         │ • Recomendaciones│        │  (vectores)     │
│ • Diagnóstico│         │ • Generación CVs │        │  MinIO/S3       │
└──────────────┘         └──────────────────┘        │  (archivos)     │
                                                     └─────────────────┘
```

**Principio arquitectónico:** *"IA solo donde la lógica determinista no puede escalar; reglas donde la transparencia es obligatoria."*

---

## 3. STACK TECNOLÓGICO DEFINIDO

| Capa | Tecnología | Justificación |
|------|-----------|---------------|
| **API / Backend** | Python 3.11+ + FastAPI | Alto rendimiento, async nativo, ecosistema ML maduro |
| **Parser CV** | `pdfplumber` + `python-docx` + `spaCy` (es/en) | Extracción robusta de PDF nativos (no imágenes escaneadas en MVP) |
| **NLP Local** | `spaCy` + `SentenceTransformers` (`all-MiniLM-L6-v2`) | Embeddings sin costo de API, offline |
| **Vector DB** | Qdrant | Open source, buen rendimiento para búsqueda semántica de skills/roles |
| **DB Relacional** | PostgreSQL 15+ | Datos estructurados de CVs, ofertas, scores históricos |
| **Cache / Colas** | Redis | Cache de embeddings, rate limiting de APIs externas |
| **IA Generativa** | Groq API (Llama 3/Mixtral) | Principal. Fallback: Mistral AI API |
| **Frontend** | React 18 + Tailwind + Recharts | Dashboard interactivo, radar charts |
| **Almacenamiento** | MinIO (local) / AWS S3 (prod) | PDFs originales y datasets |
| **Contenerización** | Docker + Docker Compose | Entorno reproducible para IA agent |

---

## 4. MODELO DE DATOS (CONTRATOS ESTRICTOS)

### 4.1 Entrada: CV Procesado (`ParsedCV`)
```json
{
  "cv_id": "uuid",
  "raw_text": "string (texto completo extraído)",
  "file_type": "pdf | docx",
  "extracted_at": "ISO8601",
  "sections": {
    "contact": { "name": "...", "email": "...", "phone": "...", "location": "..." },
    "summary": "string",
    "experience": [
      {
        "company": "string",
        "role": "string",
        "start_date": "YYYY-MM",
        "end_date": "YYYY-MM | present",
        "description": "string (texto crudo)",
        "technologies": ["python", "django"],
        "has_metrics": true,
        "metric_indicators": ["aumentó", "redujo", "mejoró", "%", "millones", "k"]
      }
    ],
    "education": [...],
    "skills": {
      "raw": ["Python", "Django", "AWS"],
      "normalized": ["python", "django", "amazon_web_services"]
    },
    "languages": [...],
    "certifications": [...]
  },
  "parsing_confidence": 0.92,
  "parsing_errors": []
}
```

### 4.2 Dataset Interno: Oferta Laboral (`JobPosting`)
```json
{
  "job_id": "uuid",
  "source": "linkedin | indeed | occ_mundial | manual",
  "role_category": "backend | frontend | data_engineer | data_scientist | devops | mobile",
  "role_level": "junior | mid | senior | lead",
  "title_raw": "string",
  "company": "string",
  "location": "string | remote",
  "required_skills": ["python", "postgresql", "docker"],
  "optional_skills": ["kubernetes", "aws"],
  "min_years_experience": 3,
  "preferred_years": 5,
  "education_required": "string | null",
  "description_vector": [0.12, -0.05, ...],
  "posted_at": "ISO8601",
  "scraped_at": "ISO8601",
  "is_active": true
}
```

### 4.3 Dataset Interno: CV Sintético (`SyntheticCV`)
```json
{
  "cv_id": "uuid",
  "generation_method": "groq_llm",
  "target_role": "backend",
  "target_level": "mid",
  "quality_label": "high | medium | low | generic_ai | buggy",
  "content": { "mismo esquema que ParsedCV.sections" },
  "intentional_issues": [
    { "type": "no_metrics", "severity": "high", "location": "experience[0].description" },
    { "type": "buzzword_stuffing", "severity": "medium", "location": "summary" }
  ],
  "expected_ats_score_range": [30, 45],
  "validation_status": "pending | validated | rejected"
}
```

### 4.4 Salida: Evaluación Completa (`CVAssessment`)
```json
{
  "assessment_id": "uuid",
  "cv_id": "uuid",
  "job_id": "uuid | null",
  "generated_at": "ISO8601",
  "ats_score": {
    "total": 68,
    "breakdown": {
      "keyword_match": 75,
      "experience_years": 60,
      "structure_quality": 85,
      "readability": 52
    },
    "explanation": "string (legible por humanos)"
  },
  "market_match": {
    "top_matching_roles": [
      { "role_category": "backend", "match_percent": 82, "level": "mid" }
    ],
    "skill_gaps": ["kubernetes", "microservices"],
    "overskilled_in": ["jquery", "php"]
  },
  "quality_analysis": {
    "has_metrics": false,
    "metric_score": 15,
    "specificity_score": 40,
    "coherence_score": 88,
    "generic_language_score": 72,
    "red_flags": ["uso excesivo de 'responsable de'", "sin resultados cuantificables"]
  },
  "recommendations": [
    {
      "category": "metrics | specificity | structure | skills",
      "priority": "critical | high | medium | low",
      "original_text": "Fui responsable del desarrollo backend",
      "proposed_text": "Desarrollé APIs REST que soportaron 10k req/s, reduciendo latencia en 40%",
      "rationale": "El texto original es genérico y no demuestra impacto. Las métricas aumentan la probabilidad de pasar ATS en un 35%."
    }
  ],
  "simulated_decision": {
    "verdict": "rejected | potential | strong_candidate",
    "confidence": 0.85,
    "recruiter_explanation": "string (tono humano, tipo reclutador)"
  }
}
```

---

## 5. COMPONENTES DEL SISTEMA (ESPECIFICACIÓN DETALLADA)

### 5.1 COMPONENTE: CV Parser Engine (`/services/parser`)

**Responsabilidad:** Transformar archivo PDF/DOCX → `ParsedCV`.

**Reglas de negocio:**
- **Extracción de texto:** Usar `pdfplumber` para tablas y texto flotante. Si el PDF es imagen escaneada (OCR needed), retornar `parsing_errors: ["ocr_required"]` y NO procesar en MVP.
- **Detección de secciones:** Usar regex + spaCy NER para identificar: `experience`, `education`, `skills`, `summary`, `contact`.
- **Normalización de skills:** Mapear contra `SKILL_DICTIONARY` (ver 5.5). Si un skill no está en el diccionario, guardar el raw y marcar `normalized: null`.
- **Detección de métricas:** Regex para números, porcentajes, monedas, seguido de palabras clave de impacto ("aumentó", "redujo", "optimizó", "escaló").

**Input:** Archivo binario (PDF/DOCX) + `user_id`.
**Output:** Objeto `ParsedCV`.
**Criterio de aceptación:** Debe parsear correctamente 90%+ de 50 CVs reales de prueba.

---

### 5.2 COMPONENTE: ATS Scoring Engine (`/services/ats_scorer`)

**Responsabilidad:** Simular filtros ATS deterministas. **Sin IA.**

**Algoritmo:**
```
ATS_TOTAL = (
  keyword_match * 0.35 +
  experience_years * 0.25 +
  structure_quality * 0.20 +
  readability * 0.20
)
```

**Sub-módulos:**

| Sub-módulo | Lógica | Explicabilidad |
|-----------|--------|----------------|
| `keyword_match` | Intersección de `skills.normalized` vs `JobPosting.required_skills`. Bonus por `optional_skills`. | Lista exacta de hits y misses. |
| `experience_years` | Suma de duración en `experience`. Comparar contra `min_years` y `preferred_years`. | "Requiere 3 años, CV tiene 2.5 años." |
| `structure_quality` | Checklist: ¿Tiene contacto? ¿Tiene experience? ¿Tiene skills? ¿Las fechas son coherentes (sin overlap imposible)? | Lista de checks pass/fail. |
| `readability` | Métricas de texto: longitud promedio de oración, densidad de buzzwords (lista negra), uso de voz pasiva. | Score numérico con ejemplos de frases problemáticas. |

**Input:** `ParsedCV` + `JobPosting` (opcional; si no se provee, usa perfil genérico del rol).
**Output:** Objeto `ats_score` dentro de `CVAssessment`.

---

### 5.3 COMPONENTE: Job Matching Engine (`/services/matcher`)

**Responsabilidad:** Comparar CV contra el mercado laboral real.

**Arquitectura híbrida:**
1. **Filtro determinista (pre-filter):** Roles donde `required_skills` tienen >50% match con CV.
2. **Ranking semántico (IA local):** Para los roles filtrados, calcular embedding de:
   - Vector del CV: concatenar `summary + experience_descriptions + skills`.
   - Vector de la oferta: `title_raw + description`.
   - Usar `SentenceTransformers` (modelo `all-MiniLM-L6-v2`).
   - Similaridad coseno entre vectores.
3. **Clasificación de nivel:** Basado en años de experiencia vs `min_years` / `preferred_years` de cada oferta.

**Input:** `ParsedCV` + `limit: int` (default 5).
**Output:** Array de `market_match.top_matching_roles` ordenado por `match_percent`.

---

### 5.4 COMPONENTE: Quality & Specificity Analyzer (`/services/quality_analyzer`)

**Responsabilidad:** Evaluar la calidad intrínseca del CV, independiente del rol.

**Métricas deterministas (sin IA):**

| Métrica | Cálculo | Rango |
|---------|---------|-------|
| `has_metrics` | Booleano global + score por sección | 0-100 |
| `metric_score` | Cantidad de indicadores numéricos / cantidad de bullets de experiencia | 0-100 |
| `specificity_score` | Inversamente proporcional a palabras genéricas ("varios", "diferentes", "algunos", "etcétera") | 0-100 |
| `coherence_score` | Detección de inconsistencias: skill mencionado en experiencia pero no en skills, fechas imposibles, títulos de rol inconsistentes con tecnologías | 0-100 |
| `generic_language_score` | Frecuencia de frases genéricas predefinidas ("responsable de", "trabajo en equipo", "proactivo") | 0-100 (menor es mejor) |

**Red flags:** Lista acumulativa de problemas específicos encontrados.

**Input:** `ParsedCV`.
**Output:** Objeto `quality_analysis`.

---

### 5.5 COMPONENTE: Recommendation Engine (`/services/recommender`)

**Responsabilidad:** Generar mejoras accionables.

**Arquitectura de dos etapas:**

**Etapa 1 - Diagnóstico (Reglas):**
Identificar qué secciones necesitan mejora basado en:
- `quality_analysis.red_flags`
- `ats_score.breakdown` (items < 60 puntos)
- `market_match.skill_gaps`

**Etapa 2 - Generación (IA API - Groq):**
Para cada problema identificado, enviar a Groq un prompt estructurado:

```json
{
  "task": "rewrite_bullet",
  "context": {
    "original_text": "Fui responsable del desarrollo backend",
    "role": "backend developer",
    "technologies": ["python", "django"],
    "issue_type": "no_metrics"
  },
  "constraints": [
    "Máximo 25 palabras",
    "Incluir al menos 1 métrica cuantificable",
    "Usar verbo de acción al inicio",
    "Mantener tecnologías mencionadas"
  ]
}
```

**Fallback:** Si Groq falla (rate limit / timeout), usar plantillas predefinidas por tipo de issue.

**Input:** `ParsedCV` + `quality_analysis` + `ats_score`.
**Output:** Array de `recommendations`.

---

### 5.6 COMPONENTE: Decision Simulator (`/services/decision_simulator`)

**Responsabilidad:** Síntesis final tipo "reclutador".

**Lógica determinista:**
```
IF ats_score.total < 40 → "rejected"
IF ats_score.total >= 40 AND quality_analysis.coherence_score < 50 → "rejected"
IF ats_score.total >= 40 AND ats_score.total < 75 → "potential"
IF ats_score.total >= 75 AND quality_analysis.has_metrics → "strong_candidate"
ELSE → "potential"
```

**Explicación tipo reclutador:** Generada vía Groq con prompt de few-shot, usando como contexto todos los scores y recomendaciones. Debe tener tono profesional pero directo.

**Input:** `CVAssessment` completo (sin `simulated_decision`).
**Output:** Objeto `simulated_decision`.

---

### 5.7 COMPONENTE: Skill Dictionary Manager (`/services/skill_dictionary`)

**Responsabilidad:** Mantener el diccionario maestro de tecnologías.

**Estructura:**
```json
{
  "skill_id": "python",
  "aliases": ["py", "python3", "python 3"],
  "category": "language",
  "related_to": ["django", "fastapi", "flask"],
  "market_demand_score": 95
}
```

**Origen:** Inicialmente seed manual de top 500 skills tech. Luego, derivación automática del dataset de ofertas (frecuencia de aparición).

---

## 6. FLUJO DE DATOS END-TO-END

```
1. Usuario sube CV (PDF)
   │
   ▼
2. [Parser] → ParsedCV
   │    └─ Si error → retorna 422 con detalle
   ▼
3. [ATS Scorer] + [Quality Analyzer] (paralelizables)
   │    ├─ ATS Score (con/sin JobPosting target)
   │    └─ Quality Analysis
   ▼
4. [Job Matcher] (depende de ParsedCV)
   │    └─ Market Match
   ▼
5. [Recommender] (depende de 3 y 4)
   │    └─ Recommendations
   ▼
6. [Decision Simulator] (depende de todo lo anterior)
   │    └─ Simulated Decision
   ▼
7. Persistencia en PostgreSQL + Cache en Redis
   ▼
8. Respuesta al Frontend → Renderización de Dashboard
```

**Nota de performance:** Los pasos 3 pueden ejecutarse en paralelo usando `asyncio.gather()` o colas de Celery si se escala.

---

## 7. PLAN DE IMPLEMENTACIÓN POR FASES

### 🔷 FASE 0 — Infraestructura y Arquitectura Base (Semana 1)
**Objetivo:** Tener un entorno donde cualquier IA agente pueda desarrollar sin configurar nada.

| Tarea | Entregable | Criterio de Aceptación |
|-------|-----------|------------------------|
| 0.1 Setup Docker Compose | `docker-compose.yml` con PostgreSQL, Redis, Qdrant, MinIO, API FastAPI | `docker compose up` levanta todo sin errores |
| 0.2 Estructura de carpetas | Monorepo: `/api`, `/frontend`, `/models`, `/datasets`, `/notebooks` | Documentado en `README.md` |
| 0.3 Esquema DB | Migraciones SQL (Alembic) para todas las tablas | Tests de integración pasan |
| 0.4 Skill Dictionary Seed | JSON con 500 skills tech categorizados | Carga exitosa en DB |

---

### 🔷 FASE 1 — Datos y Fundamentos (Semanas 2-3)
**Objetivo:** Dataset controlado + realista. **Bloqueante para todo lo demás.**

| Tarea | Entregable | Detalle Técnico |
|-------|-----------|-----------------|
| 1.1 Generador de CVs Sintéticos | Script `generate_synthetic_cvs.py` | Usa Groq API. Genera 100 CVs por categoría (high/medium/low/generic/buggy). Guarda en PostgreSQL con `validation_status`. |
| 1.2 Generador de CVs Defectuosos | Sub-módulo en script anterior | Prompts específicos para crear issues intencionales. |
| 1.3 Scraper de Ofertas | Script `scrape_jobs.py` | Fuentes: LinkedIn, Indeed, OCC Mundial. Estructura: `JobPosting`. Frecuencia: batch semanal. |
| 1.4 Dataset de Ofertas inicial | 500 ofertas activas en DB | Mínimo 100 por categoría de rol. |
| 1.5 Generación de embeddings de ofertas | Script `embed_jobs.py` | Precalcula vectores con SentenceTransformers, guarda en Qdrant. |

**Validación cruzada:** 20% de CVs sintéticos deben ser revisados manualmente para confirmar que `quality_label` y `expected_ats_score_range` son coherentes.

---

### 🔷 FASE 2 — CV Parser Engine (Semana 4)
**Objetivo:** Extracción robusta PDF → JSON.

| Tarea | Entregable |
|-------|-----------|
| 2.1 Extracción de texto crudo | Endpoint `POST /parser/extract` |
| 2.2 Detección de secciones | Clase `SectionDetector` con spaCy |
| 2.3 Normalización de skills | Integración con Skill Dictionary |
| 2.4 Detección de métricas | Regex engine + lista de indicadores |
| 2.5 Tests de regresión | 50 CVs reales de prueba con expected output |

---

### 🔷 FASE 3 — Motor ATS (Semana 5)
**Objetivo:** Scoring determinista con explicabilidad total.

| Tarea | Entregable |
|-------|-----------|
| 3.1 Keyword matcher | `KeywordMatcher` con pesos por skill |
| 3.2 Experience calculator | `ExperienceCalculator` (manejo de fechas, overlaps) |
| 3.3 Structure validator | `StructureValidator` (checklist) |
| 3.4 Readability analyzer | `ReadabilityAnalyzer` (buzzwords, voz pasiva) |
| 3.5 Composición de score | `ATSScorer` con fórmula ponderada |
| 3.6 Explicador automático | Generador de texto explicativo a partir del breakdown |

---

### 🔷 FASE 4 — Job Matching Engine (Semana 6)
**Objetivo:** Matching CV vs Mercado.

| Tarea | Entregable |
|-------|-----------|
| 4.1 Pre-filter determinista | Filtro por skills y años |
| 4.2 Embedding de CVs | `CVEmbedder` con SentenceTransformers |
| 4.3 Búsqueda semántica | Query a Qdrant con vector del CV |
| 4.4 Clasificación de nivel | Lógica de nivel basada en años |
| 4.5 Skill gap analyzer | Diferencia entre skills del CV y skills del rol |

---

### 🔷 FASE 5 — Quality & Specificity Analyzer (Semana 6, paralelo a 4)
**Objetivo:** Evaluar calidad intrínseca.

| Tarea | Entregable |
|-------|-----------|
| 5.1 Métricas detector | Contador de indicadores numéricos |
| 5.2 Specificity scorer | Contador de palabras genéricas |
| 5.3 Coherence checker | Validación de consistencia interna |
| 5.4 Generic language scorer | Frecuencia de frases de lista negra |
| 5.5 Red flag accumulator | Consolidador de problemas |

---

### 🔷 FASE 6 — Motor de Recomendaciones (Semana 7)
**Objetivo:** Mejoras accionables con IA controlada.

| Tarea | Entregable |
|-------|-----------|
| 6.1 Diagnóstico por reglas | `RuleDiagnoser` (mapeo problema → sección) |
| 6.2 Prompt builder para Groq | `GroqPromptBuilder` con templates estructurados |
| 6.3 Generador de reescrituras | `RewriteGenerator` con validación de constraints |
| 6.4 Fallback a templates | `TemplateFallback` para cuando Groq no responde |
| 6.5 Sistema de cache | Cachear reescrituras por tipo de issue en Redis |

---

### 🔷 FASE 7 — Simulación de Decisión (Semana 8)
**Objetivo:** Output final tipo reclutador.

| Tarea | Entregable |
|-------|-----------|
| 7.1 Lógica de veredicto | `VerdictEngine` (determinista) |
| 7.2 Generador de explicaciones | `RecruiterExplainer` vía Groq few-shot |
| 7.3 Ensamblaje de assessment | `AssessmentAssembler` que consolida todo en `CVAssessment` |

---

### 🔷 FASE 8 — Visualización y UX (Semanas 9-10)
**Objetivo:** Dashboard interactivo.

| Tarea | Entregable |
|-------|-----------|
| 8.1 Upload de CV | Componente drag-and-drop |
| 8.2 Dashboard de resultados | Vista de `CVAssessment` completo |
| 8.3 Radar de skills | Chart comparando CV vs Rol vs Mercado |
| 8.4 Comparador de roles | Selector para comparar CV contra múltiples roles |
| 8.5 Vista de recomendaciones | Side-by-side original vs propuesto |

---

### 🔷 FASE 9 — Optimización y Producción (Semana 11)
**Objetivo:** Sistema robusto y escalable.

| Tarea | Entregable |
|-------|-----------|
| 9.1 Rate limiting y fallback de IA | Circuit breaker para Groq → Mistral |
| 9.2 Cache agresivo | Redis para embeddings y reescrituras frecuentes |
| 9.3 Procesamiento batch | Cola para procesar múltiples CVs |
| 9.4 Logging y observabilidad | Structured logging, métricas básicas |
| 9.5 Tests E2E | Flujo completo automatizado |

---

## 8. PROMPTS DE IA GENERATIVA (PARA GROQ)

### Prompt: Generación de CV Sintético
```text
Eres un generador de CVs profesionales para desarrolladores de software.
Genera un CV en formato JSON válido para un {target_role} de nivel {target_level}.
Calidad objetivo: {quality_label}.
Si quality_label es "buggy", incluye intencionalmente: sin métricas, lenguaje genérico, buzzwords.
Si quality_label es "high", incluye métricas cuantificables, tecnologías específicas, logros medibles.
Estructura JSON obligatoria: [pegar esquema SyntheticCV.content].
Solo responde con el JSON, sin markdown.
```

### Prompt: Reescritura de Bullet Point
```text
Tarea: Mejora el siguiente bullet point de un CV de {role}.
Original: "{original_text}"
Tecnologías relevantes: {technologies}
Problema detectado: {issue_type}

Instrucciones:
1. Usa un verbo de acción fuerte al inicio.
2. Incluye al menos una métrica cuantificable (%, tiempo, dinero, escala).
3. Menciona tecnologías específicas si aplica.
4. Máximo 25 palabras.
5. Mantén la verosimilitud profesional.

Responde SOLO con el texto mejorado, sin comillas ni explicaciones.
```

### Prompt: Explicación tipo Reclutador
```text
Eres un reclutador tech senior. Escribe una explicación de 3-4 oraciones para un candidato sobre por qué su CV recibió el veredicto "{verdict}".
Datos del CV:
- ATS Score: {ats_score.total}/100
- Problemas principales: {red_flags}
- Match con rol deseado: {top_match_percent}%

Tono: Profesional, directo, constructivo. No uses jerga técnica excesiva.
```

---

## 9. CRITERIOS DE ACEPTACIÓN GLOBALES

Antes de dar por terminada cualquier fase, debe cumplirse:

1. **Tests unitarios:** Cobertura mínima 70% en lógica de negocio.
2. **Contratos de API:** Todos los endpoints documentados con OpenAPI/Swagger.
3. **Datos de prueba:** Cada componente debe tener fixtures de prueba basados en datos sintéticos.
4. **Explicabilidad:** Ningún score puede ser devuelto sin su breakdown y justificación.
5. **Independencia de IA:** El sistema debe funcionar (con degradación controlada) si las APIs de IA están caídas, usando reglas y templates.

---

## 10. RIESGOS Y MITIGACIONES

| Riesgo | Probabilidad | Impacto | Mitigación |
|--------|-------------|---------|------------|
| Groq API no disponible / rate limit | Media | Alto | Fallback a Mistral. Templates locales para reescrituras. Cache Redis. |
| PDFs escaneados / imágenes | Alta | Medio | MVP rechaza con mensaje claro. Fase futura: integrar OCR (Tesseract/EasyOCR). |
| Dataset de ofertas obsoleto | Media | Medio | Scraper automatizado semanal. Timestamp de freshness en cada oferta. |
| Sesgo en CVs sintéticos | Media | Medio | Validación manual del 20%. Diversidad de roles y niveles. |
| Over-engineering de IA | Alta | Alto | Principio: "Reglas primero, IA solo si escala mal". |

---

## 11. CHECKLIST PARA LA IA AGENTE QUE DESARROLLE

Al iniciar, la IA debe:

- [ ] Leer `docker-compose.yml` y levantar la infraestructura.
- [ ] Ejecutar migraciones de base de datos.
- [ ] Cargar el seed de Skill Dictionary.
- [ ] Verificar conectividad con Groq API (y configurar fallback si no hay créditos).
- [ ] Correr tests de la Fase actual antes de empezar la siguiente.
- [ ] No implementar OCR en el MVP (rechazar PDFs escaneados con error claro).
- [ ] Mantener todos los prompts de IA en archivos `.j2` o `.txt` separados (no hardcodeados en el código).
- [ ] Documentar decisiones técnicas en `/docs/adr/` (Architecture Decision Records).

---

## 12. DIRECTRICES DE DESARROLLO PARA IA AGENT

### 12.1 Principios de código
- **Explicit over implicit:** Todo contrato de datos debe estar tipado (Pydantic v2).
- **Fail fast, explain always:** Si algo falla, retornar error estructurado con `error_code`, `message`, `suggestion`.
- **No magic numbers:** Todo peso, umbral o threshold debe ser configurable vía variables de entorno o tabla de config en DB.
- **Idempotencia:** Los endpoints de scoring deben ser idempotentes para el mismo CV (mismo input = mismo output, salvo que el modelo de datos cambie).

### 12.2 Estructura de carpetas sugerida
```
project-root/
├── api/
│   ├── app/
│   │   ├── main.py
│   │   ├── routers/
│   │   ├── services/
│   │   │   ├── parser/
│   │   │   ├── ats_scorer/
│   │   │   ├── matcher/
│   │   │   ├── quality_analyzer/
│   │   │   ├── recommender/
│   │   │   ├── decision_simulator/
│   │   │   └── skill_dictionary/
│   │   ├── models/          # Pydantic schemas
│   │   ├── core/            # Config, logging, exceptions
│   │   └── prompts/         # Templates de IA (.j2)
│   ├── tests/
│   ├── alembic/             # Migraciones
│   └── Dockerfile
├── frontend/
│   ├── src/
│   └── Dockerfile
├── datasets/
│   ├── synthetic_cvs/
│   ├── job_postings/
│   └── skill_dictionary/
├── notebooks/               # EDA, validación
├── docs/
│   └── adr/                 # Architecture Decision Records
├── docker-compose.yml
└── README.md
```

### 12.3 Variables de entorno obligatorias
```bash
# Base de datos
DATABASE_URL=postgresql://user:pass@postgres:5432/cv_simulator

# Vector DB
QDRANT_URL=http://qdrant:6333

# Cache
REDIS_URL=redis://redis:6379/0

# IA Generativa
GROQ_API_KEY=sk-...
GROQ_MODEL=llama3-70b-8192
MISTRAL_API_KEY=sk-...  # Fallback
MISTRAL_MODEL=mistral-large-latest

# Almacenamiento
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=...
MINIO_SECRET_KEY=...
MINIO_BUCKET=cvs

# App
ENV=development
LOG_LEVEL=INFO
MAX_CV_SIZE_MB=10
```

### 12.4 Convenciones de nombrado
- **Clases de servicio:** `{Nombre}Service` (ej: `ATSScorerService`)
- **Schemas Pydantic:** `{Nombre}Schema` o `{Nombre}DTO`
- **Prompts:** `{task}_{entity}.j2` (ej: `rewrite_bullet_experience.j2`)
- **Tests:** `test_{modulo}_{escenario}.py`

---

*Documento generado para ejecución por IA Agent. Mantener sincronizado con el estado real del repositorio.*
