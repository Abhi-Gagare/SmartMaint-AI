"""Add preventive schedules and work-order occurrence history."""
from alembic import op
import sqlalchemy as sa

revision = '20261201_08'
down_revision = '20261201_07'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('preventive_schedules',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('organization_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('machine_id', sa.Integer(), sa.ForeignKey('machines.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('title', sa.String(160), nullable=False), sa.Column('description', sa.Text()),
        sa.Column('priority', sa.String(20), nullable=False), sa.Column('interval_days', sa.Integer(), nullable=False),
        sa.Column('next_due', sa.Date(), nullable=False), sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('interval_days BETWEEN 1 AND 3650', name='ck_preventive_interval'),
        sa.CheckConstraint("priority IN ('low','medium','high','critical')", name='ck_preventive_priority'))
    op.create_index('ix_preventive_schedules_organization_id', 'preventive_schedules', ['organization_id'])
    op.create_table('preventive_occurrences',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('schedule_id', sa.Integer(), sa.ForeignKey('preventive_schedules.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('due_date', sa.Date(), nullable=False),
        sa.Column('work_order_id', sa.Integer(), sa.ForeignKey('work_orders.id', ondelete='RESTRICT'), nullable=False, unique=True),
        sa.UniqueConstraint('schedule_id', 'due_date', name='uq_preventive_schedule_due'))
    op.create_index('ix_preventive_occurrences_schedule_id', 'preventive_occurrences', ['schedule_id'])


def downgrade():
    op.drop_table('preventive_occurrences')
    op.drop_table('preventive_schedules')
