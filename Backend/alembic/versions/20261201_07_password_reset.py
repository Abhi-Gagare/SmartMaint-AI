"""Add single-use password reset records without changing existing accounts."""
from alembic import op
import sqlalchemy as sa

revision = '20261201_07'
down_revision = '20261122_06'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'password_resets',
        sa.Column('email_hash', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE')),
        sa.Column('token_hash', sa.String(64), unique=True),
        sa.Column('requested_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True)),
        sa.Column('used_at', sa.DateTime(timezone=True)),
    )


def downgrade():
    op.drop_table('password_resets')
