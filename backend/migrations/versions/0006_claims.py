"""Private claims and user-judged relations to immutable source anchors."""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('claims',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('revision > 0', name='ck_claim_revision'))
    op.create_index('ix_claims_owner_id', 'claims', ['owner_id'])
    op.create_table('evidence_relations',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('claim_id', sa.Integer(), sa.ForeignKey('claims.id', ondelete='CASCADE'), nullable=False),
        sa.Column('anchor_id', sa.Integer(), sa.ForeignKey('anchors.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('claim_id', 'anchor_id', name='uq_claim_anchor'),
        sa.CheckConstraint("kind IN ('supports', 'contradicts', 'related')", name='ck_evidence_kind'))
    op.create_index('ix_evidence_relations_anchor_id', 'evidence_relations', ['anchor_id'])


def downgrade():
    op.drop_table('evidence_relations')
    op.drop_table('claims')
