"""Store one private image per machine."""
from alembic import op
import sqlalchemy as sa
revision = '20261122_02'
down_revision = '20261122_01'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('machine_images', sa.Column('machine_id', sa.Integer(), sa.ForeignKey('machines.id', ondelete='CASCADE'), primary_key=True), sa.Column('content_type', sa.String(30), nullable=False), sa.Column('data', sa.LargeBinary(), nullable=False))

def downgrade():
    op.drop_table('machine_images')
