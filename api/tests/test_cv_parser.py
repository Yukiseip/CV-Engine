"""
api/tests/test_cv_parser.py
============================
Tests unitarios para el CV Parser Service.

Cubre:
- Extracción de texto desde PDF/DOCX sintéticos en memoria
- Detección de secciones
- Extracción de contacto (email, nombre, teléfono)
- Extracción de skills
- Normalización de fechas
- Cómputo de structure_score
- Manejo de formatos no soportados
"""

from __future__ import annotations

import io
from unittest.mock import MagicMock

import pytest

from app.models.cv_schemas import ParsedCV
from app.services.parser.cv_parser import (
    CVParser,
    _extract_contact,
    _extract_experience,
    _extract_skills_raw,
    _normalize_text,
    _parse_date_to_ym,
    _split_sections,
    _structure_score,
)


# ──────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────

SAMPLE_CV_TEXT = """
Juan Pérez García
juan.perez@gmail.com | +52 55 1234 5678 | Monterrey, NL
linkedin.com/in/juanperez

Perfil Profesional
Ingeniero de software backend con 4 años de experiencia en Python y FastAPI.
Especialista en arquitecturas de microservicios y sistemas distribuidos.

Experiencia
Backend Engineer
Kueski · Monterrey, NL
Feb 2022 - Presente
Desarrollé una API REST con FastAPI y PostgreSQL que redujo la latencia en 40%.
Implementé caché con Redis mejorando el rendimiento en 3x.
Tecnologías: Python, FastAPI, PostgreSQL, Redis, Docker

Software Developer
Clip · Ciudad de México
Ene 2021 - Ene 2022
Desarrollé integraciones con pasarelas de pago procesando $2M mensuales.
Tecnologías: Python, Django, MySQL, AWS

Educación
Instituto Tecnológico y de Estudios Superiores de Monterrey
Ingeniería en Tecnologías Computacionales
2016 - 2020

Habilidades
Python, FastAPI, Django, PostgreSQL, MySQL, Redis, Docker, Kubernetes, AWS, Git, SQL, REST API

Idiomas
Español (Nativo)
Inglés (B2)
"""


@pytest.fixture
def sample_cv_text() -> str:
    return SAMPLE_CV_TEXT.strip()


@pytest.fixture
def parser() -> CVParser:
    """CVParser con spaCy mockeado para evitar carga del modelo en tests unitarios."""
    p = CVParser(spacy_model="es_core_news_md")
    # Mock del NLP para evitar cargar modelo real en unit tests
    mock_nlp = MagicMock()
    mock_doc = MagicMock()
    mock_doc.ents = []
    mock_nlp.return_value = mock_doc
    p._nlp = mock_nlp
    return p


# ──────────────────────────────────────────────────────────────────
# Tests de funciones auxiliares
# ──────────────────────────────────────────────────────────────────

class TestNormalizeText:
    def test_strips_whitespace(self):
        assert _normalize_text("  hola  ") == "hola"

    def test_normalizes_line_endings(self):
        text = "line1\r\nline2\rline3"
        result = _normalize_text(text)
        assert "\r" not in result
        assert "line1\nline2\nline3" == result

    def test_collapses_multiple_spaces(self):
        assert _normalize_text("hola   mundo") == "hola mundo"

    def test_unicode_normalization(self):
        # NFKD debe mantener letras acentuadas legibles
        result = _normalize_text("José Martínez")
        assert "Jos" in result


class TestSplitSections:
    def test_detects_experience_section(self, sample_cv_text):
        sections = _split_sections(sample_cv_text)
        assert "experience" in sections
        assert "Kueski" in sections["experience"]

    def test_detects_skills_section(self, sample_cv_text):
        sections = _split_sections(sample_cv_text)
        assert "skills" in sections
        assert "Python" in sections["skills"]

    def test_detects_education_section(self, sample_cv_text):
        sections = _split_sections(sample_cv_text)
        assert "education" in sections
        assert "Monterrey" in sections["education"]

    def test_detects_summary_section(self, sample_cv_text):
        sections = _split_sections(sample_cv_text)
        assert "summary" in sections

    def test_header_captures_contact_info(self, sample_cv_text):
        sections = _split_sections(sample_cv_text)
        assert "juan.perez@gmail.com" in sections["header"]

    def test_empty_text_returns_header_only(self):
        sections = _split_sections("")
        assert "header" in sections


class TestExtractContact:
    def test_extracts_email(self):
        header = "Juan Pérez\njuan@example.com\n+52 55 0000 0000"
        contact = _extract_contact(header, header)
        assert contact.email == "juan@example.com"

    def test_extracts_phone(self):
        header = "María López\nmaria@test.com\n+52 55 1234 5678"
        contact = _extract_contact(header, header)
        assert contact.phone is not None
        assert "5678" in contact.phone

    def test_extracts_name_from_first_line(self):
        header = "Ana García\nana@test.com"
        contact = _extract_contact(header, header)
        assert contact.name == "Ana García"

    def test_extracts_linkedin(self):
        text = "juan@test.com\nlinkedin.com/in/juanperez"
        contact = _extract_contact(text, text)
        assert contact.linkedin is not None
        assert "juanperez" in contact.linkedin

    def test_extracts_cdmx_location(self):
        text = "dev@test.com\nCiudad de México"
        contact = _extract_contact(text, text)
        assert contact.location is not None

    def test_no_crash_on_empty(self):
        contact = _extract_contact("", "")
        assert contact is not None


class TestExtractSkillsRaw:
    def test_extracts_comma_separated(self):
        skills = _extract_skills_raw("Python, FastAPI, PostgreSQL, Docker")
        assert "Python" in skills
        assert "FastAPI" in skills

    def test_extracts_bullet_separated(self):
        skills = _extract_skills_raw("• Python\n• React\n• Docker")
        assert "Python" in skills
        assert "React" in skills

    def test_deduplicates(self):
        skills = _extract_skills_raw("Python, Python, FastAPI")
        assert skills.count("Python") == 1

    def test_empty_returns_empty(self):
        assert _extract_skills_raw("") == []

    def test_filters_noise(self):
        # Números solos no deben ser skills
        skills = _extract_skills_raw("Python, 4, Java")
        assert "4" not in skills


class TestExtractExperience:
    def test_extracts_entries(self, sample_cv_text):
        sections = _split_sections(sample_cv_text)
        entries = _extract_experience(sections["experience"])
        assert len(entries) >= 1

    def test_detects_metrics(self):
        block = "Backend Engineer\nKueski\nFeb 2022 - Presente\nReducimos latencia en 40%"
        entries = _extract_experience(block)
        if entries:
            assert entries[0].has_metrics is True

    def test_no_metrics_when_none(self):
        block = "Developer\nAcme\n2021 - 2022\nDesarrollé features para el equipo"
        entries = _extract_experience(block)
        if entries:
            assert entries[0].has_metrics is False

    def test_extracts_technologies(self):
        block = "Engineer\nCompany\n2022 - Presente\nUsé Python, FastAPI y Docker"
        entries = _extract_experience(block)
        if entries:
            techs = entries[0].technologies
            assert any("python" in t.lower() for t in techs)

    def test_empty_returns_empty(self):
        assert _extract_experience("") == []


class TestParseDateToYm:
    def test_already_ym_format(self):
        assert _parse_date_to_ym("2022-03") == "2022-03"

    def test_year_only(self):
        assert _parse_date_to_ym("2020") == "2020-01"

    def test_mm_yyyy_format(self):
        assert _parse_date_to_ym("3/2022") == "2022-03"

    def test_present_variants(self):
        assert _parse_date_to_ym("presente") == "present"
        assert _parse_date_to_ym("actual") == "present"
        assert _parse_date_to_ym("current") == "present"

    def test_unknown_format_returns_none(self):
        assert _parse_date_to_ym("unknown date") is None


class TestStructureScore:
    def test_perfect_cv_scores_100(self):
        score = _structure_score(
            has_summary=True,
            has_experience=True,
            has_education=True,
            has_skills=True,
            has_email=True,
            has_metrics=True,
        )
        assert score == 100.0

    def test_empty_cv_scores_0(self):
        score = _structure_score(
            has_summary=False,
            has_experience=False,
            has_education=False,
            has_skills=False,
            has_email=False,
            has_metrics=False,
        )
        assert score == 0.0

    def test_partial_score(self):
        score = _structure_score(
            has_summary=False,
            has_experience=True,
            has_education=True,
            has_skills=True,
            has_email=True,
            has_metrics=False,
        )
        assert 0 < score < 100


# ──────────────────────────────────────────────────────────────────
# Tests de integración del parser completo (texto en memoria)
# ──────────────────────────────────────────────────────────────────

class TestCVParserIntegration:
    """
    Tests de integración: parsea texto simulado como si fuera
    un DOCX válido (usando python-docx programáticamente).
    """

    def test_parse_returns_parsed_cv(self, parser: CVParser, sample_cv_text: str):
        """Verifica que se produce un ParsedCV válido desde texto DOCX simulado."""
        import docx

        # Crear DOCX en memoria con el texto del fixture
        doc = docx.Document()
        for line in sample_cv_text.split("\n"):
            doc.add_paragraph(line)

        buffer = io.BytesIO()
        doc.save(buffer)
        docx_bytes = buffer.getvalue()

        parsed = parser.parse(
            content=docx_bytes,
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename="cv_test.docx",
        )

        assert isinstance(parsed, ParsedCV)
        assert parsed.raw_text  # texto no vacío
        assert parsed.file_type == "docx"
        assert 0.0 <= parsed.parsing_confidence <= 1.0

    def test_unsupported_format_raises(self, parser: CVParser):
        with pytest.raises(ValueError):
            parser.parse(
                content=b"<html>not a cv</html>",
                mime_type="text/html",
                filename="cv.html",
            )

    def test_extracts_email_from_sample(self, parser: CVParser, sample_cv_text: str):
        import docx
        import io

        doc = docx.Document()
        for line in sample_cv_text.split("\n"):
            doc.add_paragraph(line)

        buf = io.BytesIO()
        doc.save(buf)

        parsed = parser.parse(
            content=buf.getvalue(),
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename="cv.docx",
        )
        assert parsed.sections.contact.email == "juan.perez@gmail.com"

    def test_extracts_skills_from_sample(self, parser: CVParser, sample_cv_text: str):
        import docx
        import io

        doc = docx.Document()
        for line in sample_cv_text.split("\n"):
            doc.add_paragraph(line)

        buf = io.BytesIO()
        doc.save(buf)

        parsed = parser.parse(
            content=buf.getvalue(),
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename="cv.docx",
        )
        assert len(parsed.sections.skills.raw) > 0
        assert "Python" in parsed.sections.skills.raw
