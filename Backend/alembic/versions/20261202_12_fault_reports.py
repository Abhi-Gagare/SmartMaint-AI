"""Add technician fault reporting."""
from alembic import op
import sqlalchemy as sa

revision = '20261202_12'
down_revision = '20261202_11'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('fault_reports',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('organization_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('reporter_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('work_order_id', sa.Integer(), sa.ForeignKey('work_orders.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('machine_id', sa.Integer(), sa.ForeignKey('machines.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('title', sa.String(160), nullable=False), sa.Column('description', sa.Text(), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False), sa.Column('status', sa.String(20), nullable=False),
        sa.Column('breakdown_id', sa.Integer(), sa.ForeignKey('breakdowns.id', ondelete='RESTRICT'), unique=True),
        sa.Column('reviewed_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT')),
        sa.Column('reviewed_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('submitted','reviewed','converted','cancelled')", name='ck_fault_report_status'),
        sa.CheckConstraint("(status = 'converted') = (breakdown_id IS NOT NULL)", name='ck_fault_report_breakdown'))
    op.create_index('ix_fault_reports_organization_id', 'fault_reports', ['organization_id'])


def downgrade():
    raise RuntimeError('Fault-report migration cannot be downgraded automatically because it contains history.')
