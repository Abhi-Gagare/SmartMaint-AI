"""Create account-owned work orders."""
from alembic import op
import sqlalchemy as sa
revision = '20261122_04'
down_revision = '20261122_03'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('work_orders',
        sa.Column('id', sa.Integer(), primary_key=True), sa.Column('number', sa.String(40), nullable=False, unique=True),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('machine_id', sa.Integer(), sa.ForeignKey('machines.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('assigned_user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT')),
        sa.Column('title', sa.String(160), nullable=False), sa.Column('description', sa.Text()),
        sa.Column('priority', sa.String(20), nullable=False), sa.Column('order_type', sa.String(20), nullable=False),
        sa.Column('status', sa.String(20), nullable=False), sa.Column('due_date', sa.Date()),
        sa.Column('checklist', sa.JSON(), nullable=False), sa.Column('technician_notes', sa.Text()),
        sa.Column('labor_hours', sa.Numeric(10,2), nullable=False), sa.Column('repair_cost', sa.Numeric(12,2), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("priority IN ('low','medium','high','critical')", name='ck_work_order_priority'),
        sa.CheckConstraint("order_type IN ('preventive','corrective','inspection','emergency')", name='ck_work_order_type'),
        sa.CheckConstraint("status IN ('open','assigned','in_progress','on_hold','completed','cancelled')", name='ck_work_order_status'),
        sa.CheckConstraint('labor_hours >= 0 AND repair_cost >= 0', name='ck_work_order_nonnegative'))
    op.create_index('ix_work_orders_owner_created', 'work_orders', ['owner_id', 'created_at'])

def downgrade():
    op.drop_index('ix_work_orders_owner_created', table_name='work_orders')
    op.drop_table('work_orders')
