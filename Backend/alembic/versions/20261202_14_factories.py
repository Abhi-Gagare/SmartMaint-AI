"""Add optional organization-owned factories without altering existing locations."""
from alembic import op
import sqlalchemy as sa

revision='20261202_14'
down_revision='20261202_13'
branch_labels=None
depends_on=None


def upgrade():
    op.create_table('factories',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('organization_id',sa.Integer(),sa.ForeignKey('organizations.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('code',sa.String(80),nullable=False),sa.Column('name',sa.String(150),nullable=False),
        sa.Column('address',sa.String(500)),sa.Column('archived',sa.Boolean(),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.UniqueConstraint('organization_id','code',name='uq_factory_org_code'),
        sa.UniqueConstraint('organization_id','id',name='uq_factory_org_id'))
    op.create_index('ix_factories_organization_id','factories',['organization_id'])
    op.add_column('machines',sa.Column('factory_id',sa.Integer()))
    op.create_foreign_key('fk_machine_org_factory','machines','factories',['organization_id','factory_id'],['organization_id','id'],ondelete='RESTRICT')
    op.create_index('ix_machines_factory_id','machines',['factory_id'])


def downgrade():
    raise RuntimeError('Factory migration cannot be downgraded automatically because it contains factory assignments.')
