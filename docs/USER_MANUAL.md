# 🚀 Antigravity CV Simulator - Manual de Uso

Bienvenido al manual de operación y despliegue del **CV Simulator**. Este proyecto es una plataforma avanzada impulsada por reglas deterministas e Inteligencia Artificial que simula el proceso de evaluación de currículums de los sistemas ATS modernos (Applicant Tracking Systems).

---

## 🏗️ 1. Requisitos Previos

Asegúrate de contar con lo siguiente instalado en tu máquina local:
- **Docker Desktop** (o Docker Engine + Docker Compose).
- Sistema Operativo compatible (Windows/WSL2, macOS, Linux).
- Clave de API de **Groq** (opcional, pero recomendada para habilitar las recomendaciones con IA).

---

## ⚙️ 2. Configuración Inicial (Variables de Entorno)

El sistema utiliza un archivo `.env` en el directorio `api/`. Asegúrate de que existe y contiene tu API Key de Groq para explotar al máximo la IA.

Crea o edita el archivo `api/.env`:
```env
# Ejemplo de api/.env
ENV=development
LOG_LEVEL=INFO

# Groq API Key (Recomendaciones y Simulación de Decisión)
GROQ_API_KEY=gsk_tu_clave_de_groq_aqui
GROQ_MODEL=llama-3.3-70b-versatile
```

---

## 🚀 3. Levantando la Infraestructura

El proyecto utiliza Docker Compose para orquestar la Base de Datos (PostgreSQL), la Base de Datos Vectorial (Qdrant), la Caché (Redis), el Almacenamiento (MinIO), el Backend (FastAPI) y el Frontend (React/Vite).

Para iniciar todo el ecosistema, ejecuta en tu terminal desde la raíz del proyecto:
```powershell
# Compilar las imágenes e iniciar en segundo plano
docker compose build
docker compose up -d
```

> **Nota importante para PowerShell:** Si necesitas reconstruir un solo contenedor (como la API) y luego levantarlo, utiliza el punto y coma (;) en lugar de `&&`:
> `docker compose build api; docker compose up -d api`

---

## 🌱 4. Población de Datos (Seeding)

Para que el **Job Matching Engine** (Motor de Qdrant) funcione correctamente, necesitas inyectar la data sintética de trabajos en el sistema para que puedan compararse con el CV del usuario.

Con los contenedores en ejecución, lanza estos 3 comandos secuencialmente:

1. **Cargar el diccionario de Skills en PostgreSQL:**
```powershell
docker compose exec api python scripts/seed_skills.py
```

2. **Cargar las ofertas laborales sintéticas:**
```powershell
docker compose exec api python scripts/load_jobs.py
```

3. **Generar los Embeddings (Vectores) en Qdrant para las ofertas laborales:**
```powershell
docker compose exec api python scripts/embed_jobs.py
```

---

## 💻 5. Uso del Sistema

Una vez levantado y configurado el sistema, tienes dos puntos de acceso principales:

### Frontend Interactiva (UI)
- **URL:** [http://localhost:3001](http://localhost:3001)
- **Instrucciones:** 
  1. Entra a la página web.
  2. Selecciona el **Rol Objetivo** en el menú desplegable (Ej: Backend Engineer, Frontend, Data Scientist).
  3. Arrastra tu documento PDF o DOCX en la zona delimitada.
  4. Haz clic en **Simular ATS**.
  5. Observa tu puntaje general, el desglose en el radar de habilidades, las posibles *Red Flags*, y las recomendaciones proactivas de cómo mejorar tu texto generadas por Inteligencia Artificial.

### Documentación API (Swagger UI)
- **URL:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Instrucciones:** Puedes utilizar directamente los endpoints de la API (como `/api/v1/assess/quick`) probando diferentes payloads o integrándolos en otro software.

---

## 🧠 6. Cómo funciona por debajo (El Pipeline)

Cuando un usuario sube su CV, ocurre el siguiente proceso asíncrono en cadena:

1. **Parser:** Extrae el texto del PDF/DOCX y utiliza `spaCy` para identificar experiencia, métricas, datos de contacto y estructura.
2. **Job Matcher (Fase 4):** Toma los datos extraídos, los vectoriza con `SentenceTransformers` y los consulta contra `Qdrant` para encontrar qué porcentaje de afinidad tiene el CV con el mercado real. Determina tus *Skill Gaps*.
3. **ATS Scorer (Fases 3 y 5):** Aplica matemáticas deterministas (sin alucinaciones) para puntuar *Keywords*, Experiencia, Estructura y Legibilidad penalizando cosas como falta de correos o "Red Flags".
4. **Recommender (Fase 6):** Conecta con **Groq**. La IA analiza los bullets de tu experiencia que carecen de métricas o usan lenguaje genérico, y te sugiere una reescritura mucho más impactante (ej: _"Reduje latencia en 40%..."_).
5. **Decision Simulator (Fase 7):** Otra llamada a **Groq**. La IA asume el rol de un Reclutador Técnico Senior y genera un resumen directivo de por qué pasaste el filtro o fuiste rechazado.

> *Optimización:* Para evitar gastos excesivos de tokens y demoras, el sistema usa **Redis** como mecanismo de Rate Limiting y para aplicar caché agresivo sobre las respuestas que ya han sido generadas por la IA anteriormente.

---

## 🧪 7. Pruebas y Diagnósticos (Tests)

Si modificas el código y deseas confirmar que el motor de evaluación central no se ha roto, puedes correr la suite de pruebas automatizadas:

```powershell
docker compose exec api pytest
```
*(Nota: Asegúrate de tener los paquetes de testing correctamente instalados en el contenedor si los modificaste).*
