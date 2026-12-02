"""Create account-owned machines without modifying existing auth tables."""
from alembic import op
import sqlalchemy as sa
revision = '20261122_01'
down_revision = '20261122_00'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('machines',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('name', sa.String(150), nullable=False), sa.Column('asset_code', sa.String(80), nullable=False),
        sa.Column('machine_type', sa.String(100), nullable=False), sa.Column('manufacturer', sa.String(150)),
        sa.Column('model_number', sa.String(100)), sa.Column('serial_number', sa.String(100)),
        sa.Column('installation_date', sa.Date()), sa.Column('location', sa.String(150), nullable=False),
        sa.Column('department', sa.String(150)), sa.Column('operational_status', sa.String(30), nullable=False),
        sa.Column('description', sa.Text()), sa.Column('archived', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('archived_at', sa.DateTime(timezone=True)),
        sa.UniqueConstraint('owner_id', 'asset_code', name='uq_machine_owner_asset'))
    op.create_index('ix_machines_owner_archived', 'machines', ['owner_id', 'archived'])

def downgrade():
    op.drop_index('ix_machines_owner_archived', table_name='machines')
    op.drop_table('machines')
