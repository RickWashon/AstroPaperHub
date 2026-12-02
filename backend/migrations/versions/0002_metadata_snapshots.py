"""Represent source snapshots without inventing document version numbers."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("work_versions", "version", nullable=True)
    op.alter_column("work_versions", "abstract", nullable=True)
    op.add_column("work_versions", sa.Column("record_digest", sa.String(64)))
    op.add_column("work_versions", sa.Column("metadata_source_url", sa.String))
    op.add_column("work_versions", sa.Column("metadata_snapshot_sha256", sa.String(64)))
    op.create_unique_constraint("uq_work_snapshot", "work_versions", ["work_id", "record_digest"])
    op.create_check_constraint("ck_version_or_snapshot", "work_versions", "version IS NOT NULL OR record_digest IS NOT NULL")


def downgrade():
    # Refuse if unknown versions/abstracts remain; never fabricate data on downgrade.
    op.alter_column("work_versions", "version", nullable=False)
    op.alter_column("work_versions", "abstract", nullable=False)
    op.drop_constraint("ck_version_or_snapshot", "work_versions", type_="check")
    op.drop_constraint("uq_work_snapshot", "work_versions", type_="unique")
    op.drop_column("work_versions", "metadata_snapshot_sha256")
    op.drop_column("work_versions", "metadata_source_url")
    op.drop_column("work_versions", "record_digest")
