"""Immutable private PDF assets, exact-file anchors and personal annotations."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('document_assets',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('owner_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),
        sa.Column('work_id',sa.Integer(),sa.ForeignKey('works.id'),nullable=False),
        sa.Column('sha256',sa.String(64),nullable=False),
        sa.Column('storage_key',sa.String(),nullable=False,unique=True),
        sa.Column('filename',sa.String(),nullable=False),
        sa.Column('byte_size',sa.Integer(),nullable=False),
        sa.Column('page_count',sa.Integer(),nullable=False),
        sa.Column('page_texts',postgresql.JSONB(),nullable=False),
        sa.Column('extraction_warnings',postgresql.JSONB(),nullable=False),
        sa.Column('extractor',sa.String(),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.UniqueConstraint('owner_id','work_id','sha256',name='uq_private_document'))
    op.create_index('ix_document_assets_owner_id','document_assets',['owner_id'])
    op.create_table('anchors',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('document_asset_id',sa.Integer(),sa.ForeignKey('document_assets.id',ondelete='CASCADE'),nullable=False),
        sa.Column('page',sa.Integer(),nullable=False),
        sa.Column('text_start',sa.Integer()),sa.Column('text_end',sa.Integer()),
        sa.Column('quote',sa.Text()),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint('page > 0',name='ck_anchor_page'),
        sa.CheckConstraint('(text_start IS NULL AND text_end IS NULL AND quote IS NULL) OR '
                           '(text_start IS NOT NULL AND text_end IS NOT NULL AND text_start >= 0 AND text_end > text_start AND quote IS NOT NULL)',name='ck_anchor_range'))
    op.create_index('ix_anchors_document_asset_id','anchors',['document_asset_id'])
    op.create_table('annotations',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('anchor_id',sa.Integer(),sa.ForeignKey('anchors.id',ondelete='CASCADE'),nullable=False,unique=True),
        sa.Column('body',sa.Text(),nullable=False),sa.Column('revision',sa.Integer(),nullable=False),
        sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False),
        sa.CheckConstraint('revision > 0',name='ck_annotation_revision'))


def downgrade():
    op.drop_table('annotations')
    op.drop_table('anchors')
    op.drop_table('document_assets')
