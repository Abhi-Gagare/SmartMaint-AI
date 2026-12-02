from alembic import op
import sqlalchemy as sa
revision='20261122_05'
down_revision='20261122_04'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('organizations', sa.Column('id',sa.Integer(),primary_key=True), sa.Column('name',sa.String(150),nullable=False))
    op.create_table('organization_memberships', sa.Column('id',sa.Integer(),primary_key=True), sa.Column('organization_id',sa.Integer(),sa.ForeignKey('organizations.id',ondelete='RESTRICT'),nullable=False), sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='RESTRICT'),nullable=False), sa.Column('role',sa.String(20),nullable=False), sa.UniqueConstraint('organization_id','user_id',name='uq_membership_org_user'), sa.CheckConstraint("role IN ('admin','manager','technician','viewer')",name='ck_membership_role'))
    op.create_table('organization_invitations', sa.Column('id',sa.Integer(),primary_key=True), sa.Column('organization_id',sa.Integer(),sa.ForeignKey('organizations.id',ondelete='CASCADE'),nullable=False), sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False), sa.Column('invited_by',sa.Integer(),sa.ForeignKey('users.id',ondelete='RESTRICT'),nullable=False), sa.Column('role',sa.String(20),nullable=False), sa.UniqueConstraint('organization_id','user_id',name='uq_org_invitation_user'), sa.CheckConstraint("role IN ('admin','manager','technician','viewer')",name='ck_invitation_role'))
    conn=op.get_bind(); mapping={}
    for user in conn.execute(sa.text('SELECT id, company FROM users')).all():
        oid=conn.execute(sa.text('INSERT INTO organizations (name) VALUES (:name) RETURNING id'),{'name':user.company}).scalar_one(); mapping[user.id]=oid
        conn.execute(sa.text("INSERT INTO organization_memberships (organization_id,user_id,role) VALUES (:org,:user,'admin')"),{'org':oid,'user':user.id})
    for table in ('machines','work_orders'):
        op.add_column(table,sa.Column('organization_id',sa.Integer(),nullable=True))
        for uid,oid in mapping.items(): conn.execute(sa.text(f'UPDATE {table} SET organization_id=:org WHERE owner_id=:user'),{'org':oid,'user':uid})
        op.alter_column(table,'organization_id',nullable=False)
        op.create_foreign_key(f'fk_{table}_organization',table,'organizations',['organization_id'],['id'],ondelete='RESTRICT')
        op.create_index(f'ix_{table}_organization_id',table,['organization_id'])
    op.drop_constraint('uq_machine_owner_asset','machines',type_='unique')
    op.create_unique_constraint('uq_machine_org_asset','machines',['organization_id','asset_code'])

def downgrade():
    raise RuntimeError('Organization migration cannot be automatically reversed without risking shared data.')
