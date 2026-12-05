"""Persist source-check history separately from imported metadata."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('metadata_checks',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('work_version_id', sa.Integer(), sa.ForeignKey('work_versions.id'), nullable=False),
        sa.Column('authority', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('checked_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('request_url', sa.Text(), nullable=False),
        sa.Column('response_sha256', sa.String(64)),
        sa.Column('policy', sa.String(), nullable=False),
        sa.Column('fields', postgresql.JSONB(), nullable=False),
        sa.Column('error', sa.Text()),
        sa.CheckConstraint("status IN ('matched', 'differences', 'unavailable')", name='ck_metadata_check_status'))
    op.create_index('ix_metadata_checks_work_version_id', 'metadata_checks', ['work_version_id'])


def downgrade():
    op.drop_table('metadata_checks')
