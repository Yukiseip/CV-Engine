# Yukisei CV Engine

> **AI Recruitment Intelligence Platform — Motor multi-agente para análisis, evaluación y diagnóstico profesional de CVs.**

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## ¿Qué es Yukisei CV Engine?

Yukisei CV Engine es una **plataforma de inteligencia de reclutamiento basada en IA multi-agente** que simula el proceso completo de evaluación de un candidato. El sistema orquesta múltiples agentes especializados que colaboran mediante un contexto compartido:

- **Multi-Agent Orchestrator** — Coordina agentes especializados (Parser, ATS, RAG, Recruiter, Critic).
- **ATS Scoring** con desglose en 4 dimensiones ponderadas (Keywords, Experiencia, Estructura, Legibilidad).
- **RAG Pipeline** — Retrieval-Augmented Generation con Qdrant para matching semántico contra el mercado laboral.
- **Critic Agent** — Detecta inconsistencias, skill inflation, buzzwords y red flags reales.
- **Recruiter Simulator** — Veredicto estratégico con posicionamiento de mercado y seniority estimado.
- **Análisis de calidad semántica** — Métricas de especificidad, lenguaje de acción y cuantificación de impacto.
- **Enriquecimiento con IA generativa** vía Groq (LLaMA-3.3-70B) con fallback a Mistral.
- **Recomendaciones accionables** ordenadas por prioridad (`CRITICAL → HIGH → MEDIUM → LOW`).
- **Compatibilidad de skills** — qué tienes vs qué te falta para el rol objetivo.

---

## Galería de Demostración

A continuación, ejemplos del **Dashboard Enterprise** y el análisis en diferentes escenarios:

### Interfaz Principal
![Interfaz Principal](./images-demo/interfaz.png)

### Ejemplos de Evaluación
| **CV Alto Rendimiento** | **CV Medio** | **CV Bajo Rendimiento** |
|:---:|:---:|:---:|
| ![CV Alto](./images-demo/cv_alto.png) | ![CV Medio](./images-demo/cv_medio.png) | ![CV Bajo 1](./images-demo/cv_bajo.png) |
| *Análisis de un CV Senior estructurado* | *Análisis con áreas de oportunidad claras* | *Detección de problemas estructurales severos* |

> *Imagen adicional de CV bajo rendimiento:* ![CV Bajo 2](./images-demo/cv_bajo2.png)

---

## Arquitectura del Sistema — V2 Multi-Agent

```
[ Frontend React 19 + TypeScript ]
          ↓
[ Assessment Orchestrator ]  ←  Coordina el pipeline
          ↓
 ┌─────────────────────────┐
 │     AGENTS (V2)         │
 ├─────────────────────────┤
 │ Parser Agent            │  ← Extracción semántica PDF/DOCX
 │ ATS Agent               │  ← Scoring determinístico
 │ RAG Agent               │  ← Retrieval + Qdrant VectorDB
 │ Recruiter Agent         │  ← Simulación de reclutador
 │ Critic Agent            │  ← Detección de inconsistencias
 └─────────────────────────┘
          ↓
[ Shared Context Memory ]
          ↓
[ Structured Final Assessment ]
```

### Estructura del Proyecto

```
yukisei-cv-engine/
├── api/                          # Backend — FastAPI
│   ├── app/
│   │   ├── core/                 # Infraestructura transversal
│   │   │   ├── config.py         # Settings centralizados (Pydantic Settings)
│   │   │   ├── database.py       # SQLAlchemy async engine
│   │   │   ├── exceptions.py     # Jerarquía de errores del dominio
│   │   │   ├── logging.py        # Logging estructurado (structlog)
│   │   │   ├── rate_limiter.py   # Rate limiting por IP (hora + día)
│   │   │   ├── redis_client.py   # Redis singleton + CacheKeys
│   │   │   └── security.py       # Sanitización, validación y hashing
│   │   ├── models/               # Contratos Pydantic v2
│   │   │   └── cv_schemas.py     # ParsedCV, CVAssessment, ATSScore, etc.
│   │   ├── routers/              # Capa HTTP
│   │   │   ├── health_router.py
│   │   │   ├── cv_router.py
│   │   │   └── assessment_router.py
│   │   ├── services/             # Lógica de negocio
│   │   │   ├── agents/           # Agentes especializados (V2)
│   │   │   │   ├── base_agent.py      # Contrato BaseAgent
│   │   │   │   ├── parser_agent.py
│   │   │   │   ├── ats_agent.py
│   │   │   │   ├── rag_agent.py
│   │   │   │   ├── recruiter_agent.py
│   │   │   │   └── critic_agent.py
│   │   │   ├── orchestrator/     # Orquestador multi-agente
│   │   │   │   └── orchestrator.py
│   │   │   ├── inference/        # Model routing (Groq/Mistral/Local)
│   │   │   ├── parser/           # Extracción semántica PDF/DOCX
│   │   │   ├── scorer/           # ATS Scoring determinístico
│   │   │   ├── matcher/          # Matching semántico con Qdrant
│   │   │   ├── recommender/      # Enriquecimiento con LLM
│   │   │   ├── decision_simulator/ # Veredicto de reclutador
│   │   │   ├── quality_analyzer/   # Métricas de legibilidad
│   │   │   └── skill_dictionary/   # Diccionario de skills con aliases
│   │   ├── mcp/                  # Model Context Protocol tools
│   │   ├── prompts/              # Templates Jinja2 para LLMs
│   │   └── main.py               # Entry point FastAPI
│   ├── alembic/                  # Migraciones de base de datos
│   ├── tests/                    # Suite pytest
│   ├── Dockerfile                # Multi-stage build optimizado
│   └── requirements.txt
│
├── frontend/                     # Frontend — React 19 + TypeScript + Vite
│   └── src/
│       ├── App.tsx               # Componente principal
│       ├── index.css             # Design system (glassmorphism, dark mode)
│       └── main.tsx
│
├── scripts/                      # Data pipelines y utilidades
│   ├── embed_jobs.py             # Indexar ofertas en Qdrant
│   └── generate_synthetic_cvs.py
│
├── datasets/                     # Datos de entrenamiento (ignorados por git)
├── docs/                         # Documentación técnica
├── docker-compose.yml            # Orquestación completa de servicios
├── .env.example                  # Plantilla de variables de entorno
└── mejoras_cv.md                 # Roadmap V2 — Multi-Agent Architecture
```

### Capas de la Arquitectura Backend

| Capa | Directorio | Responsabilidad |
|------|-----------|-----------------|
| **Presentación** | `routers/` | Validación HTTP, serialización, rate limiting |
| **Orquestación** | `services/orchestrator/` | Coordinación de agentes y contexto compartido |
| **Agentes** | `services/agents/` | Lógica especializada por agente |
| **Dominio** | `models/` | Contratos de datos y reglas de negocio |
| **Infraestructura** | `core/` | DB, Redis, logging, seguridad |

---

## Stack Tecnológico

### Backend
| Tecnología | Uso |
|-----------|-----|
| **FastAPI 0.109+** | Framework HTTP async |
| **Pydantic v2** | Validación y serialización de datos |
| **SQLAlchemy 2 (async)** | ORM para PostgreSQL |
| **Redis** | Rate limiting y cache semántico |
| **Qdrant** | Vector DB para RAG y matching semántico |
| **spaCy** | NLP para extracción de entidades (es + en) |
| **sentence-transformers** | Embeddings semánticos (`all-MiniLM-L6-v2`) |
| **Groq (LLaMA-3.3-70B)** | IA generativa — modelo principal |
| **Mistral** | Fallback de IA generativa |
| **structlog** | Logging estructurado en JSON |

### Frontend
| Tecnología | Uso |
|-----------|-----|
| **React 19 + TypeScript** | UI framework |
| **Vite 8** | Build tool y dev server |
| **Framer Motion** | Animaciones y transiciones |
| **Recharts** | Visualización de métricas |
| **Lucide React** | Sistema de iconos |

### Infraestructura
| Servicio | Puerto Local | Descripción |
|---------|-------------|-------------|
| **FastAPI** | `8000` | API REST + Docs (`/docs`) |
| **React/Vite** | `3001` (Docker) / `5173` (dev local) | Frontend |
| **PostgreSQL 15** | `5433` | Base de datos relacional |
| **Redis 7** | `6380` | Cache y rate limiting |
| **Qdrant** | `6333` | Vector DB para RAG |
| **MinIO** | `9000` (API) / `9001` (Console) | Object storage para CVs |

> Los puertos locales difieren del estándar porque existen otros proyectos corriendo en paralelo.

---

## Requisitos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) 24+ y [Docker Compose](https://docs.docker.com/compose/) 2.20+
- **Solo para desarrollo local (sin Docker):**
  - Node.js 20+ y npm 10+
  - Python 3.11+
  - `libmagic` instalado en el sistema

---

## Inicio Rápido con Docker (Recomendado)

### 1. Clonar el repositorio

```bash
git clone https://github.com/Yukiseip/CV-Engine.git
cd CV-Engine
```

### 2. Configurar variables de entorno

```bash
# Windows (PowerShell)
copy .env.example .env

# macOS/Linux
cp .env.example .env
```

Edita `.env` y configura como mínimo:

```env
GROQ_API_KEY=gsk_tu_clave_real_de_groq
POSTGRES_PASSWORD=una_contraseña_segura
MINIO_SECRET_KEY=una_contraseña_segura
```

> **Obtén tu clave Groq gratuita en:** https://console.groq.com

### 3. Levantar todos los servicios

```bash
docker compose up -d
```

> **Nota:** El primer inicio tarda entre **2 a 5 minutos** mientras Docker descarga las imágenes y la API carga los modelos de embeddings y spaCy. El frontend puede aparecer antes.

### 4. Verificar estado

```bash
# Estado de todos los contenedores
docker compose ps

# Health check de la API (esperar hasta que devuelva "healthy")
curl http://localhost:8000/api/v1/health
```

### 5. Acceder a los servicios

| Servicio | URL |
|---------|-----|
| 🎨 **Frontend** | http://localhost:3001 |
| 📡 **API Docs (Swagger)** | http://localhost:8000/docs |
| 🗄️ **MinIO Console** | http://localhost:9001 |

### 6. Detener los servicios

```bash
# Detener sin eliminar datos
docker compose stop

# Detener y eliminar contenedores (datos persistidos en volúmenes)
docker compose down

# Eliminar también los volúmenes (reset completo)
docker compose down -v
```

---

## Desarrollo Local (Sin Docker)

> Útil cuando necesitas hot-reload rápido o debuggear directamente.
> Requiere tener PostgreSQL, Redis y Qdrant corriendo (puedes levantar solo la infra con Docker).

### Levantar solo la infraestructura

```bash
# Levanta solo BD, Redis, Qdrant y MinIO (sin API ni frontend)
docker compose up -d postgres redis qdrant minio
```

### Backend (Terminal 1)

```bash
# Desde la raíz del proyecto
cd api

# Crear entorno virtual
python -m venv .venv

# Activar entorno virtual
.venv\Scripts\activate       # Windows (PowerShell)
source .venv/bin/activate    # macOS/Linux

# Instalar dependencias
pip install -r requirements.txt

# Instalar modelos spaCy (solo la primera vez)
python -m spacy download es_core_news_md
python -m spacy download en_core_web_md

# Copiar variables de entorno para desarrollo local
# Asegúrate de que DATABASE_URL, REDIS_URL y QDRANT_URL apunten a localhost con los puertos correctos:
# DATABASE_URL=postgresql+asyncpg://cvuser:cvpassword@localhost:5433/cv_simulator
# REDIS_URL=redis://localhost:6380/0
# QDRANT_URL=http://localhost:6333

# Iniciar servidor con hot-reload
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

La documentación interactiva estará en: **http://localhost:8000/docs**

### Frontend (Terminal 2)

```bash
# Desde la raíz del proyecto
cd frontend

# Instalar dependencias (solo la primera vez)
npm install

# Iniciar servidor de desarrollo con hot-reload
npm run dev
```

La aplicación estará en: **http://localhost:5173**

### Variables de entorno para desarrollo local

Al desarrollar sin Docker, actualiza estas variables en tu `.env` para apuntar a `localhost`:

```env
# Desarrollo local — servicios levantados por Docker (infra only)
DATABASE_URL=postgresql+asyncpg://cvuser:cvpassword@localhost:5433/cv_simulator
REDIS_URL=redis://localhost:6380/0
QDRANT_URL=http://localhost:6333
MINIO_ENDPOINT=localhost:9000

# CORS debe incluir el puerto del frontend en desarrollo
CORS_ORIGINS=http://localhost:5173,http://localhost:3001,http://localhost:3000
```

---

## API Endpoints

### Evaluación de CV

| Método | Endpoint | Descripción |
|--------|---------|-------------|
| `POST` | `/api/v1/assess/quick` | Evaluación rápida con skills genéricos por rol |
| `POST` | `/api/v1/assess` | Evaluación completa contra oferta específica |
| `POST` | `/api/v1/cv/parse` | Solo parseo del CV (sin scoring) |

#### Ejemplo: Evaluación rápida

```bash
curl -X POST http://localhost:8000/api/v1/assess/quick \
  -F "file=@mi_cv.pdf" \
  -F "role_category=backend"
```

#### Roles disponibles

| Valor | Skills evaluados |
|-------|-----------------|
| `backend` | Python, SQL, Docker, REST API, Git |
| `frontend` | JavaScript, React, TypeScript, CSS |
| `data_engineer` | Python, SQL, Spark, Airflow, dbt |
| `data_scientist` | Python, ML, pandas, scikit-learn |
| `devops` | Docker, Kubernetes, CI/CD, Terraform |
| `mobile` | Swift, Kotlin, REST API |

### Health Checks

| Método | Endpoint | Descripción |
|--------|---------|-------------|
| `GET` | `/api/v1/health` | Estado completo de todos los servicios |
| `GET` | `/api/v1/health/live` | Liveness probe (Kubernetes) |
| `GET` | `/api/v1/health/ready` | Readiness probe (Kubernetes) |

---

## Troubleshooting

### El API tarda en arrancar
**Normal.** La carga de los modelos de embeddings (`all-MiniLM-L6-v2`) y spaCy (`es_core_news_md` + `en_core_web_md`) puede tardar **60-90 segundos** en el primer inicio. Espera hasta que el health check devuelva `"status": "healthy"`.

```bash
# Monitorear logs en tiempo real
docker logs -f cv_simulator_api
```

### Error "dependency failed to start"
Ocurre cuando el frontend intenta iniciarse antes que el API termine de cargar. Con la configuración actual (`service_started`), esto ya no debe ocurrir. Si persiste:

```bash
# Forzar recreación limpia
docker compose down && docker compose up -d
```

### Workers muriendo ("Child process died")
Este mensaje es **normal durante el startup multi-worker**. Uvicorn reinicia workers automáticamente hasta que la app está lista. Si persiste después de 3 minutos, revisa los logs:

```bash
docker logs --tail 50 cv_simulator_api
```

### Puerto ocupado
Los puertos locales están configurados para no colisionar con otros proyectos:
- `5432` → `5433` (PostgreSQL)
- `6379` → `6380` (Redis)
- `3000` → `3001` (Frontend)

Si hay conflicto, modifica los puertos en `docker-compose.yml`.

---

## Seguridad

- **Validación MIME real** con `python-magic` (no confía en el `Content-Type` del cliente).
- **Sanitización de nombres de archivo** contra path traversal (`../../etc/passwd`).
- **Rate limiting** por IP: configurable por hora y por día vía Redis.
- **Security headers OWASP**: `X-Content-Type-Options`, `X-Frame-Options`, `X-XSS-Protection`, `Referrer-Policy`, `HSTS` (producción).
- **Request ID** en todas las respuestas para correlacionar logs.
- **Usuario no-root** en contenedor Docker (`appuser`, UID 1000).
- **Docs deshabilitados en producción** (`ENV=production` oculta `/docs` y `/openapi.json`).
- **CORS restrictivo**: solo orígenes explícitamente configurados.

---

## Tests

```bash
cd api

# Ejecutar toda la suite
pytest

# Con cobertura de código
pytest --cov=app --cov-report=html

# Módulo específico
pytest tests/test_ats_scorer.py -v
```

---

## Linting y Calidad de Código

```bash
# Verificar código
ruff check api/app

# Auto-corregir
ruff check api/app --fix

# Type checking
mypy api/app
```

---

## Variables de Entorno

| Variable | Defecto | Descripción |
|---------|---------|-------------|
| `GROQ_API_KEY` | *(requerido)* | Clave API de Groq |
| `DATABASE_URL` | `postgresql+asyncpg://...` | URL de PostgreSQL |
| `REDIS_URL` | `redis://redis:6379/0` | URL de Redis |
| `QDRANT_URL` | `http://qdrant:6333` | URL de Qdrant |
| `ENV` | `development` | Entorno (`development`/`staging`/`production`) |
| `MAX_CV_SIZE_MB` | `10` | Tamaño máximo de archivo en MB |
| `MAX_CVS_PER_HOUR` | `5` | Rate limit por hora por IP |
| `MAX_CVS_PER_DAY` | `20` | Rate limit diario por IP |
| `ATS_KEYWORD_WEIGHT` | `0.35` | Peso del score de keywords |
| `ATS_EXPERIENCE_WEIGHT` | `0.25` | Peso del score de experiencia |
| `ATS_STRUCTURE_WEIGHT` | `0.20` | Peso del score de estructura |
| `ATS_READABILITY_WEIGHT` | `0.20` | Peso del score de legibilidad |
| `CORS_ORIGINS` | `http://localhost:3001,...` | Orígenes CORS permitidos |

> Ver [`.env.example`](.env.example) para la lista completa de variables disponibles.

---

## Roadmap V2

Ver [`mejoras_cv.md`](mejoras_cv.md) para el plan completo de evolución hacia la arquitectura multi-agente.

**Fases completadas:**
- ✅ Arquitectura base (Parser, ATS Scorer, Recommender, Decision Simulator)
- ✅ Multi-Agent Core — BaseAgent, Orchestrator, Shared Context
- ✅ Agentes especializados: Parser, ATS, RAG, Recruiter, Critic
- ✅ MCP Tools (Model Context Protocol)
- ✅ Model Routing (Groq primary / Mistral fallback)
- ✅ Frontend multi-agente con glassmorphism y dark mode

**Próximas fases:**
- 🔄 Streaming SSE para visualización de agentes en tiempo real
- 🔄 Inferencia local con Ollama (DeepSeek R1 / Qwen3 8B)
- 🔄 Advanced RAG: reranking, hybrid search, semantic cache
- 🔄 Observabilidad IA: tracing por agente, token usage metrics

---

## Licencia

MIT © 2025 — Yukisei CV Engine
