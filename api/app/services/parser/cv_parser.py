"""
api/app/services/parser/cv_parser.py
=====================================
CV Parser Service — Fase 2
Extrae estructura semántica de CVs en PDF/DOCX y devuelve
un ParsedCV conforme al esquema Pydantic de cv_schemas.py.

Pipeline:
  1. Extracción de texto  (pdfplumber / python-docx)
  2. Detección de secciones (regex + heurísticas)
  3. Extracción de entidades NER (spaCy, lazy-loaded)
  4. Normalización de skills
  5. ParsedCV validado con Pydantic
"""

from __future__ import annotations

import io
import re
import unicodedata
from typing import Optional

import pdfplumber
import spacy
from docx import Document

from app.core.logging import get_logger
from app.models.cv_schemas import (
    ContactInfo,
    CVSections,
    EducationEntry,
    ExperienceEntry,
    ParsedCV,
    SkillsSection,
)

log = get_logger(__name__)

# ──────────────────────────────────────────────────────────────────
# Regex de cabeceras de sección (español + inglés)
# ──────────────────────────────────────────────────────────────────
SECTION_PATTERNS: dict[str, re.Pattern] = {
    "summary": re.compile(
        r"^(perfil(\s*(profesional|laboral|personal|de\s*carrera))?|resumen(\s*(profesional|ejecutivo|laboral|de\s*carrera))?|objetivo(\s*(profesional|de\s*carrera|laboral))?|declaraci[oó]n(\s*profesional)?|acerca(\s*de\s*(mi|m[ií]))?|sobre\s*(mi|m[ií])|summary|professional\s*summary|career\s*summary|career\s*objective|about\s*me|profile|executive\s*summary)\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
    "experience": re.compile(
        r"^(experiencia(\s*(laboral|profesional|de\s*trabajo|de\s*trabajo|relevante))?|trayectoria(\s*(profesional|laboral))?|historial(\s*(laboral|profesional))?|experience|work\s*(experience|history)|professional\s*experience|employment(\s*history)?)\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
    "education": re.compile(
        r"^(educaci[oó]n(\s*acad[eé]mica)?|formaci[oó]n(\s*acad[eé]mica)?|estudios(\s*acad[eé]micos)?|preparaci[oó]n\s*acad[eé]mica|education(al\s*background)?|academic\s*(background|formation)|schooling)\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
    "skills": re.compile(
        r"^(habilidades(\s*(t[eé]cnicas|profesionales|clave|principales))?|competencias(\s*(t[eé]cnicas|clave))?|tecnolog[ií]as(\s*(y\s*herramientas)?)?|conocimientos(\s*(t[eé]cnicos))?|stack(\s*t[eé]cnico)?|herramientas|skills|technical\s*skills|core\s*competencies|technologies|tools)\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
    "languages": re.compile(
        r"^(idiomas?(\s*extranjeros?)?|languages?|language\s*skills?|competencias?\s*ling[uü][ií]sticas?)\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
    "certifications": re.compile(
        r"^(certificaciones?(\s*y\s*logros?)?|certificados?|cursos?(\s*y\s*capacitaci[oó]n)?|formaci[oó]n\s*complementaria|logros?(\s*y\s*reconocimientos?)?|certifications?|courses?|awards?|achievements?|recognitions?)\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
    "projects": re.compile(
        r"^(proyectos?(\s*(personales?|destacados?|profesionales?|relevantes?))?|portafolio|projects?|(personal|key|open\s*source|software\s*engineering)\s*projects?)\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
    "contact": re.compile(
        r"^(contacto|contact(\s*info(rmation)?)?|datos(\s*personales)?|informaci[oó]n(\s*de\s*contacto)?)\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    ),
}

# Regex de entidades de contacto
EMAIL_RE    = re.compile(r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}", re.IGNORECASE)
PHONE_RE    = re.compile(r"(\+?\d[\d\s\-().]{7,15}\d)")
LINKEDIN_RE = re.compile(r"linkedin\.com/in/([\w\-]+)", re.IGNORECASE)
GITHUB_RE   = re.compile(r"github\.com/([\w\-]+)", re.IGNORECASE)
LOCATION_RE = re.compile(
    r"\b(Ciudad\s+de\s+M[eé]xico|CDMX|Monterrey|Guadalajara|Puebla|Quer[eé]taro"
    r"|M[eé]xico|Mexico\s*City|remote|remoto)\b",
    re.IGNORECASE,
)

# Rango de fechas en bloques de experiencia/educación
DATE_RANGE_RE = re.compile(
    r"(\b(?:ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic"
    r"|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
    r"[a-z]*\.?\s*\d{4}|\d{1,2}/\d{4}|\d{4})"
    r"\s*[-–—a]\s*"
    r"(\b(?:ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic"
    r"|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
    r"[a-z]*\.?\s*\d{4}|\d{1,2}/\d{4}|\d{4}|presente|actual|current)",
    re.IGNORECASE,
)

# Tecnologías explícitas para detectar en bloques de experiencia
TECH_RE = re.compile(
    r"\b(Python|Java(?:Script)?|TypeScript|React|Vue\.?js|Angular|Node\.js|FastAPI|Django"
    r"|Flask|PostgreSQL|MySQL|MongoDB|Redis|Docker|Kubernetes|AWS|GCP|Azure"
    r"|Terraform|Spark|Airflow|dbt|Kafka|Git|CI[/\-]?CD|REST|GraphQL|SQL|NoSQL"
    r"|Swift|Kotlin|Flutter|React\s*Native|Golang?|Rust|C\+\+|\.NET|Spring"
    r"|Elasticsearch|RabbitMQ|Celery|Pandas|NumPy|scikit[\-]?learn|PyTorch|TensorFlow"
    r"|RAG|LLMs?|Prompt\s*Engineering|LangChain|LlamaIndex|OpenAI|Generative\s*AI|IA\s*Generativa"
    r"|ETL|Pipelines?|Microservicios|Microservices|Arquitectura|Architecture)\b",
    re.IGNORECASE,
)

METRIC_RE = re.compile(
    r"\d+\s*%|\$[\d,]+|x\d+|\b\d+[kKmM]\b|\b\d{1,3}(?:,\d{3})+\b|\b\d+\s*(usuarios|requests|registros|peticiones|ms\b|MB\b|GB\b|TB\b|reducci[oó]n|mejora|aumento|optimizaci[oó]n|personas|clientes|equipos)\b",
    re.IGNORECASE,
)


# ──────────────────────────────────────────────────────────────────
# Denylist de boilerplates de herramientas de diseño
# ──────────────────────────────────────────────────────────────────

TEMPLATE_NOISE_RE = re.compile(
    r"(enhancv|resume\.io|canva\.com|novoresume|kickresume|zety\.com"
    r"|vizualize\.me|creddle\.io|cvmaker|developed\s+by\s+enhancv"
    r"|made\s+with\s+canva|created\s+with\s+resume\.io)",
    re.IGNORECASE,
)

# Frases de encabezado de plantilla que deben ignorarse como contenido
TEMPLATE_BOILERPLATE_LINES = re.compile(
    r"^(www\.|http|\+\d|\d{2,}\s*[-–]|page\s+\d|p[aá]gina\s+\d|powered by|built with|made with|designed by).*$",
    re.IGNORECASE | re.MULTILINE,
)


def _clean_template_noise(text: str) -> str:
    """Elimina líneas de boilerplate de herramientas de diseño (Enhancv, Canva, etc.)."""
    lines = text.split("\n")
    clean = []
    for line in lines:
        stripped = line.strip()
        if TEMPLATE_NOISE_RE.search(stripped):
            continue  # Descartar línea de ruido de plantilla
        if TEMPLATE_BOILERPLATE_LINES.match(stripped) and len(stripped) < 80:
            continue
        clean.append(line)
    return "\n".join(clean)


# ──────────────────────────────────────────────────────────────────
# Funciones auxiliares
# ──────────────────────────────────────────────────────────────────

def _normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = re.sub(r"\r\n|\r", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def _extract_text_from_pdf(content: bytes) -> str:
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        pages = []
        for page in pdf.pages:
            t = page.extract_text(x_tolerance=3, y_tolerance=3)
            if t:
                pages.append(t)
    return "\n".join(pages)


def _extract_text_from_docx(content: bytes) -> str:
    doc = Document(io.BytesIO(content))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def _split_sections(text: str) -> dict[str, str]:
    """Divide el texto en secciones usando cabeceras detectadas.
    
    Fallback semántico: si el header inicial contiene más de 30 palabras
    de texto corrido (párrafo), se asigna automáticamente a 'summary'
    ya que es muy probable que sea un Resumen Profesional sin título
    explícito o con un título no reconocido (ej. 'Resumen Profesional').
    """
    lines = text.split("\n")
    sections: dict[str, str] = {"header": ""}
    current = "header"
    buffer: list[str] = []

    for line in lines:
        stripped = line.strip()
        condensed = stripped.replace(" ", "")
        matched = None
        for name, pattern in SECTION_PATTERNS.items():
            if pattern.match(stripped) or (len(condensed) > 3 and pattern.match(condensed)):
                matched = name
                break
        if matched:
            sections[current] = "\n".join(buffer).strip()
            current = matched
            buffer = []
        else:
            buffer.append(line)

    sections[current] = "\n".join(buffer).strip()

    # Fallback semántico de Summary: si no se detectó summary pero el
    # header contiene un bloque de texto corrido largo, es un resumen sin título
    if not sections.get("summary") and sections.get("header"):
        # Si el header tiene más de 25 palabras de texto corrido (no solo nombre/contacto)
        # y no es puramente datos de contacto, asumir que hay un resumen embebido
        header_lines = [ln.strip() for ln in sections["header"].split("\n") if ln.strip()]
        # Buscar un bloque de 2+ líneas seguidas de texto sin patrones de contacto
        para_lines = []
        for ln in header_lines:
            is_contact = bool(
                EMAIL_RE.search(ln) or PHONE_RE.search(ln) 
                or LINKEDIN_RE.search(ln) or GITHUB_RE.search(ln)
                or len(ln.split()) <= 3  # nombre o ciudad corta
            )
            if not is_contact and len(ln) > 30:
                para_lines.append(ln)
        if len(para_lines) >= 1:
            sections["summary"] = " ".join(para_lines)

    return sections


def _extract_contact(header_text: str, full_text: str) -> ContactInfo:
    search = header_text or full_text[:600]

    email   = next(iter(EMAIL_RE.findall(search)), None)
    phones  = PHONE_RE.findall(search)
    phone   = phones[0].strip() if phones else None
    loc     = LOCATION_RE.search(header_text or full_text[:600])

    linkedin_m = LINKEDIN_RE.search(full_text[:1000])
    linkedin   = f"https://linkedin.com/in/{linkedin_m.group(1)}" if linkedin_m else None

    # Nombre: primera línea no vacía que no sea email/teléfono
    name: Optional[str] = None
    for line in search.split("\n"):
        line = line.strip()
        if line and not EMAIL_RE.search(line) and not PHONE_RE.search(line) and len(line) > 2:
            name = line
            break

    return ContactInfo(
        name=name,
        email=email,
        phone=phone,
        location=loc.group(0) if loc else None,
        linkedin=linkedin,
    )


def _extract_skills_raw(skills_text: str) -> list[str]:
    """
    Extrae skills del texto de la sección de habilidades.

    Maneja múltiples formatos:
    1. Lista simple: "Python, Go, Docker, Kubernetes"
    2. Bullets: "• Python • Go • Docker"
    3. Tabular (CVs Senior/Elite): "Lenguajes: Python, Go | Databases: PostgreSQL, Redis"
    4. Líneas por categoría: "Backend: FastAPI, Django\nInfra: Docker, K8s"
    """
    if not skills_text:
        return []

    seen: dict[str, None] = {}

    # ── Paso 1: Modo tabular "Categoría: skill1, skill2"
    # Detectar si el texto tiene al menos 2 cabeceras de categoría
    category_re = re.compile(
        r"[A-ZÁ-Úa-zá-ú][A-Za-zá-úÁ-Ú \&]*\s*:",
        re.MULTILINE
    )
    cat_matches = list(category_re.finditer(skills_text))
    if len(cat_matches) >= 2:
        positions = [(m.start(), m.end()) for m in cat_matches]
        for i, (_, cat_end) in enumerate(positions):
            val_end = positions[i + 1][0] if i + 1 < len(positions) else len(skills_text)
            val_raw = skills_text[cat_end:val_end].strip().rstrip(". ")
            for s in re.split(r"[,|]+", val_raw):
                s = s.strip().strip("•·-—*.").strip()
                if _is_valid_skill(s):
                    seen.setdefault(s, None)

    # ── Paso 2: Split estándar por delimitadores (complementa el Paso 1)
    for item in re.split(r"[•·\-,|/\n]+", skills_text):
        item = item.strip().strip("•·-—*").strip()
        # Limpiar prefijos de categoría: "Lenguajes: Python" → "Python"
        if ":" in item:
            parts = item.split(":", 1)
            left, right = parts[0].strip(), parts[1].strip()
            item = right if (len(left.split()) <= 3 and len(right) > 1) else left
        if _is_valid_skill(item):
            seen.setdefault(item, None)

    return list(seen.keys())


def _is_valid_skill(item: str) -> bool:
    """Valida si un string es un skill válido (no ruido ni URL ni etiqueta de categoría)."""
    if not item or len(item) <= 1 or len(item) > 60:
        return False
    # Solo números
    if re.match(r"^\d+$", item):
        return False
    # URLs y dominios
    is_url = bool(re.search(
        r"https?://|www\.|[a-zA-Z0-9-]+\.(com|net|org|app|io|dev|tech)\b",
        item.lower()
    ))
    if is_url:
        return False
    # Ruido de plantillas
    if any(noise in item.lower() for noise in ["enhancv", "canva", "resume.io", "zety"]):
        return False
    # Tokens de ruido conocidos (fragmentos de formato de tabla)
    NOISE_TOKENS = {
        "boot", "js", "frameworks", "languages", "lenguajes", "databases",
        "infra", "ops", "tools", "herramientas", "tecnologías", "tecnologias",
        "skills", "stack", "otros", "others", "cloud", "metodologías",
    }
    if item.lower().strip() in NOISE_TOKENS:
        return False
    # Frases largas no son skills (más de 5 palabras)
    if len(item.split()) > 5:
        return False
    return True


def _extract_experience(experience_text: str) -> list[ExperienceEntry]:
    if not experience_text:
        return []

    entries: list[ExperienceEntry] = []
    blocks = re.split(r"\n{2,}", experience_text.strip())

    for block in blocks:
        block = block.strip()
        if len(block) < 20:
            continue

        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue

        role    = lines[0]
        company = lines[1] if len(lines) > 1 else role
        desc    = " ".join(lines[2:]) if len(lines) > 2 else block

        date_m      = DATE_RANGE_RE.search(block)
        start_date  = "2020-01"   # fallback si no se detecta fecha
        end_date    = "present"
        if date_m:
            # Convertir a YYYY-MM si es posible, si no, dejar como string plano
            raw_start = date_m.group(1)
            raw_end   = date_m.group(2)
            start_date = _parse_date_to_ym(raw_start) or "2020-01"
            end_date   = _parse_date_to_ym(raw_end) or "present"

        techs       = list(dict.fromkeys(TECH_RE.findall(block)))
        has_metrics = bool(METRIC_RE.search(block))
        metric_indicators = METRIC_RE.findall(block) if has_metrics else []

        try:
            entries.append(
                ExperienceEntry(
                    company=company,
                    role=role,
                    start_date=start_date,
                    end_date=end_date,
                    description=desc,
                    technologies=techs,
                    has_metrics=has_metrics,
                    metric_indicators=[str(m) for m in metric_indicators],
                )
            )
        except Exception as e:
            log.warning("experience_entry_skipped", error=str(e))

    return entries[:6]


def _parse_date_to_ym(raw: str) -> Optional[str]:
    """Convierte un string de fecha libre a YYYY-MM cuando es posible."""
    # Ya está en YYYY-MM
    if re.match(r"^\d{4}-\d{2}$", raw):
        return raw
    # Sólo año → usar enero
    if re.match(r"^\d{4}$", raw):
        return f"{raw}-01"
    # MM/YYYY
    m = re.match(r"^(\d{1,2})/(\d{4})$", raw.strip())
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    # "present" / "actual" / "current"
    if re.match(r"^(presente|actual|current)$", raw.strip(), re.IGNORECASE):
        return "present"
    return None


def _extract_education(education_text: str) -> list[EducationEntry]:
    if not education_text:
        return []

    entries: list[EducationEntry] = []
    blocks = re.split(r"\n{2,}", education_text.strip())

    for block in blocks:
        block = block.strip()
        if len(block) < 8:
            continue
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        institution = lines[0] if lines else ""
        degree      = lines[1] if len(lines) > 1 else None
        date_m      = DATE_RANGE_RE.search(block)
        end_date    = _parse_date_to_ym(date_m.group(2)) if date_m else None

        entries.append(
            EducationEntry(
                institution=institution,
                degree=degree,
                field_of_study=None,
                end_date=end_date,
            )
        )

    return entries[:4]


def _extract_list(text: str) -> list[str]:
    if not text:
        return []
    items = re.split(r"[,\n•·\-]+", text)
    return [i.strip() for i in items if i.strip() and len(i.strip()) > 2]


def _structure_score(
    has_summary: bool,
    has_experience: bool,
    has_education: bool,
    has_skills: bool,
    has_email: bool,
    has_metrics: bool,
) -> float:
    score = 0.0
    score += 25.0 if has_email      else 0.0
    score += 20.0 if has_experience else 0.0
    score += 20.0 if has_skills     else 0.0
    score += 15.0 if has_education  else 0.0
    score += 10.0 if has_summary    else 0.0
    score += 10.0 if has_metrics    else 0.0
    return round(score, 1)


# ──────────────────────────────────────────────────────────────────
# Clase principal
# ──────────────────────────────────────────────────────────────────

class CVParser:
    """
    Parser principal de CVs.

    Lazy-carga el modelo spaCy en el primer uso para no bloquear el import.
    Thread-safe para uso en workers de FastAPI (modelo es read-only tras carga).

    Uso:
        parser = CVParser()
        parsed = parser.parse(content=file_bytes, mime_type="application/pdf", filename="cv.pdf")
    """

    def __init__(self, spacy_model: str = "es_core_news_md"):
        self._nlp: Optional[spacy.language.Language] = None
        self._model_name = spacy_model

    @property
    def nlp(self) -> spacy.language.Language:
        if self._nlp is None:
            log.info("loading_spacy_model", model=self._model_name)
            self._nlp = spacy.load(self._model_name)
        return self._nlp

    def parse(
        self,
        content: bytes,
        mime_type: str,
        filename: str,
        storage_key: Optional[str] = None,
    ) -> ParsedCV:
        """
        Parsea bytes de un CV y retorna ParsedCV validado.

        Args:
            content:     Bytes crudos del archivo
            mime_type:   MIME type detectado por python-magic
            filename:    Nombre original del archivo
            storage_key: Key del objeto en MinIO (para referencia)

        Returns:
            ParsedCV — estructura completa validada por Pydantic

        Raises:
            ValueError: Si el formato no es soportado
            pdfplumber.PDFSyntaxError: Si el PDF está corrupto
        """
        log.info("cv_parse_start", filename=filename, size_bytes=len(content))

        # 1. Extraer texto y limpiar ruido de plantillas
        raw_text = self._get_text(content, mime_type, filename)
        raw_text = _normalize_text(raw_text)
        raw_text = _clean_template_noise(raw_text)   # ← Denylist de boilerplates

        char_count = len(raw_text)
        if char_count < 100:
            log.warning("cv_text_too_short", chars=char_count, filename=filename)

        # 2. Detectar secciones (con fallback semántico de summary)
        sections = _split_sections(raw_text)

        # 3. Extraer partes estructuradas
        contact    = _extract_contact(sections.get("header", "") or sections.get("contact", ""), raw_text)
        summary    = sections.get("summary", "") or None
        experience = _extract_experience(sections.get("experience", ""))
        education  = _extract_education(sections.get("education", ""))
        skills_raw = _extract_skills_raw(sections.get("skills", ""))
        
        # Ampliar skills detectando tecnologías explícitas en todo el documento
        all_techs = list(dict.fromkeys(TECH_RE.findall(raw_text)))
        normalized_existing = {s.lower() for s in skills_raw}
        for tech in all_techs:
            if tech.lower() not in normalized_existing:
                skills_raw.append(tech)
                normalized_existing.add(tech.lower())

        languages  = _extract_list(sections.get("languages", ""))
        certs      = _extract_list(sections.get("certifications", ""))

        # 4. NER fallback para nombre si no se extrajo
        if not contact.name:
            try:
                doc = self.nlp(raw_text[:2000])
                persons = [e.text for e in doc.ents if e.label_ == "PER"]
                if persons:
                    contact.name = persons[0]
            except Exception as e:
                log.warning("spacy_ner_failed", error=str(e))

        # 5. Confidence heurística
        fields_found = sum([
            bool(contact.email), bool(experience), bool(education),
            bool(skills_raw), bool(summary), bool(languages),
        ])
        confidence = round(min(fields_found / 6, 1.0), 2)

        # 6. Determinar file_type
        file_type = "pdf" if "pdf" in mime_type.lower() or filename.lower().endswith(".pdf") else "docx"

        cv_sections = CVSections(
            contact=contact,
            summary=summary,
            experience=experience,
            education=education,
            skills=SkillsSection(
                raw=skills_raw,
                normalized=[s.lower().strip() for s in skills_raw],
            ),
            languages=languages,
            certifications=certs,
        )

        log.info(
            "cv_parse_complete",
            name=contact.name,
            email=contact.email,
            skills=len(skills_raw),
            experience_entries=len(experience),
            confidence=confidence,
        )

        return ParsedCV(
            raw_text=raw_text,
            file_type=file_type,
            sections=cv_sections,
            parsing_confidence=confidence,
        )

    def _get_text(self, content: bytes, mime_type: str, filename: str) -> str:
        if "pdf" in mime_type or filename.lower().endswith(".pdf"):
            return _extract_text_from_pdf(content)
        if any(x in mime_type for x in ("word", "docx", "msword")) or filename.lower().endswith((".docx", ".doc")):
            return _extract_text_from_docx(content)
        # Intentar PDF como fallback genérico
        try:
            return _extract_text_from_pdf(content)
        except Exception:
            raise ValueError(f"Formato no soportado: mime_type={mime_type}, filename={filename}")
