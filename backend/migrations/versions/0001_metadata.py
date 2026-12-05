"""Public work metadata and explicit versions."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table("data_sources", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name", sa.String(40), nullable=False, unique=True), sa.Column("base_url", sa.String, nullable=False))
    op.create_table("works", sa.Column("id", sa.Integer, primary_key=True), sa.Column("source_id", sa.Integer, sa.ForeignKey("data_sources.id"), nullable=False), sa.Column("external_id", sa.String(100), nullable=False), sa.UniqueConstraint("source_id", "external_id"))
    op.create_table("work_versions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("work_id", sa.Integer, sa.ForeignKey("works.id"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("title", sa.Text, nullable=False), sa.Column("abstract", sa.Text, nullable=False),
        sa.Column("authors", postgresql.JSONB, nullable=False), sa.Column("categories", postgresql.JSONB, nullable=False),
        sa.Column("primary_category", sa.String(100), nullable=False), sa.Column("doi", sa.String),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_url", sa.String, nullable=False),
        sa.UniqueConstraint("work_id", "version"), sa.CheckConstraint("version > 0"))
    op.create_index("ix_work_versions_updated_at", "work_versions", ["updated_at"])


def downgrade():
    op.drop_table("work_versions")
    op.drop_table("works")
    op.drop_table("data_sources")
