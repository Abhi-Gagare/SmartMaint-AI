"""Add technician parts requests."""
from alembic import op
import sqlalchemy as sa

revision = '20261202_11'
down_revision = '20261202_10'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('parts_requests',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('organization_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('requester_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('work_order_id', sa.Integer(), sa.ForeignKey('work_orders.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('part_id', sa.Integer(), sa.ForeignKey('inventory_parts.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('quantity', sa.Numeric(14,3), nullable=False), sa.Column('notes', sa.Text()),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('stock_movement_id', sa.Integer(), sa.ForeignKey('stock_movements.id', ondelete='RESTRICT'), unique=True),
        sa.Column('decided_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT')),
        sa.Column('decided_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('quantity > 0', name='ck_parts_request_quantity'),
        sa.CheckConstraint("status IN ('pending','fulfilled','rejected','cancelled')", name='ck_parts_request_status'),
        sa.CheckConstraint("(status = 'fulfilled') = (stock_movement_id IS NOT NULL)", name='ck_parts_request_movement'))
    op.create_index('ix_parts_requests_organization_id', 'parts_requests', ['organization_id'])


def downgrade():
    raise RuntimeError('Parts-request migration cannot be downgraded automatically because it contains history.')
