"""Invited identities and isolated personal reading records."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('users', sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('handle', sa.String(40), nullable=False, unique=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    for name in ('login_invitations', 'login_sessions'):
        op.create_table(name,
            sa.Column('token_hash', sa.String(64), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
        op.create_index('ix_' + name + '_user_id', name, ['user_id'])
    op.create_table('personal_paper_states',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('work_id', sa.Integer(), sa.ForeignKey('works.id'), primary_key=True),
        sa.Column('reading_status', sa.String(20), nullable=False),
        sa.Column('tags', postgresql.JSONB(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("reading_status IN ('to_read', 'reading', 'read')", name='ck_reading_status'),
        sa.CheckConstraint('revision > 0', name='ck_personal_revision'))


def downgrade():
    op.drop_table('personal_paper_states')
    op.drop_table('login_sessions')
    op.drop_table('login_invitations')
    op.drop_table('users')
