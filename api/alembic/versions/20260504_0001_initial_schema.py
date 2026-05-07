"""
alembic/versions/20260504_0001_initial_schema.py
=================================================
Migración inicial: crea todas las tablas del CV Simulator.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── skills ────────────────────────────────────────────────────
    op.create_table(
        "skills",
        sa.Column("skill_id", sa.String(100), primary_key=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("aliases", JSONB, nullable=False, server_default="[]"),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("related_to", JSONB, nullable=False, server_default="[]"),
        sa.Column("market_demand_score", sa.Integer, nullable=False, server_default="50"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_skills_category", "skills", ["category"])
    op.create_index("idx_skills_active", "skills", ["is_active"])

    # ── cvs ───────────────────────────────────────────────────────
    op.create_table(
        "cvs",
        sa.Column("cv_id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_ip", sa.String(45), nullable=True),
        sa.Column("file_name", sa.String(500), nullable=True),
        sa.Column("file_type", sa.String(10), nullable=False),
        sa.Column("file_size_bytes", sa.Integer, nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=True),
        sa.Column("raw_text", sa.Text, nullable=False),
        sa.Column("sections", JSONB, nullable=False, server_default="{}"),
        sa.Column("parsing_confidence", sa.Float, nullable=False, server_default="0.0"),
        sa.Column("parsing_errors", JSONB, nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_cvs_created_at", "cvs", ["created_at"])
    op.create_index("idx_cvs_user_ip", "cvs", ["user_ip"])

    # ── job_postings ──────────────────────────────────────────────
    op.create_table(
        "job_postings",
        sa.Column("job_id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("role_category", sa.String(50), nullable=False),
        sa.Column("role_level", sa.String(20), nullable=False),
        sa.Column("title_raw", sa.String(500), nullable=False),
        sa.Column("company", sa.String(300), nullable=False),
        sa.Column("location", sa.String(200), nullable=False, server_default="remote"),
        sa.Column("required_skills", JSONB, nullable=False, server_default="[]"),
        sa.Column("optional_skills", JSONB, nullable=False, server_default="[]"),
        sa.Column("min_years_experience", sa.Float, nullable=False, server_default="0"),
        sa.Column("preferred_years", sa.Float, nullable=False, server_default="0"),
        sa.Column("education_required", sa.String(300), nullable=True),
        sa.Column("description_raw", sa.Text, nullable=True),
        sa.Column("qdrant_embedded", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("posted_at", sa.DateTime, nullable=True),
        sa.Column("scraped_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_jobs_role_category", "job_postings", ["role_category"])
    op.create_index("idx_jobs_role_level_active", "job_postings", ["role_category", "role_level", "is_active"])
    op.create_index("idx_jobs_embedded", "job_postings", ["qdrant_embedded"])

    # ── cv_assessments ────────────────────────────────────────────
    op.create_table(
        "cv_assessments",
        sa.Column("assessment_id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("cv_id", UUID(as_uuid=True), sa.ForeignKey("cvs.cv_id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", UUID(as_uuid=True), sa.ForeignKey("job_postings.job_id", ondelete="SET NULL"), nullable=True),
        sa.Column("ats_score_total", sa.Float, nullable=False),
        sa.Column("ats_score_json", JSONB, nullable=False),
        sa.Column("market_match_json", JSONB, nullable=False, server_default="{}"),
        sa.Column("quality_analysis_json", JSONB, nullable=False),
        sa.Column("recommendations_json", JSONB, nullable=False, server_default="[]"),
        sa.Column("simulated_decision_json", JSONB, nullable=False),
        sa.Column("verdict", sa.String(30), nullable=False),
        sa.Column("processing_time_ms", sa.Integer, nullable=True),
        sa.Column("generated_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_assessment_cv_job", "cv_assessments", ["cv_id", "job_id", "generated_at"])
    op.create_index("idx_assessment_verdict", "cv_assessments", ["verdict"])

    # ── synthetic_cvs ─────────────────────────────────────────────
    op.create_table(
        "synthetic_cvs",
        sa.Column("cv_id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("generation_method", sa.String(30), nullable=False),
        sa.Column("target_role", sa.String(50), nullable=False),
        sa.Column("target_level", sa.String(20), nullable=False),
        sa.Column("quality_label", sa.String(20), nullable=False),
        sa.Column("content_json", JSONB, nullable=False),
        sa.Column("intentional_issues", JSONB, nullable=False, server_default="[]"),
        sa.Column("expected_ats_min", sa.Integer, nullable=False),
        sa.Column("expected_ats_max", sa.Integer, nullable=False),
        sa.Column("validation_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_synthetic_role_quality", "synthetic_cvs", ["target_role", "quality_label"])
    op.create_index("idx_synthetic_validation", "synthetic_cvs", ["validation_status"])


def downgrade() -> None:
    op.drop_table("synthetic_cvs")
    op.drop_table("cv_assessments")
    op.drop_table("job_postings")
    op.drop_table("cvs")
    op.drop_table("skills")
