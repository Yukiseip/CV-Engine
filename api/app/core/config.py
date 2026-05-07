"""
core/config.py
==============
Configuración centralizada del sistema usando Pydantic Settings.
Todas las variables de entorno se definen aquí con tipos y validaciones.
NUNCA usar magic numbers en el código — siempre referenciar settings.
"""

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field, PostgresDsn, RedisDsn, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ─── Entorno ───────────────────────────────────────────────────
    env: Literal["development", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # ─── Base de datos (PostgreSQL) ────────────────────────────────
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://cvuser:cvpassword@postgres:5432/cv_simulator"
    )

    # ─── Vector DB (Qdrant) ────────────────────────────────────────
    qdrant_url: AnyHttpUrl = Field(default="http://qdrant:6333")
    qdrant_collection: str = "job_postings"

    # ─── Cache (Redis) ─────────────────────────────────────────────
    redis_url: RedisDsn = Field(default="redis://redis:6379/0")

    # ─── IA Generativa — Principal (Groq) ─────────────────────────
    groq_api_key: str = Field(default="", min_length=0)
    groq_model: str = "llama-3.3-70b-versatile"
    groq_timeout_seconds: int = Field(default=10, ge=1, le=60)
    groq_max_retries: int = Field(default=3, ge=1, le=5)

    # ─── IA Generativa — Fallback (Mistral) ───────────────────────
    mistral_api_key: str = Field(default="")
    mistral_model: str = "mistral-large-latest"
    mistral_timeout_seconds: int = Field(default=15, ge=1, le=60)

    # ─── Object Storage (MinIO / S3) ───────────────────────────────
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "cvs"
    minio_use_ssl: bool = False

    # ─── Embeddings ────────────────────────────────────────────────
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dimensions: int = Field(default=384, ge=1)

    # ─── ATS Scoring — Pesos (deben sumar 1.0) ────────────────────
    ats_keyword_weight: float = Field(default=0.35, ge=0, le=1)
    ats_experience_weight: float = Field(default=0.25, ge=0, le=1)
    ats_structure_weight: float = Field(default=0.20, ge=0, le=1)
    ats_readability_weight: float = Field(default=0.20, ge=0, le=1)

    # ─── Thresholds de negocio ────────────────────────────────────
    ats_threshold_rejected: float = Field(default=40.0, ge=0, le=100)
    ats_threshold_strong: float = Field(default=75.0, ge=0, le=100)
    quality_coherence_min_for_pass: float = Field(default=50.0, ge=0, le=100)

    # ─── Límites de archivos ──────────────────────────────────────
    max_cv_size_mb: int = Field(default=10, ge=1, le=50)

    # ─── Rate limiting (por usuario) ─────────────────────────────
    max_cvs_per_hour: int = Field(default=500, ge=1)
    max_cvs_per_day: int = Field(default=20, ge=1)

    # ─── API ──────────────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, ge=1, le=65535)
    # Almacenado como str; usar cors_origins_list en el código
    cors_origins: str = "http://localhost:3001,http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        """Parsea CORS_ORIGINS desde string separado por comas o JSON."""
        v = self.cors_origins.strip()
        if v.startswith("["):
            import json
            return json.loads(v)
        return [o.strip() for o in v.split(",") if o.strip()]

    # ─── Validadores ──────────────────────────────────────────────
    @model_validator(mode="after")
    def validate_ats_weights_sum_to_one(self) -> "Settings":
        total = (
            self.ats_keyword_weight
            + self.ats_experience_weight
            + self.ats_structure_weight
            + self.ats_readability_weight
        )
        if abs(total - 1.0) > 0.001:
            raise ValueError(
                f"Los pesos ATS deben sumar exactamente 1.0. Suma actual: {total:.4f}. "
                f"Revisa ATS_KEYWORD_WEIGHT, ATS_EXPERIENCE_WEIGHT, "
                f"ATS_STRUCTURE_WEIGHT, ATS_READABILITY_WEIGHT en .env"
            )
        return self

    @model_validator(mode="after")
    def validate_thresholds_order(self) -> "Settings":
        if self.ats_threshold_rejected >= self.ats_threshold_strong:
            raise ValueError(
                "ATS_THRESHOLD_REJECTED debe ser menor que ATS_THRESHOLD_STRONG. "
                f"Actual: rejected={self.ats_threshold_rejected}, "
                f"strong={self.ats_threshold_strong}"
            )
        return self

    @property
    def max_cv_size_bytes(self) -> int:
        return self.max_cv_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def groq_available(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key.startswith("gsk_"))

    @property
    def mistral_available(self) -> bool:
        return bool(self.mistral_api_key)


@lru_cache
def get_settings() -> Settings:
    """
    Retorna la instancia singleton de Settings.
    Usar get_settings() en lugar de instanciar Settings() directamente.
    En tests, usar app.dependency_overrides para mockear.
    """
    return Settings()


# Instancia global — importar desde aquí
settings = get_settings()
