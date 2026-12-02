"""Add inventory parts and stock movement history."""
from alembic import op
import sqlalchemy as sa

revision = '20261202_10'
down_revision = '20261202_09'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('inventory_parts',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('organization_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('code', sa.String(80), nullable=False), sa.Column('name', sa.String(160), nullable=False),
        sa.Column('unit', sa.String(40), nullable=False), sa.Column('description', sa.Text()),
        sa.Column('quantity', sa.Numeric(14,3), nullable=False), sa.Column('reorder_level', sa.Numeric(14,3), nullable=False),
        sa.Column('archived', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('organization_id', 'code', name='uq_inventory_org_code'),
        sa.CheckConstraint('quantity >= 0 AND reorder_level >= 0', name='ck_inventory_nonnegative'))
    op.create_index('ix_inventory_parts_organization_id', 'inventory_parts', ['organization_id'])
    op.create_table('stock_movements',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('organization_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('part_id', sa.Integer(), sa.ForeignKey('inventory_parts.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('quantity_change', sa.Numeric(14,3), nullable=False), sa.Column('balance_after', sa.Numeric(14,3), nullable=False),
        sa.Column('reason', sa.String(500), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('quantity_change <> 0', name='ck_stock_movement_nonzero'),
        sa.CheckConstraint('balance_after >= 0', name='ck_stock_movement_balance'))
    op.create_index('ix_stock_movements_organization_id', 'stock_movements', ['organization_id'])
    op.create_index('ix_stock_movements_part_id', 'stock_movements', ['part_id'])


def downgrade():
    raise RuntimeError('Inventory migration cannot be downgraded automatically because it contains stock history.')
