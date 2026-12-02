"""Add private work-order attachments."""
from alembic import op
import sqlalchemy as sa

revision = '20261202_13'
down_revision = '20261202_12'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('work_order_attachments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('organization_id', sa.Integer(), sa.ForeignKey('organizations.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('work_order_id', sa.Integer(), sa.ForeignKey('work_orders.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('uploaded_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('filename', sa.String(255), nullable=False), sa.Column('content_type', sa.String(50), nullable=False),
        sa.Column('data', sa.LargeBinary(), nullable=False),
        sa.Column('removed_at', sa.DateTime(timezone=True)),
        sa.Column('removed_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index('ix_work_order_attachments_organization_id', 'work_order_attachments', ['organization_id'])
    op.create_index('ix_work_order_attachments_work_order_id', 'work_order_attachments', ['work_order_id'])


def downgrade():
    raise RuntimeError('Attachment migration cannot be downgraded automatically because it contains uploaded records.')
