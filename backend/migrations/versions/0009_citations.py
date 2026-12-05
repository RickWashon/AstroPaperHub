"""Source-deposited reference snapshots; no inferred or private relations."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('citation_snapshots',
        sa.Column('check_id', sa.Integer(), sa.ForeignKey('metadata_checks.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('list_present', sa.Boolean(), nullable=False),
        sa.Column('declared_count', sa.Integer()),
        sa.Column('entry_count', sa.Integer(), nullable=False),
        sa.Column('imported_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('entry_count >= 0 AND (declared_count IS NULL OR declared_count >= 0)', name='ck_citation_counts'))
    op.create_table('citation_relations',
        sa.Column('check_id', sa.Integer(), sa.ForeignKey('citation_snapshots.check_id', ondelete='CASCADE'), primary_key=True),
        sa.Column('ordinal', sa.Integer(), primary_key=True),
        sa.Column('target_doi', sa.Text()),
        sa.Column('reference', JSONB(), nullable=False),
        sa.CheckConstraint('ordinal > 0', name='ck_citation_ordinal'))
    op.create_index('ix_citation_relations_target_doi', 'citation_relations', ['target_doi'])


def downgrade():
    op.drop_table('citation_relations')
    op.drop_table('citation_snapshots')
