"""Baseline the existing authentication schema, preserving installed databases."""
from alembic import op
import sqlalchemy as sa
revision = '20261122_00'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if 'users' not in existing:
        op.create_table('users', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('email', sa.String(320), nullable=False), sa.Column('company', sa.String(150), nullable=False), sa.Column('full_name', sa.String(150), nullable=False), sa.Column('password_hash', sa.String(255), nullable=False), sa.Column('verified', sa.Boolean(), nullable=False), sa.Column('code_hash', sa.String(64)), sa.Column('code_expires', sa.DateTime(timezone=True)), sa.Column('attempts', sa.Integer(), nullable=False), sa.Column('code_sent', sa.DateTime(timezone=True)))
        op.create_index('ix_users_email', 'users', ['email'], unique=True)
    if 'login_sessions' not in existing:
        op.create_table('login_sessions', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('token_hash', sa.String(64), nullable=False), sa.Column('user_id', sa.Integer(), nullable=False), sa.Column('expires', sa.DateTime(timezone=True), nullable=False))
        op.create_index('ix_login_sessions_token_hash', 'login_sessions', ['token_hash'], unique=True)
        op.create_index('ix_login_sessions_user_id', 'login_sessions', ['user_id'])
    if 'login_attempts' not in existing:
        op.create_table('login_attempts', sa.Column('email_hash', sa.String(64), primary_key=True), sa.Column('failures', sa.Integer(), nullable=False), sa.Column('window_start', sa.DateTime(timezone=True), nullable=False))

def downgrade():
    # Existing authentication tables may predate Alembic and must not be dropped.
    pass
