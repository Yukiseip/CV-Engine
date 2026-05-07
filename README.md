# Yukisei CV Engine

> **Motor inteligente de análisis y evaluación de CVs mediante IA, scoring ATS y métricas de legibilidad profesional.**

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## ¿Qué es Yukisei CV Engine?

Yukisei CV Engine es una plataforma de diagnóstico profesional de currículums que simula el proceso completo de evaluación de un candidato: desde la lectura automática por un sistema ATS, hasta el veredicto de un reclutador simulado. El sistema provee:

- **ATS Scoring** con desglose en 4 dimensiones ponderadas (Keywords, Experiencia, Estructura, Legibilidad).
- **Análisis de calidad semántica** (métricas, especificidad, lenguaje de acción).
- **Recomendaciones accionables** ordenadas por prioridad (`CRITICAL → HIGH → MEDIUM → LOW`).
- **Análisis de compatibilidad de skills** (qué tienes vs qué te falta para el rol objetivo).
- **Enriquecimiento con IA generativa** vía Groq (LLaMA-3.3-70B) con fallback a Mistral.
- **Veredicto de reclutador simulado** con posicionamiento estratégico del candidato.

---

## Arquitectura del Sistema

```
yukisei-cv-engine/
├── api/                        # Backend — FastAPI
│   ├── app/
│   │   ├── core/               # Capa de infraestructura transversal
│   │   │   ├── config.py       # Settings centralizados (Pydantic Settings)
│   │   │   ├── database.py     # SQLAlchemy async engine + session factory
│   │   │   ├── exceptions.py   # Jerarquía de errores del dominio
│   │   │   ├── logging.py      # Logging estructurado (structlog)
│   │   │   ├── rate_limiter.py # Rate limiting por IP (hora + día)
│   │   │   ├── redis_client.py # Redis singleton + CacheKeys tipados
│   │   │   └── security.py     # Sanitización, validación y hashing
│   │   ├── models/             # Contratos de datos Pydantic v2
│   │   │   └── cv_schemas.py   # ParsedCV, CVAssessment, ATSScore, etc.
│   │   ├── routers/            # Capa de presentación (HTTP)
│   │   │   ├── health_router.py
│   │   │   ├── cv_router.py
│   │   │   └── assessment_router.py
│   │   ├── services/           # Capa de lógica de negocio
│   │   │   ├── parser/         # Extracción semántica de PDF/DOCX
│   │   │   ├── scorer/         # ATS Scoring determinístico
│   │   │   ├── matcher/        # Matching semántico con Qdrant
│   │   │   ├── recommender/    # Enriquecimiento con LLM (Groq/Mistral)
│   │   │   ├── decision_simulator/ # Veredicto de reclutador simulado
│   │   │   ├── quality_analyzer/   # Métricas de legibilidad y calidad
│   │   │   └── skill_dictionary/   # Diccionario de skills con aliases
│   │   ├── prompts/            # Templates Jinja2 para prompts LLM
│   │   └── main.py             # Entry point FastAPI (middlewares, lifespan)
│   ├── alembic/                # Migraciones de base de datos
│   ├── tests/                  # Suite de pruebas (pytest)
│   ├── Dockerfile              # Multi-stage build optimizado
│   └── requirements.txt        # Dependencias Python
│
├── frontend/                   # Frontend — React 19 + TypeScript + Vite
│   └── src/
│       ├── App.tsx             # Componente principal
│       ├── index.css           # Design system (variables CSS, glassmorphism)
│       └── main.tsx
│
├── scripts/                    # Scripts de utilidades y data pipelines
│   ├── embed_jobs.py           # Indexar ofertas en Qdrant
│   └── generate_synthetic_cvs.py
│
├── datasets/                   # Datos de entrenamiento (ignorados por git)
├── docs/                       # Documentación técnica adicional
├── docker-compose.yml          # Orquestación de todos los servicios
└── .env.example                # Plantilla de variables de entorno
```

### Capas de la Arquitectura Backend

| Capa | Directorio | Responsabilidad |
|------|-----------|-----------------|
| **Presentación** | `routers/` | Validación HTTP, serialización, rate limiting |
| **Aplicación** | `services/` | Orquestación del pipeline de análisis |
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
| **Redis** | Rate limiting y cache de embeddings |
| **Qdrant** | Vector DB para matching semántico |
| **spaCy** | NLP para extracción de entidades |
| **sentence-transformers** | Embeddings semánticos locales |
| **Groq (LLaMA-3.3-70B)** | IA generativa para recomendaciones |
| **Mistral** | Fallback de IA generativa |
| **structlog** | Logging estructurado en JSON |

### Frontend
| Tecnología | Uso |
|-----------|-----|
| **React 19 + TypeScript** | UI framework |
| **Vite** | Build tool y dev server |
| **Framer Motion** | Animaciones y transiciones |
| **Recharts** | Visualización de métricas |
| **Lucide React** | Sistema de iconos |

### Infraestructura
| Servicio | Puerto | Descripción |
|---------|--------|-------------|
| **PostgreSQL 15** | 5433 | Base de datos relacional |
| **Redis 7** | 6380 | Cache y rate limiting |
| **Qdrant** | 6333 | Vector DB para job matching |
| **MinIO** | 9000/9001 | Object storage para CVs |
| **FastAPI** | 8000 | API REST |
| **React/Vite** | 3001 (Docker) / 5173 (dev) | Frontend |

---

## Requisitos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) 24+
- [Docker Compose](https://docs.docker.com/compose/) 2.20+
- Node.js 20+ y npm 10+ (solo para desarrollo frontend local)
- Python 3.11+ (solo para desarrollo backend local)

---

## Inicio Rápido

### 1. Clonar el repositorio

```bash
git clone https://github.com/tu-usuario/yukisei-cv-engine.git
cd yukisei-cv-engine
```

### 2. Configurar variables de entorno

```bash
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

### 4. Verificar que todo esté funcionando

```bash
# Health check de la API
curl http://localhost:8000/api/v1/health

# Abrir el frontend
start http://localhost:3001
```

---

## Desarrollo Local (Sin Docker)

### Backend

```bash
cd api

# Crear entorno virtual
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # macOS/Linux

# Instalar dependencias
pip install -r requirements.txt

# Instalar modelos spaCy
python -m spacy download es_core_news_md
python -m spacy download en_core_web_md

# Iniciar servidor de desarrollo
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

La documentación interactiva estará disponible en: http://localhost:8000/docs

### Frontend

```bash
cd frontend

# Instalar dependencias
npm install

# Iniciar servidor de desarrollo
npm run dev
```

La aplicación estará disponible en: http://localhost:5173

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

| Valor | Descripción |
|-------|-------------|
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

## Seguridad

El sistema implementa las siguientes medidas de seguridad:

- **Validación MIME real** con `python-magic` (no confía en el `Content-Type` del cliente).
- **Sanitización de nombres de archivo** para prevenir path traversal (`../../etc/passwd`).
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
| `CORS_ORIGINS` | `http://localhost:5173` | Orígenes CORS permitidos |

> Ver `.env.example` para la lista completa de variables disponibles.

---

## Licencia

MIT © 2025 — Yukisei CV Engine
