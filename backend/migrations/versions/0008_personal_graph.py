"""Private graph positions and judgments, separate from public similarity."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('personal_graph_nodes',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('center_work_id', sa.Integer(), sa.ForeignKey('works.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('work_id', sa.Integer(), sa.ForeignKey('works.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('x', sa.Float()), sa.Column('y', sa.Float()),
        sa.Column('judgment', JSONB(none_as_null=True)),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('center_work_id <> work_id', name='ck_graph_not_self'),
        sa.CheckConstraint('revision > 0', name='ck_graph_revision'),
        sa.CheckConstraint('(x IS NULL AND y IS NULL) OR (x IS NOT NULL AND y IS NOT NULL AND x BETWEEN 0 AND 1 AND y BETWEEN 0 AND 1)', name='ck_graph_position'))


def downgrade():
    op.drop_table('personal_graph_nodes')
