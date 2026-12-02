"""Add membership status and employee activation support."""
from alembic import op
import sqlalchemy as sa
revision='20261122_06'
down_revision='20261122_05'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('organization_memberships', sa.Column('department', sa.String(150)))
    op.add_column('organization_memberships', sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('login_sessions', sa.Column('selected_role', sa.String(20)))
    op.create_table('employee_activations',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('organization_id',sa.Integer(),sa.ForeignKey('organizations.id',ondelete='CASCADE'),nullable=False),
        sa.Column('invited_by',sa.Integer(),sa.ForeignKey('users.id',ondelete='RESTRICT'),nullable=False),
        sa.Column('email',sa.String(320),nullable=False),sa.Column('full_name',sa.String(150),nullable=False),
        sa.Column('role',sa.String(20),nullable=False),sa.Column('department',sa.String(150)),
        sa.Column('token_hash',sa.String(64),nullable=False,unique=True),
        sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('used_at',sa.DateTime(timezone=True)),sa.Column('revoked_at',sa.DateTime(timezone=True)),
        sa.CheckConstraint("role IN ('manager','technician','viewer')",name='ck_employee_activation_role'))
    op.create_index('ix_employee_activations_org_email','employee_activations',['organization_id','email'])

def downgrade():
    raise RuntimeError('User management migration cannot be automatically reversed without risking access or activation data.')
