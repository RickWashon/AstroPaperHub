"""Public metadata embeddings; private documents never enter this table."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from pgvector.sqlalchemy import Vector

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('embeddings',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('work_version_id', sa.Integer(), sa.ForeignKey('work_versions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('model_signature', sa.String(64), nullable=False),
        sa.Column('input_sha256', sa.String(64), nullable=False),
        sa.Column('model_metadata', JSONB(), nullable=False),
        sa.Column('source_title', sa.Text(), nullable=False),
        sa.Column('source_abstract', sa.Text()),
        sa.Column('search_vector', TSVECTOR(), sa.Computed(
            "to_tsvector('english'::regconfig, source_title || ' ' || coalesce(source_abstract, ''))", persisted=True), nullable=False),
        sa.Column('vector', Vector(384), nullable=False),
        sa.Column('window_count', sa.Integer(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('work_version_id', 'model_signature', name='uq_embedding_version_model'),
        sa.CheckConstraint('window_count > 0 AND token_count > 0', name='ck_embedding_counts'))
    op.create_index('ix_embeddings_work_version_id', 'embeddings', ['work_version_id'])
    op.create_index('ix_embeddings_model_signature', 'embeddings', ['model_signature'])
    op.create_index('ix_embedding_vector', 'embeddings', ['vector'], postgresql_using='hnsw', postgresql_ops={'vector': 'vector_cosine_ops'})
    op.create_index('ix_embedding_terms', 'embeddings', ['search_vector'], postgresql_using='gin')


def downgrade():
    op.drop_table('embeddings')
