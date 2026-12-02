"""Add integrity safeguards and an easy-to-read machine register."""
from alembic import op
revision = '20261122_03'
down_revision = '20261122_02'
branch_labels = None
depends_on = None

def upgrade():
    op.create_foreign_key('fk_login_sessions_user_id', 'login_sessions', 'users', ['user_id'], ['id'], ondelete='CASCADE')
    op.create_check_constraint('ck_machines_operational_status', 'machines', "operational_status IN ('operational', 'idle', 'maintenance', 'out_of_service')")
    op.create_check_constraint('ck_machines_archive_timestamp', 'machines', '(archived = (archived_at IS NOT NULL))')
    op.create_check_constraint('ck_machine_images_content_type', 'machine_images', "content_type IN ('image/jpeg', 'image/png', 'image/webp')")
    op.execute('''CREATE VIEW machine_register AS
        SELECT m.id, m.name AS machine_name, m.asset_code, m.machine_type,
               m.manufacturer, m.model_number, m.serial_number, m.installation_date,
               m.location, m.department, m.operational_status, m.archived,
               m.created_at AS registration_date, (i.machine_id IS NOT NULL) AS has_image,
               u.full_name AS account_owner, u.company
        FROM machines m JOIN users u ON u.id = m.owner_id
        LEFT JOIN machine_images i ON i.machine_id = m.id''')

def downgrade():
    op.execute('DROP VIEW machine_register')
    op.drop_constraint('ck_machine_images_content_type', 'machine_images', type_='check')
    op.drop_constraint('ck_machines_archive_timestamp', 'machines', type_='check')
    op.drop_constraint('ck_machines_operational_status', 'machines', type_='check')
    op.drop_constraint('fk_login_sessions_user_id', 'login_sessions', type_='foreignkey')
