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
        r"^(educaci[oó]n(\s*(acad[eé]mica|e\s*idiomas?|y\s*idiomas?|y\s*certificaciones?|y\s*formaci[oó]n)?)?|formaci[oó]n(\s*acad[eé]mica)?|estudios(\s*acad[eé]micos)?|preparaci[oó]n\s*acad[eé]mica|education(al\s*(background|profile))?|academic\s*(background|formation)|schooling)(\s*(e|y)\s*(idiomas?|languages?|certifications?))?\s*:?\s*$",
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
PORTFOLIO_RE = re.compile(
    r"(?:portfolio|website|web|sitio\s*web|sitio)\s*:?\s*(https?://[^\s]+|[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s]*)?)",
    re.IGNORECASE,
)
GENERIC_URL_RE = re.compile(
    r"\b((?:https?://|www\.)[^\s]+)\b",
    re.IGNORECASE,
)
LOCATION_RE = re.compile(
    r"\b(Ciudad\s+de\s+M[eé]xico|CDMX|Monterrey|Guadalajara|Tijuana|Le[oó]n|Puebla"
    r"|Quer[eé]taro|M[eé]rida|Toluca|Chihuahua|Hermosillo|San\s+Luis\s+Potos[ií]"
    r"|M[eé]xico|Mexico\s*City|Buenos\s+Aires|Bogot[aá]|Santiago|Lima|Madrid"
    r"|Barcelona|remote|remoto|hybrid|h[ií]brido)\b",
    re.IGNORECASE,
)

# Patrón para detectar el inicio de un nuevo puesto de trabajo dentro del bloque de experiencia
# Detecta líneas como "Senior Backend Developer (Lead)   Enero 2022 – Presente"
JOB_TITLE_RE = re.compile(
    r"^(?P<role>.+?)\s{2,}(?P<dates>(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*\d{4}\s*[-–—a]\s*.+|\d{4}\s*[-–—]\s*.+)$",
    re.IGNORECASE,
)

# Patrón para línea de empresa con posible ubicación: "Fintech Global Solutions | CDMX"
COMPANY_LINE_RE = re.compile(
    r"^(?P<company>[^|•\n]+?)(?:\s*[|/]\s*(?P<location>[^|\n]+))?$",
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
    # Always search the entire header section + first 2000 chars for contact data
    # This ensures we pick up links that appear on the same line as labels like "GitHub: https://..."
    search_header = header_text or ""
    search_top = full_text[:2000]  # covers most headers regardless of section splitting
    search = search_top if len(search_top) > len(search_header) else search_header

    email = next(iter(EMAIL_RE.findall(search)), None)
    phones = PHONE_RE.findall(search)
    phone = phones[0].strip() if phones else None

    # Location
    loc = LOCATION_RE.search(search_header) or LOCATION_RE.search(search_top)

    # LinkedIn — always scan full top of document to catch "LinkedIn: https://..." patterns
    linkedin_m = LINKEDIN_RE.search(search)
    linkedin = f"https://linkedin.com/in/{linkedin_m.group(1)}" if linkedin_m else None

    # GitHub — same extended search
    github_m = GITHUB_RE.search(search)
    github = f"https://github.com/{github_m.group(1)}" if github_m else None

    portfolio: Optional[str] = None
    # 1. Explicit "Portfolio:" or "website:" label before URL
    port_m = PORTFOLIO_RE.search(search)
    if port_m:
        portfolio = port_m.group(1)
        if not portfolio.startswith("http"):
            portfolio = "https://" + portfolio
    else:
        # 2. Scan for generic URL that is NOT linkedin/github — common for portfolio links
        for url_m in GENERIC_URL_RE.finditer(search):
            url = url_m.group(1).rstrip(".,)>")
            low = url.lower()
            if "linkedin.com" not in low and "github.com" not in low and "mailto" not in low:
                portfolio = url if url.startswith("http") else "https://" + url
                break

    # Name: first non-empty line that is not email/phone/URL
    name: Optional[str] = None
    for line in search_header.split("\n") or search_top.split("\n"):
        line = line.strip()
        if (
            line
            and not EMAIL_RE.search(line)
            and not PHONE_RE.search(line)
            and not re.search(r"https?://|www\.|github\.com|linkedin\.com|portfolio", line, re.IGNORECASE)
            and len(line) > 2
        ):
            name = line
            break

    return ContactInfo(
        name=name,
        email=email,
        phone=phone,
        location=loc.group(0) if loc else None,
        linkedin=linkedin,
        github=github,
        portfolio=portfolio,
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


# Regex para detectar inicio de un nuevo bloque de trabajo:
# Detecta líneas con cargo seguido de fecha (separados por 1+ espacios o tabulador)
_JOB_BLOCK_START_RE = re.compile(
    r"^(?P<role>.{5,80}?)\s+(?P<dates>"
    r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre"
    r"|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*\d{4}"
    r"\s*[-–—]\s*(?:.+))"
    r"$",
    re.IGNORECASE,
)


def _split_experience_blocks(text: str) -> list[str]:
    """
    Divide el bloque de experiencia en entradas individuales.
    Estrategia:
    1. Intentar split por doble salto de línea (CVs bien formateados).
    2. Si solo hay un bloque enorme, escanear línea a línea buscando
       el patrón 'Cargo    Fecha – Fecha' como delimitador de nueva entrada.
    """
    # Estrategia 1: doble newline
    primary = [b.strip() for b in re.split(r"\n{2,}", text.strip()) if b.strip() and len(b.strip()) > 20]
    if len(primary) >= 2:
        return primary

    # Estrategia 2: detectar inicio de bloque por patrón cargo+fecha en la misma línea
    lines = text.split("\n")
    blocks: list[str] = []
    current: list[str] = []
    for line in lines:
        stripped = line.rstrip()
        if _JOB_BLOCK_START_RE.match(stripped) and current:
            blocks.append("\n".join(current).strip())
            current = [stripped]
        else:
            current.append(stripped)
    if current:
        blocks.append("\n".join(current).strip())
    return [b for b in blocks if len(b) > 20] or primary


def _parse_experience_block(block: str) -> Optional[ExperienceEntry]:
    """
    Parsea un bloque de texto de una sola entrada de experiencia.
    Extrae: role, company, location, start_date, end_date, description.
    """
    lines = [ln.rstrip() for ln in block.split("\n") if ln.strip()]
    if not lines:
        return None

    role = ""
    company = ""
    start_date = "2020-01"
    end_date = "present"

    # Línea 0: puede ser "Cargo    Enero 2022 – Presente" o solo "Cargo"
    first_line = lines[0].strip()
    job_m = _JOB_BLOCK_START_RE.match(first_line)
    if job_m:
        role = job_m.group("role").strip()
        date_str = job_m.group("dates").strip()
        dm = DATE_RANGE_RE.search(date_str)
        if dm:
            start_date = _parse_date_to_ym(dm.group(1)) or "2020-01"
            end_date   = _parse_date_to_ym(dm.group(2)) or "present"
    else:
        # La fecha puede estar en la misma línea sin separación de espacios
        dm = DATE_RANGE_RE.search(first_line)
        if dm:
            role = first_line[:dm.start()].strip()
            start_date = _parse_date_to_ym(dm.group(1)) or "2020-01"
            end_date   = _parse_date_to_ym(dm.group(2)) or "present"
        else:
            role = first_line

    # Línea 1: empresa (y opcionalmente ubicación tras " | ")
    if len(lines) > 1:
        company_raw = lines[1].strip()
        # Quitar fechas si quedaron en la línea de empresa
        company_raw = DATE_RANGE_RE.sub("", company_raw).strip().strip("-–—").strip()
        cm = COMPANY_LINE_RE.match(company_raw)
        if cm:
            company = cm.group("company").strip()
        else:
            company = company_raw
    else:
        company = role

    # Descripción: resto de las líneas
    desc_lines = lines[2:] if len(lines) > 2 else []
    desc = " ".join(desc_lines).strip() or block

    techs = list(dict.fromkeys(TECH_RE.findall(block)))
    has_metrics = bool(METRIC_RE.search(block))
    metric_indicators = METRIC_RE.findall(block) if has_metrics else []

    return ExperienceEntry(
        company=company,
        role=role,
        start_date=start_date,
        end_date=end_date,
        description=desc,
        technologies=[t.lower() for t in techs],
        has_metrics=has_metrics,
        metric_indicators=[str(m) for m in metric_indicators],
    )


def _extract_experience(experience_text: str) -> list[ExperienceEntry]:
    if not experience_text:
        return []

    entries: list[ExperienceEntry] = []
    blocks = _split_experience_blocks(experience_text)

    for block in blocks:
        try:
            entry = _parse_experience_block(block)
            if entry:
                entries.append(entry)
        except Exception as e:
            log.warning("experience_entry_skipped", error=str(e))

    return entries[:6]


_MONTH_MAP: dict[str, str] = {
    "ene": "01", "enero": "01", "jan": "01", "january": "01",
    "feb": "02", "febrero": "02", "february": "02",
    "mar": "03", "marzo": "03", "march": "03",
    "abr": "04", "abril": "04", "apr": "04", "april": "04",
    "may": "05", "mayo": "05",
    "jun": "06", "junio": "06", "june": "06",
    "jul": "07", "julio": "07", "july": "07",
    "ago": "08", "agosto": "08", "aug": "08", "august": "08",
    "sep": "09", "sept": "09", "septiembre": "09", "september": "09",
    "oct": "10", "octubre": "10", "october": "10",
    "nov": "11", "noviembre": "11", "november": "11",
    "dic": "12", "diciembre": "12", "dec": "12", "december": "12",
}


def _parse_date_to_ym(raw: str) -> Optional[str]:
    """Convierte un string de fecha libre a YYYY-MM cuando es posible."""
    raw = raw.strip()
    # Ya está en YYYY-MM
    if re.match(r"^\d{4}-\d{2}$", raw):
        return raw
    # Sólo año → usar enero
    if re.match(r"^\d{4}$", raw):
        return f"{raw}-01"
    # MM/YYYY
    m = re.match(r"^(\d{1,2})/(\d{4})$", raw)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    # "present" / "actual" / "current" / "presente"
    if re.match(r"^(presente|actual|current|present)$", raw, re.IGNORECASE):
        return "present"
    # "Enero 2022" / "Jan 2022" / "enero2022"
    m2 = re.match(r"^([a-z\u00e1\u00e9\u00ed\u00f3\u00fa\u00fc\u00f1]+)\.?\s*(\d{4})$", raw, re.IGNORECASE)
    if m2:
        month_num = _MONTH_MAP.get(m2.group(1).lower())
        if month_num:
            return f"{m2.group(2)}-{month_num}"
    return None


# Patrón de año de graduación: "Graduado en 2018" / "2018" / "Egresado 2020"
_GRAD_YEAR_RE = re.compile(
    r"(?:graduado?\s+en|egresado?\s+en|titulado?\s+en|graduated?\s+in)?\s*(?P<year>\d{4})",
    re.IGNORECASE,
)

# Patrón de idioma con nivel: "Inglés: C1 (Avanzado)" / "Japanese: N2"
_LANG_ENTRY_RE = re.compile(
    r"(?P<lang>[A-ZÁ-Úa-zá-ú]+(?:\s+[A-Za-z]+)?)\s*:\s*(?P<level>[A-C][12]|N[1-5]|[Bb]ásico|[Ii]ntermedio|[Aa]vanzado|[Nn]ative?|[Nn]ativo?|[Bb]ilingüe|[Bb]ilingual)[^.\n]*",
    re.IGNORECASE,
)


def _extract_education(education_text: str) -> list[EducationEntry]:
    """
    Extrae entradas de educación.
    Maneja también el caso donde el header es 'Educación e Idiomas',
    en cuyo caso el texto mezcla grados y entradas de idioma.
    """
    if not education_text:
        return []

    # Separar la parte de idiomas si están embebidos (líneas con patrón idioma:nivel)
    # para no confundirlos con institución/grado
    clean_lines = []
    for line in education_text.split("\n"):
        stripped = line.strip()
        # Si la línea es un bullet de idioma, no la incluir en educación
        if _LANG_ENTRY_RE.search(stripped) and stripped.startswith("•"):
            continue
        clean_lines.append(line)
    education_only = "\n".join(clean_lines)

    entries: list[EducationEntry] = []
    blocks = re.split(r"\n{2,}", education_only.strip())
    if len(blocks) == 1:
        # Sin doble salto: tratar cada línea no-bullet como un posible bloque
        blocks = [education_only]

    for block in blocks:
        block = block.strip()
        if len(block) < 6:
            continue
        lines = [ln.strip() for ln in block.split("\n") if ln.strip() and not ln.strip().startswith("•")]
        if not lines:
            continue

        # Buscar línea con año de graduación
        degree = None
        institution = None
        end_date = None

        for ln in lines:
            ym = _GRAD_YEAR_RE.search(ln)
            if ym and degree is None:
                # Esta línea contiene el año → es grado + año
                year = ym.group("year")
                end_date = f"{year}-01"
                # El grado es todo lo anterior al año
                candidate_degree = ln[:ym.start()].strip().strip("-–— ").strip()
                degree = candidate_degree if candidate_degree else ln.strip()
            elif institution is None:
                # Primera línea sin año → puede ser institución o grado
                # Si ya tenemos degree, esta es la institución
                if degree is not None:
                    institution = ln
                else:
                    # Aún no tenemos nada: guardar como institución provisional
                    institution = ln
            elif degree is None:
                degree = ln

        # Si el degree quedó vacío (año al inicio de línea), usar la primera línea
        if not institution:
            institution = lines[0] if lines else ""
        if not degree and len(lines) > 1:
            degree = lines[1]

        # Fallback: buscar DATE_RANGE_RE si no encontramos año suelto
        if not end_date:
            dm = DATE_RANGE_RE.search(block)
            if dm:
                end_date = _parse_date_to_ym(dm.group(2))

        entries.append(
            EducationEntry(
                institution=institution,
                degree=degree,
                field_of_study=None,
                end_date=end_date,
            )
        )

    return entries[:4]


def _extract_languages_from_education(education_text: str) -> list[str]:
    """
    Extrae idiomas embebidos en la sección de educación
    cuando el header fue 'Educación e Idiomas'.
    Formato: '• Inglés: C1 (Avanzado) - Certificación TOEFL iBT 105.'
    """
    if not education_text:
        return []
    results = []
    for m in _LANG_ENTRY_RE.finditer(education_text):
        lang = m.group("lang").strip()
        level = m.group("level").strip()
        results.append(f"{lang}: {level}")
    return results


def _extract_certifications_from_education(education_text: str) -> list[str]:
    """
    Extrae certificaciones mencionadas en la sección de educación/idiomas.
    Detecta patrones: 'Certificación TOEFL iBT 105', 'JLPT Certified', etc.
    """
    if not education_text:
        return []
    cert_re = re.compile(
        r"(?:Certificaci[oó]n|Certificado|Certified|TOEFL|IELTS|JLPT|Cambridge|DELE|\bCert\.?)\s+[\w\s.]+",
        re.IGNORECASE,
    )
    seen: dict[str, None] = {}
    for m in cert_re.finditer(education_text):
        val = m.group(0).strip().rstrip(".")
        if len(val) > 4:
            seen.setdefault(val, None)
    return list(seen.keys())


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

        # Languages: sección propia o embebida dentro de educación
        lang_section = sections.get("languages", "")
        edu_section  = sections.get("education", "")
        if lang_section:
            languages = _extract_list(lang_section)
        else:
            # Intentar extraer idiomas embebidos en la sección education/idiomas
            languages = _extract_languages_from_education(edu_section)

        # Certifications: sección propia o embebida en education
        cert_section = sections.get("certifications", "")
        if cert_section:
            certs = _extract_list(cert_section)
        else:
            certs = _extract_certifications_from_education(edu_section)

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
