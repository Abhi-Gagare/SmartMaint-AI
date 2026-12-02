"""Add organization-scoped breakdown and downtime records."""
from alembic import op
import sqlalchemy as sa

revision = '20261202_09'
down_revision = '20261201_08'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('breakdowns',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('organization_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('machine_id', sa.Integer(), sa.ForeignKey('machines.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('work_order_id', sa.Integer(), sa.ForeignKey('work_orders.id', ondelete='RESTRICT')),
        sa.Column('title', sa.String(160), nullable=False), sa.Column('description', sa.Text(), nullable=False),
        sa.Column('resolution', sa.Text()),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False), sa.Column('ended_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('ended_at IS NULL OR ended_at >= started_at', name='ck_breakdown_time_order'))
    op.create_index('ix_breakdowns_organization_id', 'breakdowns', ['organization_id'])


def downgrade():
    op.drop_table('breakdowns')
